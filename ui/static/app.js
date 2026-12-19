"use strict";

// Card encoding mirrors core/cards.py: card id = rank * 4 + suit. The page keeps the game
// record (setup + event log, the same JSON track.py saves) and sends it with every request;
// the server replays it with the tracker and returns what to show.
const RANKS = ["3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A", "2"];
const RANK_NAMES = ["3", "4", "5", "6", "7", "8", "9", "10", "Jack", "Queen", "King", "Ace", "2"];
const SUIT_LETTERS = ["S", "C", "D", "H"];
const SUIT_SYMBOLS = ["♠", "♣", "♦", "♥"];
const SUIT_NAMES = ["spades", "clubs", "diamonds", "hearts"];
const GAME_KEY = "tien-len-tracker/game-v1";
const DRAFT_KEY = "tien-len-tracker/setup-v1";
const SETTINGS_KEY = "tien-len-tracker/settings-v1";
const THREE_OF_SPADES = 0;

const rankOf = (id) => Math.floor(id / 4);
const suitOf = (id) => id % 4;
const isRed = (id) => suitOf(id) >= 2;
const cardText = (id) => RANKS[rankOf(id)] + SUIT_LETTERS[suitOf(id)];
const cardId = (text) => RANKS.indexOf(text.slice(0, -1)) * 4 + SUIT_LETTERS.indexOf(text.slice(-1));
const sorted = (ids) => [...ids].sort((a, b) => a - b);

// ---------------------------------------------------------------- state

let game = readStorage(GAME_KEY); // the canonical record: { format, setup, events }
let view = null; // what the server derived from `game`
let draft = Object.assign(defaultDraft(), readStorage(DRAFT_KEY) || {});
// Application settings live in this browser: rules for new games, theme, display. Each game keeps
// its own rules in its record, so changing settings never changes a game already being played.
let settings = Object.assign({ rules: null, theme: "light", showFractions: true }, readStorage(SETTINGS_KEY) || {});
let ruleDefaults = null; // from the server: Python's GameRules defaults
let choppingLabels = []; // [{key, label}] from the server
let settingsDraft = null; // working copy while the Settings dialog is open
let handPick = new Set(); // your cards picked, to analyse or play
let seenPick = new Set(); // unseen cards picked as an opponent's play
let busy = false;
let message = null; // { kind: "error" | "info", text, observeAction }
let setupError = "";
let report = null; // { key, loading } | { key, data } | { key, error }
let reportNumber = 0;
let newGameArmed = false;
let newGameTimer = null;

function defaultDraft() {
  return { hand: [], names: ["A", "B", "C"], clockwise: true, threeSpades: false, firstPlay3s: false, starter: null };
}

function readStorage(key) {
  try {
    return JSON.parse(localStorage.getItem(key));
  } catch (error) {
    return null;
  }
}

function saveDraft() {
  localStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
}

function saveSettings() {
  localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
}

// The rules a new game would use: the saved settings, or the defaults if none were saved.
function newGameRules() {
  const rules = settings.rules || ruleDefaults;
  return rules && { suit_order: rules.suit_order, same_rank_pairs_compare_by_suit: rules.same_rank_pairs_compare_by_suit, chopping: rules.chopping };
}

