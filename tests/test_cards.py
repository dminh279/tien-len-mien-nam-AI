import pytest

from core.cards import (
    DECK_SIZE,
    FULL_DECK,
    card_to_str,
    cards_to_str,
    group_by_rank,
    make_card,
    parse_card,
    parse_cards,
    rank_of,
    suit_of,
    validate_card,
)
from core.validation import validate_cards


def test_encoding_matches_the_specification():
    assert parse_card("3S") == 0
    assert parse_card("3C") == 1
    assert parse_card("3D") == 2
    assert parse_card("3H") == 3
    assert parse_card("4S") == 4
    assert parse_card("10D") == 7 * 4 + 2
    assert parse_card("AS") == 11 * 4
    assert parse_card("2H") == 51
    for card in range(DECK_SIZE):
        assert rank_of(card) == card // 4
        assert suit_of(card) == card % 4


def test_every_card_round_trips_through_text():
    for card in range(DECK_SIZE):
        assert parse_card(card_to_str(card)) == card


@pytest.mark.parametrize("text", ["3S", "4H", "10D", "KC", "2H"])
def test_formatting_examples_from_the_specification(text):
    assert card_to_str(parse_card(text)) == text


def test_parser_accepts_aliases_lower_case_and_symbols():
    assert parse_card("10d") == parse_card("TD") == parse_card("td") == parse_card("10♦")
    assert parse_card("k♣") == parse_card("KC")
    assert parse_card(" 4h ") == parse_card("4H")


@pytest.mark.parametrize("text", ["", "4", "S4", "1S", "11H", "4X", "44S", "10", "ZZ", "4SS"])
def test_parser_rejects_malformed_cards(text):
    with pytest.raises(ValueError):
        parse_card(text)


def test_parse_cards_splits_on_spaces_and_commas_and_keeps_duplicates():
    assert parse_cards("4S 4H,10D ,  KC") == [parse_card(text) for text in ("4S", "4H", "10D", "KC")]
    assert parse_cards("4S 4S") == [4, 4]
    assert parse_cards("") == []


def test_integer_order_is_single_card_strength_with_default_suits():
    weakest_to_strongest = [parse_card(text) for text in ("3S", "3H", "4S", "KH", "AS", "2S", "2C", "2D", "2H")]
    assert weakest_to_strongest == sorted(weakest_to_strongest)


@pytest.mark.parametrize("bad", [True, False, 1.0, "4S", None])
def test_validate_card_rejects_non_integers(bad):
    with pytest.raises(TypeError):
        validate_card(bad)


@pytest.mark.parametrize("bad", [-1, 52, 100])
def test_validate_card_rejects_out_of_range_ids(bad):
    with pytest.raises(ValueError):
        validate_card(bad)


def test_make_card_rejects_bad_indices():
    assert make_card(12, 3) == 51
    with pytest.raises(ValueError):
        make_card(13, 0)
    with pytest.raises(ValueError):
        make_card(0, 4)


def test_group_by_rank():
    groups = group_by_rank(parse_cards("KH 3S KS 2D"))
    assert len(groups) == 13
    assert groups[0] == (parse_card("3S"),)
    assert groups[10] == (parse_card("KS"), parse_card("KH"))
    assert groups[12] == (parse_card("2D"),)
    assert all(group == () for rank, group in enumerate(groups) if rank not in (0, 10, 12))


def test_validate_cards_sorts_and_rejects_duplicates_and_strings():
    assert validate_cards([51, 0, 7], "cards") == (0, 7, 51)
    with pytest.raises(ValueError, match="duplicate"):
        validate_cards([4, 5, 4], "cards")
    with pytest.raises(TypeError):
        validate_cards("4S 4H", "cards")
    with pytest.raises(ValueError, match="my_hand"):
        validate_cards([60], "my_hand")


def test_full_deck_and_formatting():
    assert FULL_DECK == frozenset(range(52))
    assert cards_to_str([0, 51]) == "3S 2H"
