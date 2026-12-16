"""Exact DP results checked against hand-derived values and the brute-force reference."""

import random
from fractions import Fraction
from itertools import permutations
from math import comb, factorial

import pytest

from core.cards import CLUBS, DIAMONDS, FULL_DECK, HEARTS, SPADES, parse_cards
from games.tien_len.rules import DEFAULT_RULES, TienLenRules, pair_beats
from probability.brute_force import brute_force_pair_counter_counts
from probability.pair_probability import (
    PAIR_OF_TWOS_WARNING,
    advance_layer,
    calculate_pair_counter_probability,
    calculate_pair_counter_probability_from_unknown,
    count_total_allocations,
    safe_rank_transitions,
)

FOURS = tuple(parse_cards("4S 4H"))
ALL = (True, True, True)

# Twelve unknown cards in which KS KH is the only pair that can beat 4S 4H:
# 3S 3C is a weaker pair, and every other rank has a single unknown card.
ONE_COUNTER = parse_cards("KS KH 3S 3C 5S 6S 7S 8S 9S 10S JS QS")
# Twelve unknown cards in which KS KH and AS AH are the only possible counters.
TWO_COUNTERS = parse_cards("KS KH AS AH 3S 3C 5S 6S 7S 8S 9S 10S")


def cards(text):
    return parse_cards(text)


def exact(unknown, counts, pair=FOURS, eligible=None, rules=DEFAULT_RULES):
    result = calculate_pair_counter_probability_from_unknown(unknown, counts, pair, eligible, rules)
    assert isinstance(result.total_allocations, int)
    assert isinstance(result.safe_allocations, int)
    assert 0 <= result.safe_allocations <= result.total_allocations
    assert 0 <= result.probability <= 1
    assert result.total_allocations == count_total_allocations(counts)
    return result


def assert_matches_brute_force(unknown, counts, pair=FOURS, eligible=None, rules=DEFAULT_RULES):
    result = exact(unknown, counts, pair, eligible, rules)
    reference = brute_force_pair_counter_counts(unknown, counts, pair, eligible, rules)
    assert (result.total_allocations, result.safe_allocations) == (
        reference.total_allocations,
        reference.safe_allocations,
    )
    return result


def both_cards_together(sizes):
    """P(two specific unknown cards end up in the same hand)."""
    n = sum(sizes)
    return Fraction(sum(k * (k - 1) for k in sizes), n * (n - 1))


def both_pairs_together(sizes):
    """P(two specific 2-card pairs each end up inside a single hand), by counting ordered placements."""
    n = sum(sizes)
    ordered = 0
    for i, k in enumerate(sizes):
        rest = [size - 2 * (j == i) for j, size in enumerate(sizes)]
        ordered += k * (k - 1) * sum(m * (m - 1) for m in rest)
    return Fraction(ordered, n * (n - 1) * (n - 2) * (n - 3))


# --- Test cases from the specification -------------------------------------------------


def test_case_1_two_opponents_with_two_kings_and_two_aces():
    result = assert_matches_brute_force(cards("KS KH AS AH"), (2, 2, 0))
    assert result.total_allocations == 6
    assert result.safe_allocations == 4
    assert result.unsafe_allocations == 2
    assert result.probability == Fraction(1, 3)
    assert result.percentage == pytest.approx(33.3333333333)


def test_case_2_two_opponents_and_six_unknown_cards():
    result = assert_matches_brute_force(cards("3S 3H KS KH AS AH"), (3, 3, 0))
    assert (result.total_allocations, result.safe_allocations, result.unsafe_allocations) == (20, 8, 12)
    assert result.probability == Fraction(3, 5)
    assert result.percentage == pytest.approx(60.0)


def test_case_3_exactly_one_possible_counter_pair():
    result = assert_matches_brute_force(ONE_COUNTER, (5, 4, 3))
    expected = Fraction(comb(5, 2) + comb(4, 2) + comb(3, 2), comb(12, 2))
    assert expected == Fraction(19, 66)
    assert result.probability == expected
    assert result.percentage == pytest.approx(28.787878787)