function applyTheme() {
  const dark = settings.theme === "dark" || (settings.theme === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}

async function post(path, body) {
  try {
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    return await response.json();
  } catch (error) {
    return { ok: false, error: "Cannot reach the local server. Is “python -m ui” still running?" };
  }
}

function adopt(result) {
  game = result.game;
  view = result.view;
  localStorage.setItem(GAME_KEY, JSON.stringify(game));
  handPick.clear();
  seenPick.clear();
  report = null;
  reportNumber++; // a report still on its way was computed for the old position
  message = null;
}

// ---------------------------------------------------------------- setup

function names() {
  return ["You", ...draft.names.map((name, index) => name.trim() || ["A", "B", "C"][index])];
}

function draftOrder() {
  return draft.clockwise ? [0, 1, 2, 3] : [0, 3, 2, 1];
}

function starterOptions() {
  return draft.threeSpades ? [1, 2, 3] : [0, 1, 2, 3];
}

function draftStarter() {
  if (draft.threeSpades && draft.hand.includes(THREE_OF_SPADES)) return 0;
  return starterOptions().includes(draft.starter) ? draft.starter : null;
}

async function startGame() {
  setupError = "";
  const starter = draftStarter();
  if (draft.hand.length !== 13) setupError = `Pick all 13 of your cards first (you have ${draft.hand.length}).`;
  else if (starter === null) setupError = "Choose who takes the first turn.";
  if (setupError) {
    render();
    return;
  }
  busy = true;
  render();
  const result = await post("/api/new-game", {
    hand: sorted(draft.hand).map(cardText),
    names: names().slice(1),
    clockwise: draft.clockwise,
    three_spades_rule: draft.threeSpades,
    first_play_3s: draft.threeSpades && draft.firstPlay3s,
    starter,
    rules: newGameRules(),
  });
  busy = false;
  if (result.ok) adopt(result);
  else setupError = result.error;
  render();
}

// ---------------------------------------------------------------- play

async function submit(action) {
  if (busy || !game) return;
  busy = true;
  render();
  const result = await post("/api/game", { game, action });
  busy = false;
  if (result.ok) adopt(result);
  else message = { kind: "error", text: `Not recorded: ${result.error}`, observeAction: result.unsupported ? { ...action, observe_only: true } : null };
  render();
  refreshReport();
}

function playPicked() {
  const mine = view.current === view.main;
  const ids = sorted(mine ? handPick : seenPick);
  if (ids.length) submit({ type: "play", player: view.current, cards: ids.map(cardText), observe_only: false });
}

async function undo() {
  if (busy || !game || !game.events.length) return;
  busy = true;
  render();
  const result = await post("/api/game", { game: { ...game, events: game.events.slice(0, -1) } });
  busy = false;
  if (result.ok) {
    adopt(result);
    message = { kind: "info", text: "Took back the last action." };
  } else {
    message = { kind: "error", text: result.error };
  }
  render();
}

function saveToFile() {
  const blob = new Blob([JSON.stringify(game, null, 2)], { type: "application/json" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = `tien-len-game-${new Date().toISOString().slice(0, 10)}.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  message = { kind: "info", text: "Saved. Load the file here or with: python track.py --load FILE" };
  render();
}

async function loadFromFile(file) {
  let data;
  try {
    data = JSON.parse(await file.text());
  } catch (error) {
    data = null;
  }
  busy = true;
  render();
  const result = data ? await post("/api/game", { game: data }) : { ok: false, error: "That file is not a saved game." };
  busy = false;
  if (result.ok) {
    adopt(result);
    message = { kind: "info", text: `Loaded a game with ${game.events.length} actions.` };
  } else if (game) {
    message = { kind: "error", text: `Could not load that file: ${result.error}` };
  } else {
    setupError = `Could not load that file: ${result.error}`;
  }
  render();
}

function newGameClicked() {
  if (!newGameArmed) {
    newGameArmed = true; // a second click within 4 seconds confirms
    clearTimeout(newGameTimer);
    newGameTimer = setTimeout(() => {
      newGameArmed = false;
      render();
    }, 4000);
    render();
    return;
  }
  newGameArmed = false;
  // The next game is usually the same people at the same table: keep their names and the
  // direction of play. The new hand and who starts are asked again, never assumed.
  const order = view.turn_order.join(",");
  if (view.main === 0 && (order === "0,1,2,3" || order === "0,3,2,1")) {
    draft.names = [1, 2, 3].map(playerName);
    draft.clockwise = order === "0,1,2,3";
  }
  game = null;
  view = null;
  localStorage.removeItem(GAME_KEY);
  draft.hand = [];
  draft.starter = null;
  saveDraft();
  handPick.clear();
  seenPick.clear();
  report = null;
  message = null;
  render();
}

// Odds for the picked cards, whatever combination they form; the server recognises it with the
// tracker's own rules and says so if the cards form none.
async function refreshReport() {
  const ids = sorted(handPick);
  const key = ids.length ? ids.map(cardText).join(" ") : null;
  if (!key || !game || !view || view.winner !== null) {
    report = null;
    renderSelection();
    return;
  }
  if (report && report.key === key && !report.error) return;
  const number = ++reportNumber;
  report = { key, loading: true };
  renderSelection();
  const result = await post("/api/report", { game, move: key.split(" ") });
  if (number !== reportNumber) return; // a newer pick replaced this one
  report = result.ok ? { key, data: result.report } : { key, error: result.error };
  renderSelection();
}

// ---------------------------------------------------------------- rendering helpers

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function playerName(id) {
  return view.players.find((player) => player.id === id).name;
}

function whoseTurn(id) {
  return id === view.main ? "Your turn" : `${escapeHtml(playerName(id))}'s turn`;
}

function cardHtml(id) {
  return `<span class="${isRed(id) ? "red" : ""}">${RANKS[rankOf(id)]}${SUIT_SYMBOLS[suitOf(id)]}</span>`;
}

function cardsHtml(texts) {
  return texts.map(cardId).map(cardHtml).join(" ");
}

function tile(id, { where, clickable = false, classes = [], badge = null, label = "" }) {
  const all = ["card", isRed(id) ? "red" : "", ...classes].filter(Boolean).join(" ");
  const face = `<span class="rank">${RANKS[rankOf(id)]}</span><span class="suit">${SUIT_SYMBOLS[suitOf(id)]}</span>`;
  const owner = badge ? `<span class="owner">${escapeHtml(badge)}</span>` : "";
  const name = `${RANK_NAMES[rankOf(id)]} of ${SUIT_NAMES[suitOf(id)]}${label ? `, ${label}` : ""}`;
  if (!clickable) return `<span class="${all}" role="img" aria-label="${escapeHtml(name)}">${face}${owner}</span>`;
  const pressed = classes.includes("picked");
  return `<button type="button" class="${all}" data-card="${id}" data-where="${where}" aria-label="${escapeHtml(name)}" aria-pressed="${pressed}">${face}${owner}</button>`;
}

function chance(value) {
  if (value.exact === "0") return "0%";
  if (value.exact === "1") return "100%";
  if (value.percentage < 0.01) return "<0.01%";
  if (value.percentage > 99.99) return ">99.99%";
  return `${value.percentage.toFixed(2)}%`;
}

function focusKeyOf(element) {
  if (!element || !element.dataset) return null;
  if (element.dataset.card) return `[data-where="${element.dataset.where}"][data-card="${element.dataset.card}"]`;
  if (element.dataset.action) return `[data-action="${element.dataset.action}"]`;
  return null;
}

function render() {
  const focusKey = focusKeyOf(document.activeElement);
  const playing = Boolean(game && view);
  document.body.dataset.view = playing ? "play" : "setup";
  document.body.classList.toggle("busy", busy);
  if (playing) renderPlay();
  else renderSetup();
  if (focusKey) document.querySelector(focusKey)?.focus();
}

// ---------------------------------------------------------------- setup screen

function renderSetup() {
  const hand = new Set(draft.hand);
  let html = "";
  for (let suit = 0; suit < 4; suit++) {
    html += `<span class="suit-label${suit >= 2 ? " red" : ""}" aria-hidden="true">${SUIT_SYMBOLS[suit]}</span>`;
    for (let rank = 0; rank < 13; rank++) {
      const id = rank * 4 + suit;
      html += tile(id, { where: "setup", clickable: true, classes: hand.has(id) ? ["in-hand"] : [], label: hand.has(id) ? "in your hand" : "" });
    }
  }
  document.getElementById("setup-deck").innerHTML = html;
  const count = draft.hand.length;
  const countLine = document.getElementById("setup-count");
  countLine.textContent = count === 13 ? "You have all 13 cards." : `You have picked ${count} of 13.`;
  countLine.classList.toggle("problem", count > 13);

  const all = names();
  [1, 2, 3].forEach((index) => {
    const input = document.getElementById(`name-${index}`);
    if (document.activeElement !== input) input.value = draft.names[index - 1];
  });
  document.getElementById("label-clockwise").textContent = `Clockwise: ${all[1]} plays after you`;
  document.getElementById("label-counterclockwise").textContent = `Counterclockwise: ${all[3]} plays after you`;
  for (const radio of document.querySelectorAll('input[name="direction"]')) {
    radio.checked = (radio.value === "clockwise") === draft.clockwise;
  }
  document.getElementById("rule-3s").checked = draft.threeSpades;
  document.getElementById("rule-first-3s").checked = draft.firstPlay3s;
  document.getElementById("first-play-row").hidden = !draft.threeSpades;

  const starterRow = document.getElementById("starter-row");
  const starter = draftStarter();
  if (draft.threeSpades && draft.hand.includes(THREE_OF_SPADES)) {
    starterRow.innerHTML = `<p class="decided">You hold 3♠, so you take the first turn.</p>`;
  } else {
    const question = draft.threeSpades ? "Who started? (They hold 3♠.)" : "Who takes the first turn?";
    const options = starterOptions()
      .map((id) => `<option value="${id}"${id === starter ? " selected" : ""}>${escapeHtml(all[id])}</option>`)
      .join("");
    starterRow.innerHTML =
      `<label>${question} <select id="starter"><option value=""${starter === null ? " selected" : ""}>choose…</option>${options}</select></label>`;
  }

  const order = draftOrder();
  let preview = `Order of play: ${order.map((id) => escapeHtml(all[id])).join(" → ")} → back to You.`;
  if (starter !== null) {
    const start = order.indexOf(starter);
    const rotated = [...order.slice(start), ...order.slice(0, start)];
    preview += ` <strong>${escapeHtml(all[starter])}</strong> ${starter === 0 ? "start" : "starts"}, so the first turns go ${rotated
      .map((id) => escapeHtml(all[id]))
      .join(" → ")}.`;
  } else {
    preview += " Choose who starts.";
  }
  document.getElementById("order-preview").innerHTML = preview;
  document.getElementById("setup-rules").textContent = `Rules for this game: ${rulesSummary(newGameRules())}`;
  document.getElementById("start-game").disabled = busy || count !== 13 || starter === null || !ruleDefaults;
  document.getElementById("setup-error").textContent = setupError;
}

// ---------------------------------------------------------------- play screen

function renderPlay() {
  const finished = view.winner !== null;
  const banner = document.getElementById("banner");
  if (finished) {
    banner.innerHTML = view.winner === view.main
      ? `<strong>Game over: you played your last card and win.</strong>`
      : `<strong>Game over: ${escapeHtml(playerName(view.winner))} played their last card and wins.</strong>`;
  } else {
    const order = view.order_from_here
      .map((id) => {
        const player = view.players.find((p) => p.id === id);
        return escapeHtml(player.name) + (player.passed ? " <span class=\"muted\">(passed)</span>" : "");
      })
      .join(" → ");
    const anyPassed = view.players.some((p) => p.passed);
    banner.innerHTML =
      `<span class="step">Round ${view.round}</span><span class="banner-text"><strong>${whoseTurn(view.current)}.</strong> ` +
      `Order of play from here: ${order}.${anyPassed ? " Players who passed are skipped until someone wins the round." : ""}</span>`;
  }

  renderSeats(finished);
  renderTableArea(finished);
  renderAction(finished);
  renderDeck(finished);
  renderHand(finished);
  renderSelection();
  renderMoves();
  renderKnowledge();
  renderHistory();

  document.getElementById("game-rules").textContent = `This game's rules (fixed for the whole game): ${rulesSummary(view.rules)}`;
  document.getElementById("undo").disabled = busy || !game.events.length;
  const newGame = document.getElementById("new-game");
  newGame.textContent = newGameArmed ? "Click again to discard this game" : "New game";
  newGame.classList.toggle("armed", newGameArmed);
}

function renderSeats(finished) {
  const seats = view.order_from_here.map((id) => {
    const player = view.players.find((p) => p.id === id);
    const badges = [];
    if (!finished && id === view.current) badges.push(`<span class="badge now">${id === view.main ? "your turn" : "to play"}</span>`);
    if (player.passed) badges.push(`<span class="badge quiet">passed</span>`);
    if (view.table && view.table.player === id) badges.push(`<span class="badge lead">on the table</span>`);
    if (finished && view.winner === id) badges.push(`<span class="badge now">winner</span>`);
    const classes = ["seat", !finished && id === view.current ? "current" : "", player.passed ? "passed" : ""].filter(Boolean).join(" ");
    return (
      `<div class="${classes}"><div class="seat-name">${escapeHtml(player.name)}</div>` +
      `<div class="seat-count"><span class="count">${player.remaining}</span> card${player.remaining === 1 ? "" : "s"}</div>` +
      `<div class="seat-badges">${badges.join("")}</div></div>`
    );
  });
  document.getElementById("seats").innerHTML = seats.join(`<span class="arrow" aria-hidden="true">→</span>`);
}

function renderTableArea(finished) {
  const area = document.getElementById("table-area");
  const table = view.table;
  if (table) {
    const tiles = table.cards.map((text) => tile(cardId(text), { where: "table" })).join("");
    // An observation-only play is described as such by the tracker ("... (observation only)").
    area.innerHTML =
      `<div class="table-cards">${tiles}</div><p>${escapeHtml(table.description)}, played by <strong>${escapeHtml(playerName(table.player))}</strong></p>`;
  } else if (!finished) {
    area.innerHTML = `<p class="muted">The table is empty: ${view.current === view.main ? "you lead" : `${escapeHtml(playerName(view.current))} leads`} and must play.</p>`;
  } else {
    area.innerHTML = "";
  }
}

function renderAction(finished) {
  const box = document.getElementById("action");
  let html = "";
  if (finished) {
    html = `<p>The game is over. Undo takes back the last card if it was recorded by mistake.</p>`;
  } else if (view.current === view.main) {
    const count = handPick.size;
    const how = view.can_pass
      ? "Pick cards in <em>Your hand</em> to see the odds, then play them or pass."
      : "You lead the round and must play: pick cards in <em>Your hand</em> to see the odds, then play them.";
    html =
      `<p><strong>Your turn.</strong> ${how}</p>` +
      `<div class="buttons"><button type="button" data-action="play"${busy || !count ? " disabled" : ""}>Play these cards${count ? ` (${count})` : ""}</button>` +
      (view.can_pass ? `<button type="button" class="secondary" data-action="pass"${busy ? " disabled" : ""}>Pass</button>` : "") +
      `</div>`;
  } else {
    const name = escapeHtml(playerName(view.current));
    const count = seenPick.size;
    const how = view.can_pass
      ? `Click the cards ${name} played in the grid below, then press “${name} played these”, or press “${name} passed”.`
      : `${name} leads the round and must play: click those cards in the grid below, then press “${name} played these”.`;
    html =
      `<p><strong>${name}'s turn.</strong> ${how}</p>` +
      `<div class="buttons"><button type="button" data-action="play"${busy || !count ? " disabled" : ""}>${name} played these${count ? ` (${count})` : ""}</button>` +
      (view.can_pass ? `<button type="button" class="secondary" data-action="pass"${busy ? " disabled" : ""}>${name} passed</button>` : "") +
      (count ? `<button type="button" class="secondary" data-action="clear">Clear</button>` : "") +
      `</div>`;
  }
  if (message) {
    html +=
      `<div class="message ${message.kind}">${escapeHtml(message.text)}` +
      (message.observeAction
        ? `<div class="buttons"><button type="button" class="secondary" data-action="observe">It really happened: record it as observation only</button></div>`
        : "") +
      `</div>`;
  }
  box.innerHTML = html;
}

function renderDeck(finished) {
  const hand = new Set(view.main_hand.map(cardId));
  const opponentTurn = !finished && view.current !== view.main;
  let html = "";
  for (let suit = 0; suit < 4; suit++) {
    html += `<span class="suit-label${suit >= 2 ? " red" : ""}" aria-hidden="true">${SUIT_SYMBOLS[suit]}</span>`;
    for (let rank = 0; rank < 13; rank++) {
      const id = rank * 4 + suit;
      const text = cardText(id);
      const playedBy = view.played_by[text];
      const fixedOwner = view.fixed[text];
      let options;
      if (hand.has(id)) options = { classes: ["in-hand"], label: "in your hand" };
      else if (playedBy !== undefined) {
        options = { classes: ["played"], badge: playerName(playedBy).slice(0, 1).toUpperCase(), label: `played by ${playerName(playedBy)}` };
      } else if (fixedOwner !== undefined) {
        options = { classes: ["fixed"], badge: playerName(fixedOwner).slice(0, 1).toUpperCase(), label: `known to be held by ${playerName(fixedOwner)}` };
      } else {
        options = { classes: [], label: "unseen" };
      }
      const pickable = opponentTurn && !hand.has(id) && playedBy === undefined && (fixedOwner === undefined || fixedOwner === view.current);
      if (seenPick.has(id)) options.classes = [...options.classes, "picked"];
      html += tile(id, { where: "deck", clickable: pickable, ...options });
    }
  }
  const deck = document.getElementById("deck");
  deck.innerHTML = html;
  deck.classList.toggle("picking", opponentTurn);
}

function renderHand(finished) {
  const hand = view.main_hand.map(cardId);
  document.getElementById("hand").innerHTML = hand.length
    ? hand.map((id) => tile(id, { where: "hand", clickable: !finished, classes: handPick.has(id) ? ["in-hand", "picked"] : ["in-hand"] })).join("")
    : `<p class="muted">No cards left.</p>`;
}

function renderSelection() {
  const box = document.getElementById("selection");
  if (!view) return;
  if (view.winner !== null) {
    box.innerHTML = `<p class="muted">The game is over.</p>`;
    return;
  }
  const ids = sorted(handPick);
  if (!ids.length) {
    box.innerHTML = `<p class="muted">Pick cards from your hand, or a move below, to see which opponents could counter them.</p>`;
    return;
  }
  const picked = `<p class="chosen">${ids.map(cardHtml).join(" ")}</p>`;
  if (!report || report.key !== ids.map(cardText).join(" ") || report.loading) {
    box.innerHTML = `${picked}<p class="muted">Calculating…</p>`;
    return;
  }
  if (report.error) {
    box.innerHTML = `${picked}<p class="muted">${escapeHtml(report.error)}</p>`;
    return;
  }
  const data = report.data;
  const status = data.playability;
  let statusLine;
  if (status.status === "playable") statusLine = `<p class="status-ok">You can play this now.</p>`;
  else statusLine = `<p class="note">${escapeHtml(status.message)}</p>`;
  const ending = status.ends_game
    ? `<p class="warning">Playing these cards empties your hand and ends the game, so nobody gets to respond. ` +
      `The numbers below only say whether opponents hold a counter, not a chance of losing.</p>`
    : "";
  const categoryRows = data.categories
    .map((c) => `<tr><td>${escapeHtml(c.label)}</td><td class="num">${withExact(c.now)}</td></tr>`)
    .join("");
  const overlap = data.categories.length > 1
    ? `<p class="muted small">These kinds of counter overlap, so they do not add up to the combined value, which is computed directly.</p>`
    : "";
  const switchedOff = data.switched_off.length
    ? `<p class="muted small">Not counted, because this game's rules switch them off: ${data.switched_off.map(escapeHtml).join(", ")}.</p>`
    : "";
  const opponentRows = data.opponents
    .map(
      (o) =>
        `<tr><td>${escapeHtml(o.name)}</td><td class="num">${chance(o.holds)}</td><td>${o.may_respond ? "yes" : "no (passed)"}</td>` +
        `<td class="num"><strong>${chance(o.now)}</strong></td></tr>`
    )
    .join("");
  box.innerHTML =
    `<p class="chosen">${ids.map(cardHtml).join(" ")} <span class="kind">${escapeHtml(data.name)}</span></p>` +
    statusLine + ending +
    `<table class="report categories"><thead><tr><th>Counter</th><th class="num">an opponent who may respond now holds one</th></tr></thead>` +
    `<tbody>${categoryRows}` +
    `<tr class="total"><td>Any applicable counter</td><td class="num"><strong>${withExact(data.any_now)}</strong></td></tr>` +
    `<tr><td>No applicable counter</td><td class="num">${withExact(data.none_now)}</td></tr></tbody></table>` +
    overlap + switchedOff +
    `<table class="report"><thead><tr><th>Opponent</th><th class="num">holds a counter</th><th>may respond now</th><th class="num">can counter now</th></tr></thead>` +
    `<tbody>${opponentRows}</tbody></table>` +
    `<p class="muted">At least one opponent holds a counter, counting those who passed: ${withExact(data.any)}</p>`;
}

function withExact(value) {
  return settings.showFractions && value.exact !== "0" && value.exact !== "1"
    ? `${chance(value)} <span class="exact">${escapeHtml(value.exact)}</span>`
    : chance(value);
}

const KIND_TITLES = { single: "Singles", pair: "Pairs", triple: "Triples", four_of_a_kind: "Four of a kind" };

function renderMoves() {
  const container = document.getElementById("moves");
  const hint = document.getElementById("moves-hint");
  if (view.winner !== null || !view.moves.length) {
    container.innerHTML = `<p class="muted">—</p>`;
    hint.textContent = "";
    return;
  }
  // On your turn, moves that cannot be played now (they do not beat the table, or break the
  // opening rule) are greyed out. They stay clickable for the odds.
  const myTurn = view.current === view.main;
  const blocked = (move) => myTurn && !move.playable_now;
  const anyBlocked = view.moves.some(blocked);
  if (!myTurn) hint.textContent = `It is ${playerName(view.current)}'s turn, so these are what-ifs for now.`;
  else if (view.table) hint.textContent = "Greyed-out moves do not beat the table.";
  else hint.textContent = anyBlocked ? "Greyed-out moves break the opening rule: the first play must include 3♠." : "You lead, so any of them can be played.";
  const groups = { single: [], pair: [], triple: [], four_of_a_kind: [] };
  for (const move of view.moves) groups[move.kind].push(move);
  const active = sorted(handPick).map(cardText).join(" ");
  const classes = (base, move) => [base, move.cards.join(" ") === active ? "active" : "", blocked(move) ? "blocked" : ""].filter(Boolean).join(" ");
  const label = (move) => `${move.cards.join(" ")}: ${chance(move)}${blocked(move) ? ", cannot be played now" : ""}`;
  let html = "";
  if (groups.single.length) {
    html +=
      `<h4>Singles</h4><div class="chips">` +
      groups.single
        .map(
          (move) =>
            `<button type="button" class="${classes("chip", move)}" data-cards="${move.cards.join(" ")}" aria-label="${label(move)}">` +
            `${cardsHtml(move.cards)}<span class="chip-chance">${chance(move)}</span></button>`
        )
        .join("") +
      `</div>`;
  }
  for (const kind of ["pair", "triple", "four_of_a_kind"]) {
    const title = KIND_TITLES[kind];
    if (!groups[kind].length) continue;
    html +=
      `<h4>${title}</h4><table class="moves-table"><tbody>` +
      groups[kind]
        .map(
          (move) =>
            `<tr data-cards="${move.cards.join(" ")}" class="${classes("", move)}" title="${label(move)}"><td class="move-name">${cardsHtml(move.cards)}</td>` +
            `<td><div class="bar"><span style="width:${move.percentage}%"></span></div></td><td class="num">${chance(move)}</td></tr>`
        )
        .join("") +
      `</tbody></table>`;
  }
  if (view.sequences.length) {
    // Sequence odds need the larger streak calculation, so they are worked out when you pick one.
    html +=
      `<h4>Straights and consecutive pairs</h4><p class="hint">Pick one to work out its odds.</p><div class="chips">` +
      view.sequences
        .map((sequence) => {
          const key = sequence.cards.join(" ");
          return `<button type="button" class="chip sequence${key === active ? " active" : ""}" data-cards="${key}" ` +
            `aria-label="${escapeHtml(sequence.description)}">${cardsHtml(sequence.cards)}</button>`;
        })
        .join("") +
      `</div>`;
  }
  container.innerHTML = html;
}

function suitOrderText(order) {
  return order.map((suit) => SUIT_SYMBOLS[suit]).join(" < ");
}

// One line describing a rule set, compared with the defaults.
function rulesSummary(rules) {
  if (!rules || !ruleDefaults) return "";
  const parts = [];
  if (rules.suit_order.join() !== ruleDefaults.suit_order.join()) parts.push(`suit order ${suitOrderText(rules.suit_order)}`);
  if (rules.same_rank_pairs_compare_by_suit !== ruleDefaults.same_rank_pairs_compare_by_suit) {
    parts.push(rules.same_rank_pairs_compare_by_suit ? "pairs of one rank compare by suit" : "pairs of one rank never beat each other");
  }
  const chopping = rules.chopping;
  if (!chopping.enabled) parts.push("no chopping");
  else {
    const off = choppingLabels.filter((item) => item.key !== "enabled" && !chopping[item.key]);
    if (off.length) parts.push(`chopping on except: ${off.map((item) => item.label.toLowerCase()).join("; ")}`);
  }
  return parts.length ? `Custom rules: ${parts.join(", ")}.` : "Standard rules: suits ♠ < ♣ < ♦ < ♥, every chopping relation on.";
}

function renderKnowledge() {
  const opponents = view.players.filter((p) => !p.is_main);
  let html = opponents
    .map((p) => {
      const original = p.original_hand
        ? `original hand fully known: ${cardsHtml(p.original_hand)}`
        : `original hand: ${p.original_known} of 13 cards known`;
      return (
        `<div class="who"><strong>${escapeHtml(p.name)}</strong>: ${p.remaining} card${p.remaining === 1 ? "" : "s"} left, ${p.unknown_slots} unknown` +
        `<br><span class="muted">played:</span> ${p.revealed.length ? cardsHtml(p.revealed) : "—"}` +
        `<br><span class="muted">known to hold now:</span> ${p.known.length ? cardsHtml(p.known) : "—"}` +
        `<br><span class="muted">${original}</span></div>`
      );
    })
    .join("");
  if (view.ownership.length) {
    const shares = view.ownership.map((share) => `${escapeHtml(share.name)} ${share.slots}/${view.unknown_count} (${chance(share)})`).join(", ");
    html += `<p class="odds">Each of the ${view.unknown_count} unseen cards whose owner is unknown is with: ${shares}. Without more evidence the model cannot tell those cards apart.</p>`;
  }
  const fixed = Object.entries(view.fixed);
  if (fixed.length) {
    html += `<p class="odds">Known for certain: ${fixed.map(([card, owner]) => `${cardsHtml([card])} with ${escapeHtml(playerName(owner))}`).join(", ")}.</p>`;
  }
  document.getElementById("knowledge").innerHTML = html;
}

function renderHistory() {
  document.getElementById("history").innerHTML = view.history.length
    ? view.history
        .map(
          (item) =>
            `<li>Round ${item.round}: ${escapeHtml(playerName(item.player))} ` +
            (item.type === "pass" ? "passed" : `played ${cardsHtml(item.cards)}${item.observe_only ? " (observation only)" : ""}`) +
            ` <span class="muted">(${item.left} left)</span></li>`
        )
        .join("")
    : `<li class="muted">No actions yet.</li>`;
}

// ---------------------------------------------------------------- events

function cardFrom(event) {
  const button = event.target.closest("button[data-card]");
  return button ? Number(button.dataset.card) : null;
}

document.getElementById("setup-deck").addEventListener("click", (event) => {
  const id = cardFrom(event);
  if (id === null) return;
  draft.hand = draft.hand.includes(id) ? draft.hand.filter((card) => card !== id) : [...draft.hand, id];
  setupError = "";
  saveDraft();
  render();
});

[1, 2, 3].forEach((index) => {
  document.getElementById(`name-${index}`).addEventListener("input", (event) => {
    draft.names[index - 1] = event.target.value;
    saveDraft();
    render();
  });
});

document.querySelectorAll('input[name="direction"]').forEach((radio) => {
  radio.addEventListener("change", () => {
    draft.clockwise = radio.value === "clockwise";
    saveDraft();
    render();
  });
});

document.getElementById("rule-3s").addEventListener("change", (event) => {
  draft.threeSpades = event.target.checked;
  saveDraft();
  render();
});

document.getElementById("rule-first-3s").addEventListener("change", (event) => {
  draft.firstPlay3s = event.target.checked;
  saveDraft();
  render();
});

document.getElementById("starter-row").addEventListener("change", (event) => {
  if (event.target.id !== "starter") return;
  draft.starter = event.target.value === "" ? null : Number(event.target.value);
  saveDraft();
  render();
});

document.getElementById("start-game").addEventListener("click", startGame);

for (const id of ["load-setup", "load-play"]) {
  document.getElementById(id).addEventListener("change", (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (file) loadFromFile(file);
  });
}

document.getElementById("deck").addEventListener("click", (event) => {
  const id = cardFrom(event);
  if (id === null) return;
  if (seenPick.has(id)) seenPick.delete(id);
  else seenPick.add(id);
  message = null;
  render();
});

document.getElementById("hand").addEventListener("click", (event) => {
  const id = cardFrom(event);
  if (id === null) return;
  if (handPick.has(id)) handPick.delete(id);
  else handPick.add(id);
  message = null;
  render();
  refreshReport();
});

document.getElementById("action").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const action = button.dataset.action;
  if (action === "play") playPicked();
  if (action === "pass") submit({ type: "pass", player: view.current });
  if (action === "observe" && message && message.observeAction) submit(message.observeAction);
  if (action === "clear") {
    seenPick.clear();
    render();
  }
});

document.getElementById("moves").addEventListener("click", (event) => {
  const target = event.target.closest("[data-cards]");
  if (!target) return;
  handPick = new Set(target.dataset.cards.split(" ").map(cardId));
  render();
  refreshReport();
});

document.getElementById("load").addEventListener("click", () => document.getElementById("load-play").click());
document.getElementById("undo").addEventListener("click", undo);
document.getElementById("save").addEventListener("click", saveToFile);
document.getElementById("new-game").addEventListener("click", newGameClicked);

// ---------------------------------------------------------------- settings dialog

const dialog = document.getElementById("settings");

function openSettings() {
  if (!ruleDefaults) return;
  const rules = settings.rules || ruleDefaults;
  settingsDraft = { rules: JSON.parse(JSON.stringify(rules)), theme: settings.theme, showFractions: settings.showFractions };
  document.getElementById("settings-error").textContent = "";
  renderSettings();
  dialog.showModal();
}

function renderSettings() {
  const rules = settingsDraft.rules;
  const note = document.getElementById("settings-game");
  note.innerHTML = view
    ? `<p><strong>The game in progress</strong> keeps its own rules: ${escapeHtml(rulesSummary(view.rules))} ` +
      `A game's rules are fixed once it starts, so saved games always replay as they were played. ` +
      `The rule choices below apply to your next new game.</p>`
    : "";
  document.getElementById("suit-order").innerHTML = rules.suit_order
    .map((suit, index) =>
      `<li><span class="suit-symbol${suit >= 2 ? " red" : ""}">${SUIT_SYMBOLS[suit]}</span> ${SUIT_NAMES[suit]}` +
      `<span class="spacer"></span>` +
      `<button type="button" class="secondary small" data-move="-1" data-index="${index}" ${index === 0 ? "disabled" : ""} aria-label="Move ${SUIT_NAMES[suit]} weaker">▲</button>` +
      `<button type="button" class="secondary small" data-move="1" data-index="${index}" ${index === 3 ? "disabled" : ""} aria-label="Move ${SUIT_NAMES[suit]} stronger">▼</button></li>`)
    .join("");
  document.getElementById("pairs-by-suit").checked = rules.same_rank_pairs_compare_by_suit;
  const chopping = rules.chopping;
  document.getElementById("chopping-options").innerHTML = choppingLabels
    .map(({ key, label }) => {
      const master = key === "enabled";
      const disabled = !master && !chopping.enabled ? " disabled" : "";
      return `<label class="check${master ? " master" : " relation"}"><input type="checkbox" data-chop="${key}"` +
        `${chopping[key] ? " checked" : ""}${disabled}> ${escapeHtml(label)}</label>`;
    })
    .join("");
  for (const radio of document.querySelectorAll('input[name="theme"]')) radio.checked = radio.value === settingsDraft.theme;
  document.getElementById("show-fractions").checked = settingsDraft.showFractions;
}

document.querySelectorAll("#open-settings, [data-open-settings]").forEach((button) => button.addEventListener("click", openSettings));

document.getElementById("suit-order").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-move]");
  if (!button) return;
  const order = settingsDraft.rules.suit_order;
  const index = Number(button.dataset.index);
  const other = index + Number(button.dataset.move);
  [order[index], order[other]] = [order[other], order[index]];
  renderSettings();
  document.querySelector(`#suit-order button[data-index="${other}"][data-move="${button.dataset.move}"]`)?.focus();
});

