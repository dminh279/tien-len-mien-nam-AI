"use strict";

// Card encoding mirrors core/cards.py: card id = rank * 4 + suit.
const RANKS = ["3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A", "2"];
const RANK_NAMES = ["3", "4", "5", "6", "7", "8", "9", "10", "Jack", "Queen", "King", "Ace", "2"];
const SUIT_LETTERS = ["S", "C", "D", "H"];
const SUIT_SYMBOLS = ["♠", "♣", "♦", "♥"];
const SUIT_NAMES = ["spades", "clubs", "diamonds", "hearts"];
const KIND_BY_SIZE = { 1: "single", 2: "pair", 3: "triple" };
const CARDS_PER_PLAYER = 13;
const STORAGE_KEY = "tien-len-odds/v2";
const ALL_CARDS = Array.from({ length: 52 }, (_, id) => id);

const rankOf = (id) => Math.floor(id / 4);
const suitOf = (id) => id % 4;
const isRed = (id) => suitOf(id) >= 2;
const cardText = (id) => RANKS[rankOf(id)] + SUIT_LETTERS[suitOf(id)];
const cardIdFromText = (text) => RANKS.indexOf(text.slice(0, -1)) * 4 + SUIT_LETTERS.indexOf(text.slice(-1));
const sum = (numbers) => numbers.reduce((total, n) => total + n, 0);
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

function sameRankKind(ids) {
  if (ids.length < 1 || ids.length > 3) return null;
  return ids.every((id) => rankOf(id) === rankOf(ids[0])) ? KIND_BY_SIZE[ids.length] : null;
}

// ---------------------------------------------------------------- state

let game = loadGame(); // { phase, cards, counts, passed }: saved in localStorage so a reload keeps it
let selected = new Set(); // cards from your hand picked for your move
let recording = null; // index of the opponent whose play is being recorded, or null
let recorded = new Set(); // unseen cards picked as that opponent's play
let markPlayed = false; // setup: clicking a grid card marks it as already played
const undoStack = [];
let latest = null; // last successful analysis from the server
let problem = null; // why no odds can be shown, if anything
let pending = false; // an analysis request is on its way
let requestNumber = 0;
let analysisTimer = null;

function newGame() {
  return { phase: "setup", cards: Array(52).fill("unknown"), counts: [13, 13, 13], passed: [false, false, false] };
}

function loadGame() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY));
    const valid =
      saved &&
      (saved.phase === "setup" || saved.phase === "play") &&
      Array.isArray(saved.cards) && saved.cards.length === 52 &&
      Array.isArray(saved.counts) && saved.counts.length === 3 &&
      Array.isArray(saved.passed) && saved.passed.length === 3;
    if (valid) return saved;
  } catch (error) {
    // Unreadable saved data: start a fresh game.
  }
  return newGame();
}

function cardsWhere(state) {
  return ALL_CARDS.filter((id) => game.cards[id] === state);
}

function selectedIds() {
  return [...selected].sort((a, b) => a - b);
}

// ---------------------------------------------------------------- changes to the game

function change(mutate) {
  undoStack.push(JSON.stringify(game));
  if (undoStack.length > 200) undoStack.shift();
  mutate(game);
  afterGameChange();
}

function afterGameChange() {
  for (const id of [...selected]) if (game.cards[id] !== "hand") selected.delete(id);
  for (const id of [...recorded]) if (game.cards[id] !== "unknown") recorded.delete(id);
  localStorage.setItem(STORAGE_KEY, JSON.stringify(game));
  render();
  scheduleAnalysis();
}

function undo() {
  if (undoStack.length === 0) return;
  game = JSON.parse(undoStack.pop());
  recording = null;
  recorded.clear();
  afterGameChange();
}

// Step 1: setup.

function setupProblem() {
  const hand = cardsWhere("hand").length;
  const played = cardsWhere("played").length;
  const unseen = 52 - hand - played;
  const opponents = sum(game.counts);
  if (hand === 0) return "Pick your cards first.";
  if (hand > CARDS_PER_PLAYER) return `You have picked ${hand} cards, but each player is dealt only ${CARDS_PER_PLAYER}.`;
  if (unseen === opponents) return null;
  if (played === 0 && opponents === 3 * CARDS_PER_PLAYER) {
    return (
      `At the start of a game you hold ${CARDS_PER_PLAYER} cards; you have picked ${hand}. ` +
      "Joining a game that has already started? Open the section under the grid."
    );
  }
  return (
    `The cards don't add up: 52 − ${hand} in your hand − ${played} played = ${unseen} unseen, ` +
    `but the opponents hold ${opponents} between them.`
  );
}

