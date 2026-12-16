"""Stage 1A entry points named in the project specification: pairs only.

These functions check that the proposed move is a pair, then call the general
engine in :mod:`probability.counter_probability`, which handles singles, pairs
and triples with one dynamic programme.
"""

from collections.abc import Iterable, Sequence

from core.cards import cards_to_str
from core.validation import validate_cards
from games.tien_len.rules import DEFAULT_RULES, TienLenRules, is_pair
from probability.counter_probability import (
    CounterResult,
    calculate_counter_probability,
    calculate_counter_probability_from_unknown,
)


def _require_pair(proposed_pair: Sequence[int]) -> tuple[int, ...]:
    pair = validate_cards(proposed_pair, "proposed_pair")
    if not is_pair(pair):
        raise ValueError(f"proposed_pair must be two distinct cards of the same rank, got [{cards_to_str(pair)}]")
    return pair


def calculate_pair_counter_probability(
    my_hand: Iterable[int],
    played_cards: Iterable[int],
    opponent_card_counts: Sequence[int],
    proposed_pair: Sequence[int],
    eligible_opponents: Sequence[bool],
    rules: TienLenRules = DEFAULT_RULES,
) -> CounterResult:
    """P(at least one eligible opponent holds an ordinary pair that beats ``proposed_pair``).

    See :func:`probability.counter_probability.calculate_counter_probability`.
    """
    return calculate_counter_probability(
        my_hand, played_cards, opponent_card_counts, _require_pair(proposed_pair), eligible_opponents, rules
    )


def calculate_pair_counter_probability_from_unknown(
    unknown_cards: Iterable[int],
    opponent_card_counts: Sequence[int],
    proposed_pair: Sequence[int],
    eligible_opponents: Sequence[bool] | None = None,
    rules: TienLenRules = DEFAULT_RULES,
) -> CounterResult:
    """Pairs-only version of :func:`probability.counter_probability.calculate_counter_probability_from_unknown`."""
    return calculate_counter_probability_from_unknown(
        unknown_cards, opponent_card_counts, _require_pair(proposed_pair), eligible_opponents, rules
    )