def test_case_4_two_possible_counter_pairs_are_not_simply_added():
    result = assert_matches_brute_force(TWO_COUNTERS, (5, 4, 3))
    assert result.probability == Fraction(27, 55)
    # Inclusion-exclusion: P(K or A) = P(K) + P(A) - P(K and A).
    p_kings = p_aces = both_cards_together((5, 4, 3))
    p_both = both_pairs_together((5, 4, 3))
    assert p_kings == Fraction(19, 66)
    assert p_both == Fraction(14, 165)
    assert result.probability == p_kings + p_aces - p_both
    assert result.probability < p_kings + p_aces


def test_cases_3_and_4_through_the_full_game_state_api():
    my_hand = cards("4S 4H 9H 2S")
    for unknown, expected in ((ONE_COUNTER, Fraction(19, 66)), (TWO_COUNTERS, Fraction(27, 55))):
        played = sorted(FULL_DECK - set(my_hand) - set(unknown))
        result = calculate_pair_counter_probability(my_hand, played, (5, 4, 3), FOURS, ALL)
        assert result.unknown_cards == tuple(sorted(unknown))
        assert result.probability == expected


# --- The DP transition itself ------------------------------------------------------------


def test_transition_example_from_the_specification():
    # dp[3][2][3][1] = 10; the next rank holds 6S 6C 6H; the proposed pair is a pair of fours.
    transitions = safe_rank_transitions(cards("6S 6C 6H"), (5, 5, 5), FOURS, ALL)
    assert transitions == {(1, 1, 1): 6}
    assert advance_layer({(2, 3, 1): 10}, transitions, (5, 5, 5)) == {(3, 4, 2): 60}


def test_transitions_respect_eligibility():
    # If B may not respond, B can safely receive two or three of the sixes.
    transitions = safe_rank_transitions(cards("6S 6C 6H"), (5, 5, 5), FOURS, (True, False, True))
    assert transitions == {(0, 3, 0): 1, (1, 2, 0): 3, (0, 2, 1): 3, (1, 1, 1): 6}


def test_same_rank_transitions_depend_on_which_suits_are_unknown():
    # Against 4S 4D, the unknown 4C 4H beat it only together; 4C alone or 4H alone is harmless.
    transitions = safe_rank_transitions(cards("4C 4H"), (2, 2, 2), tuple(cards("4S 4D")), ALL)
    assert transitions == {(1, 1, 0): 2, (1, 0, 1): 2, (0, 1, 1): 2}
    # Against 4C 4H, the unknown 4S 4D can never win, so one opponent may hold both.
    transitions = safe_rank_transitions(cards("4S 4D"), (2, 2, 2), tuple(cards("4C 4H")), ALL)
    assert transitions == {(2, 0, 0): 1, (0, 2, 0): 1, (0, 0, 2): 1, (1, 1, 0): 2, (1, 0, 1): 2, (0, 1, 1): 2}


@pytest.mark.parametrize("seed", range(5))
def test_with_supported_rules_safety_within_a_rank_depends_only_on_counts(seed):
    # README section 11: at the proposed pair's rank at most two cards are unknown, so for the
    # rules implemented so far all assignments with the same counts are equally safe, and each
    # transition weight is either 0 or the multinomial k! / (x! y! z!). The DP still enumerates
    # assignments, which stays correct for rule variants where this shortcut would fail.
    rng = random.Random(6000 + seed)
    for _ in range(40):
        pair = random_pair(rng)
        rank = rng.randrange(13)
        rank_cards = sorted(card for card in range(rank * 4, rank * 4 + 4) if card not in pair)
        rank_cards = rng.sample(rank_cards, rng.randint(0, len(rank_cards)))
        eligible = tuple(rng.random() < 0.7 for _ in range(3))
        transitions = safe_rank_transitions(sorted(rank_cards), (13, 13, 13), pair, eligible, random_rules(rng))
        for counts, ways in transitions.items():
            k = sum(counts)
            assert ways == factorial(k) // (factorial(counts[0]) * factorial(counts[1]) * factorial(counts[2]))


def test_advance_layer_merges_states_and_respects_hand_sizes():
    layer = {(1, 0, 0): 2, (0, 1, 0): 3}
    transitions = {(0, 1, 0): 1, (1, 0, 0): 1}
    # (1,0,0)+(0,1,0) and (0,1,0)+(1,0,0) both reach (1,1,0): 2*1 + 3*1 = 5.
    assert advance_layer(layer, transitions, (1, 2, 0)) == {(1, 1, 0): 5, (0, 2, 0): 3}


