"""Stage 1C: fixed ownership, target masks and individual probabilities in the exact DP."""

import random
from fractions import Fraction
from math import comb, factorial

import pytest

from core.cards import FULL_DECK, parse_cards
from games.tien_len.rules import DEFAULT_RULES, TienLenRules
from probability.brute_force import brute_force_counter_counts, brute_force_ownership, iter_allocations
from probability.counter_probability import calculate_counter_probability_from_unknown, count_total_allocations

FOURS = parse_cards("4S 4H")
ONE_COUNTER = parse_cards("KS KH 3S 3C 5S 6S 7S 8S 9S 10S JS QS")  # only KS KH beats 4S 4H
TWO_COUNTERS = parse_cards("KS KH AS AH 3S 3C 5S 6S 7S 8S 9S 10S")  # KS KH or AS AH


def card(text):
    return parse_cards(text)[0]


def only(position, size=3):
    return tuple(index == position for index in range(size))


def exact(unknown, counts, move=FOURS, eligible=None, fixed=None, target=None, rules=DEFAULT_RULES):
    return calculate_counter_probability_from_unknown(
        unknown, counts, move, eligible, rules, fixed_owners=fixed, target_opponents=target
    )


def assert_matches_brute_force(unknown, counts, move=FOURS, eligible=None, fixed=None, target=None, rules=DEFAULT_RULES):
    result = exact(unknown, counts, move, eligible, fixed, target, rules)
    reference = brute_force_counter_counts(
        unknown, counts, move, eligible, rules, fixed_owners=fixed, target_opponents=target
    )
    assert (result.total_allocations, result.safe_allocations) == (
        reference.total_allocations,
        reference.safe_allocations,
    )
    assert 0 <= result.safe_allocations <= result.total_allocations
    return result


# --- Fixtures from the specification --------------------------------------------------------


def test_fixture_a():
    result = assert_matches_brute_force(parse_cards("KS KH AS AH"), (2, 2, 0))
    assert (result.total_allocations, result.safe_allocations, result.probability) == (6, 4, Fraction(1, 3))


def test_fixture_b():
    result = assert_matches_brute_force(parse_cards("3S 3H KS KH AS AH"), (3, 3, 0))
    assert (result.total_allocations, result.safe_allocations, result.probability) == (20, 8, Fraction(3, 5))


def test_fixture_c_individual_and_aggregate_probabilities():
    individual = [assert_matches_brute_force(ONE_COUNTER, (5, 4, 3), target=only(i)).probability for i in range(3)]
    assert individual == [Fraction(10, 66), Fraction(6, 66), Fraction(3, 66)]
    assert assert_matches_brute_force(ONE_COUNTER, (5, 4, 3)).probability == Fraction(19, 66)
    # B is ineligible: the eligible aggregate drops, but B's own possession probability does not.
    b_out = (True, False, True)
    assert assert_matches_brute_force(ONE_COUNTER, (5, 4, 3), eligible=b_out).probability == Fraction(13, 66)
    assert exact(ONE_COUNTER, (5, 4, 3), target=only(1)).probability == Fraction(6, 66)
    assert exact(ONE_COUNTER, (5, 4, 3), eligible=b_out, target=only(1)).probability == 0


def test_fixture_d_known_card_pairs_with_an_unknown_card():
    unknown = parse_cards("KS KH AS AH")
    fixed = {card("KH"): 0}  # A is known to hold KH
    result = assert_matches_brute_force(unknown, (2, 2, 0), fixed=fixed)
    assert (result.total_allocations, result.safe_allocations, result.probability) == (3, 2, Fraction(1, 3))
    # The three feasible allocations, listed by hand: only A: KH KS holds a counter (and B: AS AH).
    allocations = sorted(tuple(sorted(hands[0])) for hands in iter_allocations(parse_cards("KS AS AH"), (1, 2, 0)))
    assert allocations == [(card("KS"),), (card("AS"),), (card("AH"),)]
    # Ignoring the fixed card in the legality check would wrongly give a smaller probability.
    assert exact(unknown, (2, 2, 0), fixed=fixed, target=only(0)).probability == Fraction(1, 3)


# --- Fixed ownership -------------------------------------------------------------------------


def test_fixed_ownership_shrinks_the_denominator_consistently():
    unknown = ONE_COUNTER
    fixed = {card("3S"): 1, card("QS"): 2}
    result = exact(unknown, (5, 4, 3), fixed=fixed, eligible=(False, False, False))
    # With nobody counted every feasible allocation is safe: M! / (mA! mB! mC!) with M = 10, slots (5, 3, 2).
    expected = factorial(10) // (factorial(5) * factorial(3) * factorial(2))
    assert result.safe_allocations == result.total_allocations == expected == count_total_allocations((5, 3, 2))


def test_a_fixed_counter_card_changes_the_answer():
    # KS fixed to C: the K-pair counter needs KH with C too, which happens with probability 2/11.
    result = assert_matches_brute_force(ONE_COUNTER, (5, 4, 3), fixed={card("KS"): 2})
    assert result.probability == Fraction(2, 11)
    assert exact(ONE_COUNTER, (5, 4, 3)).probability == Fraction(19, 66)


