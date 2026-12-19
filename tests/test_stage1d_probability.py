"""Stage 1D: four of a kind, straights, consecutive pairs, chopping and the unified counter event."""

import random
from dataclasses import replace
from fractions import Fraction
from itertools import combinations
from math import comb

import pytest

from core.cards import parse_card, parse_cards
from games.tien_len.combinations import (
    CHOP_FOUR_OF_A_KIND,
    CHOP_FOUR_PAIRS,
    CHOP_THREE_PAIRS,
    CONSECUTIVE_PAIRS,
    COUNTER_CATEGORIES,
    DEFAULT_CHOPPING,
    ORDINARY,
    STRAIGHT,
    ChoppingRules,
    Combination,
    counter_category,
    recognise,
)
from games.tien_len.rules import TienLenRules
from probability.brute_force import brute_force_counter_counts, hand_counter_categories
from probability.counter_probability import (
    calculate_counter_breakdown_from_unknown,
    calculate_counter_probability_from_unknown,
    solve_counter,
)
from probability.counters import LAST_SEQUENCE_RANK, analyse_rank, counter_profile, run_combination
from probability.monte_carlo import estimate_counter_probability
from probability.query import CounterQuery

ALL_OFF = ChoppingRules(**{name: False for name in ChoppingRules.__dataclass_fields__})


def only(**relations):
    """Chopping with exactly the given relations switched on."""
    return replace(ALL_OFF, enabled=True, **relations)


def cards(text):
    return tuple(parse_cards(text))


def exact(unknown, counts, move, chopping=DEFAULT_CHOPPING, **options):
    return calculate_counter_probability_from_unknown(cards(unknown), counts, cards(move), chopping=chopping, **options)


def checked(unknown, counts, move, chopping=DEFAULT_CHOPPING, **options):
    """The DP with and without its streak optimisations, and the brute force, must agree exactly."""
    query = CounterQuery(cards(unknown), counts, cards(move), chopping=chopping, **options)
    fast, raw = solve_counter(query), solve_counter(query, normalise=False)
    brute = brute_force_counter_counts(cards(unknown), counts, cards(move), chopping=chopping, **options)
    for result in (fast, raw):
        assert (result.total_allocations, result.safe_allocations) == (brute.total_allocations, brute.safe_allocations)
    return fast


# ---- the specification's fixtures --------------------------------------------------------------


def test_fixture_a_one_possible_four_of_a_kind():
    unknown, counts = "KS KC KD KH 5S 7D", (4, 2, 0)
    result = checked(unknown, counts, "2H", only(four_of_a_kind_chops_single_two=True))
    assert (result.total_allocations, result.unsafe_allocations, result.safe_allocations) == (15, 1, 14)
    assert result.probability == Fraction(1, 15)
    assert checked(unknown, counts, "2H").probability == Fraction(1, 15)  # the defaults agree
    switched_off = replace(DEFAULT_CHOPPING, four_of_a_kind_chops_single_two=False)
    assert checked(unknown, counts, "2H", switched_off).probability == 0
    assert checked(unknown, counts, "2H", chopping=None).probability == 0  # ordinary only: nothing beats 2H


def test_fixture_b_same_rank_straight_comparison():
    result = checked("7H 8D 9H 3C", (3, 1, 0), "7S 8C 9D")
    assert (result.total_allocations, result.unsafe_allocations) == (4, 1)
    assert result.probability == Fraction(1, 4)
    assert checked("7H 8D 9S 3C", (3, 1, 0), "7S 8C 9D").probability == 0  # 9S is weaker than 9D


def test_fixture_c_three_consecutive_pairs():
    result = checked("7S 7H 8S 8H 9S 9H 3C JD", (6, 2, 0), "2H", only(three_pairs_chop_single_two=True))
    assert (result.total_allocations, result.unsafe_allocations) == (28, 1)
    assert result.probability == Fraction(1, 28)


