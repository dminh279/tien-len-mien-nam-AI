# Tiến Lên Miền Nam AI

An exact probability engine for **Tiến Lên Miền Nam**, the four-player Vietnamese shedding card game.
The internal project name is *Tiến Lên Miền Nam Cheater*. It is a computer-science portfolio
project in combinatorics, probability and algorithms. Every number it reports can be checked by
hand or by brute force.

**What it computes.** You give it your hand, every card played so far, each opponent's remaining
card count, and which opponents may still respond. It computes the exact probability that
**at least one opponent who may still respond holds a stronger single, pair or triple than the
one you propose to play**. Stage 1A covered pairs. Singles and triples use the same exact
algorithm.

```text
> python main.py --hand "AS AH 2S 3C 4D 5H 6S 7C 8D 9H 10S JC QD" --opponents 13 13 13 --move "AS AH"
...
Total possible allocations: 84,478,098,072,866,400
Safe allocations: 20,308,390,575,127,200
Counter-containing allocations: 64,169,707,497,739,200

Exact probability: 534/703
Percentage: 75.9602%
```

There is also a small browser interface (`python -m ui`). You pick your cards, record what
everyone plays, and see the odds for every single, pair and triple in your hand as you go
([section 4](#browser-interface)).

> This is a standalone analysis tool. It does not connect to, read from or play on any game
> platform. Future gameplay testing will use our own simulator or environments that explicitly
> permit assistance.

## Contents

1. [Long-term objective](#1-long-term-objective)
2. [Three different probabilities](#2-three-different-probabilities)
3. [Current scope](#3-current-scope)
4. [Quick start](#4-quick-start)
5. [Card representation and rules](#5-card-representation-and-rules)
6. [The model and its assumptions](#6-the-model-and-its-assumptions)
7. [Counting allocations](#7-counting-allocations)
8. [The dynamic programme](#8-the-dynamic-programme)
9. [Verification](#9-verification)
10. [Benchmark results](#10-benchmark-results)
11. [Review of the specification](#11-review-of-the-specification)
12. [Design decisions](#12-design-decisions)
13. [Known limitations](#13-known-limitations)
14. [Roadmap](#14-roadmap)
15. [Project layout](#15-project-layout)

## 1. Long-term objective

The long-term goal is to recommend strategically sound moves. The inputs are the player's own
hand, every card already played, how many cards each opponent holds, the history of moves and
passes, the probability distribution of the opponents' possible hands, and the consequences of
each candidate move.

The framework may later cover other Vietnamese card games, especially Tấn and Phỏm. The code
therefore keeps four concerns apart:

| Concern | Where it lives |
|---|---|
| Generic card representation | `core/` |
| Game-specific rules | `games/tien_len/` |
| Probability calculations | `probability/` |
| Strategic decision-making | not started (Stages 2 and 3) |

## 2. Three different probabilities

| Quantity | Meaning | Status |
|---|---|---|
| **P(can beat)** | At least one eligible opponent *holds* a legal combination that beats the proposed move | **Done for ordinary singles, pairs and triples** |
| P(will beat) | An opponent actually *chooses* to beat it | Future work: needs a model of opponent behaviour |
| P(win) | The main player eventually wins after making the move | Future work: needs simulation or search |

These are different quantities, and a low P(can beat) is not a recommendation:

* Playing 3♠ is almost always beatable, yet getting rid of it early is often necessary, unless
  you plan to finish on it.
* A pair containing 2♥ cannot be beaten by any ordinary pair. Spending it now may still throw
  away your best way to regain control later.

The engine never recommends a move. It reports one precisely defined probability.

## 3. Current scope

For a proposed single, pair or triple, the engine computes exactly:

```text
P(at least one eligible opponent possesses a stronger ordinary combination of the same kind)
```

Stage 1A, as specified, covered pairs. Singles and triples came next. They also lie within one
rank, so the same dynamic programme handles them unchanged; only the test "does this beat the
move?" differs.

**In scope:**

* Ordinary comparison of a single, pair or triple against one of the same kind, with a
  configurable suit order and same-rank pair rule.
* Opponents who may not respond (for example because they passed).
* Exact integer counts and an exact fraction.
* An independent brute-force reference and a Monte Carlo cross-check.
* A command-line interface, a browser interface and reproducible benchmarks.

**Not in scope yet:**

* Special chopping combinations: four of a kind (tứ quý), and three or four consecutive pairs
  (ba / bốn đôi thông), used against 2s.
* Multi-rank combinations: straights (sảnh) and consecutive pairs (đôi thông).
* Four of a kind as an ordinary combination.
* Any model of opponent behaviour, and any strategy (Stages 2 and 3).

## 4. Quick start

The project needs Python 3.10 or later. It was developed and tested on Python 3.12.10 under
Windows 11. There are no runtime dependencies; pytest is needed only to run the tests.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1                  # macOS/Linux: source .venv/bin/activate
python -m pip install pytest
python -m pytest                            # 283 tests, about 10 seconds
python benchmarks/benchmark_pair_probability.py
```

### Browser interface

```powershell
python -m ui
```

This starts a small local server and opens the page at `http://127.0.0.1:8765/`. Use `--port` to
pick another port and `--no-browser` to skip opening a window; press Ctrl+C to stop it. The server
listens only on your own computer and needs nothing beyond the standard library.

The page walks you through two steps:

1. **Pick your cards.** A new game starts at "Step 1 of 2". Click each card in your hand in the
   grid, then press **Start playing**. Joining a game that has already started? Open the section
   under the grid. Tick the box there, click every card that has already been played, and set
   each opponent's card count.
2. **Play.**
   * **On your turn**, click cards in **Your hand**. For a single, pair or triple, the page shows
     the exact chance that an opponent who may still respond holds a stronger one of the same
     kind. **Every move in your hand** lists the same figure for all your options. Press
     **Play these cards** to record your move.
   * **On an opponent's turn**, press **Played…** under their name, click the cards they played
     in the grid, then press **Done**. Their card count drops automatically. If they pass, press
     **Passed**. Press **New round** when a new round starts.

The status line under the grid checks that your hand, the played cards and the opponents' counts
add up to 52. **Edit setup** goes back to step 1 to fix a mistake, and **Undo** reverses the last
change. The game is saved in the browser, so reloading the page keeps it.

Straights, four of a kind and consecutive pairs are not analysed yet. Selecting one says so, and
**Play these cards** still records it. The page never calculates probabilities itself: it sends
the position to the local server, which calls the same tested engine. A full 13-card hand has
around 20 candidate moves. Analysing all of them took about 0.2 s at the opening lead and 31 ms
mid-game in one measurement.

### Command line

```powershell
# A full game state. The unknown cards are derived as deck - hand - played.
python main.py --hand "4S 4H 9H 2S" --played "<every card played so far>" --opponents 5 4 3 --move "4S 4H" --eligible y n y

# Unknown cards given directly, which is handy for worked examples:
python main.py --unknown "3S 3H KS KH AS AH" --opponents 3 3 0 --move "4S 4H"

# A single or a triple works the same way:
python main.py --unknown "7H 9C KS 3C 4D 5H 6S 3D 4S" --opponents 3 4 2 --move "7D" --eligible y n y

# Add a Monte Carlo cross-check (secondary):
python main.py --hand "AS AH 2S 3C 4D 5H 6S 7C 8D 9H 10S JC QD" --opponents 13 13 13 --move "AS AH" --monte-carlo 100000 --seed 2026

# Be prompted for each input:
python main.py
```

`--pair` is still accepted as another name for `--move`. Cards are written as the rank followed
by the suit: `3S 4H 10D KC 2H`, with suits `S C D H` for ♠ ♣ ♦ ♥. The parser also accepts `T` for
ten, lower case, and the suit symbols themselves. Here is the actual output for the second
command:

```text
Proposed move: 4S 4H (pair)

Opponent 1: 3 cards, may respond
Opponent 2: 3 cards, may respond
Opponent 3: 0 cards, finished
Unknown cards (6): 3S 3H KS KH AS AH

Event: At least one eligible opponent possesses
a stronger ordinary pair.

Total possible allocations: 20
Safe allocations: 8
Counter-containing allocations: 12

Exact probability: 3/5
Percentage: 60.0000%

Assumption: Uniform distribution of unknown cards.

Note: This measures whether an opponent can beat
the pair, not whether they will choose to do so.

Special chopping combinations are not included.
```

The third command prints `Proposed move: 7D (single)` and `Exact probability: 20/21`.

### Python API

```python
from core.cards import parse_cards
from probability.counter_probability import calculate_counter_probability

result = calculate_counter_probability(
    my_hand=parse_cards("AS AH 2S 3C 4D 5H 6S 7C 8D 9H 10S JC QD"),
    played_cards=[],
    opponent_card_counts=(13, 13, 13),
    proposed_move=parse_cards("AS AH"),     # a single, pair or triple from my_hand
    eligible_opponents=(True, True, True),
)
result.move_kind     # "pair"
result.probability   # Fraction(534, 703), exact
result.percentage    # 75.96..., a float for display only
result.to_dict()     # event, allocation counts, probability, percentage, assumptions, limitations
```

`calculate_counter_probability_from_unknown(unknown_cards, opponent_card_counts, proposed_move,
eligible_opponents=None, rules=DEFAULT_RULES)` is the lower-level entry point. It takes the
unknown cards directly, which makes mathematical tests simpler.

The specification's pairs-only functions also remain, in `probability/pair_probability.py`:
`calculate_pair_counter_probability` and `calculate_pair_counter_probability_from_unknown`. They
check that the move is a pair and then call the same engine.

## 5. Card representation and rules

The 52 cards are the integers 0 to 51:

```text
rank_index = card_id // 4     ranks 3 4 5 6 7 8 9 10 J Q K A 2   ->  0 .. 12
suit_index = card_id % 4      suits ♠ ♣ ♦ ♥                       ->  0 .. 3
```

So `3S = 0`, `3C = 1`, `4S = 4`, `10D = 30` and `2H = 51`. With the default suit order, a larger
ID is a stronger single card. Combinations are never compared by raw IDs, though. All comparison
rules live in `games/tien_len/rules.py`, and the options that differ between Tiến Lên
implementations are gathered in one frozen dataclass:

```python
TienLenRules(
    suit_order=(SPADES, CLUBS, DIAMONDS, HEARTS),   # weakest to strongest
    same_rank_pairs_compare_by_suit=True,           # 7C 7H beats 7S 7D
)
```

**Ordinary combination rules.** One, two or three cards of the same rank form a single, a pair
or a triple. In ordinary play, a combination can only be beaten by a stronger one of the same
kind:

* A higher rank wins, whatever the suits.
* Within one rank, the stronger highest suit wins: 7♥ beats 7♦, and 7♣7♥ beats 7♠7♦.
* The pair holding the strongest suit of a rank can never be beaten by a same-rank pair. With the
  default order, that is the pair holding the ♥.
* Two triples of the same rank cannot exist at once, since a rank has only four cards.

The `same_rank_pairs_compare_by_suit` option affects pairs only. Singles of one rank are always
compared by suit.

## 6. The model and its assumptions

```text
D  the complete deck                  U = D - H - P      the unknown cards
H  the main player's hand             (n1, n2, n3)       the opponents' remaining card counts
P  every card played so far           invariant:         |U| = n1 + n2 + n3
```

The proposed move is part of `H`, so none of its cards can appear in an opponent's hypothetical
hand. `eligible_opponents`, for example `(True, False, True)`, says who may respond in the
current round. **An opponent who has passed still receives their full share of the unknown
cards.** Their hands are dealt as usual; they are simply left out of the event being measured.

**Uniform allocation assumption.** Every allocation of `U` that gives opponent *i* exactly `n_i`
cards is treated as equally likely. This would be the exact posterior distribution if the
opponents' past decisions were independent of the cards they still hold. Real players' choices
do depend on their hands: an opponent who passes is somewhat less likely to hold a stronger
combination, but it is not proof. The true conditional distribution therefore differs. A pass is
never treated as proof of anything. Modelling that evidence is future work.

**Input validation.** The engine rejects invalid card IDs, including `True`. In Python
`True == 1`, so it would otherwise silently become 3♣. It also rejects:

* duplicate cards, and cards that are both in the hand and played;
* a proposed move that is not a single, pair or triple, or that is not in the hand;
* negative hand sizes, or sizes above 13;
* the wrong number of opponents;
* counts that do not add up to 52;
* a game in which every opponent has 0 cards, because that game is over.

## 7. Counting allocations

### 7.1 Total allocations

Opponents are distinguishable, every card is distinct, and the order within a hand does not
matter. To build an allocation, choose opponent A's `n1` cards from the `N` unknown cards, then
B's `n2` cards from the rest; C gets what remains:

```text
N_total = C(N, n1) * C(N - n1, n2) = N! / (n1! * n2! * n3!)
```

At the opening lead `N = 39` and the hands are 13-13-13, which gives
`84,478,098,072,866,400 ≈ 8.45 × 10^16` allocations.

### 7.2 Complementary counting

"At least one eligible opponent holds a stronger combination" is a union of overlapping events.
Several opponents may hold one, and one opponent may hold several, so counting the event
directly invites double counting. Its complement is simple: *every* eligible opponent holds
*no* stronger combination. So we count that instead:

```text
N_safe       = number of allocations in which no eligible opponent holds a stronger
               ordinary combination of the proposed kind
P(can beat)  = 1 - N_safe / N_total = (N_total - N_safe) / N_total
```

All counts are exact Python integers. The probability is returned as an exact `Fraction`, and is
converted to a float only for display.

Test case 4 shows why the probabilities must not be added. With 12 unknown cards dealt 5-4-3,
K♠K♥ and A♠A♥ are the only possible counters to a pair of fours. Each one alone gives `19/66`,
but together they give `27/55`, not `38/66`, because
`P(K or A) = 19/66 + 19/66 - P(K and A) = 38/66 - 14/165 = 27/55`.

### 7.3 A closed form for singles

Singles have a shortcut, which the tests use as an independent check. Let:

* `S` be the number of unseen cards that beat the single;
* `E` be the number of cards the eligible opponents hold between them.

Under the uniform model, the eligible opponents' cards, taken together, are a uniformly random
`E`-card subset of the `N` unseen cards. The single is safe exactly when that subset contains
none of the `S` stronger cards:

```text
P(can beat a single) = 1 - C(N - S, E) / C(N, E)
```

With everyone eligible, `E = N`, so the answer is exactly 0 (no stronger card is unseen) or
exactly 1. P(can beat) only becomes informative for a single once someone has passed, which is
another reminder that it measures possibility, not intent. The engine still uses the DP for
singles, so one algorithm serves every kind.

## 8. The dynamic programme

### 8.1 State

The unknown cards are grouped by rank and processed in the order 3, 4, ..., K, A, 2. One rank
holds at most four unknown cards.

```text
dp[r][(a, b, c)] = the number of ways to deal the unknown cards of the first r ranks so that
                   A receives a of them, B receives b and C receives c, and no eligible
                   opponent receives a beating combination among those ranks.
```

`r` measures progress through the calculation, not turns of the actual game. The DP starts from
`dp[0] = {(0, 0, 0): 1}`, since there is exactly one way to deal no cards. It ends with
`N_safe = dp[13][(n1, n2, n3)]`. Each layer is stored sparsely, as a dictionary holding only its
non-zero entries.

### 8.2 Transition

Suppose rank `r` has `k` unknown cards. `safe_rank_transitions` enumerates all `3^k ≤ 81` ways to
give each card to an opponent. It discards any assignment that gives an eligible opponent a
combination beating the proposed move. It then groups the survivors by the counts `(x, y, z)`
handed to A, B and C. Then `advance_layer` applies:

```text
dp[r+1][(a+x, b+y, c+z)] += dp[r][(a, b, c)] * ways[(x, y, z)]     if a+x <= n1, b+y <= n2, c+z <= n3
```

The `+=` matters, because several earlier states can reach the same new state. `ways` already
counts individual assignments, so it is never multiplied by a multinomial coefficient again.

Here is the specification's example as a test. With `dp[3][(2, 3, 1)] = 10`, the next rank holds
6♠ 6♣ 6♥, and the proposed pair is a pair of fours. Only the split `(1, 1, 1)` is safe, in
`3! = 6` ways, so the step contributes `dp[4][(3, 4, 2)] += 60`. See
`test_transition_example_from_the_specification`.

### 8.3 Why partial allocations with equal counts can be merged

A full allocation is the combination of 13 per-rank assignments `f_0, ..., f_12`. Three facts
make the merge valid:

1. **Safety factorises by rank.** A single, a pair and a triple each lie within one rank. So an
   opponent holds a beating combination exactly when, for some rank, the cards of that rank they
   received contain one. An allocation is therefore safe exactly when every `f_r` is safe on its
   own.
2. Whether `f_r` is safe depends only on `f_r` itself.
3. The ranks interact only through the hand-size constraint
   `count(f_0) + ... + count(f_12) = (n1, n2, n3)`.

Hence, with `T_r(v)` the number of safe assignments of rank `r` with counts `v`:

```text
N_safe = sum over v_0 + ... + v_12 = (n1, n2, n3) of  T_0(v_0) * T_1(v_1) * ... * T_12(v_12)
```

The DP evaluates this sum incrementally. By induction on `r`, `dp[r][s]` is the same sum taken
over the first `r` ranks with total `s`. Put intuitively: two partial deals with the same counts
have exactly the same set of safe completions. The later ranks only care how much room each hand
has left, not which earlier cards filled it. So the two deals can be merged by adding their
counts. This is the state-sufficiency (optimal substructure) property that dynamic programming
needs.

The same structure can be written as polynomials. If `S_r(x, y, z)` sums `x^#A y^#B z^#C` over
the safe assignments of rank `r`, then `N_safe` is the coefficient of `x^n1 y^n2 z^n3` in
`S_0 · S_1 ··· S_12`. With no eligible opponent every `S_r` is `(x + y + z)^k_r`, so the product
is `(x + y + z)^N`, and the coefficient is the multinomial `N_total`. A test checks that the DP
reproduces it.

**Where this breaks.** Straights and consecutive pairs span several ranks, so fact 1 fails for
them. Extending the DP to those combinations will need extra state, such as per-opponent
information about neighbouring ranks.

### 8.4 Suit-dependent legality

It can matter which unknown suits exist, and which of them each opponent receives.

* **Pairs.** Against 4♠4♦, the unknown 4♣4♥ is a counter if one opponent holds both, because its
  highest card is ♥, above ♦. Against 4♣4♥, the unknown 4♠4♦ can never win.
* **Singles go further.** Against 7♦, an opponent who receives 7♥ can beat it, and one who
  receives 7♠ cannot. So two assignments that hand out the same *numbers* of 7s can differ in
  safety. Suppose 7♠ and 7♥ are unseen and opponent B cannot respond. Then the split `(1, 1, 0)`
  is safe only when the 7♥ goes to B: 1 safe assignment, not the multinomial 2.

Enumerating each assignment card by card, and testing it with the literal rules, handles every
such case exactly, with no special-case reasoning. See also
[section 11](#11-review-of-the-specification).

### 8.5 Worked example: test case 2

The unknown cards are 3♠ 3♥ K♠ K♥ A♠ A♥, the hands are 3-3-0, and the proposed pair is 4♠4♥.
The table below was printed by the real code.

| After rank | Unknown cards of that rank | Safe transitions `(x,y,z): ways` | Non-zero DP entries |
|---|---|---|---|
| start | | | `dp[0] = {(0,0,0): 1}` |
| 3 | 3♠ 3♥ | `(2,0,0): 1, (1,1,0): 2, (0,2,0): 1` | `dp[1] = {(2,0,0): 1, (1,1,0): 2, (0,2,0): 1}` |
| 4 to Q | none | `(0,0,0): 1` (identity) | `dp[2..10]` unchanged |
| K | K♠ K♥ | `(1,1,0): 2` | `dp[11] = {(3,1,0): 2, (2,2,0): 4, (1,3,0): 2}` |
| A | A♠ A♥ | `(1,1,0): 2` | `dp[12] = {(3,3,0): 8}` |
| 2 | none | `(0,0,0): 1` | `dp[13] = {(3,3,0): 8}` |

The 3s cannot beat 4s, so every way to deal them is safe; C has no room, so they go only to A
and B. Both kings in one hand would be a counter, so the kings must be split. At the aces,
`(3,1,0) + (1,1,0)` would give A four cards, so that state is dropped. The result is
`N_safe = 8` out of `C(6,3) = 20`, so `P = 12/20 = 3/5`.

### 8.6 Complexity

Let `m = 3` be the number of opponents and `k ≤ 4` the number of unknown cards in a rank.

* **Per rank:** `m^k ≤ 81` assignments. For each eligible opponent, each assignment tests at most
  six subsets of the move's size (`C(4,1) = 4`, `C(4,2) = 6` or `C(4,3) = 4`).
* **States:** in layer `r`, `a + b + c` equals the number of cards processed so far, so `c` is
  determined by `a` and `b`. A layer therefore holds at most `(n1 + 1)(n2 + 1) ≤ 196` states,
  and all 14 layers together hold at most `2,744`. That is tighter than the specification's
  `14^4 = 38,416`. The largest state space measured is 910 states, with at most 147 in one layer.
* **Transitions per state:** at most `C(k + 2, 2) ≤ 15` count vectors.
* **Total work:** at most about `13 × 196 × 15 ≈ 38,000` multiply-adds of exact integers below
  10^17. Memory is negligible: two layers would suffice, and the implementation keeps all 14 so
  they can be inspected.
* **With m opponents in general:** at most `∏_{i<m}(n_i + 1)` states per layer, `m^k` assignments
  and `C(k + m − 1, m − 1)` transitions per rank. The probability engine accepts any number of
  opponents; the four-player constraints are enforced in `games/tien_len/game_state.py`.
* **Brute force:** enumerates all `N!/(n1! n2! n3!)` allocations, up to `8.45 × 10^16`.

## 9. Verification

Mathematical correctness was the top priority, so the DP is checked in five independent ways.

### 9.1 Brute-force reference (`probability/brute_force.py`)

The brute force enumerates every complete allocation with `itertools.combinations`. For each
eligible opponent it tries every subset of their whole hand with as many cards as the proposed
move. It does not group cards by rank or use the DP transitions, and it counts the total by
enumeration rather than by formula. The DP and the brute force must produce **identical integer
counts**, not merely close probabilities.

### 9.2 Hand-derived values

| Case | Expected | Checked against |
|---|---|---|
| 1. K♠K♥A♠A♥, hands 2-2-0, proposed 4♠4♥ | 6 total, 4 safe, 2 unsafe, `1/3` | DP and brute force |
| 2. 3♠3♥K♠K♥A♠A♥, hands 3-3-0 | 20 total, 8 safe, 12 unsafe, `3/5` | DP and brute force |
| 3. Only K♠K♥ can counter, 12 cards, hands 5-4-3 | `[C(5,2)+C(4,2)+C(3,2)] / C(12,2) = 19/66` | DP, brute force, and full game-state API |
| 4. K♠K♥ and A♠A♥ can counter, hands 5-4-3 | `27/55`, also checked by inclusion–exclusion | DP, brute force, and full game-state API |
| Opening lead, 2♠2♦ proposed, only 2♣2♥ can counter | `3·C(13,2)/C(39,2) = 6/19` | DP |
| Opening lead, A♠A♥ proposed with 2♠ in hand | `1 − (26/38)(13/37) = 534/703` | DP and Monte Carlo |
| Four unknown kings, one of three opponents ineligible | 72 of 560 safe, `61/70` | DP and brute force |
| Passed opponent B (case 3 cards) | `13/66`; B's cards still count in the denominator | DP and brute force |
| Single 7♦; 7♥ 9♣ K♠ among 9 unseen, hands 3-4-2, B passed | `1 − C(6,5)/C(9,5) = 20/21` | DP, brute force and Monte Carlo |
| Singles on 50 random states with up to 39 unseen cards | `1 − C(N−S, E)/C(N, E)` | DP |
| Triple 5-5-5; only K♠K♣K♦ can counter, hands 5-4-3 | `Σ n(n−1)(n−2) / (12·11·10) = 3/44` | DP, brute force, and full game-state API |
| Triple 5-5-5; all four kings unseen, hands 4-3-3 | `13/70`: some hand holds three or four of the kings | DP, brute force and Monte Carlo |

The fixture for case 3 is `K♠ K♥ 3♠ 3♣ 5♠ 6♠ 7♠ 8♠ 9♠ 10♠ J♠ Q♠`. 3♠3♣ is a weaker pair, and
every other rank has only one unknown card, so K♠K♥ is the only possible counter.

### 9.3 The test suite (283 tests, `python -m pytest`)

The tests cover these areas:

* **Cards and rules:** encoding, parsing round-trips, and rules for singles, pairs and triples,
  including every same-rank pair suit combination.
* **Spec cases:** test cases 1–4, and the transition example from section 9.4 of the
  specification.
* **Edge cases:**
  * no possible counter (P = 0) and an unavoidable counter (P = 1);
  * four unknown cards of a stronger rank among three eligible opponents (P = 1);
  * opponents with fewer than two cards, passed opponents, and all opponents ineligible;
  * ranks with no unknown cards, and no unknown cards at all.
* **Configurable rules:** same-rank pair comparison switched off, and custom suit orders.
* **Large counts:** exact integers at the opening lead, and the DP rebuilding the multinomial
  coefficient by itself when nobody can respond.
* **Randomised, reproducible seeds:**
  * 650 small game states compared with brute force: 300 pairs with three opponents, 50 pairs
    with one to four opponents, 150 singles and 150 triples;
  * singles on large states against the closed form;
  * relabelling the opponents leaves the counts unchanged;
  * the probability is monotone in eligibility and obeys the union bound;
  * a stronger proposed pair is never easier to beat.
* **Per-rank structure:** for pairs and triples every transition weight is 0 or the full
  multinomial; for singles a test shows it need not be.
* **Invariants** asserted on every result: `0 ≤ safe ≤ total` and `0 ≤ P ≤ 1`.
* **Input validation**, and the command-line interface, including interactive mode.
* **The browser interface:** its analysis function, compared directly with the engine, and its
  web server, started on a free port and queried over HTTP.

### 9.4 Mutation check

To confirm that the tests can actually detect bugs, each of these deliberate faults was planted in
a throwaway copy of the code and the full suite was run against it:

| Planted bug | Tests failing |
|---|---|
| DP overwrites instead of adding (`=` for `+=`) when merging states | 55 |
| DP ignores eligibility | 35 |
| DP counts allocation-count vectors instead of individual assignments | 56 |
| Same-rank pairs never beat each other | 10 |
| Wrong multinomial total | 56 |
| Hand-size pruning removed from the merge step | 2 |

Only two tests notice the last one, and that is expected. A state that exceeds a hand size can
never reach `(n1, n2, n3)`, because counts only grow. Pruning therefore changes the speed and the
state counts, not the answer. (These counts come from the run before singles and triples were
added.)

The check was repeated for the singles and triples code. The suite failed for each of these
three faults:

* singles of one rank never beat each other;
* every legality test looks at two-card subsets, whatever the move's size;
* the DP ignores eligibility for one-card subsets.

A fourth change made triples of the same rank follow the pairs-only option. It changed nothing
observable: two triples of one rank would share a card, so they can never meet. It is an
equivalent mutant, not a gap in the tests.

### 9.5 Monte Carlo cross-check (`probability/monte_carlo.py`)

The Monte Carlo estimator is a secondary check for states far too large for brute force. It
shuffles the unknown cards uniformly and deals them by hand size. It then asks whether all cards
of any beating subset (a stronger single, pair or triple) landed with the same eligible
opponent. That is a third formulation of the event. Each result reports the seed, the standard
error and a Wilson score interval. The exact DP value lies inside a z = 4 Wilson interval in
every test, including the opening lead. One actual run of the A♠A♥ example with 100,000 deals
(seed 2026) estimated `76.057%` with a standard error of 0.135 percentage points. The exact
value, `534/703 = 75.960%`, lies inside the 95% interval.

## 10. Benchmark results

These are the actual results of `python benchmarks/benchmark_pair_probability.py` on Python
3.12.10, Windows 11, on an AMD64 Family 25 CPU. Deals come from fixed seeds, so every run
analyses the same states. The proposed move is the weakest or strongest move of the stated kind
in the dealt hand. The seeds for the single and triple rows were picked so that the probability
is strictly between 0 and 1, because many deals give exactly 0 or 1 for those kinds. DP times are
the median of 15 runs; brute force was run once, and only up to 300,000 allocations. Timings vary
noticeably between runs: the second row took 16.6 ms in an earlier run and 28.7 ms in this one.

| Stage | Unknown cards | Opponent sizes | Eligible | Proposed move (in hand) | Allocations | Reachable DP states (max per layer) | DP time | Brute-force time | Counts agree | P(can beat) |
|---|---|---|---|---|---|---|---|---|---|---|
| early (opening lead) | 39 | 13-13-13 | y y y | 5C 5H (weakest pair) | 8.448e+16 | 84 (45) | 10.18 ms | not run (too many allocations) | n/a | exactly 1 |
| early (opening lead) | 39 | 13-13-13 | y y y | 2C 2H (strongest pair) | 8.448e+16 | 873 (145) | 28.67 ms | not run (too many allocations) | n/a | exactly 0 |
| early | 35 | 12-11-12 | y y y | 9S 9D (strongest pair) | 1.128e+15 | 497 (114) | 9.12 ms | not run (too many allocations) | n/a | exactly 1 |
| mid | 24 | 9-7-8 | y n y | 10S 10C (weakest pair) | 8.414e+09 | 417 (60) | 3.74 ms | not run (too many allocations) | n/a | 75.2870% |
| mid | 18 | 7-6-5 | y y y | QC QH (strongest pair) | 1.470e+07 | 240 (36) | 1.98 ms | not run (too many allocations) | n/a | 87.1795% |
| late | 14 | 5-5-4 | y y y | 5C 5H (weakest pair) | 252,252 | 140 (24) | 1.88 ms | 7,169 ms | yes | exactly 1 |
| late | 12 | 5-4-3 | y y n | QD QH (weakest pair) | 27,720 | 128 (18) | 0.78 ms | 724 ms | yes | 43.2323% |
| late | 9 | 3-2-4 | y y y | 9S 9C (weakest pair) | 1,260 | 72 (11) | 0.61 ms | 26 ms | yes | exactly 0 |
| mid | 24 | 9-7-8 | y n y | 2C (strongest single) | 8.414e+09 | 345 (60) | 6.11 ms | not run (too many allocations) | n/a | 92.3913% |
| late | 9 | 3-2-4 | y n y | 2C (strongest single) | 1,260 | 94 (11) | 0.57 ms | 41 ms | yes | 77.7778% |
| early (opening lead) | 39 | 13-13-13 | y y y | QS QC QH (weakest triple) | 8.448e+16 | 910 (147) | 19.63 ms | not run (too many allocations) | n/a | 29.7297% |
| late | 14 | 5-5-4 | y y y | 5C 5D 5H (weakest triple) | 252,252 | 173 (24) | 2.72 ms | 12,062 ms | yes | 6.5934% |
| stress: nobody eligible | 39 | 13-13-13 | n n n | 5C 5H (weakest pair) | 8.448e+16 | 873 (145) | 14.81 ms | not run (too many allocations) | n/a | exactly 0 |

What the measurements show:

* **The DP is fast.** It needs under 30 ms for every state here, including the opening lead with
  8.45 × 10^16 allocations. No optimisation beyond the hand-size pruning was added, because none
  is needed.
* **Singles and triples cost about the same as pairs.** The DP is identical; only the per-rank
  legality test changes. The late-game 2♣ single's 77.78% matches the closed form of section
  7.3: exactly one unseen card beats it, and the eligible opponents hold 7 of the 9 unseen cards,
  so P = 7/9.
* **Brute force agreed exactly wherever it ran.** But it already needed 7 s for 252,252 pair
  allocations in this run, about 35,000 per second (about 50,000 in an earlier run). At that rate
  the opening lead's 8.45 × 10^16 allocations would take tens of thousands of years. That figure
  is an extrapolation, not a measurement.
* **The worst-case DP time splits roughly in half.** The 2C 2H row and the stress row have
  identical state spaces, because no allocation is ever unsafe in either. With all three
  opponents eligible, though, each per-rank assignment must be checked for a beating
  combination. So roughly half of the worst-case time is legality checking and half is DP
  merging.
* **P(can beat) is often exactly 1 at the opening lead.** If any rank stronger than your pair
  has all four cards unknown, then by the pigeonhole principle some opponent must hold two of
  them. That rank then has no safe assignment, every later DP layer is empty (only 84 states),
  and `P = 1` exactly. This is the clearest illustration that **P(can beat) is not P(will
  beat)**: early in the game somebody almost always *can* beat a low pair, and whether they
  *will* depends on strategy.

## 11. Review of the specification

The specification's mathematics is sound, and its numbers all check out: test cases 1–4, the
transition example, and the 8.45 × 10^16 allocation count were verified independently before
any project code was written. The points below are refinements and clarifications. None changes
the agreed algorithm.

1. **Tighter state bound.** `14^4 = 38,416` is a valid upper bound, but `c` is determined by
   `r`, `a` and `b`. So at most `14 × 14 × 14 = 2,744` DP states can be non-zero, and at most 196
   in one layer. Measured: at most 910 and 147.
2. **Per-assignment enumeration turned out to matter.**
   * **For pairs it is not strictly needed.** At the proposed pair's rank at most two cards are
     unknown, because you hold the other two. Any opponent who receives two cards of that rank
     therefore receives exactly those two. At other ranks, any two cards either always beat the
     proposed pair (a higher rank) or never do (a lower rank). So a rank's assignments with the
     same counts are all safe or all unsafe, and each transition weight is either 0 or the
     multinomial `k!/(x! y! z!)`. The same holds for triples, and property tests check both.
   * **Singles break the shortcut.** Against 7♦, an opponent holding 7♥ can beat it and one
     holding 7♠ cannot, so assignments with the same counts can differ in safety (section 8.4).
   * The implementation enumerates assignments, as the specification asked in its section 9.5.
     So supporting singles needed no change to the algorithm. The same choice keeps it correct
     for rule variants such as colour-matching requirements.
3. **The pigeonhole test is always exactly 1.** "Four unknown cards of a stronger rank among three
   eligible opponents" gives P = 1 with certainty, and the same effect makes P(can beat) = 1
   common at the opening lead.
4. **Merging relies on single-rank combinations.** The DP's merge step is valid because singles,
   pairs and triples each lie within one rank. Straights, consecutive pairs and their chops span
   ranks and will need a richer state.
5. **The uniform model is an assumption about behaviour.** It equals the true posterior only if
   past actions carry no information about the cards still held. This is now stated explicitly in
   every result.
6. **Python's `bool` is an `int`.** `True` would silently pass as card ID 1 (3♣), so booleans are
   rejected explicitly. Eligibility flags must be real `bool`s for the same reason: `"no"` is
   truthy.
7. **A game in which every opponent has 0 cards is over,** so the game-state layer rejects it.
   The lower-level function still accepts it and returns P = 0.
8. **Eligibility should be tracked per event.** Some house rules let a player chop out of turn
   (for example with four consecutive pairs) even after passing. When chopping is added,
   eligibility for chops may differ from eligibility for ordinary combinations.

## 12. Design decisions

* **The DP layers are sparse dictionaries keyed by count tuples.** This keeps the code close to
  the maths (`dp[r][(a, b, c)]`), stores only reachable states, and works for any number of
  opponents without changing the code.
* **One engine serves three kinds.** `probability/counter_probability.py` holds the DP for
  singles, pairs and triples. The only kind-specific piece is the rules function
  `hand_contains_beating_move`. The specification's pairs-only functions in
  `probability/pair_probability.py` are thin wrappers that check the move is a pair.
* **The probability engine is generic; the game rules are not.** `probability/` works for any
  number of opponents and any rules object. `games/tien_len/game_state.py` enforces the
  four-player, 13-card constraints.
* **Assignments are enumerated, never multiplied by multinomials,** so suit-dependent legality is
  handled by construction (see section 11, point 2).
* **Arithmetic is exact.** Counts are Python integers and the probability is a `Fraction`; a
  float appears only for display.
* **There is one validated query type.** `CounterQuery` validates and normalises its inputs once.
  The DP, the brute force and the Monte Carlo estimator all use it, so they provably answer the
  same question.
* **The verifiers are independent of the DP.** The brute force uses the literal definition, and
  the Monte Carlo estimator uses a third formulation. Only the comparison function `beats` is
  shared; it has its own exhaustive tests.
* **The browser interface is a guided two-step flow,** with explicit **Played…** and **Passed**
  buttons. An earlier version used one grid with a click-mode switch, which proved hard to
  follow. The banner stays one line, so the grid never jumps while you click.
* **Some API choices deviate from the specification:**
  * The functions return a frozen `CounterResult` instead of a dictionary. `.to_dict()` gives
    the dictionary form with the specified keys. `probability` is a `Fraction`, and `percentage`
    is a float.
  * The result also carries `move_kind`, `unknown_cards`, `dp_layer_sizes` and `rules`, for
    reproducibility and benchmarking.
  * `eligible_opponents` is required in the game-state API, so that the caller has to think
    about passes. It is optional in the lower-level API, where `None` means all opponents.
* **The CLI prints plain ASCII,** so it works in any Windows console.

## 13. Known limitations

* Only ordinary counters of the same kind are counted: a higher single, pair or triple. Special
  chopping combinations are not included. A 2 showing P = 0 is **not** unbeatable, and the output
  says so explicitly.
* Straights, consecutive pairs and four of a kind are not implemented.
* The uniform allocation model ignores what opponents' plays and passes reveal.
* The engine computes P(can beat) only: not P(will beat), not P(win), and not a recommendation.
* The game layer assumes one standard 52-card deck and four players dealt 13 cards each.
* Brute force is practical only up to roughly 300,000 allocations, about 14 unknown cards.
* The engine has been tested on CPython 3.12.10 only. `pyproject.toml` declares Python ≥ 3.10,
  but 3.10 and 3.11 have not been tested.

## 14. Roadmap

* **Stage 1, continued:** straights, four of a kind, three and four consecutive pairs, and
  configurable chopping rules. Multi-rank combinations need an extended DP state (see section
  8.3).
* **Stage 2, strategic evaluation:** clearing weak cards, preserving control cards and useful
  combinations, minimising the number of moves needed to empty the hand, and stopping opponents
  from finishing. Not started; the scoring function is not yet decided.
* **Stage 3, predictive decision-making:** Monte Carlo rollouts, Bayesian updating from
  opponents' behaviour, information-set search and self-play, all in our own simulator.
* Tấn and Phỏm, as separate packages under `games/` that reuse `core/`.

## 15. Project layout

```text
core/
  cards.py                 card IDs <-> text, rank/suit, grouping by rank (game-independent)
  validation.py            strict input checks shared by all layers
games/tien_len/
  rules.py                 TienLenRules, same_rank_kind, move_strength, beats, hand_contains_beating_move
  game_state.py            four-player view: validation and unknown = deck - hand - played
probability/
  query.py                 CounterQuery: the validated question
  counter_probability.py   exact DP, CounterResult and the public API (singles, pairs, triples)
  pair_probability.py      the specification's pairs-only entry points
  brute_force.py           independent exhaustive reference
  monte_carlo.py           secondary Monte Carlo estimator with Wilson intervals
ui/
  analysis.py              position from the page -> JSON-ready probabilities (no HTTP code)
  server.py                standard-library web server on 127.0.0.1 (python -m ui)
  static/                  index.html, app.js, style.css: the page itself
tests/                     283 pytest tests
benchmarks/
  benchmark_pair_probability.py   reproducible timing and agreement benchmark
main.py                    command-line interface
pyproject.toml             metadata and pytest configuration (no runtime dependencies)
```
