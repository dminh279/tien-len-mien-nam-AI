# Tiến Lên Miền Nam AI

Exact probabilities and game tracking for **Tiến Lên Miền Nam**, the four-player Vietnamese
shedding card game. The internal project name is *Tiến Lên Miền Nam Cheater*. It is a
computer-science portfolio project in combinatorics, probability and algorithms, and every number
it reports can be checked by hand or by brute force.

It does three things:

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

```text
> python track.py --hand "3C 4S 5C 6D 7H 8S 9C 9D 10D JH QS KC 2H" --names A B C --start B --three-spades-rule
...
C's turn > analyse 9C 9D
If you play 9C 9D (pair) now:
  (it is not your turn; this is hypothetical)
       holds a stronger pair   may respond now   can beat it now
  A                   94.52%   yes               94.52%
  B                   90.68%   no (passed)       0%
  C                   90.68%   yes               90.68%
  At least one opponent holds one:            100%  (1)
  At least one who may respond now holds one: 99.85%  (3174180655/3179047396)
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
12. [Verification](#12-verification)
13. [Benchmark results](#13-benchmark-results)
14. [Review of the specifications](#14-review-of-the-specifications)
15. [Design decisions](#15-design-decisions)
16. [Known limitations](#16-known-limitations)
17. [Roadmap](#17-roadmap)
18. [Project layout](#18-project-layout)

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
| **P(can beat)** | An opponent *holds* a legal counter and is eligible to use it | Done for ordinary singles, pairs and triples |
| P(will beat) | An opponent actually *chooses* to counter | Future work: needs a behavioural model |
| P(win) | You eventually win after making the move | Future work: needs simulation or search |

### 2.3 Follow the real game

The owner's new ideas for this stage were:

* specify who goes first, or determine it from the 3♠ rule;
* establish the order of turns, and track the game as it actually unfolds;
* rebuild each player's original hand as they reveal cards;
* use all of that to understand each opponent's possible remaining hand better.

Sections 6, 7 and 11 implement these ideas.

## 3. Development stages and current scope

| Stage | Content | Status |
|---|---|---|
| 1A | Exact P(can beat) for ordinary pairs, by dynamic programming and complementary counting | done |
| 1A+ | The same exact engine for singles and triples | done (added before 1B) |
| **1B** | Stateful game tracker: players, seating, direction, starting player, turns, rounds, passes, counts, history, end of game, undo, reset, replay, save and load | **done** |
| **1C** | Opponent hand reconstruction, hard ownership facts, constrained exact probabilities, eligibility and target masks, per-opponent and per-card probabilities | **done** |
| 1D | Probability for straights, four of a kind and consecutive pairs, and chopping counters | next |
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
python -m pytest                            # 467 tests, about 20 seconds
python benchmarks/benchmark_pair_probability.py
python benchmarks/benchmark_tracker.py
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
| `analyse <cards>` | per-opponent and combined odds for one of your singles, pairs or triples; nothing is played |
| `hands` | what is known about each opponent's hand |
| `odds` | the probability that each opponent holds each unseen card |
| `history` | every action, with its round and the cards left afterwards |
| `status`, `undo`, `reset`, `save FILE`, `load FILE`, `help`, `quit` | as named |

You can skip the questions with flags. Without `--start` you are still asked who takes the first
turn, unless the 3♠ rule decides it:

```powershell
python track.py --hand "3C 4S 5C 6D 7H 8S 9C 9D 10D JH QS KC 2H" --names A B C --start B --three-spades-rule
python track.py --load game.json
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
4. **Odds.**
   * Picking a single, pair or triple from your hand shows the same per-opponent table as
     `analyse`: holds a stronger one, may respond now, can beat it now, and the combined values.
   * The list of every move in your hand greys out, on your turn, the moves that do not beat
     the table.
   * Side panels show what is known about each opponent's hand and the history.
5. **Undo, Save, Load, New game.**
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
  asks for each input.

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
highest card is weaker, comparing rank first and then suit. Singles, pairs and triples reuse
exactly the comparison the probability engine uses.

**Chopping (chặt)** relations are switches in `ChoppingRules`, all on by default:

* three consecutive pairs chop a single 2;
* four of a kind chops a single 2, a pair of 2s, or three consecutive pairs;
* four consecutive pairs chop a single 2, a pair of 2s, four of a kind, or three consecutive pairs.