def test_ranks_without_unknown_cards_are_identity_steps():
    assert safe_rank_transitions((), (5, 4, 3), FOURS, ALL) == {(0, 0, 0): 1}
    result = assert_matches_brute_force(cards("KS KC KD"), (1, 1, 1))
    assert result.probability == 0
    assert result.dp_layer_sizes == (1,) * 14


def test_no_unknown_cards_at_all():
    result = exact([], (0, 0, 0))
    assert (result.total_allocations, result.safe_allocations, result.probability) == (1, 1, 0)


# --- Edge cases ----------------------------------------------------------------------------


def test_no_possible_counter_gives_zero():
    # 2C 2H contains the strongest card in the deck, so no ordinary pair can beat it.
    result = assert_matches_brute_force(cards("2S 2D AS AH KS KH 3S 3C 5S"), (3, 3, 3), pair=tuple(cards("2C 2H")))
    assert result.probability == 0
    assert result.safe_allocations == result.total_allocations
    # No stronger rank appears twice among the unknown cards.
    assert assert_matches_brute_force(cards("3S 3C 3D 5S 6S 7S"), (2, 2, 2)).probability == 0


def test_unavoidable_counter_gives_one():
    result = assert_matches_brute_force(cards("KS KH 5S"), (3, 0, 0))
    assert result.probability == 1
    assert result.safe_allocations == 0


@pytest.mark.parametrize(
    "unknown, counts",
    [
        ("KS KC KD KH", (2, 1, 1)),
        ("KS KC KD KH 5S 6S 7S 8S", (3, 3, 2)),
        ("KS KC KD KH 5S 6S 7S 8S", (1, 1, 6)),
        ("KS KC KD KH 5S 6S 7S 8S", (4, 4, 0)),
    ],
)
def test_four_cards_of_a_stronger_rank_among_eligible_opponents_is_certain(unknown, counts):
    # Pigeonhole principle: four kings in at most three hands puts two kings in one hand.
    assert assert_matches_brute_force(cards(unknown), counts).probability == 1


def test_four_kings_when_one_opponent_cannot_respond():
    # C may not respond. A and B are safe only if each holds at most one king, which forces
    # C's two cards to be kings: C(4,2) * 2 * C(4,2) = 72 safe allocations out of 8!/(3!3!2!) = 560.
    result = assert_matches_brute_force(cards("KS KC KD KH 5S 6S 7S 8S"), (3, 3, 2), eligible=(True, True, False))
    assert (result.total_allocations, result.safe_allocations) == (560, 72)
    assert result.probability == Fraction(61, 70)


def test_same_rank_counters_depend_on_the_suits():
    others = "3S 3C 3D 5S 6S 7S"  # nothing here can beat a pair of 4s
    # 4S 4D can be beaten by 4C 4H, but only if a single opponent holds both.
    weak = assert_matches_brute_force(cards("4C 4H " + others), (3, 3, 2), pair=tuple(cards("4S 4D")))
    assert weak.probability == both_cards_together((3, 3, 2)) == Fraction(1, 4)
    # 4C 4H holds the heart, so the remaining 4S 4D can never beat it.
    strong = assert_matches_brute_force(cards("4S 4D " + others), (3, 3, 2), pair=tuple(cards("4C 4H")))
    assert strong.probability == 0


def test_rule_configuration_changes_same_rank_results():
    others = "3S 3C 3D 5S 6S 7S"
    no_same_rank = TienLenRules(same_rank_pairs_compare_by_suit=False)
    diamonds_strongest = TienLenRules(suit_order=(SPADES, CLUBS, HEARTS, DIAMONDS))
    pair_4s_4d = tuple(cards("4S 4D"))
    pair_4c_4h = tuple(cards("4C 4H"))
    unknown_4c_4h = cards("4C 4H " + others)
    unknown_4s_4d = cards("4S 4D " + others)
    assert assert_matches_brute_force(unknown_4c_4h, (3, 3, 2), pair_4s_4d, rules=no_same_rank).probability == 0
    assert assert_matches_brute_force(unknown_4c_4h, (3, 3, 2), pair_4s_4d, rules=diamonds_strongest).probability == 0
    assert assert_matches_brute_force(
        unknown_4s_4d, (3, 3, 2), pair_4c_4h, rules=diamonds_strongest
    ).probability == Fraction(1, 4)


