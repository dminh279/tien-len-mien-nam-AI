"""The Monte Carlo estimator is a secondary check; the exact DP is the reference here.

Every run uses a fixed seed, so these tests are deterministic.
"""

import random

import pytest

from core.cards import FULL_DECK, parse_cards
from probability.monte_carlo import MonteCarloEstimate, estimate_pair_counter_probability
from probability.pair_probability import calculate_pair_counter_probability_from_unknown

FOURS = parse_cards("4S 4H")
TWO_COUNTERS = parse_cards("KS KH AS AH 3S 3C 5S 6S 7S 8S 9S 10S")


def assert_estimate_agrees_with_exact(unknown, counts, pair, eligible, trials, seed):
    exact = calculate_pair_counter_probability_from_unknown(unknown, counts, pair, eligible).probability
    estimate = estimate_pair_counter_probability(unknown, counts, pair, eligible, trials=trials, seed=seed)
    low, high = estimate.wilson_interval(z=4.0)
    assert low <= float(exact) <= high
    return estimate


def test_same_seed_gives_the_same_estimate():
    first = estimate_pair_counter_probability(TWO_COUNTERS, (5, 4, 3), FOURS, trials=2000, seed=7)
    second = estimate_pair_counter_probability(TWO_COUNTERS, (5, 4, 3), FOURS, trials=2000, seed=7)
    assert first == second


def test_a_random_seed_is_recorded_so_the_run_can_be_repeated():
    estimate = estimate_pair_counter_probability(TWO_COUNTERS, (5, 4, 3), FOURS, trials=200)
    repeated = estimate_pair_counter_probability(TWO_COUNTERS, (5, 4, 3), FOURS, trials=200, seed=estimate.seed)
    assert repeated == estimate


def test_certain_and_impossible_events():
    certain = estimate_pair_counter_probability(parse_cards("KS KH"), (2, 0, 0), FOURS, trials=500, seed=1)
    impossible = estimate_pair_counter_probability(TWO_COUNTERS, (5, 4, 3), FOURS, (False,) * 3, trials=500, seed=1)
    assert certain.probability == 1
    assert impossible.probability == 0


def test_agrees_with_test_case_4():
    assert_estimate_agrees_with_exact(TWO_COUNTERS, (5, 4, 3), FOURS, None, trials=20_000, seed=11)


def test_agrees_with_the_exact_value_on_a_mid_game_state():
    rng = random.Random(5)
    unknown = rng.sample(sorted(FULL_DECK - set(FOURS)), 24)
    assert_estimate_agrees_with_exact(unknown, (9, 7, 8), FOURS, (True, False, True), trials=20_000, seed=12)


def test_agrees_with_the_exact_value_at_the_opening_lead():
    # 39 unknown cards: about 8.4e16 allocations, far beyond brute force. Holding AS AH and 2S
    # leaves 2C 2D 2H as the only counters; the exact value is 534/703 (see test_pair_probability).
    my_hand = parse_cards("AS AH 2S 3C 4D 5H 6S 7C 8D 9H 10S JC QD")
    unknown = sorted(FULL_DECK - set(my_hand))
    assert_estimate_agrees_with_exact(unknown, (13, 13, 13), parse_cards("AS AH"), None, trials=10_000, seed=13)


def test_certain_counter_at_the_opening_lead():
    # 5S 5H against 39 unknown cards with seed 6: some higher rank has all four cards unknown,
    # so by the pigeonhole principle a counter is certain, and every simulated deal agrees.
    rng = random.Random(6)
    my_hand = parse_cards("5S 5H") + rng.sample(sorted(FULL_DECK - set(parse_cards("5S 5H"))), 11)
    unknown = sorted(FULL_DECK - set(my_hand))
    estimate = assert_estimate_agrees_with_exact(
        unknown, (13, 13, 13), parse_cards("5S 5H"), None, trials=2_000, seed=13
    )
    assert estimate.probability == 1


def test_wilson_interval_is_well_formed():
    for hits in (0, 1, 500, 999, 1000):
        estimate = MonteCarloEstimate(trials=1000, counter_trials=hits, seed=0)
        low, high = estimate.wilson_interval()
        assert 0 <= low <= estimate.probability <= high <= 1


@pytest.mark.parametrize("trials", [0, -5, 1.5, True])
def test_invalid_trial_counts_are_rejected(trials):
    with pytest.raises(ValueError):
        estimate_pair_counter_probability(TWO_COUNTERS, (5, 4, 3), FOURS, trials=trials, seed=1)