A bigger chop of the same kind beats a smaller one as ordinary play.

### 5.3 Supported and unsupported rules

| Rule | Status |
|---|---|
| Turn order around the table, clockwise or counterclockwise | supported |
| Any starting player | supported |
| 3♠ holder starts (configurable) | supported; makes 3♠ a hard fact about the starter |
| First play must contain 3♠ (configurable, separate) | supported |
| Pass lockout: no re-entry in the same round | supported |
| Leader cannot pass on an empty table | supported |
| Round won when all others pass; winner leads next | supported |
| Ordinary comparisons for all six combination kinds | supported |
| Chopping relations above, played in turn | supported, each switchable |
| Chopping out of turn, or after passing | **not supported**: rejected with an explicit error |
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

**Input validation** in the snapshot API rejects these inputs:

* invalid card IDs, including `True`, which would otherwise silently become 3♣ because
  `True == 1` in Python;
* duplicates, and cards that are both in the hand and played;
* moves that are not a single, pair or triple, or not in your hand;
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

Straights and consecutive pairs span ranks, which breaks this argument. That is why they are
Stage 1D and need a larger state.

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

## 12. Verification

### 12.1 Independent references

* **Brute force** (`probability/brute_force.py`) enumerates every feasible allocation:
  * it deals the genuinely unknown cards into the slots and adds each opponent's fixed cards;
  * it tries every subset of each counted opponent's whole hand.

  It does not use the DP or the multinomial formula. A second function enumerates card-ownership
  marginals.
* **Monte Carlo** (`probability/monte_carlo.py`) shuffles only the genuinely unknown cards into
  the slots, keeps fixed cards in place, and reports a Wilson interval.
* **A random-game simulator** (`tests/test_random_games.py`) deals four real hands and plays legal
  moves. It sometimes passes even when it could play, as real players do. Only your hand is given
  to the tracker. After every event the test checks that everything the tracker claims as a hard
  fact is true of the actual deal.

### 12.2 The specification's fixtures

| Fixture | Expected | Result |
|---|---|---|
| A: K♠K♥A♠A♥, capacities 2-2-0, pair of fours | 6 total, 4 safe, 1/3 | DP = brute force = expected |
| B: 3♠3♥K♠K♥A♠A♥, 3-3-0 | 20 total, 8 safe, 3/5 | DP = brute force = expected |
| C: K♠K♥ the only counter, slots 5-4-3 | A 10/66, B 6/66, C 3/66; 19/66; 13/66 with B ineligible; B's own 6/66 unchanged | all equal |
| D: K♥ fixed to A, capacities 2-2-0 | 3 feasible, 2 safe, 1/3 | DP = brute force = expected |

The Stage 1A cases still hold: test cases 1–4, the opening-lead closed forms 6/19 and 534/703,
singles (20/21), and triples (3/44, 13/70).

### 12.3 The test suite (467 tests, `python -m pytest`)

| Area | What is tested |
|---|---|
| Turn progression | each starting player; several cyclic orders and counterclockwise seating; wraparound; skipping passed players; pass lockout surviving later plays; reset at a new round; round leadership; out-of-turn actions; passing on an empty table; ending at the first empty hand |
| Ownership and reconstruction | attribution to the right player; reconstruction growing; revealed cards absent from current hands; no replays of played cards; your cards and other opponents' fixed cards protected; the slot rule; counts; invariants after every action; fully known versus explicitly incomplete original hands; elimination |
| Undo and replay | undoing plays, passes, a round-ending pass and the winning move; restoring a known 3♠; reset; replay; save and load; eight kinds of corrupted history rejected |
| Rules | all six combination kinds; ordinary comparison; every chopping relation and its switch; opening rules; observation-only plays; illegal versus unsupported |
| Probability integration | unchanged results without constraints; eligibility derived from the game; targets never changing eligibility or the game; ineligible opponents keeping their cards; individual and combined values; fixed cards in comparisons; consistent numerator and denominator; infeasible constraints rejected; 200 random constrained states equal to brute force; card-ownership marginals equal to brute force |
| Random complete games | 40 seeded games, every hard fact checked against the true deal after every event; save/load and replay give identical states; undoing every action returns to the deal; analysis coherent mid-game |
| Interfaces | the tracker CLI (scripted sessions, setup questions, the order of play shown clockwise and counterclockwise, the starter asked rather than assumed, named players checked against the turn order, save/load, observation-only, errors, game over), the original CLI, and the browser page's API and server (seating and direction, the starter asked rather than assumed, actions following the turn order, refused and observation-only actions, undo as a shorter record, corrupted records, moves that do not beat the table, odds equal to the engine's) |
| Stage 1A material | all the earlier tests, unchanged |

