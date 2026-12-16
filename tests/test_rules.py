import pytest

from core.cards import CLUBS, DIAMONDS, HEARTS, SPADES, parse_cards
from games.tien_len.rules import TienLenRules, hand_contains_beating_pair, is_pair, pair_beats, pair_strength


def pair(text):
    return tuple(parse_cards(text))


def test_is_pair():
    assert is_pair(pair("4S 4H"))
    assert is_pair(pair("2D 2C"))
    assert not is_pair(pair("4S 5S"))
    assert not is_pair(pair("4S"))
    assert not is_pair(pair("4S 4C 4D"))
    assert not is_pair((4, 4))  # the same card twice


def test_higher_rank_beats_lower_rank_whatever_the_suits():
    assert pair_beats(pair("5S 5C"), pair("4D 4H"))
    assert pair_beats(pair("2S 2C"), pair("AD AH"))
    assert not pair_beats(pair("4D 4H"), pair("5S 5C"))
    assert not pair_beats(pair("3D 3H"), pair("4S 4C"))


@pytest.mark.parametrize(
    "target, challenger, expected",
    [
        # Of the four cards of a rank, the pair holding the heart wins; so a same-rank
        # counter exists exactly when the target pair does not contain the heart.
        ("4S 4H", "4C 4D", False),
        ("4C 4H", "4S 4D", False),
        ("4D 4H", "4S 4C", False),
        ("4S 4C", "4D 4H", True),
        ("4S 4D", "4C 4H", True),
        ("4C 4D", "4S 4H", True),
    ],
)
def test_same_rank_pairs_compare_by_their_highest_suit(target, challenger, expected):
    assert pair_beats(pair(challenger), pair(target)) is expected


def test_same_rank_comparison_can_be_disabled():
    rules = TienLenRules(same_rank_pairs_compare_by_suit=False)
    assert not pair_beats(pair("4C 4H"), pair("4S 4D"), rules)
    assert pair_beats(pair("5S 5C"), pair("4D 4H"), rules)


def test_custom_suit_order_changes_same_rank_comparisons_only():
    diamonds_strongest = TienLenRules(suit_order=(SPADES, CLUBS, HEARTS, DIAMONDS))
    assert pair_beats(pair("4S 4D"), pair("4C 4H"), diamonds_strongest)
    assert not pair_beats(pair("4C 4H"), pair("4S 4D"), diamonds_strongest)
    assert pair_beats(pair("5S 5C"), pair("4D 4H"), diamonds_strongest)


@pytest.mark.parametrize("order", [(0, 1, 2), (0, 1, 2, 2), (0, 1, 2, 4), (3, 2, 1, 0, 0)])
def test_invalid_suit_orders_are_rejected(order):
    with pytest.raises(ValueError):
        TienLenRules(suit_order=order)


def test_pair_strength_is_rank_then_highest_suit():
    assert pair_strength(pair("4S 4H")) == (1, 3)
    assert pair_strength(pair("KC KD")) == (10, 2)
    hearts_weakest = TienLenRules(suit_order=(HEARTS, SPADES, CLUBS, DIAMONDS))
    assert pair_strength(pair("4S 4H"), hearts_weakest) == (1, 1)


def test_pair_beats_rejects_non_pairs_and_shared_cards():
    with pytest.raises(ValueError):
        pair_beats(pair("4S 5S"), pair("3S 3C"))
    with pytest.raises(ValueError):
        pair_beats(pair("5S 5C"), pair("4S"))
    with pytest.raises(ValueError, match="share"):
        pair_beats(pair("4S 4H"), pair("4S 4C"))


def test_hand_contains_beating_pair():
    fours = pair("4S 4H")
    assert hand_contains_beating_pair(parse_cards("3C 9D KS KH"), fours)
    assert hand_contains_beating_pair(parse_cards("JS JC JD"), fours)
    assert not hand_contains_beating_pair(parse_cards("3C 3D 5S 6S 7S"), fours)  # 3-3 is weaker
    assert not hand_contains_beating_pair(parse_cards("4C 4D"), fours)  # same rank, lower highest suit
    assert not hand_contains_beating_pair([], fours)
    assert hand_contains_beating_pair(parse_cards("4C 4H"), pair("4S 4D"))
