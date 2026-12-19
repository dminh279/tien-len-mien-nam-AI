"""Singles and triples: the same exact DP, checked against closed forms and brute force."""

import random
from fractions import Fraction
from math import comb, factorial

import pytest

from core.cards import FULL_DECK, parse_cards
from games.tien_len.rules import DEFAULT_RULES, TienLenRules, beats
from probability.brute_force import brute_force_counter_counts
from probability.counter_probability import (
    TWOS_WARNING,
    calculate_counter_probability,
    calculate_counter_probability_from_unknown,
    safe_rank_transitions,
)
from probability.monte_carlo import estimate_counter_probability
from probability.pair_probability import calculate_pair_counter_probability_from_unknown

ALL = (True, True, True)
# 7H, 9C and KS beat a single 7D; the other six cards are weaker.
SINGLE_FIXTURE = parse_cards("7H 9C KS 3C 4D 5H 6S 3D 4S")
# K-K-K is the only triple that can beat 5-5-5; 3S 3C is just a pair.
ONE_TRIPLE = parse_cards("KS KC KD 3S 3C 6D 7H 8S 9C 10D JH QS")
# All four kings are unseen, so any hand with three of them beats 5-5-5.
FOUR_KINGS = parse_cards("KS KC KD KH 3S 6D 7H 8S 9C 10D")


def cards(text):
    return parse_cards(text)


def exact(unknown, counts, move, eligible=None, rules=DEFAULT_RULES):
    result = calculate_counter_probability_from_unknown(unknown, counts, move, eligible, rules)
    assert 0 <= result.safe_allocations <= result.total_allocations
    assert 0 <= result.probability <= 1
    return result


def assert_matches_brute_force(unknown, counts, move, eligible=None, rules=DEFAULT_RULES):
    result = exact(unknown, counts, move, eligible, rules)
    reference = brute_force_counter_counts(unknown, counts, move, eligible, rules)
    assert (result.total_allocations, result.safe_allocations) == (
        reference.total_allocations,
        reference.safe_allocations,
    )
    return result


def single_closed_form(unknown, counts, single, eligible):
    """P(can beat a single) = 1 - C(N - S, E) / C(N, E).

    S is the number of unseen cards that beat the single and E is how many cards the
    eligible opponents hold together. Their combined cards are a uniformly random
    E-card subset of the N unseen cards, and the move is safe exactly when that subset
    contains none of the S stronger cards.
    """
    n = len(unknown)
    s = sum(1 for card in unknown if beats([card], single))
    e = sum(size for size, flag in zip(counts, eligible) if flag)
    return 1 - Fraction(comb(n - s, e), comb(n, e))


# --- Singles --------------------------------------------------------------------------------


def test_with_everyone_eligible_a_single_is_beaten_for_certain_or_never():
    # Every unseen card sits in some eligible hand, so one stronger unseen card is enough.
    assert assert_matches_brute_force(cards("8S 3C 4D 5H 6S"), (2, 2, 1), cards("7D")).probability == 1
    # 7S is weaker than 7D, and nothing else is stronger.
    assert assert_matches_brute_force(cards("3C 4D 5H 6S 7S"), (2, 2, 1), cards("7D")).probability == 0


@pytest.mark.parametrize("eligible", [(True, False, False), (False, True, True), (True, False, True), (False,) * 3])
def test_single_matches_the_closed_form(eligible):
    result = assert_matches_brute_force(SINGLE_FIXTURE, (3, 4, 2), cards("7D"), eligible)
    assert result.probability == single_closed_form(SINGLE_FIXTURE, (3, 4, 2), cards("7D"), eligible)


def test_single_example_with_one_opponent_passed():
    # E = 3 + 2 = 5 cards with the eligible opponents: P = 1 - C(6, 5) / C(9, 5) = 1 - 6/126 = 20/21.
    assert exact(SINGLE_FIXTURE, (3, 4, 2), cards("7D"), (True, False, True)).probability == Fraction(20, 21)


@pytest.mark.parametrize("seed", range(5))
def test_singles_match_the_closed_form_on_large_random_states(seed):
    rng = random.Random(8000 + seed)
    for _ in range(10):
        single = (rng.randrange(52),)
        unknown = rng.sample(sorted(FULL_DECK - set(single)), rng.randint(0, 39))
        counts = random_composition(rng, len(unknown), 3)
        eligible = tuple(rng.random() < 0.5 for _ in range(3))
        assert exact(unknown, counts, single, eligible).probability == single_closed_form(
            unknown, counts, single, eligible
        )


def test_single_transitions_depend_on_which_suit_an_opponent_receives():
    # Against 7D the unseen 7H wins but the unseen 7S does not. With B unable to respond, the
    # 7H must go to B while the 7S can go anywhere. So (1, 1, 0) has 1 safe assignment, not the
    # multinomial 2: for singles, counts alone do not decide safety, and the DP's per-assignment
    # enumeration is genuinely needed.
    transitions = safe_rank_transitions(cards("7S 7H"), (5, 5, 5), cards("7D"), (True, False, True))
    assert transitions == {(1, 1, 0): 1, (0, 2, 0): 1, (0, 1, 1): 1}


# --- Triples --------------------------------------------------------------------------------


def test_triple_with_exactly_one_possible_counter():
    # The three kings must all land in one hand: sum n(n-1)(n-2) / (N(N-1)(N-2)) = 90/1320 = 3/44.
    result = assert_matches_brute_force(ONE_TRIPLE, (5, 4, 3), cards("5S 5C 5D"))
    n = len(ONE_TRIPLE)
    expected = Fraction(sum(k * (k - 1) * (k - 2) for k in (5, 4, 3)), n * (n - 1) * (n - 2))
    assert result.probability == expected == Fraction(3, 44)


