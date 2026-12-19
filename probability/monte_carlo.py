"""Monte Carlo estimate of the counter probability: a secondary cross-check only.

Each trial shuffles the genuinely unknown cards uniformly, deals them into the
opponents' unknown slots (fixed cards stay with their owner), and records
whether any counted opponent holds a counter. The estimate carries sampling
error, so it never replaces the exact dynamic programme; its purpose is to catch
gross modelling mistakes on states far too large for brute force.

The check uses a different formulation from the DP: each simulated hand is
scanned whole. Every same-rank subset, and every run of consecutive ranks of a
length that could counter the move (with each possible top card or top pair), is
built as a real combination and offered to ``counter_category``. No streaks and
no rank-by-rank dealing are involved.
"""

import math
import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations

from games.tien_len.combinations import ORDINARY, ChoppingRules
from games.tien_len.rules import DEFAULT_RULES, TienLenRules
from probability.counters import (
    LAST_SEQUENCE_RANK,
    MIN_CARDS_PER_RANK,
    CounterProfile,
    counter_profile,
    run_combination,
    same_rank_combination,
)
from probability.query import CounterQuery


@dataclass(frozen=True)
class MonteCarloEstimate:
    """Result of a Monte Carlo run. ``seed`` reproduces the run exactly."""

    trials: int
    counter_trials: int
    seed: int

    @property
    def probability(self) -> float:
        """Fraction of simulated deals in which a counted opponent held a counter."""
        return self.counter_trials / self.trials

    @property
    def standard_error(self) -> float:
        """Estimated standard error sqrt(p (1 - p) / n) of ``probability``."""
        p = self.probability
        return math.sqrt(p * (1 - p) / self.trials)

    def wilson_interval(self, z: float = 1.96) -> tuple[float, float]:
        """Wilson score interval (95% for z = 1.96). Unlike p ± z·SE, it behaves well near 0 and 1."""
        n, p = self.trials, self.probability
        denominator = 1 + z * z / n
        centre = (p + z * z / (2 * n)) / denominator
        half_width = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
        # When no trial (or every trial) had a counter, the Wilson bound is exactly 0 (or 1).
        # Set it directly: the formula would leave rounding error such as 0.9999999999999999.
        low = 0.0 if self.counter_trials == 0 else max(0.0, centre - half_width)
        high = 1.0 if self.counter_trials == self.trials else min(1.0, centre + half_width)
        return (low, high)


def hand_categories(hand: Iterable[int], profile: CounterProfile) -> set[str]:
    """Categories of counter present in a whole hand, by building candidate combinations explicitly."""
    by_rank: dict[int, list[int]] = {}
    for card in hand:
        by_rank.setdefault(card // 4, []).append(card)
    found: set[str] = set()
    for cards in by_rank.values():
        for size in profile.same_rank_sizes:
            for subset in combinations(sorted(cards), size):
                category = profile.category(same_rank_combination(subset))
                if category:
                    found.add(category)
    for family in profile.families:
        need = MIN_CARDS_PER_RANK[family.kind]
        for length in family.lengths:
            for end in range(length - 1, LAST_SEQUENCE_RANK + 1):
                if all(len(by_rank.get(rank, ())) >= need for rank in range(end - length + 1, end + 1)):
                    for top in combinations(sorted(by_rank[end]), need):
                        category = profile.category(run_combination(family.kind, length, end, top))
                        if category:
                            found.add(category)
    return found


def estimate_counter_probability(
    unknown_cards: Iterable[int],
    opponent_card_counts: Sequence[int],
    proposed_move: Sequence[int],
    eligible_opponents: Sequence[bool] | None = None,
    rules: TienLenRules = DEFAULT_RULES,
    *,
    trials: int = 100_000,
    seed: int | None = None,
    fixed_owners: Mapping[int, int] | None = None,
    target_opponents: Sequence[bool] | None = None,
    chopping: ChoppingRules | None = None,
    categories: Iterable[str] | None = None,
    chop_eligible_opponents: Sequence[bool] | None = None,
) -> MonteCarloEstimate:
    """Estimate P(at least one counted opponent holds a counter to ``proposed_move``) by simulation.

    Same question as the exact engine for the same arguments. If ``seed`` is None
    a random seed is drawn and recorded in the result, so every run can be repeated.
    """
    query = CounterQuery(
        tuple(unknown_cards), opponent_card_counts, proposed_move, eligible_opponents, rules,
        fixed_owners=fixed_owners, target_opponents=target_opponents, chopping=chopping,
        categories=categories, chop_eligible_opponents=chop_eligible_opponents,
    )
    if isinstance(trials, bool) or not isinstance(trials, int) or trials < 1:
        raise ValueError(f"trials must be a positive integer, got {trials!r}")
    if seed is None:
        seed = random.SystemRandom().randrange(2**32)

    profile = counter_profile(query.target_combination, query.rules, query.chopping_rules, query.wanted_categories)
    fixed_cards = [[card for card, owner in query.fixed_owners if owner == position] for position in range(len(query.unknown_slots))]
    hand_slices = []
    start = 0
    for size in query.unknown_slots:
        hand_slices.append((start, start + size))
        start += size

    ordinary_counts = query.counted_opponents
    chop_counts = query.chop_counted_opponents
    rng = random.Random(seed)
    deck = list(query.genuinely_unknown)
    counter_trials = 0
    for _ in range(trials):
        rng.shuffle(deck)
        for opponent, (begin, end) in enumerate(hand_slices):
            if not (ordinary_counts[opponent] or chop_counts[opponent]):
                continue
            held = hand_categories(deck[begin:end] + fixed_cards[opponent], profile)
            if any(ordinary_counts[opponent] if category == ORDINARY else chop_counts[opponent] for category in held):
                counter_trials += 1
                break
    return MonteCarloEstimate(trials=trials, counter_trials=counter_trials, seed=seed)