function clickDeckCard(id) {
  if (game.phase === "setup") {
    const target = markPlayed ? "played" : "hand";
    change((g) => { g.cards[id] = g.cards[id] === target ? "unknown" : target; });
  } else if (recording !== null && game.cards[id] === "unknown") {
    if (recorded.has(id)) recorded.delete(id);
    else recorded.add(id);
    render();
  }
}

function adjustCount(index, delta) {
  const next = game.counts[index] + delta;
  if (next < 0 || next > CARDS_PER_PLAYER) return;
  change((g) => { g.counts[index] = next; });
}

function startPlaying() {
  if (setupProblem() === null) change((g) => { g.phase = "play"; });
}

function editSetup() {
  selected.clear();
  recording = null;
  recorded.clear();
  change((g) => { g.phase = "setup"; });
}

// Step 2: play.

function toggleHandCard(id) {
  if (game.phase !== "play" || recording !== null) return;
  if (selected.has(id)) selected.delete(id);
  else selected.add(id);
  render();
}

function playSelected() {
  const ids = selectedIds();
  if (ids.length === 0) return;
  selected.clear();
  change((g) => { for (const id of ids) g.cards[id] = "played"; });
}

function startRecording(index) {
  if (game.counts[index] === 0) return;
  recording = index;
  recorded.clear();
  selected.clear();
  render();
}

function cancelRecording() {
  recording = null;
  recorded.clear();
  render();
}

function finishRecording() {
  const index = recording;
  const ids = [...recorded];
  if (index === null || ids.length === 0 || ids.length > game.counts[index]) return;
  recording = null;
  recorded.clear();
  change((g) => {
    for (const id of ids) g.cards[id] = "played";
    g.counts[index] -= ids.length;
  });
}

function togglePassed(index) {
  change((g) => { g.passed[index] = !g.passed[index]; });
}

function newRound() {
  if (game.passed.some(Boolean)) change((g) => { g.passed = [false, false, false]; });
}

function startNewGame() {
  selected.clear();
  recording = null;
  recorded.clear();
  markPlayed = false;
  document.getElementById("mark-played").checked = false;
  change((g) => Object.assign(g, newGame())); // Undo brings the previous game back
}

// ---------------------------------------------------------------- odds from the local server

function scheduleAnalysis() {
  clearTimeout(analysisTimer);
  const reason = setupProblem();
  if (game.phase !== "play" || reason) {
    problem = game.phase === "play" ? `${reason} Press “Edit setup” to fix it.` : reason;
    latest = null;
    pending = false;
    requestNumber++; // ignore any answer still on its way
    renderAnalysis();
    return;
  }
  problem = null;
  pending = true;
  renderAnalysis();
  analysisTimer = setTimeout(runAnalysis, 100);
}