def test_opponents_with_fewer_than_two_cards_cannot_hold_a_pair():
    assert assert_matches_brute_force(cards("KS KH AS"), (1, 1, 1)).probability == 0
    # Only C (two cards) can hold a pair: C(3,2) = 3 equally likely hands, one of which is KS KH.
    result = assert_matches_brute_force(cards("KS KH AS"), (1, 0, 2))
    assert (result.total_allocations, result.probability) == (3, Fraction(1, 3))


def test_passed_opponents_keep_their_cards_but_cannot_respond():
    # Same twelve cards as test case 3. B's four cards are still dealt, so the denominator
    # stays C(12, 2), but only A and C can supply the counter.
    result = assert_matches_brute_force(ONE_COUNTER, (5, 4, 3), eligible=(True, False, True))
    assert result.probability == Fraction(comb(5, 2) + comb(3, 2), comb(12, 2)) == Fraction(13, 66)
    result = assert_matches_brute_force(ONE_COUNTER, (5, 4, 3), eligible=(False, True, True))
    assert result.probability == Fraction(comb(4, 2) + comb(3, 2), comb(12, 2)) == Fraction(3, 22)


def test_all_opponents_ineligible():
    result = assert_matches_brute_force(TWO_COUNTERS, (5, 4, 3), eligible=(False, False, False))
    assert result.probability == 0
    assert result.safe_allocations == result.total_allocations == 27_720


# --- Large states ----------------------------------------------------------------------------


def test_opening_lead_counts_are_exact_integers():
    assert count_total_allocations((13, 13, 13)) == factorial(39) // factorial(13) ** 3 == 84_478_098_072_866_400
    my_hand = cards("2S 2D 3S 4C 5D 6H 7S 8C 9D 10H JS QC KD")
    result = calculate_pair_counter_probability(my_hand, [], (13, 13, 13), tuple(cards("2S 2D")), ALL)
    # Every other rank is below 2, so only 2C 2H can beat 2S 2D: P = 3 * C(13,2) / C(39,2) = 6/19.
    assert result.total_allocations == 84_478_098_072_866_400
    assert result.probability == both_cards_together((13, 13, 13)) == Fraction(6, 19)
    assert PAIR_OF_TWOS_WARNING in result.limitations


def test_opening_lead_with_three_unknown_cards_of_the_only_stronger_rank():
    # Holding AS AH and 2S, the only counters are pairs from 2C 2D 2H (AC AD loses to AS AH).
    # No counter exists only if the three 2s go to three different hands: (26/38) * (13/37).
    my_hand = cards("AS AH 2S 3C 4D 5H 6S 7C 8D 9H 10S JC QD")
    result = calculate_pair_counter_probability(my_hand, [], (13, 13, 13), tuple(cards("AS AH")), ALL)
    assert result.probability == 1 - Fraction(26, 38) * Fraction(13, 37) == Fraction(534, 703)


def test_any_stronger_rank_with_four_unknown_cards_makes_a_counter_certain():
    # Pigeonhole at the opening lead: 5S 5H with every 6 unknown means some hand holds two 6s.
    my_hand = cards("5S 5H 3S 3C 3D 3H 4S 4C 4D 4H 5C 5D 7S")
    result = calculate_pair_counter_probability(my_hand, [], (13, 13, 13), tuple(cards("5S 5H")), ALL)
    assert result.probability == 1
    assert result.safe_allocations == 0


def test_dp_reproduces_the_multinomial_when_nobody_can_respond():
    # With no eligible opponent every allocation is safe, so the DP alone must count all of them.
    rng = random.Random(4000)
    for counts in [(13, 13, 13), (9, 7, 8), (0, 5, 0), (1, 2, 3)]:
        unknown = rng.sample(sorted(FULL_DECK - set(FOURS)), sum(counts))
        result = exact(unknown, counts, FOURS, (False, False, False))
        expected = factorial(sum(counts)) // (factorial(counts[0]) * factorial(counts[1]) * factorial(counts[2]))
        assert result.safe_allocations == expected


