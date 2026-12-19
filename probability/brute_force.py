"""Independent brute-force reference.

Enumerates every complete allocation of the genuinely unknown cards into the
opponents' unknown slots, adds each opponent's fixed (known) cards, and checks
each counted opponent's whole hand literally: every subset of the hand, of every
size, is offered to the rule functions (``recognise`` and ``counter_category``),
and the hand holds a counter if any subset is one. Nothing here groups cards by
rank, tracks streaks, or uses the DP transitions, and the total is counted by
enumeration rather than with the multinomial formula. Exact agreement with the
dynamic programme is therefore meaningful evidence that the DP is correct.

The number of allocations grows explosively (about 8.4 * 10**16 at the start of
a game), so this is only usable when few cards are unknown.
"""

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import combinations
from math import comb

from games.tien_len.combinations import NO_CHOPPING, ORDINARY, ChoppingRules, Combination, counter_category, recognise
from games.tien_len.rules import DEFAULT_RULES, TienLenRules
from probability.query import CounterQuery

DEFAULT_MAX_ALLOCATIONS = 2_000_000
LONGEST_COMBINATION = 12  # a straight 3..A, or six consecutive pairs


@dataclass(frozen=True)
class BruteForceCounts:
    """Allocation counts found by explicit enumeration.

    ``by_categories`` maps each set of counter categories to the number of
    allocations in which exactly those categories are held by counted opponents
    (the empty set is the safe allocations). It gives every overlap directly.
    """

    total_allocations: int
    safe_allocations: int
    by_categories: dict[frozenset[str], int] = field(default_factory=dict)

    @property
    def unsafe_allocations(self) -> int:
        return self.total_allocations - self.safe_allocations

    @property
    def probability(self) -> Fraction:
        return Fraction(self.unsafe_allocations, self.total_allocations)

    def category_probability(self, *categories: str) -> Fraction:
        """P(every one of ``categories`` is held by some counted opponent)."""
        wanted = set(categories)
        hits = sum(count for found, count in self.by_categories.items() if wanted <= found)
        return Fraction(hits, self.total_allocations)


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


def hand_counter_categories(
    hand: Iterable[int],
    target: Combination,
    rules: TienLenRules = DEFAULT_RULES,
    chopping: ChoppingRules | None = None,
) -> frozenset[str]:
    """Every category of counter to ``target`` that some subset of ``hand`` forms. The literal definition."""
    cards = tuple(sorted(hand))
    found = set()
    for size in range(1, min(len(cards), LONGEST_COMBINATION) + 1):
        for subset in combinations(cards, size):
            combination = recognise(subset)
            if combination is None:
                continue
            category = counter_category(combination, target, rules, chopping or NO_CHOPPING)
            if category:
                found.add(category)
    return frozenset(found)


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
    chopping: ChoppingRules | None = None,
    categories: Iterable[str] | None = None,
    chop_eligible_opponents: Sequence[bool] | None = None,
) -> BruteForceCounts:
    """Count total and safe allocations by enumerating every feasible allocation.

    Same inputs and meaning as
    :func:`probability.counter_probability.calculate_counter_probability_from_unknown`.
    Raises ``ValueError`` if the enumeration would exceed ``max_allocations``.
    """
    query = CounterQuery(
        tuple(unknown_cards), opponent_card_counts, proposed_move, eligible_opponents, rules,
        fixed_owners=fixed_owners, target_opponents=target_opponents, chopping=chopping,
        categories=categories, chop_eligible_opponents=chop_eligible_opponents,
    )
    slots = query.unknown_slots
    expected = _number_of_allocations(slots)
    if expected > max_allocations:
        raise ValueError(
            f"brute force would enumerate {expected:,} allocations (limit {max_allocations:,}); "
            "use the dynamic programme instead"
        )

    target = query.target_combination
    wanted = query.wanted_categories
    fixed_cards = [[card for card, owner in query.fixed_owners if owner == position] for position in range(len(slots))]
    ordinary_counts = query.counted_opponents
    chop_counts = query.chop_counted_opponents
    memo: dict[tuple[int, ...], frozenset[str]] = {}

    def held(hand: tuple[int, ...]) -> frozenset[str]:
        if hand not in memo:
            memo[hand] = hand_counter_categories(hand, target, query.rules, query.chopping) & wanted
        return memo[hand]

    total = 0
    tally: dict[frozenset[str], int] = {}
    for hands in iter_allocations(query.genuinely_unknown, slots):
        total += 1
        present: set[str] = set()
        for position, hand in enumerate(hands):
            if not (ordinary_counts[position] or chop_counts[position]):
                continue
            for category in held(tuple(sorted(hand + tuple(fixed_cards[position])))):
                if ordinary_counts[position] if category == ORDINARY else chop_counts[position]:
                    present.add(category)
        key = frozenset(present)
        tally[key] = tally.get(key, 0) + 1
    return BruteForceCounts(total_allocations=total, safe_allocations=tally.get(frozenset(), 0), by_categories=tally)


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
