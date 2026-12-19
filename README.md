# Tiến Lên Miền Nam AI

Exact probabilities and game tracking for **Tiến Lên Miền Nam**, the four-player Vietnamese
shedding card game. The internal project name is *Tiến Lên Miền Nam Cheater*. It is a
computer-science portfolio project in combinatorics, probability and algorithms, and every number
it reports can be checked by hand or by brute force.

It does four things:

* **Stage 1A, exact counter probability.** Given what you know, it computes the exact probability
  that at least one opponent holds a stronger single, pair or triple than the one you propose to
  play.
* **Stage 1B, game tracker.** It follows a real game from the deal: seating, turn order, who
  starts, passes, rounds and every card each player reveals. You only record what each player
  does, by typing in a terminal (`python track.py`) or by clicking in a browser
  (`python -m ui`).
* **Stage 1C, hand reconstruction.** It builds up each opponent's original hand as they reveal
  cards and keeps the hard facts about who must hold what. It then answers per-opponent questions
  with the same exact algorithm.
* **Stage 1D, every counter.**
  * The exact engine now covers four of a kind, straights and consecutive pairs.
  * It also counts the special chopping combinations, under configurable rules.
  * It reports the overlapping kinds of counter separately and their union exactly.
  * A Settings screen chooses the rules for new games, and every game keeps its own.

```text
> python track.py --hand "3C 4S 5C 6D 7H 8S 9C 9D 10D JH QS KC 2H" --names A B C --start B --three-spades-rule
...
C's turn > analyse 2H
If you play 2H (single) now:
  (It is C's turn, so this is hypothetical.)
  Counter                              an opponent who may respond now holds one
    Higher single                             0%
    Four of a kind (chop)                  1.78%
    Three consecutive pairs (chop)         7.13%
    Four consecutive pairs (chop)          0.56%
    Any applicable counter                 8.80%  (8508905035091/96706621786320)
    No applicable counter                 91.20%
  (These kinds of counter overlap, so they do not add up to the combined value.)
       holds a counter   may respond now   can counter now
  A              5.66%   yes               5.66%
  B              3.55%   no (passed)       0%
  C              3.30%   yes               3.30%
  At least one opponent holds a counter (counting those who passed): 12.05%
  These are chances that someone CAN counter it, not that they WILL.
```

> This is a standalone analysis tool. It does not connect to, read from or play on any game
> platform, and it has no screen recognition. Testing uses recorded games, our own simulator, or
> environments that explicitly permit assistance.

## Contents