### 12.4 Mutation checks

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
14).

## 13. Benchmark results

These are actual runs on Python 3.12.10, Windows 11, on an AMD64 Family 25 CPU. Deals and games
come from fixed seeds. Timings vary between runs by more than the differences between versions,
so treat single-digit-millisecond differences as noise.

### 13.1 The exact DP (`benchmarks/benchmark_pair_probability.py`)

DP times are the median of 15 runs; brute force was run once, up to 300,000 allocations. Seeds for
the single and triple rows were picked so their probabilities lie strictly between 0 and 1.

| Stage | Unknown cards | Opponent sizes | Eligible | Proposed move (in hand) | Allocations | Reachable DP states (max per layer) | DP time | Brute-force time | Counts agree | P(can beat) |
|---|---|---|---|---|---|---|---|---|---|---|
| early (opening lead) | 39 | 13-13-13 | y y y | 5C 5H (weakest pair) | 8.448e+16 | 84 (45) | 5.99 ms | not run (too many allocations) | n/a | exactly 1 |
| early (opening lead) | 39 | 13-13-13 | y y y | 2C 2H (strongest pair) | 8.448e+16 | 873 (145) | 19.64 ms | not run (too many allocations) | n/a | exactly 0 |
| early | 35 | 12-11-12 | y y y | 9S 9D (strongest pair) | 1.128e+15 | 497 (114) | 8.22 ms | not run (too many allocations) | n/a | exactly 1 |
| mid | 24 | 9-7-8 | y n y | 10S 10C (weakest pair) | 8.414e+09 | 417 (60) | 3.59 ms | not run (too many allocations) | n/a | 75.2870% |
| mid | 18 | 7-6-5 | y y y | QC QH (strongest pair) | 1.470e+07 | 240 (36) | 1.76 ms | not run (too many allocations) | n/a | 87.1795% |
| late | 14 | 5-5-4 | y y y | 5C 5H (weakest pair) | 252,252 | 140 (24) | 2.46 ms | 6,086 ms | yes | exactly 1 |
| late | 12 | 5-4-3 | y y n | QD QH (weakest pair) | 27,720 | 128 (18) | 0.74 ms | 610 ms | yes | 43.2323% |
| late | 9 | 3-2-4 | y y y | 9S 9C (weakest pair) | 1,260 | 72 (11) | 0.57 ms | 36 ms | yes | exactly 0 |
| mid | 24 | 9-7-8 | y n y | 2C (strongest single) | 8.414e+09 | 345 (60) | 9.20 ms | not run (too many allocations) | n/a | 92.3913% |
| late | 9 | 3-2-4 | y n y | 2C (strongest single) | 1,260 | 94 (11) | 0.91 ms | 58 ms | yes | 77.7778% |
| early (opening lead) | 39 | 13-13-13 | y y y | QS QC QH (weakest triple) | 8.448e+16 | 910 (147) | 17.28 ms | not run (too many allocations) | n/a | 29.7297% |
| late | 14 | 5-5-4 | y y y | 5C 5D 5H (weakest triple) | 252,252 | 173 (24) | 1.46 ms | 10,385 ms | yes | 6.5934% |
| stress: nobody eligible | 39 | 13-13-13 | n n n | 5C 5H (weakest pair) | 8.448e+16 | 873 (145) | 12.38 ms | not run (too many allocations) | n/a | exactly 0 |

### 13.2 Old versus new DP

The same benchmark was run twice with the previous commit's engine (`39330e3`, before fixed
ownership and target masks) and twice with the new one, alternating:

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

### 13.3 Tracker and Stage 1C queries (`benchmarks/benchmark_tracker.py`)

These were measured on 20 seeded random games, 1,161 events in total (58 per game on average).
The probability rows use each game's mid-game position.

