"""Exact probability that an eligible opponent CAN counter a proposed move (Stages 1A and 1D).

A *counter* is any combination an opponent could legally play on the proposed
move: a stronger combination of the same kind and size ("ordinary"), or, when
chopping rules are given, a special chopping combination (four of a kind, three
or four consecutive pairs) for the targets those rules allow.

Under the uniform allocation model, every way of dealing the unknown cards that is
consistent with the hard facts is equally likely, so

    P(can counter) = 1 - safe_allocations / total_allocations

where ``safe_allocations`` counts the deals in which no counted opponent holds any
counter. Counting the complement handles every overlap automatically: a deal in
which several opponents, or several kinds of counter, are present is excluded once.
Individual categories (ordinary, four of a kind, ...) overlap, so their
probabilities must never be added; :func:`calculate_counter_breakdown_from_unknown`
computes each one with its own DP run, and the union with another.

The dynamic programme deals the cards rank by rank (3, 4, ..., A, 2):

* **Fast path, same-rank counters only** (singles, pairs, triples, four of a kind
  and the chops by four of a kind). Whether a deal is safe can be checked one rank
  at a time, so the state is just how many cards each opponent has received:

      dp[r][counts] = number of safe ways to deal the first r ranks giving these counts.

* **Streak DP, sequence counters** (straights, consecutive pairs and the chops by
  consecutive pairs). Counts are no longer enough: after ranks 5 and 6 an opponent
  holding 5S 6S and one holding 5S 5H both have two cards, but only the first
  completes a straight with a 7. So each tracked opponent also carries a *streak*:
  the number of consecutive ranks, ending at the rank just dealt, at which they
  hold at least one card (straights) or at least two (consecutive pairs).

      dp[r][counts][streaks] = number of safe ways to deal the first r ranks.

  A run of length L ending at rank e exists exactly when the streak at e reaches L,
  and whether that run is a counter depends only on L, e and the cards at e (see
  ``counters.py``). Streaks are stored capped at max(L) - 1, which is all the
  future needs, and a streak that can no longer complete any counter is reset to 0
  so that equivalent partial deals merge. README.md proves both steps exact.

Either way, every assignment of a rank's cards (at most 3**4 = 81) is examined
individually, respecting fixed owners, so suit-dependent comparisons are exact
and no multinomial coefficient is ever applied on top.

This module computes P(can counter) only. It is not P(will beat) and not P(win).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from functools import lru_cache
from itertools import product
from math import comb

from core.cards import cards_to_str, group_by_rank
from core.validation import validate_cards
from games.tien_len.combinations import COUNTER_CATEGORIES, NO_CHOPPING, ORDINARY, ChoppingRules, recognise
from games.tien_len.game_state import make_player_view
from games.tien_len.rules import DEFAULT_RULES, RANK_OF_TWOS, TienLenRules
from probability.counters import (
    LAST_SEQUENCE_RANK,
    CounterProfile,
    SequenceFamily,
    analyse_rank,
    counted,
    counter_profile,
)
from probability.query import CounterQuery

ASSUMPTIONS: tuple[str, ...] = (
    "Uniform allocation: every way of dealing the unknown cards that matches the opponents' "
    "remaining hand sizes is equally likely.",
    "Opponents' earlier plays and passes are not used as evidence about their hands; a pass is "
    "not taken as proof that an opponent cannot beat the move.",
    "Opponents who are not eligible to respond still hold their share of the unknown cards.",
)

LIMITATIONS: tuple[str, ...] = (
    "This is P(can beat): whether some eligible opponent holds a stronger combination of the same "
    "kind. It is not P(will beat), whether they choose to play it, and it is not P(win).",
    "Only ordinary counters are counted: a stronger combination of the same kind and size. Special "
    "chopping combinations (for example four of a kind or consecutive pairs) are not included.",
    "Real opponents' behaviour carries information about their hands, so the true conditional "
    "probability can differ from this uniform-model value.",
)

CHOPPING_LIMITATIONS: tuple[str, ...] = (
    "This is P(can counter): whether some eligible opponent holds a combination they could legally "
    "play on the move. It is not P(will beat), whether they choose to play it, and it is not P(win).",
    "Counters include the chopping combinations enabled in the rules. Chopping after passing or out "
    "of turn, which some house rules allow, is not modelled.",
    "Real opponents' behaviour carries information about their hands, so the true conditional "
    "probability can differ from this uniform-model value.",
)

TWOS_WARNING = (
    "The proposed move is made of 2s. Under many rule sets 2s can also be chopped by special "
    "combinations: a single 2 by three consecutive pairs or four of a kind, a pair of 2s by four of a "
    "kind or four consecutive pairs. Those counters are not included, so a low value here does not "
    "mean the move is unbeatable."
)

Counts = tuple[int, ...]
"""How many unknown cards each opponent has received so far, e.g. ``(a, b, c)``."""


def event_name(kind: str) -> str:
    """``'ordinary_single_counter'``, ``'ordinary_pair_counter'``, ..., for ordinary-only questions."""
    return f"ordinary_{kind}_counter"


@dataclass(frozen=True)
class CounterResult:
    """Exact outcome of the calculation for one proposed move.

    Allocation counts are exact Python integers. ``probability`` is an exact
    :class:`fractions.Fraction`; it is converted to a float only in ``percentage``.
    ``categories`` lists the kinds of counter that were counted and can occur
    for this move under the rules.
    """

    proposed_move: tuple[int, ...]
    move_kind: str
    opponent_card_counts: tuple[int, ...]
    eligible_opponents: tuple[bool, ...]
    rules: TienLenRules
    unknown_cards: tuple[int, ...]
    total_allocations: int
    safe_allocations: int
    dp_layer_sizes: tuple[int, ...]
    assumptions: tuple[str, ...]
    limitations: tuple[str, ...]
    target_opponents: tuple[bool, ...] = ()
    fixed_owners: tuple[tuple[int, int], ...] = ()
    chopping: ChoppingRules | None = None
    categories: tuple[str, ...] = (ORDINARY,)
    chop_eligible_opponents: tuple[bool, ...] = ()
    streaks: tuple[str, ...] = field(default=())

    @property
    def event(self) -> str:
        if self.categories == (ORDINARY,):
            return event_name(self.move_kind)
        return "counter_" + "_or_".join(self.categories) if self.categories else "no_possible_counter"

    @property
    def counted_opponents(self) -> tuple[bool, ...]:
        """Opponents whose ordinary counters counted towards the event: eligible and targeted."""
        targets = self.target_opponents or (True,) * len(self.eligible_opponents)
        return tuple(eligible and target for eligible, target in zip(self.eligible_opponents, targets))

    @property
    def unknown_card_count(self) -> int:
        return len(self.unknown_cards)

    @property
    def unsafe_allocations(self) -> int:
        """Allocations in which at least one counted opponent holds a counter."""
        return self.total_allocations - self.safe_allocations

    @property
    def probability(self) -> Fraction:
        """Exact P(at least one counted opponent holds a counter)."""
        return Fraction(self.unsafe_allocations, self.total_allocations)

    @property
    def percentage(self) -> float:
        """``probability`` as a percentage, for display only."""
        return float(self.probability * 100)

    @property
    def reachable_dp_states(self) -> int:
        """Number of non-zero DP entries, summed over the layers r = 0..13."""
        return sum(self.dp_layer_sizes)

    @property
    def peak_layer_size(self) -> int:
        return max(self.dp_layer_sizes)

    def to_dict(self) -> dict[str, object]:
        """The structured form described in the project specification."""
        return {
            "event": self.event,
            "proposed_move": self.proposed_move,
            "move_kind": self.move_kind,
            "categories": self.categories,
            "opponent_card_counts": self.opponent_card_counts,
            "eligible_opponents": self.eligible_opponents,
            "target_opponents": self.target_opponents,
            "fixed_owners": self.fixed_owners,
            "total_allocations": self.total_allocations,
            "safe_allocations": self.safe_allocations,
            "unsafe_allocations": self.unsafe_allocations,
            "probability": self.probability,
            "percentage": self.percentage,
            "assumptions": self.assumptions,
            "limitations": self.limitations,
        }


def count_total_allocations(opponent_card_counts: Sequence[int]) -> int:
    """Number of ways to deal sum(counts) distinct cards into hands of the given sizes.

    This is the multinomial coefficient N! / (n1! n2! ... nm!). It is computed
    as C(N, n1) * C(N - n1, n2) * ..., which keeps every intermediate value an
    exact integer. Opponents are distinguishable and the order of cards inside
    a hand does not matter.
    """
    total = 1
    remaining = sum(opponent_card_counts)
    for count in opponent_card_counts:
        total *= comb(remaining, count)
        remaining -= count
    return total


# ---- one rank: every assignment of its cards, grouped ---------------------------------------


def _assignments(rank_cards: Sequence[int], num_opponents: int, fixed: Mapping[int, int]) -> Iterable[list[int]]:
    """Yield, for every assignment of ``rank_cards`` to opponents, the bit mask of cards each receives.

    A card in ``fixed`` can go only to its known owner (Approach B in the README).
    """
    allowed = [(fixed[card],) if card in fixed else range(num_opponents) for card in rank_cards]
    for owners in product(*allowed):
        masks = [0] * num_opponents
        for bit, owner in enumerate(owners):
            masks[owner] |= 1 << bit
        yield masks


def _popcount(mask: int) -> int:
    return bin(mask).count("1")


def _same_rank_unsafe(analysis, ordinary_counted: Sequence[bool], chop_counted: Sequence[bool]) -> list[list[bool]]:
    """unsafe[i][mask]: opponent i would hold a counted same-rank counter with these cards."""
    return [
        [counted(categories, ordinary_counted[i], chop_counted[i]) for categories in analysis.same_rank]
        for i in range(len(ordinary_counted))
    ]


def safe_rank_transitions(
    rank_cards: Sequence[int],
    opponent_card_counts: Sequence[int],
    proposed_move: Sequence[int],
    eligible_opponents: Sequence[bool],
    rules: TienLenRules = DEFAULT_RULES,
    fixed_owners: Mapping[int, int] | None = None,
) -> dict[Counts, int]:
    """Count the safe ways to deal one rank's cards, grouped by how many each opponent gets.

    Ordinary counters only (the Stage 1A question). Returns ``{(x, y, z): ways}``,
    where ``ways`` is the number of assignments of the distinct cards in
    ``rank_cards`` that give opponent A ``x`` of them, B ``y`` and C ``z``, and give
    no counted opponent (``eligible_opponents``) a combination that beats
    ``proposed_move``.

    Every assignment is examined individually: at most 3**4 = 81 per rank. That is
    what makes suit-dependent legality exact: whether an opponent can beat a single
    7♦ depends on whether they receive the 7♥, not only on how many 7s they
    receive. Because individual assignments are counted here, ``ways`` must not be
    multiplied by a multinomial coefficient again.

    A card in ``fixed_owners`` can go only to its known owner. The legality check
    sees the owner's whole share of the rank, so a fixed K♥ and a freshly dealt K♠
    together form a pair, as they should.
    """
    target = recognise(validate_cards(proposed_move, "proposed_move"))
    profile = counter_profile(target, rules, NO_CHOPPING, frozenset({ORDINARY}))
    rank_cards = tuple(rank_cards)
    rank = rank_cards[0] // 4 if rank_cards else 0
    analysis = analyse_rank(rank, rank_cards, profile)
    flags = tuple(eligible_opponents)
    unsafe = _same_rank_unsafe(analysis, flags, flags)
    return _count_transitions(rank_cards, opponent_card_counts, unsafe, fixed_owners or {})


def _count_transitions(
    rank_cards: Sequence[int], capacities: Sequence[int], unsafe: list[list[bool]], fixed: Mapping[int, int]
) -> dict[Counts, int]:
    transitions: dict[Counts, int] = {}
    for masks in _assignments(rank_cards, len(capacities), fixed):
        if any(unsafe[i][mask] for i, mask in enumerate(masks)):
            continue  # a counted opponent would hold a counter at this rank: not safe
        counts = tuple(_popcount(mask) for mask in masks)
        if any(count > capacity for count, capacity in zip(counts, capacities)):
            continue  # an opponent cannot hold that many cards at all (pruning only)
        transitions[counts] = transitions.get(counts, 0) + 1
    return transitions


def advance_layer(
    layer: dict[Counts, int],
    transitions: dict[Counts, int],
    opponent_card_counts: Sequence[int],
) -> dict[Counts, int]:
    """One DP step: extend every partial deal in ``layer`` by every safe deal of the next rank.

        next[counts + delta] += layer[counts] * transitions[delta]

    The ``+=`` matters: different (counts, delta) combinations can reach the same
    new state, and their counts must be added. States in which an opponent
    would exceed their hand size are dropped.
    """
    next_layer: dict[Counts, int] = {}
    for counts, ways_so_far in layer.items():
        for delta, ways_for_rank in transitions.items():
            new_counts = tuple(have + extra for have, extra in zip(counts, delta))
            if any(have > capacity for have, capacity in zip(new_counts, opponent_card_counts)):
                continue
            next_layer[new_counts] = next_layer.get(new_counts, 0) + ways_so_far * ways_for_rank
    return next_layer


# ---- the two dynamic programmes ----------------------------------------------------------


def _same_rank_dp(query: CounterQuery, profile: CounterProfile) -> tuple[int, tuple[int, ...]]:
    """Fast path: every counted counter lies inside one rank, so counts are the whole state."""
    capacities = query.opponent_card_counts
    fixed = query.fixed_owner_map
    layer: dict[Counts, int] = {(0,) * len(capacities): 1}
    sizes = [1]
    for rank, rank_cards in enumerate(group_by_rank(query.unknown_cards)):
        analysis = analyse_rank(rank, rank_cards, profile)
        unsafe = _same_rank_unsafe(analysis, query.counted_opponents, query.chop_counted_opponents)
        layer = advance_layer(layer, _count_transitions(rank_cards, capacities, unsafe, fixed), capacities)
        sizes.append(len(layer))
    return layer.get(capacities, 0), tuple(sizes)


@lru_cache(maxsize=4096)
def _streak_table(extends: bool, run_counts: tuple[bool, ...], lengths: tuple[int, ...], cap: int) -> tuple[int, ...]:
    """New streak for every old streak 0..cap, or -1 if extending it completes a counted counter.

    run_counts[i] says whether a run of length lengths[i] ending at this rank, with
    the cards received here at its top, is a counted counter. Such a run exists
    exactly when old streak + 1 >= lengths[i]. Values are capped at ``cap``.
    """
    table = []
    for streak in range(cap + 1):
        if not extends:
            table.append(0)  # a missing rank (or too few cards) breaks the run
            continue
        longer = streak + 1
        if any(bad and longer >= length for bad, length in zip(run_counts, lengths)):
            table.append(-1)
        else:
            table.append(min(longer, cap))
    return tuple(table)


def _extension_room(query: CounterQuery, family: SequenceFamily, opponent: int) -> list[int]:
    """room[r]: how many consecutive ranks after rank r the opponent could still extend a run through.

    A rank can extend a run only if the opponent can receive ``family.min_cards`` of
    its cards (genuinely unknown cards, or cards fixed to this opponent). 2s never can.
    """
    fixed = query.fixed_owner_map
    available = [0] * (RANK_OF_TWOS + 1)
    for card in query.unknown_cards:
        if fixed.get(card, opponent) == opponent:
            available[card // 4] += 1
    room = [0] * (RANK_OF_TWOS + 1)
    for rank in range(RANK_OF_TWOS - 1, -1, -1):
        nxt = rank + 1
        if nxt <= LAST_SEQUENCE_RANK and available[nxt] >= family.min_cards:
            room[rank] = 1 + room[nxt]
    return room


def _streak_needs(family: SequenceFamily, room: int) -> list[float]:
    """needs[s]: fewest further cards with which a streak s could still complete some run.

    A run of length L that uses the current streak s must continue for
    max(1, L - s) more ranks, each with ``min_cards`` cards. If no length fits in
    ``room`` ranks, the streak can never matter again (infinity).
    """
    needs = []
    for streak in range(family.cap + 1):
        options = [
            family.min_cards * max(1, length - streak)
            for length in family.lengths
            if max(1, length - streak) <= room
        ]
        needs.append(min(options) if options else float("inf"))
    return needs


def _streak_dp(query: CounterQuery, profile: CounterProfile, normalise: bool = True) -> tuple[int, tuple[int, ...], tuple[str, ...]]:
    """Counts plus, for each tracked (opponent, sequence family), the current streak.

    Returns (safe allocations, layer sizes, description of the tracked streaks).
    """
    capacities = query.opponent_card_counts
    m = len(capacities)
    ordinary_counted = query.counted_opponents
    chop_counted = query.chop_counted_opponents
    fixed = query.fixed_owner_map

    # Only opponents whose counters count need a streak, and only if they hold enough cards
    # for the shortest run at all (a hand of five cannot contain three pairs). They still
    # receive cards like everyone else.
    slots: list[tuple[int, int]] = []
    for f_index, family in enumerate(profile.families):
        shortest = family.min_cards * min(family.lengths)
        for i in range(m):
            if (ordinary_counted[i] or chop_counted[i]) and (not normalise or capacities[i] >= shortest):
                slots.append((i, f_index))
    slot_opponent = [i for i, _ in slots]
    slot_family = [profile.families[f] for _, f in slots]
    rooms = [_extension_room(query, profile.families[f], i) for i, f in slots]

    layer: dict[tuple[int, ...], int] = {(0,) * (m + len(slots)): 1}
    sizes = [1]
    for rank, rank_cards in enumerate(group_by_rank(query.unknown_cards)):
        analysis = analyse_rank(rank, rank_cards, profile)
        unsafe = _same_rank_unsafe(analysis, ordinary_counted, chop_counted)
        effects = [
            [
                (analysis.extends[f][mask],
                 tuple(counted(cats, ordinary_counted[i], chop_counted[i]) for cats in analysis.run_ends[f][mask]))
                for mask in range(1 << len(rank_cards))
            ]
            for i, f in slots
        ]
        # Group the assignments of this rank by everything the future depends on: the counts each
        # opponent receives and, per tracked streak, whether it extends and which runs it completes.
        groups: dict[tuple, int] = {}
        for masks in _assignments(rank_cards, m, fixed):
            if any(unsafe[i][mask] for i, mask in enumerate(masks)):
                continue
            delta = tuple(_popcount(mask) for mask in masks)
            if any(d > c for d, c in zip(delta, capacities)):
                continue
            signature = (delta, tuple(effects[t][masks[i]] for t, i in enumerate(slot_opponent)))
            groups[signature] = groups.get(signature, 0) + 1
        transitions = [
            (delta, tuple(_streak_table(ext, runs, slot_family[t].lengths, slot_family[t].cap)
                          for t, (ext, runs) in enumerate(effect)), ways)
            for (delta, effect), ways in groups.items()
        ]
        needs = [_streak_needs(slot_family[t], rooms[t][rank]) for t in range(len(slots))] if normalise else None

        next_layer: dict[tuple[int, ...], int] = {}
        for key, ways_so_far in layer.items():
            for delta, tables, ways_for_rank in transitions:
                new = list(key)
                fits = True
                for i in range(m):
                    total = key[i] + delta[i]
                    if total > capacities[i]:
                        fits = False
                        break
                    new[i] = total
                if not fits:
                    continue
                for t, table in enumerate(tables):
                    streak = table[key[m + t]]
                    if streak < 0:
                        fits = False  # a counted opponent completes a counter: not safe
                        break
                    if streak and needs is not None:
                        i = slot_opponent[t]
                        if needs[t][streak] > capacities[i] - new[i]:
                            streak = 0  # can never complete a run any more: same future as 0
                    new[m + t] = streak
                if not fits:
                    continue
                new_key = tuple(new)
                next_layer[new_key] = next_layer.get(new_key, 0) + ways_so_far * ways_for_rank
        layer = next_layer
        sizes.append(len(layer))

    # Several final streak configurations may remain (with normalisation they all collapse to
    # zero), so add every final state in which each opponent holds exactly their hand size.
    safe = sum(ways for key, ways in layer.items() if key[:m] == capacities)
    described = tuple(
        f"{family.kind} streak (lengths {', '.join(map(str, family.lengths))}) for opponent {i}"
        for i, family in zip(slot_opponent, slot_family)
    )
    return safe, tuple(sizes), described


# ---- solving a query -----------------------------------------------------------------------


def solve_counter(query: CounterQuery, normalise: bool = True) -> CounterResult:
    """Exact P(can counter) for a validated query.

    ``normalise=False`` disables the streak optimisations (resetting useless streaks
    and skipping opponents too short of cards); results are identical, which the
    tests check. It exists for those tests and for benchmarks.
    """
    target = query.target_combination
    profile = counter_profile(target, query.rules, query.chopping_rules, query.wanted_categories)
    if profile.uses_streaks:
        safe, sizes, streaks = _streak_dp(query, profile, normalise)
    else:
        safe, sizes = _same_rank_dp(query, profile)
        streaks = ()
    # With fixed-card constraints only, the feasible allocations are the ways to deal the M
    # genuinely unknown cards into the unknown slots: M! / (mA! mB! mC!). The numerator above is
    # counted over exactly the same feasible set. The denominator never depends on the move,
    # the categories or the chopping rules.
    total = count_total_allocations(query.unknown_slots)

    categories = tuple(category for category in COUNTER_CATEGORIES if category in profile.categories)
    if query.chopping is None:
        limitations = LIMITATIONS
        if target.top_rank == RANK_OF_TWOS:
            limitations = LIMITATIONS + (TWOS_WARNING,)
    else:
        limitations = CHOPPING_LIMITATIONS

    return CounterResult(
        proposed_move=query.proposed_move,
        move_kind=query.move_kind,
        opponent_card_counts=query.opponent_card_counts,
        eligible_opponents=query.eligible_opponents,
        rules=query.rules,
        unknown_cards=query.unknown_cards,
        total_allocations=total,
        safe_allocations=safe,
        dp_layer_sizes=sizes,
        assumptions=ASSUMPTIONS,
        limitations=limitations,
        target_opponents=query.target_opponents,
        fixed_owners=query.fixed_owners,
        chopping=query.chopping,
        categories=categories,
        chop_eligible_opponents=query.chop_eligible_opponents,
        streaks=streaks,
    )


def calculate_counter_probability_from_unknown(
    unknown_cards: Iterable[int],
    opponent_card_counts: Sequence[int],
    proposed_move: Sequence[int],
    eligible_opponents: Sequence[bool] | None = None,
    rules: TienLenRules = DEFAULT_RULES,
    *,
    fixed_owners: Mapping[int, int] | None = None,
    target_opponents: Sequence[bool] | None = None,
    chopping: ChoppingRules | None = None,
    categories: Iterable[str] | None = None,
    chop_eligible_opponents: Sequence[bool] | None = None,
) -> CounterResult:
    """Lower-level entry point: give the opponents' cards directly.

    Convenient for mathematical tests and worked examples. Any number of
    opponents is allowed; ``eligible_opponents=None`` and ``target_opponents=None``
    mean all of them. ``fixed_owners`` maps cards with a known owner to that
    opponent's position. ``chopping=None`` counts ordinary counters only; pass a
    :class:`ChoppingRules` to include the chops it enables. ``categories`` restricts
    the question to some kinds of counter. Four-player game constraints are not
    checked here; use :func:`calculate_counter_probability` or the game tracker for
    a real game.
    """
    query = CounterQuery(
        tuple(unknown_cards), opponent_card_counts, proposed_move, eligible_opponents, rules,
        fixed_owners=fixed_owners, target_opponents=target_opponents, chopping=chopping,
        categories=categories, chop_eligible_opponents=chop_eligible_opponents,
    )
    return solve_counter(query)


@dataclass(frozen=True)
class CounterBreakdown:
    """The union of every applicable kind of counter, and each kind on its own.

    The individual values overlap (an opponent can hold four of a kind and three
    consecutive pairs at once, and four consecutive pairs contain three), so they
    must never be added. ``any`` is computed directly as a union.
    """

    any: CounterResult
    by_category: dict[str, CounterResult]

    @property
    def none(self) -> Fraction:
        """P(no counted opponent holds any applicable counter)."""
        return 1 - self.any.probability


def calculate_counter_breakdown_from_unknown(
    unknown_cards: Iterable[int],
    opponent_card_counts: Sequence[int],
    proposed_move: Sequence[int],
    eligible_opponents: Sequence[bool] | None = None,
    rules: TienLenRules = DEFAULT_RULES,
    *,
    fixed_owners: Mapping[int, int] | None = None,
    target_opponents: Sequence[bool] | None = None,
    chopping: ChoppingRules | None = None,
    chop_eligible_opponents: Sequence[bool] | None = None,
) -> CounterBreakdown:
    """One DP run for the union of all applicable counter categories, and one per category."""
    common = dict(
        fixed_owners=fixed_owners, target_opponents=target_opponents, chopping=chopping,
        chop_eligible_opponents=chop_eligible_opponents,
    )
    union = calculate_counter_probability_from_unknown(
        unknown_cards, opponent_card_counts, proposed_move, eligible_opponents, rules, **common
    )
    parts = {
        category: calculate_counter_probability_from_unknown(
            unknown_cards, opponent_card_counts, proposed_move, eligible_opponents, rules,
            categories=[category], **common,
        )
        for category in union.categories
    }
    return CounterBreakdown(union, parts)


def calculate_counter_probability(
    my_hand: Iterable[int],
    played_cards: Iterable[int],
    opponent_card_counts: Sequence[int],
    proposed_move: Sequence[int],
    eligible_opponents: Sequence[bool],
    rules: TienLenRules = DEFAULT_RULES,
    *,
    target_opponents: Sequence[bool] | None = None,
    chopping: ChoppingRules | None = None,
    categories: Iterable[str] | None = None,
) -> CounterResult:
    """Probability that at least one eligible opponent holds a counter to ``proposed_move``.

    ``proposed_move`` is a combination from ``my_hand``. The unknown cards are
    derived as ``deck - my_hand - played_cards`` after the game state has been
    validated (see :func:`games.tien_len.game_state.make_player_view`).

    The result measures whether an opponent CAN counter the move. It is not a
    prediction that the move WILL be beaten, nor a recommendation to play it.
    """
    view = make_player_view(my_hand, played_cards, opponent_card_counts, eligible_opponents)
    move = validate_cards(proposed_move, "proposed_move")
    not_in_hand = [card for card in move if card not in view.my_hand]
    if not_in_hand:
        raise ValueError(f"the proposed move must come from my_hand; not in hand: {cards_to_str(not_in_hand)}")
    return calculate_counter_probability_from_unknown(
        view.unknown_cards, view.opponent_card_counts, move, view.eligible_opponents, rules,
        target_opponents=target_opponents, chopping=chopping, categories=categories,
    )
