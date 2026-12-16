"""Exact probability that an eligible opponent CAN beat a proposed single, pair or triple.

Event ``ordinary_<kind>_counter``: at least one eligible opponent holds an
ordinary combination of the same kind (a single, a pair or a triple) that beats
the proposed one under the configured rules.

Under the uniform allocation model, every way of dealing the N unknown cards
into opponent hands of sizes n1, n2, n3 is equally likely, so

    P(can beat) = 1 - safe_allocations / total_allocations

where ``total_allocations = N! / (n1! n2! n3!)`` and ``safe_allocations`` counts
the allocations in which no eligible opponent holds a beating combination.
Counting the complement avoids double counting allocations in which several
opponents, or several combinations, could beat the move.

``safe_allocations`` comes from a dynamic programme over ranks:

    dp[r][counts] = number of ways to deal the unknown cards of the first r ranks
                    so that opponent i receives counts[i] of them and no eligible
                    opponent receives a beating combination.

Singles, pairs and triples each lie within one rank, so whether a deal is safe
can be checked one rank at a time. The only link between ranks is how many cards
each opponent has received so far. Partial deals with the same counts therefore
have exactly the same safe completions and can be merged by adding their counts.
README.md gives the full argument.

This module computes P(can beat) only. It is not P(will beat), not P(win), and
it does not include special chopping combinations.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import product
from math import comb

from core.cards import cards_to_str, group_by_rank, rank_of
from core.validation import validate_cards
from games.tien_len.game_state import make_player_view
from games.tien_len.rules import DEFAULT_RULES, RANK_OF_TWOS, TienLenRules, hand_contains_beating_move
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
    "Only ordinary counters of the same kind are counted: a higher single, pair or triple. Special "
    "chopping combinations (for example four of a kind or consecutive pairs) are not included.",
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
    """``'ordinary_single_counter'``, ``'ordinary_pair_counter'`` or ``'ordinary_triple_counter'``."""
    return f"ordinary_{kind}_counter"


@dataclass(frozen=True)
class CounterResult:
    """Exact outcome of the calculation for one proposed move.

    Allocation counts are exact Python integers. ``probability`` is an exact
    :class:`fractions.Fraction`; it is converted to a float only in ``percentage``.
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

    @property
    def event(self) -> str:
        return event_name(self.move_kind)

    @property
    def counted_opponents(self) -> tuple[bool, ...]:
        """Opponents whose counters counted towards the event: eligible and targeted."""
        targets = self.target_opponents or (True,) * len(self.eligible_opponents)
        return tuple(eligible and target for eligible, target in zip(self.eligible_opponents, targets))

    @property
    def unknown_card_count(self) -> int:
        return len(self.unknown_cards)

    @property
    def unsafe_allocations(self) -> int:
        """Allocations in which at least one eligible opponent holds a stronger combination."""
        return self.total_allocations - self.safe_allocations

    @property
    def probability(self) -> Fraction:
        """Exact P(at least one eligible opponent holds a stronger combination of the same kind)."""
        return Fraction(self.unsafe_allocations, self.total_allocations)

    @property
    def percentage(self) -> float:
        """``probability`` as a percentage, for display only."""
        return float(self.probability * 100)

    @property
    def reachable_dp_states(self) -> int:
        """Number of non-zero DP entries dp[r][counts], summed over the layers r = 0..13."""
        return sum(self.dp_layer_sizes)

    def to_dict(self) -> dict[str, object]:
        """The structured form described in the project specification."""
        return {
            "event": self.event,
            "proposed_move": self.proposed_move,
            "move_kind": self.move_kind,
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


def safe_rank_transitions(
    rank_cards: Sequence[int],
    opponent_card_counts: Sequence[int],
    proposed_move: Sequence[int],
    eligible_opponents: Sequence[bool],
    rules: TienLenRules = DEFAULT_RULES,
    fixed_owners: Mapping[int, int] | None = None,
) -> dict[Counts, int]:
    """Count the safe ways to deal one rank's cards, grouped by how many each opponent gets.

    Returns ``{(x, y, z): ways}``, where ``ways`` is the number of assignments of
    the distinct cards in ``rank_cards`` that give opponent A ``x`` of them, B
    ``y`` and C ``z``, and give no counted opponent (``eligible_opponents``) a
    combination that beats ``proposed_move``.

    Every assignment is examined individually: at most 3**4 = 81 per rank. That is
    what makes suit-dependent legality exact: whether an opponent can beat a single
    7♦ depends on whether they receive the 7♥, not only on how many 7s they
    receive. Because individual assignments are counted here, ``ways`` must not be
    multiplied by a multinomial coefficient again.

    A card in ``fixed_owners`` can go only to its known owner (Approach B in the
    README). The legality check sees the owner's whole share of the rank, so a
    fixed K♥ and a freshly dealt K♠ together form a pair, as they should.
    """
    num_opponents = len(opponent_card_counts)
    fixed = fixed_owners or {}
    allowed = [(fixed[card],) if card in fixed else range(num_opponents) for card in rank_cards]
    transitions: dict[Counts, int] = {}
    for owners in product(*allowed):
        # owners[j] is the opponent who receives rank_cards[j].
        received: list[list[int]] = [[] for _ in range(num_opponents)]
        for card, owner in zip(rank_cards, owners):
            received[owner].append(card)
        counts = tuple(len(cards) for cards in received)

        if any(count > capacity for count, capacity in zip(counts, opponent_card_counts)):
            continue  # an opponent cannot hold that many cards at all (pruning only)
        if any(
            eligible and hand_contains_beating_move(cards, proposed_move, rules)
            for cards, eligible in zip(received, eligible_opponents)
        ):
            continue  # an eligible opponent would hold a stronger combination: not safe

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


def safe_allocation_layers(query: CounterQuery) -> list[dict[Counts, int]]:
    """Run the dynamic programme. ``layers[r]`` is dp[r], stored sparsely (non-zero entries only).

    ``layers[0] == {(0, 0, 0): 1}``: there is exactly one way to deal no cards.
    Ranks are processed in the order 3, 4, ..., A, 2, so ``layers`` has 14 entries.
    """
    start: Counts = (0,) * len(query.opponent_card_counts)
    layers = [{start: 1}]
    counted = query.counted_opponents
    fixed = query.fixed_owner_map
    for rank_cards in group_by_rank(query.unknown_cards):
        transitions = safe_rank_transitions(
            rank_cards, query.opponent_card_counts, query.proposed_move, counted, query.rules, fixed
        )
        layers.append(advance_layer(layers[-1], transitions, query.opponent_card_counts))
    return layers


def solve_counter(query: CounterQuery) -> CounterResult:
    """Exact P(can beat) for a validated query."""
    layers = safe_allocation_layers(query)
    # After all 13 ranks every card has been dealt, so the only state that can
    # remain is the one where each opponent holds exactly their hand size.
    safe = layers[-1].get(query.opponent_card_counts, 0)
    # With fixed-card constraints only, the feasible allocations are the ways to
    # deal the M genuinely unknown cards into the unknown slots: M! / (mA! mB! mC!).
    # The numerator above is counted over exactly the same feasible set.
    total = count_total_allocations(query.unknown_slots)

    limitations = LIMITATIONS
    if rank_of(query.proposed_move[0]) == RANK_OF_TWOS:
        limitations = LIMITATIONS + (TWOS_WARNING,)

    return CounterResult(
        proposed_move=query.proposed_move,
        move_kind=query.move_kind,
        opponent_card_counts=query.opponent_card_counts,
        eligible_opponents=query.eligible_opponents,
        rules=query.rules,
        unknown_cards=query.unknown_cards,
        total_allocations=total,
        safe_allocations=safe,
        dp_layer_sizes=tuple(len(layer) for layer in layers),
        assumptions=ASSUMPTIONS,
        limitations=limitations,
        target_opponents=query.target_opponents,
        fixed_owners=query.fixed_owners,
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
) -> CounterResult:
    """Lower-level entry point: give the opponents' cards directly.

    Convenient for mathematical tests and worked examples. Any number of
    opponents is allowed; ``eligible_opponents=None`` and ``target_opponents=None``
    mean all of them. ``fixed_owners`` maps cards with a known owner to that
    opponent's position. Four-player game constraints are not checked here; use
    :func:`calculate_counter_probability` or the game tracker for a real game.
    """
    query = CounterQuery(
        tuple(unknown_cards), opponent_card_counts, proposed_move, eligible_opponents, rules,
        fixed_owners=fixed_owners, target_opponents=target_opponents,
    )
    return solve_counter(query)


def calculate_counter_probability(
    my_hand: Iterable[int],
    played_cards: Iterable[int],
    opponent_card_counts: Sequence[int],
    proposed_move: Sequence[int],
    eligible_opponents: Sequence[bool],
    rules: TienLenRules = DEFAULT_RULES,
    *,
    target_opponents: Sequence[bool] | None = None,
) -> CounterResult:
    """Probability that at least one eligible opponent holds a combination that beats ``proposed_move``.

    ``proposed_move`` is a single, a pair or a triple from ``my_hand``. The
    unknown cards are derived as ``deck - my_hand - played_cards`` after the game
    state has been validated (see :func:`games.tien_len.game_state.make_player_view`).

    The result measures whether an opponent CAN beat the move. It is not a
    prediction that the move WILL be beaten, nor a recommendation to play it.
    """
    view = make_player_view(my_hand, played_cards, opponent_card_counts, eligible_opponents)
    move = validate_cards(proposed_move, "proposed_move")
    not_in_hand = [card for card in move if card not in view.my_hand]
    if not_in_hand:
        raise ValueError(f"the proposed move must come from my_hand; not in hand: {cards_to_str(not_in_hand)}")
    return calculate_counter_probability_from_unknown(
        view.unknown_cards, view.opponent_card_counts, move, view.eligible_opponents, rules,
        target_opponents=target_opponents,
    )