def test_fixture_d_overlapping_pair_lengths():
    unknown, counts = "5S 5H 6S 6H 7S 7H 8S 8H 3C JD", (8, 2, 0)
    breakdown = calculate_counter_breakdown_from_unknown(cards(unknown), counts, cards("2H"), chopping=DEFAULT_CHOPPING)
    assert breakdown.any.total_allocations == 45
    assert breakdown.by_category[CHOP_THREE_PAIRS].probability == Fraction(11, 45)
    assert breakdown.by_category[CHOP_FOUR_PAIRS].probability == Fraction(1, 45)
    assert breakdown.any.probability == Fraction(11, 45)  # four pairs contain three pairs: not 12/45
    assert breakdown.none == Fraction(34, 45)
    no_three = checked(unknown, counts, "2H", replace(DEFAULT_CHOPPING, three_pairs_chop_single_two=False))
    assert no_three.probability == Fraction(1, 45)


def test_fixture_e_four_of_a_kind_and_consecutive_pairs_overlap():
    unknown, counts = "7S 7C 7D 7H 8S 8H 9S 9H 3C JD", (8, 2, 0)
    rules = only(four_of_a_kind_chops_single_two=True, three_pairs_chop_single_two=True)
    breakdown = calculate_counter_breakdown_from_unknown(cards(unknown), counts, cards("2H"), chopping=rules)
    quads = breakdown.by_category[CHOP_FOUR_OF_A_KIND].probability
    pairs = breakdown.by_category[CHOP_THREE_PAIRS].probability
    assert (breakdown.any.total_allocations, quads, pairs) == (45, Fraction(15, 45), Fraction(15, 45))
    assert breakdown.any.probability == Fraction(29, 45)
    assert quads + pairs - breakdown.any.probability == Fraction(1, 45)  # both at once
    brute = brute_force_counter_counts(cards(unknown), counts, cards("2H"), chopping=rules)
    assert brute.category_probability(CHOP_FOUR_OF_A_KIND, CHOP_THREE_PAIRS) == Fraction(1, 45)
    assert brute.probability == Fraction(29, 45)


# ---- four of a kind ------------------------------------------------------------------------


@pytest.mark.parametrize("chopping", [None, DEFAULT_CHOPPING])
def test_four_of_a_kind_closed_form(chopping):
    # The kings are the only possible stronger four of a kind; every other unknown card has its own
    # rank, so no consecutive pairs can chop the move either. Different opponents holding all four
    # kings are mutually exclusive events, so the probabilities add.
    unknown, counts = "KS KC KD KH 3C 4D 6H 8S 9C JD QH AS 2C", (5, 4, 4)
    result = exact(unknown, counts, "7S 7C 7D 7H", chopping)
    assert result.probability == sum(Fraction(comb(n, 4), comb(13, 4)) for n in counts) == Fraction(7, 715)


def test_weaker_four_of_a_kind_is_not_a_counter():
    assert checked("4S 4C 4D 4H 9S", (4, 1, 0), "7S 7C 7D 7H").probability == 0


def test_four_pairs_chop_four_of_a_kind_when_enabled():
    unknown, counts = "3S 3C 4S 4C 5S 5C 6S 6C", (8, 0, 0)
    assert checked(unknown, counts, "7S 7C 7D 7H").probability == 1
    assert checked(unknown, counts, "7S 7C 7D 7H", replace(DEFAULT_CHOPPING, four_pairs_chop_four_of_a_kind=False)).probability == 0


def test_fixed_owner_completes_four_of_a_kind():
    # A is known to hold KH; KS KC KD are genuinely unknown. A holds four kings only if all three go to A.
    result = checked("KS KC KD KH 3C 4D 6H", (4, 3, 0), "7S 7C 7D 7H", chopping=None, fixed_owners={parse_card("KH"): 0})
    assert (result.total_allocations, result.unsafe_allocations) == (comb(6, 3), 1)