1. [Long-term objective](#1-long-term-objective)
2. [The project owner's design principles](#2-the-project-owners-design-principles)
3. [Development stages and current scope](#3-development-stages-and-current-scope)
4. [Quick start](#4-quick-start)
5. [Cards, combinations and rules](#5-cards-combinations-and-rules)
6. [The game tracker (Stage 1B)](#6-the-game-tracker-stage-1b)
7. [Hand reconstruction and hard facts (Stage 1C)](#7-hand-reconstruction-and-hard-facts-stage-1c)
8. [The probability model](#8-the-probability-model)
9. [Counting allocations](#9-counting-allocations)
10. [The dynamic programme](#10-the-dynamic-programme)
11. [Opponent-specific questions](#11-opponent-specific-questions)
12. [Every counter: four of a kind, sequences and chops (Stage 1D)](#12-every-counter-four-of-a-kind-sequences-and-chops-stage-1d)
13. [Rule settings (Stage 1D.5)](#13-rule-settings-stage-1d5)
14. [Verification](#14-verification)
15. [Benchmark results](#15-benchmark-results)
16. [Review of the specifications](#16-review-of-the-specifications)
17. [Design decisions](#17-design-decisions)
18. [Known limitations](#18-known-limitations)
19. [Roadmap](#19-roadmap)
20. [Project layout](#20-project-layout)

## 1. Long-term objective

The long-term goal is to recommend strategically sound moves. The inputs are the player's own
hand, every card already played, how many cards each opponent holds, the history of moves and
passes, the probability distribution of the opponents' possible hands, and the consequences of
each candidate move.

The framework may later cover other Vietnamese card games, especially Tấn and Phỏm. The code
therefore keeps these concerns apart:

| Concern | Where it lives |
|---|---|
| Generic card representation and validation | `core/` |
| Tiến Lên rules, combinations and the game tracker | `games/tien_len/` |
| Probability calculations | `probability/` |
| Strategic decision-making | not started (Stages 2 and 3) |

## 2. The project owner's design principles

These ideas come from the project owner and shape the architecture.

### 2.1 Opponents do not necessarily play optimally

Real players make mistakes, pass on purpose, keep combinations together, and make decisions that
look irrational. **A pass is not proof that a player could not have beaten the table.** The
tracker therefore records passes as evidence in the event log, but never turns them into
ownership facts (section 7.2). A model of opponent behaviour is future work.

### 2.2 A low chance of being beaten is not strategic value

The project owner's two examples:

* **Playing 3♠** is almost certainly beatable. Yet getting rid of it early is often necessary,
  unless you plan to finish on it.
* **Playing 2♥** may have a very low chance of being beaten. Yet spending it now can throw away
  the card that would let you regain control later.

So the project keeps three quantities apart and never recommends a move from the first one
alone:

| Quantity | Meaning | Status |
|---|---|---|
| **P(can beat)** | An opponent *holds* a legal counter and is eligible to use it | Done for every combination, chops included (Stage 1D) |
| P(will beat) | An opponent actually *chooses* to counter | Future work: needs a behavioural model |
| P(win) | You eventually win after making the move | Future work: needs simulation or search |

### 2.3 Follow the real game

The owner's new ideas for this stage were:

* specify who goes first, or determine it from the 3♠ rule;
* establish the order of turns, and track the game as it actually unfolds;
* rebuild each player's original hand as they reveal cards;
* use all of that to understand each opponent's possible remaining hand better.

Sections 6, 7 and 11 implement these ideas.

### 2.4 Configurable rules

Platforms and groups differ in their chopping rules, opening rules and turn restrictions, so the
owner asked for a Settings screen instead of rules fixed in the source code. Section 13 describes
it. Appearance preferences such as dark mode belong there too, but they come after the rules.

## 3. Development stages and current scope

| Stage | Content | Status |
|---|---|---|
| 1A | Exact P(can beat) for ordinary pairs, by dynamic programming and complementary counting | done |
| 1A+ | The same exact engine for singles and triples | done (added before 1B) |
| **1B** | Stateful game tracker: players, seating, direction, starting player, turns, rounds, passes, counts, history, end of game, undo, reset, replay, save and load | **done** |
| **1C** | Opponent hand reconstruction, hard ownership facts, constrained exact probabilities, eligibility and target masks, per-opponent and per-card probabilities | **done** |
| **1D.1** | Exact probability for four of a kind | **done** |
| **1D.2** | Exact probability for straights (streak DP) | **done** |
| **1D.3** | Exact probability for consecutive pairs (streak DP) | **done** |
| **1D.4** | Unified counter probability with chopping combinations, per-category breakdown | **done** |
| **1D.5** | Configurable rule settings, Settings screen, rule persistence | **done** |
| 2 | Strategic hand analysis and move evaluation | not started |
| 3 | Opponent behavioural modelling, predictive simulation, experimental optimisation | not started |

**Not in scope yet:** P(will beat), P(win), any recommendation, behavioural weights, platform
automation and screen recognition.

## 4. Quick start

The project needs Python 3.10 or later. It was developed and tested on Python 3.12.10 under
Windows 11, and has no runtime dependencies; pytest is needed only for the tests.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1                  # macOS/Linux: source .venv/bin/activate
python -m pip install pytest
python -m pytest                            # 821 tests, about 30 seconds
python benchmarks/benchmark_pair_probability.py
python benchmarks/benchmark_tracker.py
python benchmarks/benchmark_stage1d.py      # every counter category, early to late game
python benchmarks/mutation_check.py         # plants known bugs and counts the tests that catch them
```

### Tracking a game (Stage 1B and 1C)

```powershell
python track.py
```

The tracker asks a few setup questions:

1. Your 13 cards.
2. The opponents' names in seating order, going clockwise from you.
3. Whether play goes clockwise.
4. Whether the 3♠ opening rule applies.
5. Who starts. You don't need to answer this one if you hold 3♠ under that rule.

Nothing about the order is assumed. The tracker prints the order of play when the game starts,
for example "Order of play: You -> A -> B -> C -> back to You. B starts the game." It never takes
the first-listed player, or you, as the starter: it asks, unless the 3♠ rule settles it. After
that you only type what each player does. The prompt says whose turn it is, and every status
shows the order of play from there, for example `Order of play from here: B -> C -> You -> A`.
Players who have passed in the current round are marked, because they are skipped until someone
wins the round.

| Command | Effect |
|---|---|
| `7S 7H` or `play 7S 7H` | the player whose turn it is plays these cards |
| `pass` | the player whose turn it is passes |
| `B 7S 7H`, `C pass` | the same, naming the player; refused with the order of play if it is not their turn |
| `observe <cards>` | record a play the tracker cannot validate, marked observation-only |
| `analyse <cards>` | odds that opponents can counter one of your combinations (any kind), per kind of counter and per opponent; nothing is played |
| `hands` | what is known about each opponent's hand |
| `odds` | the probability that each opponent holds each unseen card |
| `rules` | this game's rules, which stay fixed for the whole game |
| `history` | every action, with its round and the cards left afterwards |
| `status`, `undo`, `reset`, `save FILE`, `load FILE`, `help`, `quit` | as named |

You can skip the questions with flags. Without `--start` you are still asked who takes the first
turn, unless an opening rule decides it:

```powershell
python track.py --hand "3C 4S 5C 6D 7H 8S 9C 9D 10D JH QS KC 2H" --names A B C --start B --three-spades-rule
python track.py --load game.json
python track.py --rules my-rules.json        # suit order and chopping rules from a file (section 13)
```

Here is part of an actual session. B started, so under the 3♠ rule B was dealt 3♠. C won round 1,
and in round 2 you and B have passed:

```text
ROUND 2
Current turn: C
Order of play from here: C -> You (passed) -> A -> B (passed)
(Players who passed are skipped until someone wins the round.)
Table: single 9H, played by A

  You  13 cards  passed
  A    12 cards
  B    12 cards  passed
> C    11 cards

C's turn > hands
A: 12 cards left, 12 of them unknown
  played (1): 9H
  known to hold now: -
  original hand: 1 of 13 known (9H) + 12 unknown
B: 12 cards left, 11 of them unknown
  played (1): 5H
  known to hold now: 3S
  original hand: 2 of 13 known (3S 5H) + 11 unknown
...
C's turn > odds
34 unseen cards have an unknown owner. Each of them is with: A 12/34 (35.29%), B 11/34 (32.35%), C 11/34 (32.35%).
(Every unknown card has the same odds: without more evidence the model cannot tell them apart.)
Known for certain: 3S with B.
```

### Tracking a game in the browser

```powershell
python -m ui
```

This opens a page that follows the same game by clicking, with the same tracker underneath. The
server listens on 127.0.0.1 only, so the page is reachable from your own machine and nowhere
else.

1. **Setup.**
   * Click your 13 cards.
   * Name the opponents in the order they sit, going clockwise from you.
   * Choose the direction of play and whether the 3♠ rule applies.
   * Say who takes the first turn. The page asks unless the 3♠ rule settles it. It never
     picks anyone itself, and **Start the game** stays disabled until you choose.

   A preview shows the result, for example "Order of play: You → Lan → Minh → Tuan → back to
   You. Minh starts, so the first turns go Minh → Tuan → You → Lan."
2. **Play.** A banner says whose turn it is and gives the order of play from there. Players who
   passed this round are marked, because they are skipped.
   * On an opponent's turn, click the cards they played in the grid of all 52 cards and press
     "Minh played these", or press "Minh passed".
   * On your turn, pick cards in your hand and press **Play these cards** or **Pass**.
3. **Checks.** Every action goes through the tracker.
   * An out-of-turn action, or a play that does not beat the table, is refused with the reason,
     and nothing is recorded.
   * A play the tracker cannot validate can still be recorded as observation-only after a
     second click.
4. **Odds.** Picking any combination from your hand shows what `analyse` shows:
   * whether you can play it now, or why not: not your turn, it does not beat the table, it
     breaks the opening rule, or it would empty your hand and end the game;
   * each kind of counter (a stronger one of the same kind, four of a kind, three or four
     consecutive pairs), labelled as overlapping, then the combined chance of any counter and
     of none;
   * which chops this game's rules switch off;
   * per opponent: holds a counter, may respond now, can counter now.

   Other panels:
   * The list of every single, pair, triple and four of a kind in your hand has odds and greys
     out the moves you cannot play now.
   * Straights and consecutive pairs in your hand are listed too. Their odds need the larger
     streak calculation, so they are worked out when you pick one.
   * Side panels show what is known about each opponent's hand and the history.
5. **Settings** (top right): the rules for new games, theme (light, dark or match the system)
   and whether exact fractions are shown. Section 13 explains the rules part.
6. **Undo, Save, Load, New game.**
   * **Undo** takes back the last action.
   * **Save** downloads the game as JSON in the same format as `track.py`'s `save`, so a game
     can move between the page and the terminal in either direction.
   * **New game** asks for a second click. It then keeps the names and the direction of play
     and asks again for the new hand and who starts.

The page keeps the game record in the browser and sends it with every request, so a reload or a
server restart loses nothing. The server keeps no state: it replays the record with
`GameTracker`, applies the action and returns the new record with everything the page displays.

### Other interfaces

* **One-off questions:** `python main.py --unknown "KS KH AS AH" --opponents 2 2 0 --move "4S 4H"`
  prints 1/3. `--hand/--played` derives the unknown cards from a snapshot, and `python main.py`
  asks for each input. `--move` accepts any combination. `--chopping` also counts the standard
  chopping combinations, so fixture E of section 14.2 is
  `python main.py --unknown "7S 7C 7D 7H 8S 8H 9S 9H 3C JD" --opponents 8 2 0 --move 2H --chopping`
  (29/45).

### Python API

```python
from core.cards import parse_cards
from games.tien_len.tracker import GameRules, GameSetup, GameTracker
from probability.tracker_analysis import card_ownership, counter_report

setup = GameSetup.create(
    parse_cards("3C 4S 5C 6D 7H 8S 9C 9D 10D JH QS KC 2H"),
    turn_order=(0, 1, 2, 3),            # cyclic: 0 -> 1 -> 2 -> 3 -> 0
    main_player_id=0,
    starting_player_id=2,               # B starts, so under the rule below B was dealt 3S
    rules=GameRules(three_of_spades_starts=True),
    player_names=("You", "A", "B", "C"),
)
game = GameTracker(setup)
game.play(2, parse_cards("5H"))         # B plays; the player must be the one whose turn it is
game.play(3, parse_cards("6S"))
game.pass_turn(0)
report = counter_report(game.state, parse_cards("9C 9D"))   # hypothetical: the game is unchanged
game.undo()
text = game.to_json()                   # GameTracker.from_json(text) rebuilds the same game
```

The engine can also be called directly, with any combination and chopping rules:

```python
from core.cards import parse_cards
from games.tien_len.combinations import DEFAULT_CHOPPING
from probability.counter_probability import calculate_counter_breakdown_from_unknown

breakdown = calculate_counter_breakdown_from_unknown(
    parse_cards("7S 7C 7D 7H 8S 8H 9S 9H 3C JD"), (8, 2, 0), parse_cards("2H"), chopping=DEFAULT_CHOPPING
)
breakdown.any.probability                                   # Fraction(29, 45): the union
{c: r.probability for c, r in breakdown.by_category.items()}
# {'ordinary': 0, 'chop_four_of_a_kind': 1/3, 'chop_three_pairs': 1/3, 'chop_four_pairs': 0}: overlapping
```

## 5. Cards, combinations and rules

### 5.1 Card encoding

The 52 cards are the integers 0 to 51:

```text
rank_index = card_id // 4     ranks 3 4 5 6 7 8 9 10 J Q K A 2   ->  0 .. 12
suit_index = card_id % 4      suits ♠ ♣ ♦ ♥                       ->  0 .. 3
```

So `3S = 0`, `3C = 1`, `4S = 4`, `10D = 30` and `2H = 51`. With the default suit order, a larger
ID is a stronger single card. Combinations are never compared by raw IDs, though. The comparison
options that differ between Tiến Lên implementations are in `TienLenRules` (suit order, and
whether same-rank pairs compare by suit).

### 5.2 Combinations the tracker recognises

`games/tien_len/combinations.py` recognises these combinations:

* single, pair, triple, four of a kind (tứ quý);
* straight (sảnh): three or more consecutive ranks;
* consecutive pairs (đôi thông): three or more consecutive pairs.

2s never take part in a straight or in consecutive pairs.

**Ordinary play:** a combination beats one of the same kind and the same number of cards whose
highest card is weaker, comparing rank first and then suit (in the configured suit order).

**Chopping (chặt)** relations are switches in `ChoppingRules`, all on by default:

* three consecutive pairs chop a single 2;
* four of a kind chops a single 2, a pair of 2s, or three consecutive pairs;
* four consecutive pairs chop a single 2, a pair of 2s, four of a kind, or three consecutive pairs.

A bigger chop of the same kind beats a smaller one as ordinary play.

**One rule function for everyone.** `counter_category(challenger, target, rules, chopping)`
answers whether a combination may be played on another, and as which kind of counter:

* `ordinary`;
* `chop_four_of_a_kind`;
* `chop_three_pairs`;
* `chop_four_pairs`;
* `None` (not a counter).

It is `ordinary_beats` and `chops` combined, the same functions the tracker uses to check plays.
The probability engine (section 12), the brute-force reference and the Monte Carlo estimator all
call it.

### 5.3 Supported and unsupported rules

| Rule | Status |
|---|---|
| Turn order around the table, clockwise or counterclockwise | supported |
| Any starting player | supported |
| 3♠ holder starts (configurable) | supported; makes 3♠ a hard fact about the starter |
| First play must contain 3♠ (configurable, separate) | supported; it too means the starter holds 3♠, so contradictory setups are rejected and 3♠ becomes a hard fact |
| Suit order, and whether same-rank pairs compare by suit (configurable) | supported in legality and probabilities alike |
| Pass lockout: no re-entry in the same round | supported |
| Leader cannot pass on an empty table | supported |
| Round won when all others pass; winner leads next | supported |
| Ordinary comparisons for all six combination kinds | supported |
| Chopping relations above, played in turn | supported, each switchable, in legality and probabilities alike |
| Chopping out of turn, or after passing | **not supported**: rejected with an explicit error; shown disabled in Settings |
| Instant wins (tới trắng), penalties, places 2–4 | **not supported**: the game ends when the first player empties their hand |
| Anything else a platform allows | record it with `observe`; marked unverified (section 6.5) |

## 6. The game tracker (Stage 1B)

### 6.1 Setting up a game

A `GameSetup` holds the fixed facts of one game:

* **Player IDs.** Any four integers. The main player is any one of them: nothing assumes the main
  player is 0 or always starts.
* **Turn order.** A cyclic tuple, so `(0, 1, 2, 3)` means 0 → 1 → 2 → 3 → 0. Seating and
  direction are converted into this one order: `turn_order_from_seating((0, 1, 2, 3),
  clockwise=False)` gives `(0, 3, 2, 1)`.
* **Starting player.** A separate concept from seating. With `turn_order = (0, 1, 2, 3)` and
  `starting_player_id = 2`, the first turns go 2 → 3 → 0 → 1.
* **Opening rules.**
  * With `three_of_spades_starts`, if you hold 3♠ you start, and the program works that out
    itself.
  * If you don't hold 3♠, you name the opponent who started. That records the hard fact "3♠ was
    dealt to that opponent".
  * `first_play_must_include_three_of_spades` is a separate switch.
  * Neither rule is assumed for later deals.

### 6.2 The event log is the single source of truth

The tracker stores only the setup and an ordered list of events, `Play(player, cards)` and
`Pass(player)`. Every other piece of information is derived by **replaying** that list:

* whose turn it is, the table, the round leader and who has passed;
* the round number and the winner;
* each player's revealed cards and remaining count;
* the unknown-card pool and the fixed-ownership facts.

For example, the set of played cards is the union of each player's revealed cards; it is never
stored separately, so the two can never disagree. Each event's round number and the cards left
afterwards are also derived (`history()`).

### 6.3 Turns and rounds

After each action the tracker moves to the next player in the cyclic order who has not passed in
this round. The round rules are standard pass lockout:

* **No re-entry.** A player who passes cannot act again in that round, even after a later play.
* **Round leader.** The latest successful player leads the round. When every other player has
  passed, the leader wins the round: the table clears, passes reset, and the leader starts the
  next round.
* **Empty table.** The leader of an empty table must play.
* **End of game.** The game ends when the first player empties their hand. Only first place is
  modelled, since the current objective is P(win) for first place.

The specification's example, as a test (`test_pass_lockout_example_from_the_specification`):

```text
A plays 4S.  B passes.  C plays 8D.   -> next is you, not B: C's play does not bring B back
You pass.  A passes.                  -> C wins the round and leads round 2; everyone may play again
```

### 6.4 What is checked for each play

1. **The right player.** The action must belong to the player whose turn it is.
2. **Valid cards.** The cards must be valid and distinct.
3. **Recognised and legal combination.** It must be a recognised combination that is legal on the
   table (ordinary play or an enabled chop). It must also satisfy the first-play rule if that
   applies.
4. **Consistent with every hard fact:**
   * no card already played;
   * no card from your hand, current or original, played by an opponent;
   * no card known to belong to another opponent;
   * no more cards than the player holds;
   * not more genuinely unknown cards than the player's unknown slots. For example, if B's
     only card left must be 3♠, B cannot play anything else.
5. **Update the derived state.** The tracker updates the revealed cards, counts, table, round
   leader and next turn, then re-checks all the invariants in section 7.3.

A rejected action changes nothing.

### 6.5 Observation-only plays

Real games contain rules this tracker does not know. A play it cannot validate is not silently
accepted, and not silently rejected either:

* **Unrecognised or unsupported.** If the cards form no recognised combination, or the play is
  not legal under the supported rules, the tracker raises a clearly named `UnsupportedRuleError`.
* **Clearly illegal.** A lower combination of the same kind raises `IllegalActionError`.
* **Recording anyway.** If the play really happened, `observe` records it with
  `observe_only=True`, and it is shown as unverified everywhere. The hard facts about the cards
  are still enforced in observation mode; only the combination check is skipped.

### 6.6 Undo, reset, replay, save and load

**Undo** drops the last event and replays the rest from the setup. It therefore restores turn
ownership, passes, round leadership, revealed cards and fixed ownership exactly: undoing B's play
of a known 3♠ makes 3♠ B's known card again. **Reset** clears the log. **Replay** recomputes every
state and confirms it matches.

**Save** writes the setup and the log as JSON (format `tien-len-tracker/1`). **Load** replays every
event with full validation, so a corrupted history is rejected with the number of the first bad
event. It rejects invalid JSON, missing keys, bad card names, unknown event types, out-of-turn or
impossible events.

## 7. Hand reconstruction and hard facts (Stage 1C)

### 7.1 Original hand versus current hand

For each opponent the tracker reports:

| Field | Meaning |
|---|---|
| `revealed_cards` | cards they have played, in order: certainly in their **original** hand, no longer in their **current** hand |
| `known_current_cards` | cards they must still hold (hard facts, e.g. 3♠ under the opening rule) |
| `remaining_count` | cards still in their hand |
| `unknown_slots` | remaining cards not individually known |
| `possible_unknown_cards` | unseen cards that could fill those slots |

The two are easy to confuse. If A has played 3♠ 5♥ 7♦ 7♣ K♠, then A's original hand is
`3S 5H 7D 7C KS + 8 unknown`, which is 5 of 13 known, and A's current hand is 8 unknown cards. The
reconstruction never presents a partial original hand as a current hand.

An original hand is reported as fully reconstructed only when it is determined. That happens
when:

* every remaining card is known; or
* the player has played all 13 cards, like the winner; or
* by elimination, every unseen card must be theirs because no other opponent has an unknown slot
  left.

When the game ends at the first finisher, the other hands generally stay incomplete, and the
program says so.

### 7.2 Hard facts versus soft evidence

**Hard facts** hold in every allocation the model considers:

* *A played K♠*, so K♠ was in A's original hand and is in no current hand.
* *A has four cards left.*
* *B was dealt 3♠*, under the opening rule when B started.
* *You hold 2♥.*

The tracker represents known current ownership explicitly (`fixed_owners`). For now it supports
fixed single-card ownership. In the DP each card has a set of allowed owners: a fixed card allows
only its known owner, every other card allows any opponent. Wider restrictions, such as "3♠ is
with A or B", can be added later without changing the algorithm, only the denominator (section
9.2).

**Soft evidence** may shift probabilities but proves nothing:

* *A passed on a weak single.*
* *B keeps playing pairs.*
* *C seems to save high cards.*

All of it is kept in the event log, with the responsible player, for future behavioural models.
None of it is turned into a hard fact, and no arbitrary behavioural weights are applied.

### 7.3 The unknown-card pool and its invariants

```text
D = the full deck          H = your current hand          P = every card played
U = D - H - P              every card the opponents hold now
```

Some cards in `U` have a known owner, so `U` splits into **fixed cards** and **genuinely unknown
cards**. If A has 5 cards left and one of them is known to be 3♠, then A has 4 unknown slots.

After every accepted event, undo, replay and load, the tracker checks:

```text
hand, played and U partition all 52 cards
|U| = sum of the opponents' remaining counts
every opponent's unknown slots >= 0
number of genuinely unknown cards = sum of the unknown slots
no card revealed twice; your revealed cards came from your hand; no opponent revealed one of yours
```

## 8. The probability model

**Uniform allocation.** Every allocation of the cards the opponents hold that agrees with the
hard facts is treated as equally likely: each fixed card with its owner, and each opponent
holding exactly their remaining count.

This would be the exact posterior distribution if the opponents' past decisions were independent
of the cards they still hold. Real players' choices do depend on their hands, so the true
conditional distribution differs: a pass makes "holds a stronger pair" somewhat less likely,
without proving it. That gap is the subject of Stage 3.

**The event.** Sections 9 to 11 count *ordinary* counters, the Stage 1A question: a stronger
combination of the same kind. Since Stage 1D the event can be any legal counter, chops included
(section 12), and the same counting applies:

```text
P(can counter) = 1 - N_safe / N_total
N_safe  = allocations in which no counted opponent holds any counted kind of counter
N_total = all allocations consistent with the hard facts (never depends on the move or the rules)
```

**Input validation** in the snapshot API rejects these inputs:

* invalid card IDs, including `True`, which would otherwise silently become 3♣ because
  `True == 1` in Python;
* duplicates, and cards that are both in the hand and played;
* moves that are not a recognised combination, or not in your hand;
* negative or oversized hand sizes, and the wrong number of opponents;
* counts that do not add up to 52;
* a game in which every opponent has 0 cards.

## 9. Counting allocations

### 9.1 Total allocations without constraints

Opponents are distinguishable, every card is distinct, and the order within a hand does not
matter:

```text
N_total = C(N, n1) * C(N - n1, n2) = N! / (n1! * n2! * n3!)
```

At the opening lead `N = 39` and the hands are 13-13-13, which gives
`84,478,098,072,866,400 ≈ 8.45 × 10^16` allocations.

### 9.2 With fixed ownership

If `M` cards are genuinely unknown and opponents A, B and C have `mA`, `mB` and `mC` unknown
slots, then every feasible allocation is a way to deal those `M` cards into the slots:

```text
N_total = M! / (mA! * mB! * mC!)
```

The numerator, `N_safe`, is counted by the DP over exactly the same feasible set, with each fixed
card dealt only to its owner, so numerator and denominator always use the same information. A
test checks that the DP with no counted opponent reproduces this formula. If any opponent had more
fixed cards than cards left, there would be no feasible allocation: such input is rejected as
infeasible. With more general owner restrictions this closed form would no longer apply. The DP
would then have to count the denominator as well, with the same restrictions and no counter
check.

### 9.3 Complementary counting

"At least one counted opponent holds a stronger combination" is a union of overlapping events, so
the DP counts the complement instead:

```text
N_safe       = feasible allocations in which no counted opponent holds a stronger combination
P(can beat)  = 1 - N_safe / N_total
```

All counts are exact integers and the probability is an exact `Fraction`. Test case 4 shows why
individual probabilities must not be added. K♠K♥ and A♠A♥ each give `19/66` alone, but together
`27/55 = 19/66 + 19/66 - 14/165`.

### 9.4 A closed form for singles

For a single, let `S` be the number of unseen cards that beat it and `E` the number of cards the
counted opponents hold between them. With no fixed cards:

```text
P(can beat a single) = 1 - C(N - S, E) / C(N, E)
```

With everyone eligible, `E = N`, so the answer is exactly 0 or 1. The tests use this formula as an
independent check; the engine still uses the DP.

## 10. The dynamic programme

### 10.1 State and transition

The cards the opponents hold are grouped by rank and processed in the order 3, 4, ..., A, 2:

```text
dp[r][(a, b, c)] = the number of ways to deal the cards of the first r ranks so that A receives
                   a of them, B receives b and C receives c, and no counted opponent receives a
                   beating combination among those ranks.
```

`r` counts ranks processed, not turns of the game. The DP starts from `dp[0] = {(0, 0, 0): 1}`
and ends with `N_safe = dp[13][(nA, nB, nC)]`, using sparse dictionaries.

For each rank, `safe_rank_transitions` enumerates every way to hand each card to one of its
allowed owners, at most `3^4 = 81` ways. It drops any assignment that gives a counted opponent a
beating combination, and groups the survivors by counts `(x, y, z)`. Then:

```text
dp[r+1][(a+x, b+y, c+z)] += dp[r][(a, b, c)] * ways[(x, y, z)]     if within every hand size
```

The specification's own example is a test. With `dp[3][(2,3,1)] = 10` and 6♠ 6♣ 6♥ against a pair
of fours, only `(1,1,1)` is safe, in 6 ways, so `dp[4][(3,4,2)] += 60`.

### 10.2 Why partial allocations with equal counts can be merged

Singles, pairs and triples each lie within one rank. So an opponent holds a beating combination
exactly when, for some rank, the cards of that rank they received contain one. A full allocation
is therefore safe exactly when every rank's assignment is safe on its own. The ranks interact only
through the hand-size totals.

Hence:

```text
N_safe = sum over v_0 + ... + v_12 = (nA, nB, nC) of T_0(v_0) · T_1(v_1) ··· T_12(v_12)
```

`T_r(v)` is the number of safe assignments of rank `r` with counts `v`. Two partial deals with the
same counts have exactly the same safe completions, so adding their counts is valid: this is the
state-sufficiency property dynamic programming needs.

Straights and consecutive pairs span ranks, which breaks this argument. That is why Stage 1D adds
streaks to the state (section 12).

### 10.3 Suit-dependent legality

It can matter which cards each opponent receives, not only how many:

* **Pairs.** Against 4♠4♦, the unknown 4♣4♥ wins if one opponent holds both, because ♥ is above
  ♦. Against 4♣4♥, the unknown 4♠4♦ never wins.
* **Singles.** Against 7♦, an opponent with 7♥ can beat it and one with 7♠ cannot. If B cannot
  respond and 7♠ 7♥ are unseen, the split `(1, 1, 0)` is safe in 1 way, not the multinomial 2.

Enumerating assignments card by card, as the specification required, handles all of this exactly.

### 10.4 Fixed ownership in the DP (Approach B)

The specification offered two approaches. This project uses **Approach B**: all the cards the
opponents hold are processed rank by rank, but a fixed card may only go to its known owner. The
legality check sees an opponent's whole share of the rank, fixed cards included. So a known card
correctly forms a pair with a freshly dealt one.

The specification's Fixture D tests exactly this. A and B hold 2 cards each, C holds none, the
unplayed cards are K♠ K♥ A♠ A♥, K♥ is fixed to A, and the proposed move is a pair of fours:

```text
A: KH KS    B: AS AH      <- A's KH + KS is a counter (and B's aces)
A: KH AS    B: KS AH      safe
A: KH AH    B: KS AS      safe
N_total = 3!/(1! 2!) = 3     N_safe = 2     P = 1/3
```

If the legality check ignored the fixed K♥, the first allocation would wrongly count as safe for
A.

### 10.5 Worked example and complexity

Test case 2 (3♠ 3♥ K♠ K♥ A♠ A♥, hands 3-3-0, pair of fours) runs as follows:

```text
dp[0]  = {(0,0,0): 1}
dp[1]  = {(2,0,0): 1, (1,1,0): 2, (0,2,0): 1}     the 3s
dp[11] = {(3,1,0): 2, (2,2,0): 4, (1,3,0): 2}     the kings must split
dp[12] = {(3,3,0): 8}                             the aces must split; over-full states drop
```

So `P = 1 − 8/20 = 3/5`.

Complexity:

* **States.** In layer `r`, `c` is determined by `a` and `b`, so a layer holds at most `14 × 14 =
  196` states, and all 14 layers at most `2,744`. That is tighter than the specification's
  `14^4`. The largest measured was 910 states, with 147 in one layer.
* **Work.** Each rank has at most 81 assignments and at most 15 count vectors per state. That
  totals about `13 × 196 × 15 ≈ 38,000` exact-integer multiply-adds per query.
* **Brute force.** It needs up to `8.45 × 10^16` allocations.

## 11. Opponent-specific questions

### 11.1 Eligibility mask versus target mask

Two masks answer two different questions. Their positions always follow ascending opponent ID,
whatever the turn order, so the mapping is stable.

* **Eligibility** (`eligible_opponents`) is a gameplay fact: who may still respond in this round.
  The tracker derives it. An opponent is eligible if they have not passed this round and still
  hold cards.
* **Target** (`target_opponents`) is an analytical choice: whose counters the question is about.

Only opponents that are both eligible and targeted count towards the event. An ineligible
opponent **still holds their cards**, so the denominator never changes with either mask.

Fixture C: 12 unseen cards, unknown slots 5-4-3, and K♠K♥ is the only possible counter.

| Question | Answer |
|---|---|
| A holds a stronger pair | 10/66 |
| B holds a stronger pair | 6/66 |
| C holds a stronger pair | 3/66 |
| At least one opponent holds one | 19/66 |
| B has passed: at least one *eligible* opponent holds one | 13/66 |
| B has passed: does B hold one? (target B, eligibility ignored) | still 6/66 |
| B has passed: does B hold one *and* may respond? | 0 |

The difference between the last two rows is the owner's point about passes. A passed opponent
cannot beat you *now*, but may still hold the counter for a later round. The analysis therefore
reports, per opponent, both "holds a stronger one" (a future threat) and "can beat it now"
(immediate eligibility). Whether they *will* play it is not modelled. The individual values are
never summed: several opponents can hold counters at once, so `max ≤ aggregate ≤ sum`.

### 11.2 Card-ownership probabilities

Under the uniform model with fixed facts only, every genuinely unknown card has the same
distribution: opponent `p` holds it with probability `m_p / M`. A fixed card has probability 1 for
its owner and 0 for everyone else.

For example, with 12 genuinely unknown cards and slots 5-4-3, every one of those cards is with A,
B and C with probabilities 5/12, 4/12 and 3/12. The model cannot say that A is more likely to hold
K♠ than 5♦; that would need evidence beyond hard facts. The tests check three things:

* each card's probabilities sum to 1;
* summing over cards gives each opponent's remaining count;
* the closed form equals brute-force enumeration on random constrained states.

## 12. Every counter: four of a kind, sequences and chops (Stage 1D)

### 12.1 Which combinations count as counters

A counter is any combination an opponent may legally play on your move. Under the default
rules:

| Your move | Ordinary counters | Chops (each switchable) |
|---|---|---|
| a single (not a 2) | a higher single | none |
| a single 2 | a higher 2 | four of a kind; three consecutive pairs; four consecutive pairs |
| a pair (not 2s) | a stronger pair | none |
| a pair of 2s | a stronger pair of 2s | four of a kind; four consecutive pairs |
| a triple | a higher triple | none |
| four of a kind | a higher four of a kind | four consecutive pairs |
| a straight of L cards | a stronger straight of L cards | none |
| k consecutive pairs | stronger k consecutive pairs | for k = 3: four of a kind; four consecutive pairs |

An opponent who holds a longer sequence also holds its shorter parts. So six consecutive pairs
count as holding four consecutive pairs, and a straight from 5 to 10 contains three-card
straights ending at 7, 8, 9 and 10.

The engine does not keep its own copy of this table. `probability/counters.py` finds it by
probing the rule function `counter_category` (section 5.2): it offers stand-in combinations of
every shape (same-rank combinations of every size, sequences of every length) and keeps the
shapes that can counter your move in a counted category. If the rules in `combinations.py`
change, the engine follows automatically.

### 12.2 Four of a kind reuses the original dynamic programme

Singles, pairs, triples and four of a kind lie inside one rank. Whether an opponent's cards at a
rank contain a counter can be decided at that rank, exactly as in section 10. For each rank the
engine examines every subset of the cards an opponent could receive there (at most 16) and asks
`counter_category` about every combination inside it. Fixed cards take part: if A is known to
hold K♥ and receives K♠ K♣ K♦, A holds four kings.

When all four cards of a rank are genuinely unknown and nothing else is constrained, the
hypergeometric distribution gives

```text
P(opponent A holds all four) = C(N - 4, nA - 4) / C(N, nA) = C(nA, 4) / C(N, 4)
```

For one rank, different opponents holding all four are mutually exclusive, so their probabilities
add. A test checks 7/715 for four kings among 13 unknown cards with hands of 5, 4 and 4. Fours of
*different* ranks can coexist, though, which is why the general case uses the DP and not a
formula.

### 12.3 Why counts are not enough for sequences

The Stage 1A DP merges partial deals with the same card counts (section 10.2). That argument
needs every counter to lie inside one rank, and sequences do not. Suppose ranks 5 and 6 are
dealt, and in two partial deals opponent A has two cards:

```text
deal 1: A holds 5S 6S        deal 2: A holds 5S 5H
```

Both have count 2, so the old DP would merge them. Now deal 7C to A. Deal 1 gives 5S 6S 7C, a
straight; deal 2 gives 5S 5H 7C, which is not. The future of a partial deal depends on more than
counts.

### 12.4 Streaks

The extra information is a **streak**: for each opponent, the number of consecutive ranks,
ending at the rank just dealt, at which they hold enough cards. For straights "enough" is at
least one card; for consecutive pairs it is at least two. A streak is about the latest ranks,
not the longest run anywhere in the hand.

```python
new_streak = old_streak + 1 if cards_received >= 1 else 0     # straights
new_streak = old_streak + 1 if cards_received >= 2 else 0     # consecutive pairs
```

| Rank | Cards to A | Straight streak | Pair streak |
|---|---:|---:|---:|
| 5 | 2 | 1 | 1 |
| 6 | 3 | 2 | 2 |
| 7 | 1 | 3 | 0 |
| 8 | 2 | 4 | 1 |
| 9 | 2 | 5 | 2 |
| 10 | 4 | 6 | 3 |
| J | 2 | 7 | 4 |

Two cards of one rank raise a straight streak by one only: a straight needs consecutive ranks,
not many cards. Three or four cards of a rank still count as a pair. 2s can never join a
sequence, so dealing the 2s resets every streak.

The state becomes counts plus streaks, stored sparsely as a dictionary from tuples to counts and
kept one rank layer at a time:

```text
dp[r][a, b, c][sA, sB, sC] = number of safe ways to deal the first r ranks
                             giving A, B, C these counts and these streaks
start: dp[0][0, 0, 0][0, 0, 0] = 1
dp[r+1][a+x, b+y, c+z][sA', sB', sC'] += dp[r][a, b, c][sA, sB, sC] * M
```

Here M is the number of assignments of rank r's actual cards that lead to that transition
(section 12.6).

### 12.5 Recognising a counter run, and the top card's suit

A run of L consecutive ranks ending at rank e exists exactly when the new streak at e is at
least L. Whether that run is a counter depends only on L, on e, and on the cards the opponent
holds at e:

* **Ordinary comparison** looks at the top card only: rank e, and the best suit among the
  opponent's cards at e under the configured suit order. Suits of earlier ranks are never
  needed, so they are not stored.
* **Chopping** looks at the shape only (three or four consecutive pairs).

The engine builds the run with the opponent's real top-rank cards and stand-in cards below, and
asks `counter_category`. It tries every card at e (straights), or every pair at e (consecutive
pairs). A test checks, for hundreds of random runs and targets, that real lower cards never
change the answer.

A completed run that is *weaker* than your move is not a counter, and the deal stays in the
DP. Take a target of 7♠ 8♣ 9♦: holding 7♣ 8♥ 9♠ ties on rank and loses on suit, but the same
streak can still reach 10 at the next rank and produce a stronger straight.

### 12.6 Counting the assignments of a rank exactly

Two assignments that give everyone the same number of cards can still differ in which suits
each opponent receives, in whether fixed owners are respected, and in whether they complete a
counter. So the engine never uses the multinomial shortcut. For each rank it enumerates every
actual assignment of that rank's cards: at most 3⁴ = 81, and fixed cards go only to their
owner. It then groups the assignments by a signature that holds everything the future can
depend on:

* the cards each opponent receives;
* for each tracked streak, whether it extends;
* for each tracked streak, which run lengths would be counters if completed at this rank.

M is the number of assignments in a group, and it is never multiplied by anything else.

### 12.7 Keeping the state small, and why it stays exact

**Capping.** A streak is stored as min(streak, Lmax − 1), where Lmax is the longest counted run.
A streak s is only ever used in the test s + 1 ≥ L for some L ≤ Lmax, and in the update to
s + 1. Every s ≥ Lmax − 1 passes every such test now and after any extension. So all those
values behave identically, and one stored value represents them.

**Resetting useless streaks.** After rank r, a streak matters only for runs that include rank r.
A run that starts later is detected just as well from a streak of 0. A streak can still
complete a counter only if both of these hold:

* enough consecutive ranks follow (up to the ace) at which the opponent could receive enough
  cards;
* the opponent's remaining hand size can absorb those cards.

If neither holds for any counted length, the streak is reset to 0. Its future is then
identical to that of a streak of 0, so equivalent partial deals merge.

**Only streaks that can matter.** These are skipped:

* opponents whose counters are not counted (not eligible, not targeted);
* opponents with fewer cards than the shortest counted run needs: 4 cards for four of a kind
  (a same-rank check, so no streak at all), 6 for three pairs, 8 for four pairs, L for a straight.

Skipped opponents still receive cards, because they affect everyone else's odds.

**Query-dependent state.**

| Question | Extra state |
|---|---|
| ordinary single, pair, triple or four of a kind; chops by four of a kind only | none: the Stage 1A counts-only DP |
| a straight | straight streaks |
| consecutive pairs, or any question that consecutive pairs could chop (a 2, a pair of 2s, four of a kind, three pairs) | pair streaks |

No current rule needs straight and pair streaks at once. The code supports several streak
kinds per opponent, should a future rule need them.

**The final count.** The answer adds every final state whose counts equal the hand sizes,
whatever its streaks. The 2s are dealt last and never extend a sequence, so every streak ends at
0 and exactly one final state remains. A test records this.

Section 15.5 measures the effect of these steps. For example, the 10-card straight drops from
225,737 states to 7,322. All of them are checked against the unoptimised DP (`normalise=False`)
and against brute force.

### 12.8 Overlapping counters and the union

Kinds of counter overlap:

* four consecutive pairs always contain three consecutive pairs;
* one hand can hold four of a kind and consecutive pairs at the same time;
* several opponents can each hold a counter.

So the probabilities of the kinds must never be added. Complementary counting handles every
overlap at once: a deal is unsafe as soon as any counted opponent holds any counted kind of
counter, and it is excluded once.

```text
P(any counter) = 1 - N_safe / N_total
```

The breakdown runs the DP once per kind, restricted to that kind, and once for the union. In
fixture D the parts are 11/45 and 1/45 but the union is 11/45. In fixture E the parts are 15/45
and 15/45, the union is 29/45, and so both kinds together occur with 1/45. Every display labels
the kinds as overlapping.

### 12.9 Eligibility for chops

The engine keeps three masks apart:

* **target:** whose hand the question is about;
* **ordinary eligibility:** who may respond normally;
* **chop eligibility:** who may use a chop now.

The tracker supports strict turn order with pass lockout for chops too, so it passes the same
mask for both kinds of eligibility. Chopping after passing or out of turn would need gameplay
rules first:

* who may interrupt, and when;
* whether passed players re-enter;
* who acts next;
* how competing interruptions and the end of a round are handled.

These differ between platforms and are not invented here. The options are shown disabled in
Settings.

## 13. Rule settings (Stage 1D.5)

### 13.1 What can be configured

| Setting | Where | Default |
|---|---|---|
| Suit order | Settings; `--rules` file | ♠ < ♣ < ♦ < ♥ |
| A pair beats a same-rank pair with a stronger top suit | Settings; `--rules` file | yes |
| Chopping on or off, and each of the eight relations | Settings; `--rules` file | all on |
| Whoever holds 3♠ starts | setup screen; `--three-spades-rule` | off |
| The first play must include 3♠ | setup screen; `--first-play-3s` | off |
| Direction of play, who starts | setup screen; `--counterclockwise`, `--start` | asked, never assumed |
| Chopping after passing, chopping out of turn | shown disabled | not supported |
| Theme (light, dark, match the system), exact fractions | Settings (browser only) | light, shown |

The tracker's legality checks and the probability engine read the same `GameRules` object, so
they cannot disagree. Changing the suit order changes which plays are legal and every
probability together.

### 13.2 Game rules and application preferences

The specification's structure maps onto the existing classes, without duplicates:

| Concept | Implementation |
|---|---|
| ComparisonRules | `TienLenRules` (suit order, same-rank pairs) |
| ChoppingRules | `ChoppingRules` (master switch and eight relations) |
| OpeningRules | the two 3♠ flags of `GameRules` |
| TurnRules | none yet: strict turn order and pass lockout are fixed |
| ApplicationPreferences | the page's own settings, kept in the browser |

### 13.3 Validation

* The suit order must name each suit exactly once.
* Every switch must be true or false, and unknown rule names are rejected.
* Either opening rule means the starter holds 3♠, so these are rejected before play starts:
  * you start without holding 3♠;
  * you hold 3♠ but someone else starts.

  The first-play rule alone used to accept both.

### 13.4 Persistence, and why a game's rules never change

* The page keeps its settings in the browser and uses them for every new game.
* Each game's record carries its own rules (the `rules` object of the save format), so a saved
  game replays and is analysed under the rules it was played with. Changing the settings
  afterwards changes nothing in it.
* A game's rules are fixed once it starts. Settings, and `rules` in the CLI, show them read-only.
* A rules file for `track.py --rules` has the same shape; missing entries keep their defaults:

```json
{
  "suit_order": [0, 1, 2, 3],
  "same_rank_pairs_compare_by_suit": true,
  "chopping": {"enabled": true, "four_of_a_kind_chops_single_two": false}
}
```

## 14. Verification

### 14.1 Independent references

* **Brute force** (`probability/brute_force.py`) enumerates every feasible allocation:
  * it deals the genuinely unknown cards into the slots and adds each opponent's fixed cards;
  * it offers every subset of each counted opponent's whole hand, of every size, to `recognise`
    and `counter_category`;
  * it records which kinds of counter occur together, so every overlap can be checked exactly.

  It does not group cards by rank, track streaks, or use the DP or the multinomial formula. A
  second function enumerates card-ownership marginals.
* **Monte Carlo** (`probability/monte_carlo.py`) shuffles only the genuinely unknown cards into
  the slots, keeps fixed cards in place, and reports a Wilson interval. Each simulated hand is
  scanned whole: same-rank subsets, and every run of a counted length with each possible top
  card or top pair, are built as real combinations and judged by `counter_category`. It checks
  full 39-card positions that brute force cannot reach.
* **A random-game simulator** (`tests/test_random_games.py`) deals four real hands and plays legal
  moves. It sometimes passes even when it could play, as real players do. Only your hand is given
  to the tracker. After every event the test checks that everything the tracker claims as a hard
  fact is true of the actual deal.

### 14.2 The specification's fixtures

| Fixture | Expected | Result |
|---|---|---|
| A: K♠K♥A♠A♥, capacities 2-2-0, pair of fours | 6 total, 4 safe, 1/3 | DP = brute force = expected |
| B: 3♠3♥K♠K♥A♠A♥, 3-3-0 | 20 total, 8 safe, 3/5 | DP = brute force = expected |
| C: K♠K♥ the only counter, slots 5-4-3 | A 10/66, B 6/66, C 3/66; 19/66; 13/66 with B ineligible; B's own 6/66 unchanged | all equal |
| D: K♥ fixed to A, capacities 2-2-0 | 3 feasible, 2 safe, 1/3 | DP = brute force = expected |

The Stage 1A cases still hold: test cases 1–4, the opening-lead closed forms 6/19 and 534/703,
singles (20/21), and triples (3/44, 13/70).

The Stage 1D specification's fixtures were first checked with a separate literal brute force
written for the purpose, then with the new engine. All five values in the specification are
correct:

| Fixture | Expected | DP (with and without streak optimisations) and brute force |
|---|---|---|
| A: 2♥ against K♠K♣K♦K♥ 5♠ 7♦, capacities 4-2-0, four of a kind chops a 2 | 15 total, 1 unsafe, 1/15; 0 with the chop switched off | equal |
| B: 7♠8♣9♦ against 7♥8♦9♥ 3♣, 3-1-0 | 4 total, 1 unsafe, 1/4; 0 when 9♥ becomes 9♠ | equal |
| C: 2♥ against 7♠7♥8♠8♥9♠9♥ 3♣ J♦, 6-2-0, three pairs chop a 2 | 28 total, 1 unsafe, 1/28 | equal |
| D: 2♥ against 5–8 pairs 3♣ J♦, 8-2-0 | three pairs 11/45, four pairs 1/45, union 11/45 (not 12/45); 1/45 without the three-pairs chop | equal |
| E: 2♥ against 7♠7♣7♦7♥8♠8♥9♠9♥ 3♣ J♦, 8-2-0, both chops | four of a kind 15/45, three pairs 15/45, both 1/45, union 29/45 | equal |

### 14.3 The test suite (821 tests, `python -m pytest`)

| Area | What is tested |
|---|---|
| Turn progression | each starting player; several cyclic orders and counterclockwise seating; wraparound; skipping passed players; pass lockout surviving later plays; reset at a new round; round leadership; out-of-turn actions; passing on an empty table; ending at the first empty hand |
| Ownership and reconstruction | attribution to the right player; reconstruction growing; revealed cards absent from current hands; no replays of played cards; your cards and other opponents' fixed cards protected; the slot rule; counts; invariants after every action; fully known versus explicitly incomplete original hands; elimination |
| Undo and replay | undoing plays, passes, a round-ending pass and the winning move; restoring a known 3♠; reset; replay; save and load; eight kinds of corrupted history rejected |
| Rules | all six combination kinds; ordinary comparison; every chopping relation and its switch; opening rules; observation-only plays; illegal versus unsupported |
| Probability integration | unchanged results without constraints; eligibility derived from the game; targets never changing eligibility or the game; ineligible opponents keeping their cards; individual and combined values; fixed cards in comparisons; consistent numerator and denominator; infeasible constraints rejected; 200 random constrained states equal to brute force; card-ownership marginals equal to brute force |
| Random complete games | 40 seeded games, every hard fact checked against the true deal after every event; save/load and replay give identical states; undoing every action returns to the deal; analysis coherent mid-game |
| Interfaces | the tracker CLI (scripted sessions, setup questions, the order of play shown clockwise and counterclockwise, the starter asked rather than assumed, named players checked against the turn order, save/load, observation-only, errors, game over), the original CLI, and the browser page's API and server (seating and direction, the starter asked rather than assumed, actions following the turn order, refused and observation-only actions, undo as a shorter record, corrupted records, moves that do not beat the table, odds equal to the engine's) |
| Stage 1D counters | the five fixtures; the four-of-a-kind closed form; missing ranks and missing pairs breaking runs; three or four cards counting as a pair; 2s never extending a sequence; longer runs containing shorter counters; the best top card; custom suit orders; fixed owners completing four of a kind, a straight and consecutive pairs; hands too small for a combination; ineligible opponents keeping their cards; individual targets; every opponent ineligible; separate chop eligibility; the denominator unchanged across moves and rules; every chop switch; categories restricted and reported |
| Stage 1D cross-checks | 250 seeded random states (random suit orders, chopping switches, fixed owners, masks) where the optimised DP, the unoptimised DP and brute force agree exactly, category by category; 30 simulated games whose late positions are checked combination by combination; Monte Carlo on full 39-card positions; stand-in lower cards never changing a rule decision; same-rank predicates equal to whole-hand enumeration; one final streak state |
| Rule settings | round trip through JSON; invalid suit orders, switches and names rejected; contradictory opening rules rejected and the 3♠ deduction made; saved games keeping their rules and analysis; the suit order driving legality; a chop legal only when switched on, with undo and replay; the engine counting only allowed chops; every playability status; analysis never changing the game; `track.py --rules`, `rules` and `analyse` for sequences; `main.py --chopping` |
| Browser API (Stage 1D) | settings defaults; new games taking and keeping their rules; invalid rule settings explained; reports for every combination with categories and their union; switched-off chops listed; the move that ends the game; the moves cache key following the game's suit order; sequences listed without odds |
| Stage 1A material | all the earlier tests, unchanged |

### 14.4 Mutation checks

To confirm that the tests can catch real mistakes, bugs were planted in throwaway copies of the
new code and the full suite was run against each:

| Planted bug | Tests failing |
|---|---|
| A successful play clears earlier passes | 49 |
| Passes are not reset at a new round | 86 |
| No check that played unknown cards fit the player's unknown slots | 1 |
| Opponents may play cards fixed to someone else | 3 |
| DP ignores fixed owners | 24 |
| Denominator ignores fixed owners | 23 |
| Target mask ignored | 2 |
| Card ownership uses remaining counts instead of unknown slots | 4 |

Earlier stages ran the same check on the DP core and on the singles and triples code (section
16).

The Stage 1D engine, the report and the page were checked the same way with
`benchmarks/mutation_check.py`, which copies the repository for every planted bug and runs all
821 tests:

| Planted bug | Tests failing |
|---|---|
| Never reset a streak | 45 |
| A streak needs exactly the minimum (exactly one card per rank for straights, exactly two for pairs) | 53 |
| 2s may extend a sequence | 9 |
| Ignore the top card's suit in sequences | 25 |
| DP ignores fixed owners | 132 |
| The report adds the overlapping categories instead of computing the union | 1 |
| The engine ignores the chopping settings | 19 |
| Streak cap one too small | 76 |
| Useless-streak reset off by one | 54 |
| Runs ending at their earliest possible rank are missed | 6 |
| The moves cache ignores the game's suit order | 1 |
| Take one final streak state instead of summing all | none: an equivalent change (section 16, point 18) |

Eleven of the twelve are caught. The survivor cannot be caught by any test, because after the
2s every streak is 0 and only one final state exists.

## 15. Benchmark results

These are actual runs on Python 3.12.10, Windows 11, on an AMD64 Family 25 CPU. Deals and games
come from fixed seeds. Timings vary between runs by more than the differences between versions,
so treat single-digit-millisecond differences as noise.

### 15.1 The exact DP (`benchmarks/benchmark_pair_probability.py`)

These are re-run on the Stage 1D engine. DP times are the median of 15 runs, each with the
engine's caches cleared first. Brute force was run once, up to 300,000 allocations; it is faster
than in earlier versions because it now remembers each distinct hand's answer. Seeds for the
single and triple rows were picked so their probabilities lie strictly between 0 and 1. These
are ordinary-counter questions (Stage 1A); section 15.4 covers chops and sequences.

| Stage | Unknown cards | Opponent sizes | Eligible | Proposed move (in hand) | Allocations | Reachable DP states (max per layer) | DP time | Brute-force time | Counts agree | P(can beat) |
|---|---|---|---|---|---|---|---|---|---|---|
| early (opening lead) | 39 | 13-13-13 | y y y | 5C 5H (weakest pair) | 8.448e+16 | 84 (45) | 1.99 ms | not run (too many allocations) | n/a | exactly 1 |
| early (opening lead) | 39 | 13-13-13 | y y y | 2C 2H (strongest pair) | 8.448e+16 | 873 (145) | 20.51 ms | not run (too many allocations) | n/a | exactly 0 |
| early | 35 | 12-11-12 | y y y | 9S 9D (strongest pair) | 1.128e+15 | 497 (114) | 4.27 ms | not run (too many allocations) | n/a | exactly 1 |
| mid | 24 | 9-7-8 | y n y | 10S 10C (weakest pair) | 8.414e+09 | 417 (60) | 4.05 ms | not run (too many allocations) | n/a | 75.2870% |
| mid | 18 | 7-6-5 | y y y | QC QH (strongest pair) | 1.470e+07 | 240 (36) | 1.97 ms | not run (too many allocations) | n/a | 87.1795% |
| late | 14 | 5-5-4 | y y y | 5C 5H (weakest pair) | 252,252 | 140 (24) | 1.10 ms | 1,430 ms | yes | exactly 1 |
| late | 12 | 5-4-3 | y y n | QD QH (weakest pair) | 27,720 | 128 (18) | 0.98 ms | 193 ms | yes | 43.2323% |
| late | 9 | 3-2-4 | y y y | 9S 9C (weakest pair) | 1,260 | 72 (11) | 0.71 ms | 13 ms | yes | exactly 0 |
| mid | 24 | 9-7-8 | y n y | 2C (strongest single) | 8.414e+09 | 345 (60) | 4.66 ms | not run (too many allocations) | n/a | 92.3913% |
| late | 9 | 3-2-4 | y n y | 2C (strongest single) | 1,260 | 94 (11) | 0.87 ms | 18 ms | yes | 77.7778% |
| early (opening lead) | 39 | 13-13-13 | y y y | QS QC QH (weakest triple) | 8.448e+16 | 910 (147) | 17.58 ms | not run (too many allocations) | n/a | 29.7297% |
| late | 14 | 5-5-4 | y y y | 5C 5D 5H (weakest triple) | 252,252 | 173 (24) | 1.49 ms | 1,285 ms | yes | 6.5934% |
| stress: nobody eligible | 39 | 13-13-13 | n n n | 5C 5H (weakest pair) | 8.448e+16 | 873 (145) | 16.64 ms | not run (too many allocations) | n/a | exactly 0 |

### 15.2 Old versus new DP (Stage 1C)

This comparison is from Stage 1C and is kept for the record; section 15.6 compares Stage 1D with
Stage 1C. The same benchmark was run twice with the previous commit's engine (`39330e3`, before
fixed ownership and target masks) and twice with the then-new one, alternating:

| Position | Proposed move | Old DP (runs 1, 2) | New DP (runs 1, 2) | Same P(can beat) |
|---|---|---|---|---|
| early (opening lead) | 5C 5H (weakest pair) | 5.77 ms, 7.34 ms | 5.99 ms, 9.14 ms | yes |
| early (opening lead) | 2C 2H (strongest pair) | 20.79 ms, 19.37 ms | 19.64 ms, 23.35 ms | yes |
| early | 9S 9D (strongest pair) | 9.19 ms, 8.10 ms | 8.22 ms, 9.19 ms | yes |
| mid | 10S 10C (weakest pair) | 3.53 ms, 3.47 ms | 3.59 ms, 5.00 ms | yes |
| mid | QC QH (strongest pair) | 2.50 ms, 2.08 ms | 1.76 ms, 3.02 ms | yes |
| late | 5C 5H (weakest pair) | 2.71 ms, 1.80 ms | 2.46 ms, 2.46 ms | yes |
| late | QD QH (weakest pair) | 0.83 ms, 0.78 ms | 0.74 ms, 0.80 ms | yes |
| late | 9S 9C (weakest pair) | 0.59 ms, 0.66 ms | 0.57 ms, 0.58 ms | yes |
| mid | 2C (strongest single) | 5.66 ms, 6.03 ms | 9.20 ms, 5.55 ms | yes |
| late | 2C (strongest single) | 0.57 ms, 0.57 ms | 0.91 ms, 0.55 ms | yes |
| early (opening lead) | QS QC QH (weakest triple) | 17.75 ms, 18.11 ms | 17.28 ms, 23.19 ms | yes |
| late | 5C 5D 5H (weakest triple) | 1.50 ms, 1.49 ms | 1.46 ms, 2.44 ms | yes |
| stress: nobody eligible | 5C 5H (weakest pair) | 12.18 ms, 13.66 ms | 12.38 ms, 12.52 ms | yes |

The results are identical. The timings overlap: the median over all rows was 3.5 ms for the old
code and 4.3 ms for the new, but per-row differences go both ways and are no larger than the
variation between two runs of the same code.

### 15.3 Tracker and Stage 1C queries (`benchmarks/benchmark_tracker.py`)

These were measured on 20 seeded random games, 1,161 events in total (58 per game on average),
re-run on the Stage 1D engine with cold caches. The probability rows use each game's mid-game
position and the game's rules, chops included.

| Operation | Time |
|---|---|
| Record one event (validate, update, check invariants) | 85 us |
| Replay a full game (72 events) | 6.22 ms |
| Undo the last event of that game (replays the rest) | 6.62 ms |
| Save that game to JSON and load it back | 7.34 ms |
| Pair P(can beat), no fixed cards | median 2.50 ms, max 3.84 ms (13 positions) |
| Pair P(can beat), with 3S fixed to an opponent | median 2.11 ms, max 3.47 ms (3 positions) |
| Per-opponent report (3 targeted + 2 combined DP runs) | median 12.39 ms, max 16.79 ms (16 positions) |
| Card-ownership probabilities for all unseen cards | median 0.08 ms, max 0.11 ms (16 positions) |
| Full status: table, hands, odds and one analysis | median 13.26 ms, max 17.39 ms (16 positions) |

What this shows:

* **State tracking is cheap enough to replay on every undo.** That is why undo is implemented as
  a replay rather than an inverse update: exactness is free.
* **Only safe caching.** Stage 1D caches the rule probes and the rank analyses, keyed by
  everything they depend on: the target, the comparison and chopping rules, the categories, and
  a rank's unknown cards. The DP results themselves are not cached. A key for them would need the
  unknown cards, capacities, fixed owners, the move, every mask and the rules, and a report is
  fast enough without one.
* **Fixed ownership costs nothing measurable.**
* **Brute force is far too slow beyond late positions.** It took 1.4 s for 252,252 allocations.
  At that rate the opening lead (8.4 × 10^16 allocations) would take about 15,000 years; that
  figure is an extrapolation, not a measurement.

### 15.4 Stage 1D queries (`benchmarks/benchmark_stage1d.py`)

Every time is a cold, first-time query: the rule probes and rank analyses that the engine caches
are cleared before each run. Memory is the peak the query allocated, measured with `tracemalloc`
in a separate run. "Early" positions have all 39 other cards unknown, with hands of 13, 13 and 13.
The "spread" hand holds one card of every rank, so the opponents hold three of each and no run
is blocked: the hardest case for straights.

| Position | Query | Unknown | States (peak layer) | Median time | Peak memory | Brute force |
|---|---|---|---|---|---|---|
| Early | single 7S, ordinary only (fast path) | 39 | 185 (91) | 4.6 ms | 35 KiB | - |
| Early | pair 9C 9D, ordinary only (fast path) | 39 | 729 (145) | 9.2 ms | 53 KiB | - |
| Early | triple 9C 9D 9H, ordinary only | 39 | 965 (145) | 16.0 ms | 57 KiB | - |
| Early | single 2H, chopping off (fast path) | 39 | 965 (145) | 19.7 ms | 58 KiB | - |
| Early | single 2H, only three pairs chop | 39 | 3,050 (861) | 41.8 ms | 165 KiB | - |
| Early | single 2H, every chop | 39 | 3,050 (861) | 40.8 ms | 190 KiB | - |
| Early | single 2H, every chop, one target | 39 | 1,504 (253) | 23.8 ms | 113 KiB | - |
| Early | single 2H, every chop, 3C fixed | 39 | 2,828 (841) | 38.5 ms | 189 KiB | - |
| Early | pair 2D 2H, every chop | 39 | 2,411 (495) | 31.2 ms | 135 KiB | - |
| Early | four of a kind 9s, every chop | 39 | 2,411 (495) | 25.3 ms | 135 KiB | - |
| Early | 3-card straight 7S 8S 9S | 39 | 6,405 (1,965) | 77.9 ms | 342 KiB | - |
| Early | 5-card straight 3S..7S | 39 | 3,107 (616) | 88.9 ms | 128 KiB | - |
| Early | 7-card straight 3S..9S (all four 9s yours) | 39 | 965 (145) | 13.3 ms | 85 KiB | - |
| Early | 3-card straight, spread hand | 39 | 11,268 (2,346) | 113.9 ms | 533 KiB | - |
| Early | 5-card straight, spread hand | 39 | 32,068 (7,659) | 330.6 ms | 2,157 KiB | - |
| Early | 8-card straight, spread hand | 39 | 25,727 (5,618) | 289.9 ms | 1,873 KiB | - |
| Early | 10-card straight, spread hand | 39 | 7,322 (1,109) | 113.6 ms | 213 KiB | - |
| Early | three pairs 4-5-6, every chop | 39 | 5,086 (1,395) | 50.3 ms | 317 KiB | - |
| Early | four pairs 4-5-6-7, every chop | 39 | 5,945 (1,632) | 69.9 ms | 416 KiB | - |
| Mid | single 2H, every chop | 20 | 271 (41) | 3.3 ms | 53 KiB | - |
| Mid | four of a kind 9s, every chop | 20 | 271 (41) | 2.8 ms | 39 KiB | - |
| Mid | 5-card straight 3S..7S | 20 | 335 (56) | 4.5 ms | 42 KiB | - |
| Late | single 2H, every chop | 9 | 87 (11) | 1.0 ms | 28 KiB | agrees |
| Late | pair 9C 9D, every chop | 9 | 87 (11) | 1.3 ms | 13 KiB | agrees |
| Late | 3-card straight 7S 8S 9S | 9 | 102 (19) | 1.7 ms | 25 KiB | agrees |

Observations:

* The hardest query measured is a 5-card straight from the spread hand: 32,068 states in
  0.33 s and about 2 MiB.
* Longer straights get cheaper again. Fewer runs are long enough, and the useless-streak reset
  discards streaks that can no longer reach the length.
* The 7-card straight with all four 9s in your hand is as cheap as the fast path. No opponent
  run can pass through rank 9, so every streak is reset immediately.
* By mid-game every query takes a few milliseconds.

### 15.5 Effect of the streak optimisations

Capping is always on. These runs switch the useless-streak reset and the skipping of short hands
off (`normalise=False`) and on, at the start of a game:

| Query (start of game) | States without | Time without | States with | Time with | Same result |
|---|---|---|---|---|---|
| single 2H, every chop | 5,950 | 54 ms | 3,050 | 33 ms | yes |
| 5-card straight, spread hand | 59,391 | 513 ms | 32,068 | 293 ms | yes |
| 8-card straight, spread hand | 166,195 | 1,295 ms | 25,727 | 264 ms | yes |
| 10-card straight, spread hand | 225,737 | 3,553 ms | 7,322 | 159 ms | yes |
| four pairs 4-5-6-7 | 10,792 | 174 ms | 5,945 | 108 ms | yes |

### 15.6 Ordinary singles, pairs and triples before and after Stage 1D

The Stage 1C engine is loaded from git (commit 10319d0) and timed on the same positions:

| Position | Move | Before | Now | Same result |
|---|---|---|---|---|
| Early | 7S | 10.37 ms | 4.22 ms | yes |
| Early | 9C 9D | 17.00 ms | 9.30 ms | yes |
| Early | 9C 9D 9H | 19.60 ms | 15.02 ms | yes |
| Mid | 7S | 3.03 ms | 1.38 ms | yes |
| Mid | 9C 9D | 4.50 ms | 3.22 ms | yes |
| Mid | 9C 9D 9H | 4.36 ms | 3.87 ms | yes |

There is no regression. The new rank analysis judges each subset of a rank's cards once, instead
of checking every opponent's share of every assignment, so the fast path is faster than before.

### 15.7 Whole reports

One `analyse` (or one report in the page) runs several DPs:

* one per opponent;
* "anyone" and "may respond now";
* one per kind of counter, when there are several.

They run on a tracked game at its start, with cold caches:

| Move | DP runs | Median time |
|---|---|---|
| 2H | 9 | 342 ms |
| 9C 9D | 5 | 80 ms |
| 3S 4S 5S 6S 7S | 5 | 184 ms |
| 4S 4C 5S 5C 6S 6C | 8 | 349 ms |

## 16. Review of the specifications

Each specification was checked before coding. Every fixture was verified independently: Stage 1A
test cases 1–4, Stage 1C fixtures A–D and Stage 1D fixtures A–E, as well as the 8.45 × 10^16 count.
None of the points below changes an agreed algorithm.

**From Stage 1A**

1. **Tighter state bound.** `c` is determined by `r`, `a` and `b`, so there are at most 2,744
   non-zero states, not 14^4.
2. **Per-assignment enumeration.** For pairs and triples, safety within a rank depends only on
   counts. Singles break that (7♥ versus 7♠ against 7♦), so enumerating assignments, as the
   specification required, is essential.
3. **The pigeonhole test always gives exactly 1,** and the same effect makes P(can beat) = 1
   common at the opening lead.
4. **Merging relies on single-rank combinations.** Multi-rank ones need a larger state.
5. **The uniform model is a behavioural assumption,** and every result states it.
6. **Python's `bool` is an `int`,** so `True` is rejected as a card ID.
7. **A game in which every opponent has 0 cards is over,** so it is rejected.
8. **Eligibility should be tracked per event,** since some house rules let passed players chop.

**From Stages 1B and 1C**

9. **Singles and triples were already implemented** before this stage (on the `interactive-ui`
   branch). Stage 1D is therefore reduced to straights, four of a kind, consecutive pairs and
   chopping counters.
10. **The existing "GameState" was a one-off snapshot,** `PlayerView`, not a running game. Rather
    than stretch it, the tracker is a separate event-sourced module. `PlayerView` remains for
    one-off questions (`main.py`). The browser page now runs on the tracker too.
11. **A rejection rule implied by the invariants.** It was missing from the list of rejected
    plays: an opponent cannot play more genuinely unknown cards than their unknown slots. For
    example, if B's last card must be 3♠, B cannot play anything else. The tracker enforces it.
12. **Elimination.** If only one opponent has unknown slots, every genuinely unknown card is
    theirs. The marginal `m_p / M = 1` already says so, and the reconstruction reports the full
    hand.
13. **Out-of-turn play.** Chopping out of turn conflicts with strict turn order. It is rejected
    with an explicit message, and recording it is left for a later rules extension.
14. **Eligibility for a hypothetical move** comes from the current round. If you are leading, the
    passes have just reset, so everyone may respond. The analysis notes when it is not your turn
    or your move would not beat the table.

**From Stage 1D**

15. **The fixtures are correct.** All five (A–E) were reproduced by a literal brute force written
    for the review, before any engine code changed (section 14.2).
16. **The first-play rule implies the starter holds 3♠.** The tracker previously used that fact
    only under the 3♠-starts rule. With "the first play must include 3♠" alone, it accepted:
    * you starting without 3♠, which makes your first turn impossible;
    * an opponent starting while you held 3♠.

    Both are now rejected, and the 3♠ fact is used under either rule (section 13.3).
17. **The page's move-strength cache could confuse moves under a custom suit order.** Its key used
    the default suit order. For example, with hearts weakest, 9♠9♥ and 9♣9♥ shared a key but
    differ in strength. The key now uses the game's own suit order, and a test that catches the
    old key guards it.
18. **"Take one final streak state instead of summing them" cannot be detected.** The 2s are dealt
    last and never extend a sequence, so every streak ends at 0 and exactly one final state
    remains. The code sums all matching final states, as specified, and a test records the
    invariant; the planted bug survives because it changes nothing (section 14.4).
19. **No rule in the specification needs straight and pair streaks at once,** so the extra state
    for one query is one streak per counted opponent, never two.
20. **Chopping after passing or out of turn needs gameplay rules first.** The specification lists
    the questions: who may interrupt, re-entry, who acts next. They are documented but not
    answered, because the answers differ between platforms. The engine already keeps a separate
    chop-eligibility mask for when they are.

## 17. Design decisions

* **Event sourcing.**
  * The setup and the event log are the only canonical data. Everything else is derived, so
    representations cannot silently disagree.
  * Undo is "drop and replay": about 5 ms, and exact by construction.
  * States are immutable, so hypothetical queries cannot change the game.
* **Hard facts are data.** The tracker exposes `fixed_owners`; the engine takes them as a
  constraint and nothing more. Soft evidence stays in the event log.
* **One engine, every question.**
  * Per-opponent, combined and currently-eligible probabilities all come from the same DP with
    different masks; there is no separate per-opponent algorithm.
  * Fixed ownership is Approach B: each card has a set of allowed owners.
  * The denominator is `M!/∏ m_i!` for fixed facts.
* **A stable opponent order.** Masks follow ascending opponent ID, independent of turn order and
  of which seat is yours.
* **A stateless browser server.**
  * The page posts the game record (the `track.py` save format) with every request, and the
    server replays it with the tracker.
  * The page and the terminal therefore share one format and one set of rules.
  * There is no server-side session that a reload, a restart or a second tab could put out of
    step.
* **Validation separate from probability.**
  * `combinations.py` decides legality, `tracker.py` applies the rules of play, and
    `probability/` only counts.
  * Unsupported situations raise a named error and can be recorded as observation-only.
* **One rule function shared by tracker and engine.** `counter_category` combines
  `ordinary_beats` and `chops`. The engine never restates a rule: `counters.py` probes the rule
  functions to learn which shapes can counter a move, and judges every subset and every run by
  building real combinations.
* **The Stage 1A DP stays the fast path.** Streaks are added only when a counted counter spans
  several ranks, and only for opponents whose counters count and who hold enough cards. Ordinary
  singles, pairs and triples run as fast as before (section 15.6).
* **Optimisations are switchable and checked.** `solve_counter(query, normalise=False)` turns off
  the streak reset and the skipping of short hands. The tests compare both settings with brute
  force on hundreds of states.
* **Caching only with complete keys.** Rule probes and rank analyses are cached by the target, the
  rules and the rank's cards, so the several DP runs of one report share them. The page's moves
  share a DP run only when kind, size and top-card strength under the game's own suit order
  agree.
* **Sequence odds on demand.** The page lists the straights and consecutive pairs in your hand but
  computes their odds only when you pick one, instead of running streak DPs after every action.
* **Exact arithmetic throughout:** integers and `Fraction`. Floats appear only for display.
* **Earlier API decisions remain.** Results are frozen dataclasses with `to_dict()`, and the
  specification's pairs-only functions remain as thin wrappers. Without `chopping` the low-level
  functions still answer the Stage 1A question (ordinary counters only), so old results are
  unchanged.

## 18. Known limitations

* **Uniform allocation.** The model ignores what plays and passes reveal about hands, so the true
  conditional probabilities can differ. A player who keeps passing on a 2 probably lacks a chop,
  but the model does not use that. P(will beat) and P(win) are not computed, nothing is
  recommended, and nothing here has learned opponent behaviour or been shown to improve win rates.
* **Chopping turn rules.** Chops follow strict turn order and pass lockout. Chopping after passing
  or out of turn is not modelled, in the tracker or in the probabilities.
* **Chops beyond the eight relations.** Only four of a kind and three or four consecutive pairs
  chop, as in `ChoppingRules`. Longer consecutive pairs count through the four pairs they
  contain; a relation such as five pairs chopping a triple of 2s would need a new switch.
* **Sequence odds in the page.** The move list shows odds for same-rank moves only. Straights and
  consecutive pairs are computed when picked: up to about a third of a second at the start of a
  game, a few milliseconds later on (sections 15.4 and 15.7).
* **Fixed ownership only.** The only hard ownership facts are fixed single cards (your hand,
  revealed cards, the 3♠ starter). Restrictions like "one of A or B" would need the counting-DP
  denominator.
* **Unsupported rules.** The tracker does not support chopping out of turn, instant wins, or
  places 2–4: the game ends at the first player out. Plays it cannot validate can only be
  recorded as observation-only.
* **Game format.** The tracker assumes four players dealt 13 cards each from one 52-card deck.
* **Browser page.** It keeps one game per browser profile; use Save to keep others. The server
  is meant for your own machine: it has no accounts and listens on 127.0.0.1 only.
* **Brute force.** It is practical only up to about 300,000 allocations, about 14 unknown cards.
* **Python versions.** The code is tested on CPython 3.12.10 only; `pyproject.toml` declares
  Python ≥ 3.10.

## 19. Roadmap

| Stage | Status |
|---|---|
| 1A: exact singles, pairs and triples | completed |
| 1B: game state tracker | completed |
| 1C: opponent hand reconstruction | completed at the hard-information level |
| 1D.1–1D.4: four of a kind, straights, consecutive pairs, unified counters | completed |
| 1D.5: configurable rule settings | completed |
| 2: strategic hand analysis and move evaluation | future work |
| 3: behaviour modelling, predictive simulation and self-play | future work |

* **Stage 2, strategic evaluation:**
  * clearing weak cards and preserving control cards and useful combinations;
  * minimising the moves needed to empty the hand, and stopping opponents finishing.

  Not started; the scoring function is undecided.
* **Stage 3, prediction:** behavioural models fitted to recorded histories, Bayesian updates from
  observed decisions, opponent-specific styles, information-set Monte Carlo tree search and
  self-play, all in our own simulator.
* **Other games:** Tấn and Phỏm, as separate packages under `games/` that reuse `core/`.
* **Possible later features:** Bayesian inference from plays and passes, a bitmask DP for hand
  decomposition, Monte Carlo strategic rollouts, information-set search, opponent-specific
  models, and more appearance preferences. None is started.

## 20. Project layout

```text
core/
  cards.py                 card IDs <-> text, rank/suit, grouping by rank (game-independent)
  validation.py            strict input checks shared by all layers
games/tien_len/
  rules.py                 TienLenRules; singles, pairs and triples: kinds, strength, beats
  combinations.py          all six kinds, ordinary comparison, ChoppingRules, counter_category
  game_state.py            PlayerView: a validated one-off snapshot (used by main.py)
  tracker.py               Stage 1B/1C: GameSetup, GameRules, events, GameState, GameTracker,
                           reconstruction, rules_to_dict / rules_from_dict
probability/
  query.py                 CounterQuery: cards, counts, move, masks, fixed owners, chopping, categories
  counters.py              Stage 1D: which shapes can counter a move; per-rank and per-run predicates
  counter_probability.py   the exact DPs (counts-only and streak) and CounterResult, breakdowns
  pair_probability.py      the Stage 1A specification's pairs-only entry points
  tracker_analysis.py      game queries: eligibility, reports with categories, playability, ownership
  brute_force.py           independent exhaustive references (counters and ownership)
  monte_carlo.py           secondary Monte Carlo estimator (whole-hand scans) with Wilson intervals
ui/
  server.py                the local web server (python -m ui), 127.0.0.1 only
  game_api.py              the page's JSON API: replays the posted game record with the tracker
  static/                  the page itself: index.html, app.js, style.css
tests/                     821 pytest tests, including the random-game simulator
benchmarks/
  benchmark_pair_probability.py   DP timings and brute-force agreement
  benchmark_tracker.py            tracker and Stage 1C query timings
  benchmark_stage1d.py            every counter category, optimisations, old versus new
  mutation_check.py               plants known bugs and counts the tests that catch them
track.py                   the game-tracker command line (python track.py)
main.py                    one-off command-line questions
pyproject.toml             metadata and pytest configuration (no runtime dependencies)
```