def test_dp_state_count_stays_within_the_bound():
    # c is determined by the ranks processed and by a and b, so dp[r] has at most 14 * 14 entries.
    rng = random.Random(4100)
    for _ in range(5):
        my_hand = rng.sample(range(52), 13)
        ranks = [card // 4 for card in my_hand]
        rank = next((r for r in ranks if ranks.count(r) >= 2), None)
        if rank is None:
            continue
        pair = tuple(card for card in my_hand if card // 4 == rank)[:2]
        result = calculate_pair_counter_probability(my_hand, [], (13, 13, 13), pair, ALL)
        assert len(result.dp_layer_sizes) == 14
        assert max(result.dp_layer_sizes) <= 14 * 14
        assert result.reachable_dp_states <= 14 * 14 * 14


# --- Randomised checks against brute force and structural properties ------------------------


def random_composition(rng, total, parts):
    cuts = sorted(rng.randint(0, total) for _ in range(parts - 1))
    bounds = [0, *cuts, total]
    return tuple(high - low for low, high in zip(bounds, bounds[1:]))


def random_pair(rng, excluded=frozenset()):
    while True:
        rank = rng.randrange(13)
        pair = tuple(sorted(rank * 4 + suit for suit in rng.sample(range(4), 2)))
        if not set(pair) & excluded:
            return pair


def random_unknown(rng, pair, max_unknown, excluded=frozenset()):
    """Unknown cards drawn mostly from a few ranks, so pairs, triples and same-rank counters are common."""
    available = sorted(FULL_DECK - set(pair) - excluded)
    n = rng.randint(0, max_unknown)
    if rng.random() < 0.8:
        ranks = {pair[0] // 4} | set(rng.sample(range(13), rng.randint(1, 3)))
        pool = [card for card in available if card // 4 in ranks]
        return rng.sample(pool, min(n, len(pool)))
    return rng.sample(available, n)


def random_rules(rng):
    return rng.choice(
        [
            DEFAULT_RULES,
            TienLenRules(same_rank_pairs_compare_by_suit=False),
            TienLenRules(suit_order=tuple(rng.sample(range(4), 4))),
        ]
    )


@pytest.mark.parametrize("seed", range(20))
def test_random_small_states_match_brute_force(seed):
    rng = random.Random(seed)
    for _ in range(15):
        pair = random_pair(rng)
        unknown = random_unknown(rng, pair, max_unknown=10)
        counts = random_composition(rng, len(unknown), 3)
        eligible = tuple(rng.random() < 0.7 for _ in range(3))
        assert_matches_brute_force(unknown, counts, pair, eligible, random_rules(rng))


@pytest.mark.parametrize("seed", range(5))
def test_random_states_with_other_numbers_of_opponents_match_brute_force(seed):
    # The probability engine itself is not limited to three opponents.
    rng = random.Random(500 + seed)
    for _ in range(10):
        num_opponents = rng.randint(1, 4)
        pair = random_pair(rng)
        unknown = random_unknown(rng, pair, max_unknown=9)
        counts = random_composition(rng, len(unknown), num_opponents)
        eligible = tuple(rng.random() < 0.7 for _ in range(num_opponents))
        assert_matches_brute_force(unknown, counts, pair, eligible)


@pytest.mark.parametrize("seed", range(5))
def test_relabelling_opponents_does_not_change_the_result(seed):
    rng = random.Random(1000 + seed)
    for max_unknown in (12, 30):
        pair = random_pair(rng)
        unknown = random_unknown(rng, pair, max_unknown)
        counts = random_composition(rng, len(unknown), 3)
        eligible = tuple(rng.random() < 0.6 for _ in range(3))
        baseline = exact(unknown, counts, pair, eligible)
        for order in permutations(range(3)):
            relabelled = exact(unknown, tuple(counts[i] for i in order), pair, tuple(eligible[i] for i in order))
            assert (relabelled.total_allocations, relabelled.safe_allocations) == (
                baseline.total_allocations,
                baseline.safe_allocations,
            )


@pytest.mark.parametrize("seed", range(5))
def test_eligibility_is_monotone_and_obeys_the_union_bound(seed):
    rng = random.Random(2000 + seed)
    for _ in range(8):
        pair = random_pair(rng)
        unknown = random_unknown(rng, pair, max_unknown=20)
        counts = random_composition(rng, len(unknown), 3)
        singles = [exact(unknown, counts, pair, tuple(i == j for j in range(3))).probability for i in range(3)]
        everyone = exact(unknown, counts, pair, ALL).probability
        assert max(singles) <= everyone <= sum(singles)
        assert exact(unknown, counts, pair, (False, False, False)).probability == 0


@pytest.mark.parametrize("seed", range(5))
def test_a_stronger_proposed_pair_is_never_easier_to_beat(seed):
    rng = random.Random(3000 + seed)
    for _ in range(8):
        first = random_pair(rng)
        second = random_pair(rng, excluded=frozenset(first))
        weaker, stronger = (first, second) if pair_beats(second, first) else (second, first)
        unknown = random_unknown(rng, weaker, max_unknown=20, excluded=frozenset(stronger))
        counts = random_composition(rng, len(unknown), 3)
        assert exact(unknown, counts, stronger).probability <= exact(unknown, counts, weaker).probability


# --- Input validation and result shape ------------------------------------------------------


@pytest.mark.parametrize(
    "unknown, counts, pair, eligible, error, message",
    [
        (cards("KS KH"), (1, 1, 1), FOURS, None, ValueError, "add up"),
        (cards("KS KH 4S"), (1, 1, 1), FOURS, None, ValueError, "cannot also be unknown"),
        (cards("KS KH KH"), (1, 1, 1), FOURS, None, ValueError, "duplicate"),
        (cards("KS KH"), (), FOURS, None, ValueError, "at least one opponent"),
        (cards("KS KH"), (3, -1, 0), FOURS, None, ValueError, "negative"),
        (cards("KS KH"), (1, 1, 0), tuple(cards("4S 5S")), None, ValueError, "same rank"),
        (cards("KS KH"), (1, 1, 0), (4, 4), None, ValueError, "duplicate"),
        (cards("KS KH"), (1, 1, 0), tuple(cards("4S 4H 4D")), None, ValueError, "same rank"),
        (cards("KS KH"), (1, 1, 0), FOURS, (True, True), ValueError, "entries"),
        (cards("KS KH"), (1, 1, 0), FOURS, ("yes", True, True), TypeError, "True or False"),
        ([60, 1], (1, 1, 0), FOURS, None, ValueError, "outside"),
    ],
)
def test_invalid_low_level_inputs_are_rejected(unknown, counts, pair, eligible, error, message):
    with pytest.raises(error, match=message):
        calculate_pair_counter_probability_from_unknown(unknown, counts, pair, eligible)


def test_proposed_pair_must_belong_to_the_main_player():
    my_hand = cards("4S 4H 9H 2S")
    played = sorted(FULL_DECK - set(my_hand) - set(ONE_COUNTER))
    with pytest.raises(ValueError, match="must come from my_hand"):
        calculate_pair_counter_probability(my_hand, played, (5, 4, 3), tuple(cards("KS KH")), ALL)
    with pytest.raises(ValueError, match="same rank"):
        calculate_pair_counter_probability(my_hand, played, (5, 4, 3), tuple(cards("4S 9H")), ALL)


def test_result_dictionary_has_the_specified_fields():
    data = exact(cards("KS KH AS AH"), (2, 2, 0)).to_dict()
    for key in (
        "total_allocations",
        "safe_allocations",
        "unsafe_allocations",
        "probability",
        "percentage",
        "event",
        "assumptions",
        "limitations",
    ):
        assert key in data
    assert data["event"] == "ordinary_pair_counter"
    assert data["probability"] == Fraction(1, 3)
    assert any("special chopping" in text.lower() for text in data["limitations"])
    assert any("uniform" in text.lower() for text in data["assumptions"])


def test_only_a_pair_of_twos_carries_the_chopping_warning():
    twos = exact(cards("2C 2H"), (2, 0, 0), pair=tuple(cards("2S 2D")))
    assert twos.probability == 1
    assert PAIR_OF_TWOS_WARNING in twos.limitations
    assert PAIR_OF_TWOS_WARNING not in exact(cards("KS KH AS AH"), (2, 2, 0)).limitations