def test_an_opponent_with_fewer_than_four_cards_cannot_hold_four_of_a_kind():
    assert checked("KS KC KD KH 5S", (3, 2, 0), "2H", only(four_of_a_kind_chops_single_two=True)).probability == 0


# ---- straights -------------------------------------------------------------------------------


def test_a_missing_rank_breaks_a_straight():
    assert checked("6C 7C 9C", (3, 0, 0), "3S 4S 5S").probability == 0
    assert checked("6C 7C 8C", (3, 0, 0), "3S 4S 5S").probability == 1


def test_twos_never_extend_a_straight():
    assert checked("KH AH 2H", (3, 0, 0), "QS KS AS").probability == 0
    assert checked("QH KH AH", (3, 0, 0), "QS KS AS").probability == 1


def test_a_longer_run_contains_a_shorter_counter():
    # 3C 4C 5C 6C contains 4C 5C 6C, whose top 6C beats 6S under the default suit order.
    assert checked("3C 4C 5C 6C", (4, 0, 0), "4S 5S 6S").probability == 1
    # With clubs below spades every three-card part is weaker: tops 5C (lower rank) and 6C < 6S.
    clubs_weakest = TienLenRules(suit_order=(1, 0, 2, 3))
    assert checked("3C 4C 5C 6C", (4, 0, 0), "4S 5S 6S", rules=clubs_weakest).probability == 0


def test_the_best_card_at_the_top_rank_is_used():
    assert checked("7C 8C 9S 9H", (4, 0, 0), "7S 8D 9D").probability == 1  # top 9H beats 9D
    assert checked("7C 8C 9S 9C", (4, 0, 0), "7S 8D 9D").probability == 0  # 9S and 9C do not


def test_custom_suit_order_changes_straight_comparisons():
    hearts_weakest = TienLenRules(suit_order=(3, 0, 1, 2))
    assert checked("7H 8D 9H 3C", (3, 1, 0), "7S 8C 9D", rules=hearts_weakest).probability == 0
    assert checked("7H 8D 9S 3C", (3, 1, 0), "7S 8C 9D", rules=TienLenRules(suit_order=(2, 1, 3, 0))).probability == Fraction(1, 4)


def test_fixed_owner_completes_a_straight():
    # A holds 7H for certain and two more cards; only 8D with 9C completes a stronger straight.
    result = checked("7H 8D 9C 3C 4D", (3, 2, 0), "6S 7S 8S", fixed_owners={parse_card("7H"): 0})
    assert (result.total_allocations, result.unsafe_allocations) == (6, 1)


@pytest.mark.parametrize(
    "move, unknown, counts",
    [
        ("3S 4S 5S", "4C 5C 6D 7D 8H 9H 3H 10C", (4, 3, 1)),
        ("3S 4S 5S 6S 7S", "4C 5C 6D 7D 8H 9H 3H 10C JD", (5, 4, 0)),
        ("5S 6S 7S 8S 9S 10S JS", "5C 6D 7D 8H 9H 10C JD QS KH", (7, 2, 0)),
    ],
)
def test_straights_of_several_lengths_match_brute_force(move, unknown, counts):
    checked(unknown, counts, move)


# ---- consecutive pairs -----------------------------------------------------------------------


THREE_PAIRS = only(three_pairs_chop_single_two=True)


def test_three_or_four_cards_at_a_rank_count_as_a_pair():
    assert checked("5S 5C 5D 6S 6C 7S 7C", (7, 0, 0), "2H", THREE_PAIRS).probability == 1
    assert checked("5S 5C 5D 5H 6S 6C 7S 7C", (8, 0, 0), "2H", THREE_PAIRS).probability == 1


def test_a_missing_pair_breaks_consecutive_pairs():
    assert checked("5S 5C 6S 7S 7C 8S 8C", (7, 0, 0), "2H", THREE_PAIRS).probability == 0


