"""Independent brute-force reference.

Enumerates every complete allocation of the genuinely unknown cards into the
opponents' unknown slots, adds each opponent's fixed (known) cards, and checks
each counted opponent's whole hand by trying every subset with as many cards as
the proposed move. It does not group cards by rank, does not use the DP
transitions, and counts the total by enumeration rather than with the
multinomial formula. Exact agreement with the dynamic programme is therefore
meaningful evidence that the DP is correct.

The number of allocations grows explosively (about 8.4 * 10**16 at the start of
a game), so this is only usable when few cards are unknown.
"""

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
from math import comb

from games.tien_len.rules import DEFAULT_RULES, TienLenRules, hand_contains_beating_move
from probability.query import CounterQuery

DEFAULT_MAX_ALLOCATIONS = 2_000_000


@dataclass(frozen=True)
class BruteForceCounts:
    """Allocation counts found by explicit enumeration."""

    total_allocations: int
    safe_allocations: int

    @property
    def unsafe_allocations(self) -> int:
        return self.total_allocations - self.safe_allocations

    @property
    def probability(self) -> Fraction:
        return Fraction(self.unsafe_allocations, self.total_allocations)


def iter_allocations(cards: Sequence[int], hand_sizes: Sequence[int]) -> Iterator[tuple[tuple[int, ...], ...]]:
    """Yield every way to deal ``cards`` into hands of the given sizes, one hand per opponent.

    Opponent 0 takes every possible ``hand_sizes[0]``-card subset; the remaining
    cards are dealt recursively to the other opponents.
    """
    if not hand_sizes:
        if cards:
            raise ValueError("cards are left over after every hand is full")
        yield ()
        return
    first_size, other_sizes = hand_sizes[0], hand_sizes[1:]
    for first_hand in combinations(cards, first_size):
        chosen = set(first_hand)
        remaining = [card for card in cards if card not in chosen]
        for other_hands in iter_allocations(remaining, other_sizes):
            yield (first_hand, *other_hands)


def _number_of_allocations(hand_sizes: Sequence[int]) -> int:
    # Used only to refuse hopelessly large enumerations before starting them.
    total, remaining = 1, sum(hand_sizes)
    for size in hand_sizes:
        total *= comb(remaining, size)
        remaining -= size
    return total


def brute_force_counter_counts(
    unknown_cards: Iterable[int],
    opponent_card_counts: Sequence[int],
    proposed_move: Sequence[int],
    eligible_opponents: Sequence[bool] | None = None,
    rules: TienLenRules = DEFAULT_RULES,
    max_allocations: int = DEFAULT_MAX_ALLOCATIONS,
    *,
    fixed_owners: Mapping[int, int] | None = None,
    target_opponents: Sequence[bool] | None = None,
) -> BruteForceCounts:
    """Count total and safe allocations by enumerating every feasible allocation.

    Same inputs and meaning as
    :func:`probability.counter_probability.calculate_counter_probability_from_unknown`.
    Raises ``ValueError`` if the enumeration would exceed ``max_allocations``.
    """
    query = CounterQuery(
        tuple(unknown_cards), opponent_card_counts, proposed_move, eligible_opponents, rules,
        fixed_owners=fixed_owners, target_opponents=target_opponents,
    )
    slots = query.unknown_slots
    expected = _number_of_allocations(slots)
    if expected > max_allocations:
        raise ValueError(
            f"brute force would enumerate {expected:,} allocations (limit {max_allocations:,}); "
            "use the dynamic programme instead"
        )

    fixed_cards = [[card for card, owner in query.fixed_owners if owner == position] for position in range(len(slots))]
    counted = query.counted_opponents
    total = 0
    safe = 0
    for hands in iter_allocations(query.genuinely_unknown, slots):
        total += 1
        someone_can_beat = any(
            counted[position] and hand_contains_beating_move(list(hand) + fixed_cards[position], query.proposed_move, query.rules)
            for position, hand in enumerate(hands)
        )
        if not someone_can_beat:
            safe += 1
    return BruteForceCounts(total_allocations=total, safe_allocations=safe)


def brute_force_ownership(
    unknown_cards: Iterable[int],
    opponent_card_counts: Sequence[int],
    fixed_owners: Mapping[int, int] | None = None,
    max_allocations: int = DEFAULT_MAX_ALLOCATIONS,
) -> dict[int, tuple[Fraction, ...]]:
    """P(opponent i holds card c) for every card the opponents hold, by enumerating allocations.

    An independent check of the closed form m_i / M used by the tracker.
    """
    cards = tuple(unknown_cards)
    query = CounterQuery(cards, opponent_card_counts, _dummy_move(cards), fixed_owners=fixed_owners)
    slots = query.unknown_slots
    if _number_of_allocations(slots) > max_allocations:
        raise ValueError("too many allocations to enumerate")
    tallies = {card: [0] * len(slots) for card in query.unknown_cards}
    total = 0
    for hands in iter_allocations(query.genuinely_unknown, slots):
        total += 1
        for position, hand in enumerate(hands):
            for card in hand:
                tallies[card][position] += 1
    for card, owner in query.fixed_owners:
        tallies[card][owner] = total
    return {card: tuple(Fraction(count, total) for count in counts) for card, counts in tallies.items()}


def _dummy_move(cards: Sequence[int]) -> tuple[int]:
    # CounterQuery needs a proposed move that is not among the opponents' cards; any such card will do.
    return (next(card for card in range(52) if card not in set(cards)),)