document.getElementById("pairs-by-suit").addEventListener("change", (event) => {
  settingsDraft.rules.same_rank_pairs_compare_by_suit = event.target.checked;
});

document.getElementById("chopping-options").addEventListener("change", (event) => {
  const key = event.target.dataset.chop;
  if (!key) return;
  settingsDraft.rules.chopping[key] = event.target.checked;
  if (key === "enabled") renderSettings();
});

document.querySelectorAll('input[name="theme"]').forEach((radio) =>
  radio.addEventListener("change", () => { settingsDraft.theme = radio.value; }));
document.getElementById("show-fractions").addEventListener("change", (event) => {
  settingsDraft.showFractions = event.target.checked;
});

document.getElementById("settings-reset").addEventListener("click", () => {
  settingsDraft = { rules: JSON.parse(JSON.stringify(ruleDefaults)), theme: "light", showFractions: true };
  renderSettings();
});
document.getElementById("settings-cancel").addEventListener("click", () => dialog.close());
document.getElementById("settings-save").addEventListener("click", () => {
  settings = settingsDraft;
  saveSettings();
  applyTheme();
  dialog.close();
  render();
  renderSelection();
});

window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", applyTheme);

// ---------------------------------------------------------------- start

(async function start() {
  applyTheme();
  const info = await post("/api/settings", {});
  if (info.ok) {
    ruleDefaults = info.defaults;
    choppingLabels = info.chopping;
    if (settings.rules) {
      // Saved settings from an older version may lack newer fields: fill them from the defaults.
      settings.rules = { ...ruleDefaults, ...settings.rules, chopping: { ...ruleDefaults.chopping, ...settings.rules.chopping } };
    }
  } else {
    setupError = info.error;
  }
  if (game) {
    const result = await post("/api/game", { game });
    if (result.ok) adopt(result);
    else {
      setupError = `The saved game could not be continued: ${result.error}`;
      game = null;
      localStorage.removeItem(GAME_KEY);
    }
  }
  render();
})();