def test_infeasible_constraints_are_rejected():
    with pytest.raises(ValueError, match="infeasible"):
        exact(parse_cards("KS KH AS"), (1, 2, 0), fixed={card("KS"): 0, card("KH"): 0})
    with pytest.raises(ValueError, match="not one of the cards"):
        exact(parse_cards("KS KH"), (1, 1, 0), fixed={card("AS"): 0})
    with pytest.raises(ValueError, match="opponent position"):
        exact(parse_cards("KS KH"), (1, 1, 0), fixed={card("KS"): 3})
    with pytest.raises(ValueError, match="two opponents"):
        exact(parse_cards("KS KH"), (1, 1, 0), fixed=[(card("KS"), 0), (card("KS"), 1)])


# --- Eligibility versus targeting --------------------------------------------------------------


def test_eligibility_and_targets_are_recorded_separately():
    result = exact(ONE_COUNTER, (5, 4, 3), eligible=(True, False, True), target=(False, True, True))
    assert result.eligible_opponents == (True, False, True)
    assert result.target_opponents == (False, True, True)
    assert result.counted_opponents == (False, False, True)
    assert result.probability == Fraction(3, 66)


def test_ineligible_opponents_still_receive_their_cards():
    totals = {exact(ONE_COUNTER, (5, 4, 3), eligible=mask).total_allocations
              for mask in [(True,) * 3, (True, False, True), (False,) * 3]}
    assert totals == {count_total_allocations((5, 4, 3))}


def test_individual_probabilities_are_not_summed():
    individual = [exact(TWO_COUNTERS, (5, 4, 3), target=only(i)).probability for i in range(3)]
    aggregate = exact(TWO_COUNTERS, (5, 4, 3)).probability
    assert aggregate == Fraction(27, 55)
    assert max(individual) <= aggregate < sum(individual)


# --- Randomised checks against brute force ---------------------------------------------------


def random_constrained_state(rng):
    size = rng.choice([1, 2, 2, 3])
    rank = rng.randrange(13)
    move = tuple(sorted(rank * 4 + suit for suit in rng.sample(range(4), size)))
    ranks = {rank} | set(rng.sample(range(13), rng.randint(1, 3)))
    pool = [c for c in sorted(FULL_DECK - set(move)) if c // 4 in ranks]
    unknown = rng.sample(pool, min(rng.randint(0, 10), len(pool)))
    cuts = sorted(rng.randint(0, len(unknown)) for _ in range(2))
    counts = (cuts[0], cuts[1] - cuts[0], len(unknown) - cuts[1])
    capacity = list(counts)
    fixed = {}
    for c in rng.sample(unknown, rng.randint(0, len(unknown))):
        owners = [i for i in range(3) if capacity[i] > 0]
        if owners and rng.random() < 0.5:
            owner = rng.choice(owners)
            fixed[c] = owner
            capacity[owner] -= 1
    eligible = tuple(rng.random() < 0.7 for _ in range(3))
    target = tuple(rng.random() < 0.7 for _ in range(3))
    return unknown, counts, move, eligible, fixed, target


@pytest.mark.parametrize("seed", range(20))
def test_random_constrained_states_match_brute_force(seed):
    rng = random.Random(11000 + seed)
    for _ in range(10):
        unknown, counts, move, eligible, fixed, target = random_constrained_state(rng)
        rules = rng.choice([DEFAULT_RULES, TienLenRules(suit_order=tuple(rng.sample(range(4), 4)))])
        assert_matches_brute_force(unknown, counts, move, eligible, fixed, target, rules)


@pytest.mark.parametrize("seed", range(10))
def test_card_ownership_closed_form_matches_brute_force(seed):
    rng = random.Random(12000 + seed)
    for _ in range(5):
        unknown, counts, _, _, fixed, _ = random_constrained_state(rng)
        if not unknown:
            continue
        marginals = brute_force_ownership(unknown, counts, fixed)
        slots = [count - sum(1 for owner in fixed.values() if owner == i) for i, count in enumerate(counts)]
        genuinely_unknown = len(unknown) - len(fixed)
        for c, probabilities in marginals.items():
            assert sum(probabilities) == 1
            if c in fixed:
                assert probabilities == tuple(Fraction(int(i == fixed[c])) for i in range(3))
            else:
                assert probabilities == tuple(Fraction(slot, genuinely_unknown) for slot in slots)
        for i, count in enumerate(counts):
            assert sum(probabilities[i] for probabilities in marginals.values()) == count


def test_existing_results_are_unchanged_without_constraints():
    # Same value as Stage 1A's test case 3, through the new keyword arguments left at their defaults.
    assert exact(ONE_COUNTER, (5, 4, 3), fixed={}, target=None).probability == Fraction(
        comb(5, 2) + comb(4, 2) + comb(3, 2), comb(12, 2)
    )