def test_twos_never_join_consecutive_pairs():
    assert checked("KS KC AS AC 2S 2C", (6, 0, 0), "2H", THREE_PAIRS).probability == 0
    assert checked("QS QC KS KC AS AC", (6, 0, 0), "2H", THREE_PAIRS).probability == 1


def test_fixed_owner_completes_consecutive_pairs():
    result = checked("7S 7H 8S 8H 9S 9H 3C JD", (6, 2, 0), "2H", THREE_PAIRS, fixed_owners={parse_card("8H"): 0})
    assert (result.total_allocations, result.unsafe_allocations) == (comb(7, 5), 1)


def test_ordinary_consecutive_pairs_compare_the_top_pair():
    move = "4S 4C 5S 5C 6S 6C"
    assert checked("4D 4H 5D 5H 6D 6H", (6, 0, 0), move).probability == 1  # top pair 6D 6H beats 6S 6C
    assert checked("3D 3H 4D 4H 5D 5H", (6, 0, 0), move).probability == 0  # top rank 5 is lower
    assert checked("7D 7H 8D 8H 9D 9H 10D 10H", (8, 0, 0), "4S 4C 5S 5C 6S 6C 7S 7C").probability == 1


def test_four_of_a_kind_and_four_pairs_chop_three_pairs():
    move = "4S 4C 5S 5C 6S 6C"
    assert checked("9S 9C 9D 9H", (4, 0, 0), move).probability == 1
    assert checked("9S 9C 9D 9H", (4, 0, 0), move, replace(DEFAULT_CHOPPING, four_of_a_kind_chops_three_pairs=False)).probability == 0
    # These four pairs contain only weaker three pairs (tops 5 and 6 against J), so only the chop counts.
    weak_four_pairs, high_move = "3S 3C 4S 4C 5S 5C 6S 6C", "9S 9C 10S 10C JS JC"
    assert checked(weak_four_pairs, (8, 0, 0), high_move).probability == 1
    assert checked(weak_four_pairs, (8, 0, 0), high_move, replace(DEFAULT_CHOPPING, four_pairs_chop_three_pairs=False)).probability == 0
    # Stronger four pairs also contain an ordinary stronger three pairs, so switching the chop off changes nothing.
    strong = checked("8S 8C 9S 9C 10S 10C JS JC", (8, 0, 0), move, replace(DEFAULT_CHOPPING, four_pairs_chop_three_pairs=False))
    assert strong.probability == 1


def test_an_opponent_with_fewer_than_six_cards_cannot_hold_three_pairs():
    assert checked("7S 7H 8S 8H 9S 9H", (5, 1, 0), "2H", THREE_PAIRS).probability == 0


def test_pairs_of_twos_are_chopped_by_four_of_a_kind_and_four_pairs():
    move = "2S 2C"
    assert checked("9S 9C 9D 9H 3C", (5, 0, 0), move).probability == 1
    assert checked("9S 9C 9D 9H 3C", (5, 0, 0), move, replace(DEFAULT_CHOPPING, four_of_a_kind_chops_pair_of_twos=False)).probability == 0
    assert checked("2D 2H 3C", (3, 0, 0), move).probability == 1  # an ordinary higher pair of 2s


# ---- masks, the denominator and overlaps -------------------------------------------------------


def test_ineligible_opponents_keep_their_cards():
    unknown, counts, move = "7S 7C 7D 7H 8S 8H 9S 9H 3C JD", (5, 5, 0), "2H"
    everyone = checked(unknown, counts, move)
    only_first = checked(unknown, counts, move, eligible_opponents=(True, False, False))
    assert everyone.total_allocations == only_first.total_allocations
    assert only_first.probability <= everyone.probability


def test_all_opponents_ineligible_means_no_counter():
    result = checked("7S 7C 7D 7H 8S 8H 9S 9H 3C JD", (5, 5, 0), "2H", eligible_opponents=(False, False, False))
    assert result.probability == 0 and result.total_allocations == comb(10, 5)


