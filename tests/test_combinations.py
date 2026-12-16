import pytest

from core.cards import parse_cards
from games.tien_len.combinations import (
    CONSECUTIVE_PAIRS,
    FOUR_OF_A_KIND,
    STRAIGHT,
    ChoppingRules,
    chops,
    ordinary_beats,
    recognise,
)
from games.tien_len.rules import PAIR, SINGLE, TRIPLE


def combo(text):
    result = recognise(parse_cards(text))
    assert result is not None, text
    return result


@pytest.mark.parametrize(
    "text, kind",
    [
        ("7D", SINGLE),
        ("7S 7D", PAIR),
        ("7S 7D 7H", TRIPLE),
        ("7S 7C 7D 7H", FOUR_OF_A_KIND),
        ("3S 4D 5H", STRAIGHT),
        ("10S JC QD KH AS", STRAIGHT),
        ("QS KC AD", STRAIGHT),
        ("3S 3C 4D 4H 5S 5C", CONSECUTIVE_PAIRS),
        ("8S 8C 9D 9H 10S 10C JD JH", CONSECUTIVE_PAIRS),
    ],
)
def test_recognised_combinations(text, kind):
    assert combo(text).kind == kind


@pytest.mark.parametrize(
    "text",
    [
        "",
        "3S 4D",  # a straight needs three cards
        "3S 5D 6H",  # ranks not consecutive
        "KS AD 2H",  # 2s never join a straight
        "AS 2D 3H",
        "3S 3C 4D 4H",  # consecutive pairs need three pairs
        "3S 3C 4D 4H 5S",
        "3S 3C 3D 4H 4S 4C",  # two triples are not a combination
        "QS QC KD KH AS AC 2S 2C",
    ],
)
def test_unrecognised_combinations(text):
    assert recognise(parse_cards(text)) is None


def test_ordinary_comparisons():
    assert ordinary_beats(combo("4S 5D 6H"), combo("3S 4D 5H"))
    assert ordinary_beats(combo("3S 4D 5H"), combo("3C 4C 5D"))  # same ranks: 5H beats 5D
    assert not ordinary_beats(combo("3C 4C 5D"), combo("3S 4D 5H"))
    assert not ordinary_beats(combo("4S 5D 6H 7C"), combo("3S 4D 5H"))  # different length
    assert ordinary_beats(combo("8S 8C 8D 8H"), combo("5S 5C 5D 5H"))
    assert ordinary_beats(combo("4S 4C 5D 5H 6S 6H"), combo("3S 3C 4D 4H 5S 5C"))
    assert not ordinary_beats(combo("KS KH"), combo("3S"))  # different kind
    # Singles, pairs and triples follow rules.beats exactly, so tracker and engine agree.
    assert ordinary_beats(combo("7H"), combo("7D"))
    assert not ordinary_beats(combo("7S 7D"), combo("7C 7H"))


def test_default_chopping_relations():
    single_two, pair_of_twos = combo("2S"), combo("2C 2D")
    three_pairs = combo("3S 3C 4D 4H 5S 5C")
    quads = combo("9S 9C 9D 9H")
    four_pairs = combo("JS JC QD QH KS KC AD AH")
    assert chops(three_pairs, single_two)
    assert not chops(three_pairs, pair_of_twos)
    assert chops(quads, single_two) and chops(quads, pair_of_twos) and chops(quads, three_pairs)
    assert chops(four_pairs, single_two) and chops(four_pairs, pair_of_twos)
    assert chops(four_pairs, quads) and chops(four_pairs, three_pairs)
    assert not chops(quads, combo("AS"))  # only 2s and special combinations can be chopped
    assert not chops(three_pairs, combo("KS KC KD"))


def test_chopping_relations_can_be_switched_off():
    assert not chops(combo("3S 3C 4D 4H 5S 5C"), combo("2S"), ChoppingRules(enabled=False))
    no_quads_on_pairs = ChoppingRules(four_of_a_kind_chops_pair_of_twos=False)
    assert not chops(combo("9S 9C 9D 9H"), combo("2S 2C"), no_quads_on_pairs)
    assert chops(combo("9S 9C 9D 9H"), combo("2S"), no_quads_on_pairs)


def test_descriptions():
    assert combo("3S 3C 4D 4H 5S 5C").describe() == "3 consecutive pairs 3S 3C 4D 4H 5S 5C"
    assert combo("3S 4D 5H").describe() == "3-card straight 3S 4D 5H"
    assert combo("9S 9C 9D 9H").describe() == "four of a kind 9S 9C 9D 9H"
    assert combo("7D").describe() == "single 7D"