async function runAnalysis() {
  const number = ++requestNumber;
  const body = {
    my_hand: cardsWhere("hand").map(cardText),
    played: cardsWhere("played").map(cardText),
    opponent_card_counts: game.counts,
    eligible_opponents: game.passed.map((passed) => !passed),
  };
  let result;
  try {
    const response = await fetch("/api/analyse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    result = await response.json();
  } catch (error) {
    result = { ok: false, error: "Cannot reach the local server. Is “python -m ui” still running?" };
  }
  if (number !== requestNumber) return; // a newer request has replaced this one
  pending = false;
  latest = result.ok ? result : null;
  problem = result.ok ? null : result.error;
  renderAnalysis();
}

function findMove(ids) {
  if (!latest) return null;
  const key = ids.map(cardText).join(" ");
  return latest.moves.find((move) => move.cards.join(" ") === key) || null;
}

// ---------------------------------------------------------------- rendering

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function cardHtml(id) {
  return `<span class="${isRed(id) ? "red" : ""}">${RANKS[rankOf(id)]}${SUIT_SYMBOLS[suitOf(id)]}</span>`;
}

function cardTile(id, where, clickable, picked) {
  const state = game.cards[id];
  const classes = ["card"];
  if (isRed(id)) classes.push("red");
  if (state === "hand") classes.push("in-hand");
  if (state === "played") classes.push("played");
  if (picked) classes.push("picked");
  const description = { hand: "in your hand", played: "played", unknown: "unseen" }[state];
  const label = `${RANK_NAMES[rankOf(id)]} of ${SUIT_NAMES[suitOf(id)]}, ${description}${picked ? ", picked" : ""}`;
  const face = `<span class="rank">${RANKS[rankOf(id)]}</span><span class="suit">${SUIT_SYMBOLS[suitOf(id)]}</span>`;
  if (!clickable) return `<span class="${classes.join(" ")}" role="img" aria-label="${label}">${face}</span>`;
  return (
    `<button type="button" class="${classes.join(" ")}" data-card="${id}" data-where="${where}" ` +
    `aria-label="${label}" aria-pressed="${picked}">${face}</button>`
  );
}

function formatChance(info) {
  if (info.probability === "0") return "0%";
  if (info.probability === "1") return "100%";
  if (info.percentage < 0.01) return "<0.01%";
  if (info.percentage > 99.99) return ">99.99%";
  return `${info.percentage.toFixed(2)}%`;
}

function focusKeyOf(element) {
  if (!element || !element.dataset) return null;
  const { card, where, action, opponent, cards } = element.dataset;
  if (card !== undefined) return `[data-where="${where}"][data-card="${card}"]`;
  if (action !== undefined) {
    return opponent !== undefined ? `[data-action="${action}"][data-opponent="${opponent}"]` : `[data-action="${action}"]`;
  }
  if (cards !== undefined) return `[data-cards="${cards}"]`;
  return null;
}

function render() {
  const focusKey = focusKeyOf(document.activeElement); // keep keyboard focus across re-renders
  document.body.dataset.phase = game.phase;
  renderBanner();
  renderDeck();
  renderSetupCounts();
  renderOpponents();
  renderHand();
  renderAnalysis();
  document.getElementById("undo").disabled = undoStack.length === 0;
  document.getElementById("new-round").disabled = !game.passed.some(Boolean) || recording !== null;
  document.getElementById("edit-setup").disabled = recording !== null;
  if (focusKey) document.querySelector(focusKey)?.focus();
}

function renderAnalysis() {
  renderStatus();
  renderSelection();
  renderMoves();
}

function renderBanner() {
  const banner = document.getElementById("banner");
  banner.classList.toggle("recording", recording !== null);
  // The banner stays one line in every state, so the grid below never jumps while you click;
  // longer explanations go in the status line under the grid.
  if (game.phase === "setup") {
    const hand = cardsWhere("hand").length;
    const instruction = markPlayed
      ? "Click every card that has already been played."
      : `Click each card in your hand in the grid below. You have ${hand} of ${CARDS_PER_PLAYER}.`;
    banner.innerHTML =
      `<span class="step">Step 1 of 2</span>` +
      `<span class="banner-text"><strong>Pick your cards.</strong> ${instruction}</span>` +
      `<button type="button" data-action="start"${setupProblem() ? " disabled" : ""}>Start playing</button>`;
    return;
  }
  if (recording !== null) {
    const n = recorded.size;
    const holds = game.counts[recording];
    const label = n === 0 ? "Done" : n > holds ? `Too many: they hold ${holds}` : `Done (${plural(n, "card")})`;
    banner.innerHTML =
      `<span class="step">Recording</span>` +
      `<span class="banner-text"><strong>What did Opponent ${recording + 1} play?</strong> ` +
      `Click those cards in the grid, then press Done.</span>` +
      `<button type="button" data-action="finish-recording"${n > 0 && n <= holds ? "" : " disabled"}>${label}</button>` +
      `<button type="button" class="secondary" data-action="cancel-recording">Cancel</button>`;
    return;
  }
  banner.innerHTML =
    `<span class="step">Step 2 of 2</span>` +
    `<span class="banner-text"><strong>Play.</strong> Your turn: pick cards in <em>Your hand</em>, check the odds, ` +
    `then press <em>Play these cards</em>. An opponent's turn: press <em>Played…</em> or <em>Passed</em> under their name.</span>`;
}

function renderDeck() {
  const deck = document.getElementById("deck");
  deck.classList.toggle("recording", recording !== null);
  let html = "";
  for (let suit = 0; suit < 4; suit++) {
    html += `<span class="suit-label${suit >= 2 ? " red" : ""}" aria-hidden="true">${SUIT_SYMBOLS[suit]}</span>`;
    for (let rank = 0; rank < 13; rank++) {
      const id = rank * 4 + suit;
      const clickable = game.phase === "setup" || (recording !== null && game.cards[id] === "unknown");
      html += cardTile(id, "deck", clickable, recorded.has(id));
    }
  }
  deck.innerHTML = html;
}

function renderSetupCounts() {
  document.getElementById("setup-counts").innerHTML = game.counts
    .map(
      (cards, index) => `
        <div class="opponent">
          <strong>Opponent ${index + 1}</strong>
          <div class="counter">
            <button type="button" class="secondary" data-action="minus" data-opponent="${index}"
              aria-label="Opponent ${index + 1} holds one card fewer"${cards === 0 ? " disabled" : ""}>−</button>
            <span class="count">${cards}</span><span class="muted">cards</span>
            <button type="button" class="secondary" data-action="plus" data-opponent="${index}"
              aria-label="Opponent ${index + 1} holds one card more"${cards === CARDS_PER_PLAYER ? " disabled" : ""}>+</button>
          </div>
        </div>`
    )
    .join("");
}

function renderOpponents() {
  const busy = recording !== null;
  document.getElementById("opponents").innerHTML = game.counts
    .map((cards, index) => {
      const passed = game.passed[index];
      const badge =
        cards === 0 ? `<span class="badge quiet">finished</span>`
        : passed ? `<span class="badge quiet">passed</span>`
        : `<span class="badge">may respond</span>`;
      const disabled = busy || cards === 0 ? " disabled" : "";
      return `
        <div class="opponent${passed ? " passed" : ""}${recording === index ? " recording" : ""}">
          <div class="opponent-head"><strong>Opponent ${index + 1}</strong>${badge}</div>
          <div class="opponent-count"><span class="count">${cards}</span> cards left</div>
          <div class="opponent-actions">
            <button type="button" data-action="record" data-opponent="${index}"${disabled}>Played…</button>
            <button type="button" class="secondary toggle" data-action="pass" data-opponent="${index}"
              aria-pressed="${passed}"${disabled}>${passed ? "✓ Passed" : "Passed"}</button>
          </div>
        </div>`;
    })
    .join("");
}

function renderHand() {
  const hand = cardsWhere("hand");
  const clickable = game.phase === "play" && recording === null;
  document.getElementById("hand").innerHTML = hand.length
    ? hand.map((id) => cardTile(id, "hand", clickable, selected.has(id))).join("")
    : `<p class="empty">No cards yet. Click your cards in the grid.</p>`;
  document.getElementById("play-selected").disabled = selected.size === 0 || recording !== null;
  document.getElementById("clear-selection").disabled = selected.size === 0;
}

function renderStatus() {
  const hand = cardsWhere("hand").length;
  const played = cardsWhere("played").length;
  const opponents = sum(game.counts);
  const summary = `Your hand ${hand} · played ${played} · unseen ${52 - hand - played} · opponents hold ${opponents}.`;
  const element = document.getElementById("status");
  element.classList.toggle("problem", Boolean(problem) && hand > 0);
  element.textContent = problem ? `${summary} ${problem}` : `${summary} Everything adds up.`;
}

function renderSelection() {
  const element = document.getElementById("selection");
  const ids = selectedIds();
  element.classList.toggle("updating", pending);
  if (recording !== null) {
    element.innerHTML = `<p class="muted">Finish recording Opponent ${recording + 1}'s play first.</p>`;
    return;
  }
  if (ids.length === 0) {
    element.innerHTML = `<p class="muted">Pick cards from your hand above to see the chance that an opponent can beat them.</p>`;
    return;
  }
  const names = ids.map(cardHtml).join(" ");
  const kind = sameRankKind(ids);
  if (!kind) {
    element.innerHTML =
      `<p class="chosen">${names}</p><p class="muted">Odds are calculated for singles, pairs and triples so far; ` +
      `straights, four of a kind and consecutive pairs come later. You can still press “Play these cards” to record this move.</p>`;
    return;
  }
  const heading = `<p class="chosen">${names} <span class="kind">${kind}</span></p>`;
  if (problem) {
    element.innerHTML = `${heading}<p class="muted">No odds until the cards add up: see the note under the grid.</p>`;
    return;
  }
  const info = findMove(ids);
  if (!info) {
    element.innerHTML = `${heading}<p class="muted">Calculating…</p>`;
    return;
  }
  const responders = game.counts
    .map((cards, index) => (cards > 0 && !game.passed[index] ? `Opponent ${index + 1}` : null))
    .filter(Boolean);
  element.innerHTML = `
    ${heading}
    <div class="big">${formatChance(info)}</div>
    <div class="bar"><span style="width:${info.percentage}%"></span></div>
    <p class="muted">chance that at least one opponent who may still respond holds a stronger ${kind}</p>
    <dl class="facts">
      <dt>Exact</dt><dd>${escapeHtml(info.probability)}</dd>
      <dt>Deals with a stronger ${kind}</dt><dd>${escapeHtml(info.counter_allocations)} of ${escapeHtml(info.total_allocations)}</dd>
      <dt>May respond</dt><dd>${responders.length ? responders.join(", ") : "nobody"}</dd>
    </dl>
    ${info.twos_warning ? `<p class="warning">${escapeHtml(info.twos_warning)}</p>` : ""}`;
}

function renderMoves() {
  const container = document.getElementById("moves");
  container.classList.toggle("updating", pending);
  if (problem) {
    container.innerHTML = `<p class="muted">—</p>`;
    return;
  }
  if (!latest) {
    container.innerHTML = `<p class="muted">Calculating…</p>`;
    return;
  }
  const groups = { single: [], pair: [], triple: [] };
  for (const move of latest.moves) groups[move.kind].push(move);
  const active = selectedIds().map(cardText).join(" ");
  let html = "";
  if (groups.single.length) {
    html +=
      `<h4>Singles</h4><div class="chips">` +
      groups.single
        .map((move) => {
          const key = move.cards.join(" ");
          return (
            `<button type="button" class="chip${key === active ? " active" : ""}" data-cards="${key}">` +
            `${cardHtml(cardIdFromText(move.cards[0]))}<span class="chip-chance">${formatChance(move)}</span></button>`
          );
        })
        .join("") +
      `</div>`;
  }
  for (const [kind, title] of [["pair", "Pairs"], ["triple", "Triples"]]) {
    if (!groups[kind].length) continue;
    html +=
      `<h4>${title}</h4><table class="moves-table"><thead><tr><th scope="col">${kind[0].toUpperCase() + kind.slice(1)}</th>` +
      `<th scope="col">Can be beaten</th><th scope="col" class="num">Chance</th><th scope="col">Exact</th></tr></thead><tbody>` +
      groups[kind]
        .map((move) => {
          const key = move.cards.join(" ");
          return `
            <tr data-cards="${key}"${key === active ? ` class="active"` : ""}>
              <td class="move-name">${move.cards.map(cardIdFromText).map(cardHtml).join(" ")}</td>
              <td><div class="bar"><span style="width:${move.percentage}%"></span></div></td>
              <td class="num">${formatChance(move)}</td>
              <td class="exact">${escapeHtml(move.probability)}</td>
            </tr>`;
        })
        .join("") +
      `</tbody></table>`;
  }
  container.innerHTML = html || `<p class="muted">Your hand is empty.</p>`;
}

// ---------------------------------------------------------------- events

function actionButton(event) {
  return event.target.closest("button[data-action]");
}

document.getElementById("deck").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-card]");
  if (button) clickDeckCard(Number(button.dataset.card));
});