def test_individual_targets():
    unknown, counts, move = "7S 7C 7D 7H 8S 8H 9S 9H 3C JD", (5, 5, 0), "2H"
    first = checked(unknown, counts, move, target_opponents=(True, False, False))
    second = checked(unknown, counts, move, target_opponents=(False, True, False))
    anyone = checked(unknown, counts, move)
    assert max(first.probability, second.probability) <= anyone.probability <= first.probability + second.probability


def test_chop_eligibility_can_differ_from_ordinary_eligibility():
    # The engine keeps the two masks apart; the tracker always passes the same mask. Nothing beats
    # 2H in ordinary play, so only a four of a kind counts, and only for the chop-eligible opponent.
    unknown, counts = "9S 9C 9D 9H 3C 4D 5H 6S JD QC", (5, 5, 0)
    one_may_chop = checked(unknown, counts, "2H", chop_eligible_opponents=(False, True, False))
    assert one_may_chop.probability == Fraction(comb(6, 1), comb(10, 5))  # B holds all four nines
    both_may_chop = checked(unknown, counts, "2H")
    assert both_may_chop.probability == 2 * one_may_chop.probability  # mutually exclusive


def test_the_denominator_does_not_depend_on_the_move_or_the_rules():
    unknown, counts, fixed = "7S 7C 7D 7H 8S 8H 9S 9H 3C JD", (4, 3, 3), {parse_card("3C"): 2}
    totals = {
        exact(unknown, counts, move, chopping, fixed_owners=fixed).total_allocations
        for move in ("2H", "4S 4C", "4C 5C 6C", "10S 10C 10D 10H", "4S 4C 5S 5C 6S 6C")
        for chopping in (None, DEFAULT_CHOPPING, ALL_OFF, THREE_PAIRS)
    }
    assert totals == {comb(9, 4) * comb(5, 3)}


def test_categories_are_reported_and_restricted():
    result = exact("5S 5H 6S 6H 7S 7H 8S 8H 3C JD", (8, 2, 0), "2H")
    assert result.categories == (ORDINARY, CHOP_FOUR_OF_A_KIND, CHOP_THREE_PAIRS, CHOP_FOUR_PAIRS)
    assert exact("5S 5H 6S 6H 7S 7H 8S 8H 3C JD", (8, 2, 0), "7D").categories == (ORDINARY,)
    assert exact("5S 5H 6S 6H 7S 7H 8S 8H 3C JD", (8, 2, 0), "2H", chopping=None).event == "ordinary_single_counter"
    with pytest.raises(ValueError, match="unknown counter categories"):
        exact("3C", (1, 0, 0), "2H", categories=["chop_five_pairs"])


def test_streak_optimisations_never_change_results_on_a_full_deck_state():
    hand = cards("3S 4S 5S 6S 7C 8C 9C 10H JH QH 2H 2D KS")
    unknown = sorted(set(range(52)) - set(hand))
    for move in ("2H", "2D 2H", "7C 8C 9C", "3S 4S 5S 6S 7C"):
        query = CounterQuery(unknown, (13, 13, 13), cards(move), chopping=DEFAULT_CHOPPING)
        fast, raw = solve_counter(query), solve_counter(query, normalise=False)
        assert fast.safe_allocations == raw.safe_allocations
        assert fast.reachable_dp_states <= raw.reachable_dp_states


def test_every_final_streak_is_zero_so_one_final_state_remains():
    # 2s are dealt last and can never extend a sequence, so all streaks end at 0. The DP still
    # adds up every final state whose counts match; this records why there is exactly one.
    query = CounterQuery(cards("5S 5H 6S 6H 7S 7H 8S 8H 3C JD"), (8, 2, 0), cards("2H"), chopping=DEFAULT_CHOPPING)
    assert solve_counter(query, normalise=False).dp_layer_sizes[-1] == 1


# ---- the predicates agree with the rule functions ----------------------------------------------


