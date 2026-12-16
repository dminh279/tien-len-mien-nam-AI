"""Monte Carlo estimate of the counter probability: a secondary cross-check only.

Each trial shuffles the unknown cards uniformly, deals them according to the
opponents' hand sizes, and records whether any eligible opponent holds a
combination that beats the proposed move. The estimate carries sampling error,
so it never replaces the exact dynamic programme; its purpose is to catch gross
modelling mistakes on states far too large for brute force.

The check uses a third formulation of the event: list every subset of the
unknown cards that would beat the proposed move (every stronger single, pair or
triple), then ask whether all cards of any of them landed with the same eligible
opponent.
"""

import math
import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations

from core.cards import DECK_SIZE
from games.tien_len.rules import DEFAULT_RULES, TienLenRules, beats, same_rank_kind
from probability.query import CounterQuery


@dataclass(frozen=True)
class MonteCarloEstimate:
    """Result of a Monte Carlo run. ``seed`` reproduces the run exactly."""

    trials: int
    counter_trials: int
    seed: int

    @property
    def probability(self) -> float:
        """Fraction of simulated deals in which an eligible opponent could beat the move."""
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
) -> MonteCarloEstimate:
    """Estimate P(at least one counted opponent can beat ``proposed_move``) by simulation.

    Fixed cards stay with their known owner; only the genuinely unknown cards are
    shuffled into the remaining slots. If ``seed`` is None a random seed is drawn
    and recorded in the result, so every run can be repeated.
    """
    query = CounterQuery(
        tuple(unknown_cards), opponent_card_counts, proposed_move, eligible_opponents, rules,
        fixed_owners=fixed_owners, target_opponents=target_opponents,
    )
    if isinstance(trials, bool) or not isinstance(trials, int) or trials < 1:
        raise ValueError(f"trials must be a positive integer, got {trials!r}")
    if seed is None:
        seed = random.SystemRandom().randrange(2**32)

    kind = query.move_kind
    beating_sets = [
        cards
        for cards in combinations(query.unknown_cards, len(query.proposed_move))
        if same_rank_kind(cards) == kind and beats(cards, query.proposed_move, query.rules)
    ]

    hand_slices = []
    start = 0
    for size in query.unknown_slots:
        hand_slices.append((start, start + size))
        start += size

    rng = random.Random(seed)
    deck = list(query.genuinely_unknown)
    owner = [-1] * DECK_SIZE  # owner[card] = index of the opponent holding it in this trial
    for card, known_owner in query.fixed_owners:
        owner[card] = known_owner  # fixed cards never move
    counted = query.counted_opponents
    counter_trials = 0
    for _ in range(trials):
        rng.shuffle(deck)
        for opponent, (begin, end) in enumerate(hand_slices):
            for card in deck[begin:end]:
                owner[card] = opponent
        if any(_held_by_one_eligible_opponent(cards, owner, counted) for cards in beating_sets):
            counter_trials += 1
    return MonteCarloEstimate(trials=trials, counter_trials=counter_trials, seed=seed)


def _held_by_one_eligible_opponent(cards: Sequence[int], owner: list[int], eligible: Sequence[bool]) -> bool:
    first_owner = owner[cards[0]]
    return eligible[first_owner] and all(owner[card] == first_owner for card in cards)