document.getElementById("hand").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-card]");
  if (button) toggleHandCard(Number(button.dataset.card));
});

document.getElementById("banner").addEventListener("click", (event) => {
  const button = actionButton(event);
  if (!button) return;
  if (button.dataset.action === "start") startPlaying();
  if (button.dataset.action === "finish-recording") finishRecording();
  if (button.dataset.action === "cancel-recording") cancelRecording();
});

document.getElementById("setup-counts").addEventListener("click", (event) => {
  const button = actionButton(event);
  if (button) adjustCount(Number(button.dataset.opponent), button.dataset.action === "plus" ? 1 : -1);
});

document.getElementById("opponents").addEventListener("click", (event) => {
  const button = actionButton(event);
  if (!button) return;
  const index = Number(button.dataset.opponent);
  if (button.dataset.action === "record") startRecording(index);
  if (button.dataset.action === "pass") togglePassed(index);
});

document.getElementById("moves").addEventListener("click", (event) => {
  const target = event.target.closest("[data-cards]");
  if (!target || recording !== null) return;
  selected = new Set(target.dataset.cards.split(" ").map(cardIdFromText));
  render();
});

document.getElementById("mark-played").addEventListener("change", (event) => {
  markPlayed = event.target.checked;
  render();
});

document.getElementById("play-selected").addEventListener("click", playSelected);
document.getElementById("clear-selection").addEventListener("click", () => {
  selected.clear();
  render();
});
document.getElementById("undo").addEventListener("click", undo);
document.getElementById("edit-setup").addEventListener("click", editSetup);
document.getElementById("new-round").addEventListener("click", newRound);
document.getElementById("new-game").addEventListener("click", startNewGame);
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && recording !== null) cancelRecording();
});

render();
scheduleAnalysis();