def test_stand_in_lower_cards_never_change_a_sequence_decision():
    # The DP judges a run by its top-rank cards only. Check that against counter_category for
    # random real lower cards, many targets and both sequence kinds.
    rng = random.Random(7)
    targets = [recognise(cards(text)) for text in (
        "7S 8C 9D", "3S 4S 5S 6S", "2H", "2D 2H", "4S 4C 5S 5C 6S 6C", "9S 9C 9D 9H", "QS QC KS KC AS AC",
    )]
    for _ in range(400):
        kind = rng.choice([STRAIGHT, CONSECUTIVE_PAIRS])
        per_rank = 1 if kind == STRAIGHT else 2
        length = rng.randint(3, 6)
        end = rng.randint(length - 1, LAST_SEQUENCE_RANK)
        top = [end * 4 + s for s in rng.sample(range(4), per_rank)]
        lower = [r * 4 + s for r in range(end - length + 1, end) for s in rng.sample(range(4), per_rank)]
        real = Combination(kind, tuple(sorted(lower + top)))
        stand_in = run_combination(kind, length, end, top)
        assert recognise(real.cards) == real
        for target in targets:
            for chopping in (DEFAULT_CHOPPING, ALL_OFF, THREE_PAIRS):
                if set(real.cards) & set(target.cards):
                    continue
                assert counter_category(real, target, chopping=chopping) == counter_category(stand_in, target, chopping=chopping)


def test_same_rank_predicates_match_whole_hand_enumeration():
    target = recognise(cards("7D"))
    profile = counter_profile(target, TienLenRules(), DEFAULT_CHOPPING, None)
    for rank in range(13):
        rank_cards = tuple(card for card in range(rank * 4, rank * 4 + 4) if card not in target.cards)
        analysis = analyse_rank(rank, rank_cards, profile)
        for mask in range(1 << len(rank_cards)):
            held = [card for bit, card in enumerate(rank_cards) if mask >> bit & 1]
            assert analysis.same_rank[mask] == hand_counter_categories(held, target, chopping=DEFAULT_CHOPPING)


# ---- randomised cross-validation against brute force ------------------------------------------


def _combinations_in(hand):
    found = []
    for size in range(1, min(len(hand), 8) + 1):
        for subset in combinations(sorted(hand), size):
            combination = recognise(subset)
            if combination is not None:
                found.append(combination)
    return found


def random_state(rng):
    """A small random state whose allocations brute force can enumerate quickly.

    Cards come from a narrow window of ranks (plus 2s), so pairs, four of a kind,
    straights and consecutive pairs all occur; the move is chosen by kind first so
    that 2s, sequences and four of a kind are common targets.
    """
    low = rng.randint(0, 8)
    ranks = list(range(low, min(low + rng.randint(3, 5), 12))) + ([12] if rng.random() < 0.6 else [])
    pool = [rank * 4 + suit for rank in ranks for suit in range(4)]
    rng.shuffle(pool)
    size = rng.randint(7, 11)
    unknown, rest = sorted(pool[:size]), pool[size:]
    by_kind = {}
    for combination in _combinations_in(rest[:10]) or [recognise([rest[0]])]:
        by_kind.setdefault((combination.kind, combination.top_rank == 12), []).append(combination)
    move = rng.choice(by_kind[rng.choice(sorted(by_kind))])
    num_opponents = rng.choice([2, 3, 3])
    while True:
        cuts = sorted(rng.randint(0, size) for _ in range(num_opponents - 1))
        counts = [b - a for a, b in zip([0] + cuts, cuts + [size])]
        if max(counts) <= size - 2 or rng.random() < 0.2:
            break
    fixed = {}
    for card in rng.sample(unknown, rng.randint(0, 2)):
        owner = rng.randrange(num_opponents)
        if sum(1 for o in fixed.values() if o == owner) < counts[owner]:
            fixed[card] = owner
    flags = lambda: tuple(rng.random() < 0.75 for _ in range(num_opponents))  # noqa: E731
    chopping = None if rng.random() < 0.15 else ChoppingRules(**{
        name: (rng.random() < 0.8) for name in ChoppingRules.__dataclass_fields__
    })
    suits = list(range(4))
    rng.shuffle(suits)
    rules = TienLenRules(suit_order=tuple(suits), same_rank_pairs_compare_by_suit=rng.random() < 0.7)
    return dict(
        unknown_cards=unknown, opponent_card_counts=counts, proposed_move=move.cards,
        eligible_opponents=flags(), target_opponents=flags(),
        chop_eligible_opponents=None if rng.random() < 0.7 else flags(),
        fixed_owners=fixed, chopping=chopping, rules=rules,
    )