def test_triple_from_four_unseen_cards_of_a_stronger_rank():
    # A hand holds at least three of the four kings either with exactly three (4 choices of the
    # missing king) or with all four; at most one hand can, so the events are disjoint.
    counts = (4, 3, 3)
    result = assert_matches_brute_force(FOUR_KINGS, counts, cards("5S 5C 5D"))
    n = len(FOUR_KINGS)
    ordered = sum(4 * k * (k - 1) * (k - 2) * (n - k) + k * (k - 1) * (k - 2) * (k - 3) for k in counts)
    assert result.probability == Fraction(ordered, n * (n - 1) * (n - 2) * (n - 3)) == Fraction(13, 70)


def test_triple_through_the_full_game_state_api():
    my_hand = cards("5S 5C 5D 9H 2S")
    played = sorted(FULL_DECK - set(my_hand) - set(ONE_TRIPLE))
    result = calculate_counter_probability(my_hand, played, (5, 4, 3), cards("5S 5C 5D"), ALL)
    assert result.move_kind == "triple"
    assert result.probability == Fraction(3, 44)


@pytest.mark.parametrize("seed", range(5))
def test_triple_safety_within_a_rank_depends_only_on_counts(seed):
    # Like pairs (and unlike singles), every transition weight is 0 or the full multinomial.
    rng = random.Random(9000 + seed)
    for _ in range(40):
        triple = random_move(rng, 3)
        rank = rng.randrange(13)
        available = [card for card in range(rank * 4, rank * 4 + 4) if card not in triple]
        rank_cards = sorted(rng.sample(available, rng.randint(0, len(available))))
        eligible = tuple(rng.random() < 0.7 for _ in range(3))
        transitions = safe_rank_transitions(rank_cards, (13, 13, 13), triple, eligible)
        for counts, ways in transitions.items():
            assert ways == factorial(sum(counts)) // (factorial(counts[0]) * factorial(counts[1]) * factorial(counts[2]))


# --- Random agreement with brute force ------------------------------------------------------


def random_composition(rng, total, parts):
    cuts = sorted(rng.randint(0, total) for _ in range(parts - 1))
    bounds = [0, *cuts, total]
    return tuple(high - low for low, high in zip(bounds, bounds[1:]))


def random_move(rng, size):
    rank = rng.randrange(13)
    return tuple(sorted(rank * 4 + suit for suit in rng.sample(range(4), size)))


@pytest.mark.parametrize("size", [1, 3])
@pytest.mark.parametrize("seed", range(15))
def test_random_small_states_match_brute_force(seed, size):
    rng = random.Random(7000 + 100 * size + seed)
    for _ in range(10):
        move = random_move(rng, size)
        available = sorted(FULL_DECK - set(move))
        ranks = {move[0] // 4} | set(rng.sample(range(13), rng.randint(1, 3)))
        pool = [card for card in available if card // 4 in ranks]
        unknown = rng.sample(pool, min(rng.randint(0, 10), len(pool)))
        counts = random_composition(rng, len(unknown), 3)
        eligible = tuple(rng.random() < 0.6 for _ in range(3))
        rules = rng.choice([DEFAULT_RULES, TienLenRules(suit_order=tuple(rng.sample(range(4), 4)))])
        assert_matches_brute_force(unknown, counts, move, eligible, rules)


# --- Monte Carlo, labels and validation -----------------------------------------------------


def test_monte_carlo_agrees_for_a_single_and_a_triple():
    for unknown, counts, move, eligible, seed in [
        (SINGLE_FIXTURE, (3, 4, 2), cards("7D"), (True, False, True), 21),
        (FOUR_KINGS, (4, 3, 3), cards("5S 5C 5D"), None, 22),
    ]:
        value = exact(unknown, counts, move, eligible).probability
        estimate = estimate_counter_probability(unknown, counts, move, eligible, trials=20_000, seed=seed)
        low, high = estimate.wilson_interval(z=4.0)
        assert low <= float(value) <= high


@pytest.mark.parametrize("move, kind", [("7D", "single"), ("7S 7D", "pair"), ("7S 7C 7D", "triple")])
def test_result_reports_the_kind_and_event(move, kind):
    result = exact(cards("3S"), (1, 0, 0), cards(move))
    assert result.move_kind == kind
    assert result.event == result.to_dict()["event"] == f"ordinary_{kind}_counter"


def test_moves_made_of_twos_carry_the_chopping_warning():
    assert TWOS_WARNING in exact(cards("3S"), (1, 0, 0), cards("2C")).limitations
    assert TWOS_WARNING in exact(cards("3S"), (1, 0, 0), cards("2S 2C 2D")).limitations
    assert TWOS_WARNING not in exact(cards("3S"), (1, 0, 0), cards("AH")).limitations


@pytest.mark.parametrize("move", ["7S 8S", "7S 7C 8D", "7S 8S 10S", ""])
def test_cards_that_form_no_combination_are_rejected(move):
    with pytest.raises(ValueError, match="must be a combination"):
        exact(cards("3S"), (1, 0, 0), cards(move))


def test_four_of_a_kind_is_now_a_supported_move():
    # Stage 1D: the engine accepts every combination the tracker recognises.
    assert exact(cards("3S"), (1, 0, 0), cards("7S 7C 7D 7H")).move_kind == "four_of_a_kind"


def test_the_pair_api_still_accepts_only_pairs():
    with pytest.raises(ValueError, match="same rank"):
        calculate_pair_counter_probability_from_unknown(cards("3S"), (1, 0, 0), cards("7D"))
    with pytest.raises(ValueError, match="same rank"):
        calculate_pair_counter_probability_from_unknown(cards("3S"), (1, 0, 0), cards("7S 7C 7D"))