| Operation | Time |
|---|---|
| Record one event (validate, update, check invariants) | 75 us |
| Replay a full game (72 events) | 5.38 ms |
| Undo the last event of that game (replays the rest) | 4.70 ms |
| Save that game to JSON and load it back | 6.25 ms |
| Pair P(can beat), no fixed cards | median 3.32 ms, max 4.72 ms (13 positions) |
| Pair P(can beat), with 3S fixed to an opponent | median 3.52 ms, max 4.81 ms (3 positions) |
| Per-opponent report (3 targeted + 2 combined DP runs) | median 17.06 ms, max 25.01 ms (16 positions) |
| Card-ownership probabilities for all unseen cards | median 0.07 ms, max 0.11 ms (16 positions) |
| Full status: table, hands, odds and one analysis | median 16.16 ms, max 22.71 ms (16 positions) |

What this shows:

* **State tracking is cheap enough to replay on every undo.** That is why undo is implemented as
  a replay rather than an inverse update: exactness is free.
* **No caching was added.** The slowest interactive command (a full report) takes about 25 ms, so
  caching would add invalidation risk for no visible gain. A cache key would have to include the
  unknown cards, capacities, fixed owners, the move, both masks and the rules.
* **Fixed ownership costs nothing measurable.**
* **Brute force is far too slow beyond late positions.** It took 6 s for 252,252 allocations. At
  that rate the opening lead would take tens of thousands of years; that figure is an
  extrapolation, not a measurement.

## 14. Review of the specifications

Both specifications were checked before coding: every fixture (Stage 1A test cases 1–4, Stage
1C fixtures A–D) and the 8.45 × 10^16 count were verified independently. None of the points below
changes an agreed algorithm.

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

## 15. Design decisions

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
* **Exact arithmetic throughout:** integers and `Fraction`. Floats appear only for display.
* **Earlier API decisions remain.** Results are frozen dataclasses with `to_dict()`, and the
  specification's pairs-only functions remain as thin wrappers.

## 16. Known limitations

* **Combinations.** Probabilities cover ordinary singles, pairs and triples only. Straights, four
  of a kind, consecutive pairs and chopping counters are Stage 1D. A 2 showing P = 0 is not
  unbeatable, and the output says so.
* **Uniform allocation.** The model ignores what plays and passes reveal about hands, so the true
  conditional probabilities can differ. P(will beat) and P(win) are not computed, and nothing is
  recommended.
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

## 17. Roadmap

* **Stage 1D:** exact probabilities for straights, four of a kind and consecutive pairs (with a
  larger DP state for multi-rank combinations), plus configurable chopping counters.
* **Stage 2, strategic evaluation:**
  * clearing weak cards and preserving control cards and useful combinations;
  * minimising the moves needed to empty the hand, and stopping opponents finishing.

  Not started; the scoring function is undecided.
* **Stage 3, prediction:** behavioural models fitted to recorded histories, Bayesian updates from
  observed decisions, opponent-specific styles, information-set Monte Carlo tree search and
  self-play, all in our own simulator.
* **Other games:** Tấn and Phỏm, as separate packages under `games/` that reuse `core/`.

## 18. Project layout

```text
core/
  cards.py                 card IDs <-> text, rank/suit, grouping by rank (game-independent)
  validation.py            strict input checks shared by all layers
games/tien_len/
  rules.py                 TienLenRules; singles, pairs and triples: kinds, strength, beats
  combinations.py          all six combination kinds, ordinary comparison, ChoppingRules
  game_state.py            PlayerView: a validated one-off snapshot (used by main.py)
  tracker.py               Stage 1B/1C: GameSetup, events, GameState, GameTracker, reconstruction
probability/
  query.py                 CounterQuery: cards, counts, move, eligibility, target, fixed owners
  counter_probability.py   the exact DP and CounterResult
  pair_probability.py      the Stage 1A specification's pairs-only entry points
  tracker_analysis.py      eligibility from the game, per-opponent reports, card ownership
  brute_force.py           independent exhaustive references (counters and ownership)
  monte_carlo.py           secondary Monte Carlo estimator with Wilson intervals
ui/
  server.py                the local web server (python -m ui), 127.0.0.1 only
  game_api.py              the page's JSON API: replays the posted game record with the tracker
  static/                  the page itself: index.html, app.js, style.css
tests/                     467 pytest tests, including the random-game simulator
benchmarks/
  benchmark_pair_probability.py   DP timings and brute-force agreement
  benchmark_tracker.py            tracker and Stage 1C query timings
track.py                   the game-tracker command line (python track.py)
main.py                    one-off command-line questions
pyproject.toml             metadata and pytest configuration (no runtime dependencies)
```