def random_sequence_state(rng):
    """Like ``random_state`` but aimed at the streak DP: one big hand, dense ranks, multi-rank or 2s targets."""
    state = random_state(rng)
    low = rng.randint(0, 8)
    ranks = list(range(low, min(low + rng.randint(3, 5), 12)))
    pool = [rank * 4 + suit for rank in ranks for suit in range(4)] + rng.sample(range(48, 52), 2)
    rng.shuffle(pool)
    size = rng.randint(8, 11)
    unknown, rest = sorted(pool[:size]), [card for card in range(52) if card not in pool[:size]]
    wanted = [c for c in _combinations_in([card for card in rest if card // 4 in ranks or card >= 48][:12])
              if c.kind in (STRAIGHT, CONSECUTIVE_PAIRS, "four_of_a_kind") or c.top_rank == 12]
    move = rng.choice(wanted) if wanted else recognise([next(card for card in range(51, 47, -1) if card in rest)])
    small = rng.randint(1, 3)
    counts = [size - small, small] if rng.random() < 0.5 else [size - small, small - small // 2, small // 2]
    state.update(unknown_cards=unknown, opponent_card_counts=counts, proposed_move=move.cards,
                 fixed_owners={}, eligible_opponents=None, chop_eligible_opponents=None,
                 target_opponents=tuple(rng.random() < 0.8 for _ in counts))
    if rng.random() < 0.5:
        state["fixed_owners"] = {rng.choice(unknown): 0}
    return state


@pytest.mark.parametrize("seed", range(150))
def test_random_states_match_brute_force(seed):
    _compare_with_brute_force(random_state(random.Random(seed)))


@pytest.mark.parametrize("seed", range(100))
def test_random_sequence_states_match_brute_force(seed):
    _compare_with_brute_force(random_sequence_state(random.Random(1000 + seed)))


def _compare_with_brute_force(state):
    query = CounterQuery(**state)
    fast, raw = solve_counter(query), solve_counter(query, normalise=False)
    brute = brute_force_counter_counts(**state)
    assert fast.total_allocations == raw.total_allocations == brute.total_allocations
    assert fast.safe_allocations == raw.safe_allocations == brute.safe_allocations
    # Each category on its own, from a separate DP run, against the brute-force joint counts.
    for category in fast.categories:
        alone = solve_counter(CounterQuery(**state, categories=[category]))
        assert alone.probability == brute.category_probability(category)
    assert set(fast.categories) <= set(COUNTER_CATEGORIES)


def test_monte_carlo_agrees_with_the_exact_value_on_full_deck_states():
    hand = cards("3S 4S 5S 6S 7C 8C 9C 10H JH QH 2H 2D KS")
    unknown = sorted(set(range(52)) - set(hand))
    for move, seed in (("2H", 11), ("3S 4S 5S 6S 7C", 12)):
        result = calculate_counter_probability_from_unknown(unknown, (13, 13, 13), cards(move), chopping=DEFAULT_CHOPPING)
        estimate = estimate_counter_probability(
            unknown, (13, 13, 13), cards(move), chopping=DEFAULT_CHOPPING, trials=3000, seed=seed
        )
        low, high = estimate.wilson_interval(z=3.5)
        assert low <= float(result.probability) <= high
