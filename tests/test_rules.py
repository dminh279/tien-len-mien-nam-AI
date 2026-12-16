import pytest

from core.cards import CLUBS, DIAMONDS, HEARTS, SPADES, parse_cards
from games.tien_len.rules import (
    PAIR,
    SINGLE,
    TRIPLE,
    TienLenRules,
    beats,
    hand_contains_beating_move,
    is_pair,
    move_strength,
    same_rank_kind,
)


def cards(text):
    return tuple(parse_cards(text))


@pytest.mark.parametrize(
    "text, kind",
    [
        ("7D", SINGLE),
        ("4S 4H", PAIR),
        ("2D 2C", PAIR),
        ("KS KC KH", TRIPLE),
        ("4S 5S", None),
        ("4S 4C 5D", None),
        ("4S 4C 4D 4H", None),
        ("", None),
    ],
)
def test_same_rank_kind(text, kind):
    assert same_rank_kind(cards(text)) == kind


def test_is_pair():
    assert is_pair(cards("4S 4H"))
    assert not is_pair(cards("4S"))
    assert not is_pair(cards("4S 4C 4D"))
    assert not is_pair((4, 4))  # the same card twice


def test_singles_compare_by_rank_then_suit():
    assert beats(cards("8S"), cards("7H"))  # a higher rank wins whatever the suit
    assert beats(cards("2S"), cards("AH"))
    assert beats(cards("7H"), cards("7D"))  # same rank: the stronger suit wins
    assert not beats(cards("7S"), cards("7C"))
    assert not beats(cards("3H"), cards("4S"))


def test_higher_pair_beats_lower_pair_whatever_the_suits():
    assert beats(cards("5S 5C"), cards("4D 4H"))
    assert beats(cards("2S 2C"), cards("AD AH"))
    assert not beats(cards("4D 4H"), cards("5S 5C"))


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
    assert beats(cards(challenger), cards(target)) is expected


def test_triples_compare_by_rank():
    assert beats(cards("5S 5C 5D"), cards("4S 4C 4H"))
    assert not beats(cards("4S 4C 4H"), cards("5S 5C 5D"))
    with pytest.raises(ValueError, match="share"):
        beats(cards("5S 5C 5D"), cards("5S 5C 5H"))  # two triples of one rank always share a card


def test_different_kinds_never_beat_each_other():
    assert not beats(cards("KS KH"), cards("3S"))
    assert not beats(cards("2H"), cards("3S 3C"))
    assert not beats(cards("AS AC AD"), cards("3S 3C"))


def test_same_rank_pair_comparison_can_be_disabled_without_affecting_singles():
    rules = TienLenRules(same_rank_pairs_compare_by_suit=False)
    assert not beats(cards("4C 4H"), cards("4S 4D"), rules)
    assert beats(cards("5S 5C"), cards("4D 4H"), rules)
    assert beats(cards("7H"), cards("7D"), rules)


def test_custom_suit_order_changes_same_rank_comparisons_only():
    diamonds_strongest = TienLenRules(suit_order=(SPADES, CLUBS, HEARTS, DIAMONDS))
    assert beats(cards("4S 4D"), cards("4C 4H"), diamonds_strongest)
    assert not beats(cards("4C 4H"), cards("4S 4D"), diamonds_strongest)
    assert beats(cards("7D"), cards("7H"), diamonds_strongest)
    assert beats(cards("5S 5C"), cards("4D 4H"), diamonds_strongest)


@pytest.mark.parametrize("order", [(0, 1, 2), (0, 1, 2, 2), (0, 1, 2, 4), (3, 2, 1, 0, 0)])
def test_invalid_suit_orders_are_rejected(order):
    with pytest.raises(ValueError):
        TienLenRules(suit_order=order)


def test_move_strength_is_rank_then_highest_suit():
    assert move_strength(cards("4S 4H")) == (1, 3)
    assert move_strength(cards("KC KD")) == (10, 2)
    assert move_strength(cards("7D")) == (4, 2)
    assert move_strength(cards("9S 9C 9H")) == (6, 3)
    hearts_weakest = TienLenRules(suit_order=(HEARTS, SPADES, CLUBS, DIAMONDS))
    assert move_strength(cards("4S 4H"), hearts_weakest) == (1, 1)


@pytest.mark.parametrize("bad", ["4S 5S", "4S 4C 4D 4H", ""])
def test_other_combinations_are_rejected(bad):
    with pytest.raises(ValueError, match="single, a pair or a triple"):
        beats(cards(bad), cards("3S"))
    with pytest.raises(ValueError, match="single, a pair or a triple"):
        move_strength(cards(bad))


def test_shared_cards_are_impossible():
    with pytest.raises(ValueError, match="share"):
        beats(cards("4S 4H"), cards("4S 4C"))
    with pytest.raises(ValueError, match="share"):
        beats(cards("7D"), cards("7D"))


def test_hand_contains_beating_move():
    fours = cards("4S 4H")
    assert hand_contains_beating_move(cards("3C 9D KS KH"), fours)
    assert hand_contains_beating_move(cards("JS JC JD"), fours)
    assert not hand_contains_beating_move(cards("3C 3D 5S 6S 7S"), fours)  # 3-3 is weaker
    assert not hand_contains_beating_move(cards("4C 4D"), fours)  # same rank, lower highest suit
    assert not hand_contains_beating_move([], fours)
    assert hand_contains_beating_move(cards("3S 7H"), cards("7D"))
    assert not hand_contains_beating_move(cards("3S 7S 7C"), cards("7D"))
    assert hand_contains_beating_move(cards("9S 9C 9D 3S"), cards("8S 8C 8D"))
    assert not hand_contains_beating_move(cards("9S 9C KD KH 2S"), cards("8S 8C 8D"))
