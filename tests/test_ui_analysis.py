import json

import pytest

from core.cards import parse_cards
from probability.counter_probability import calculate_counter_probability
from ui.analysis import analyse_position

HAND = "4S 4H 7D 9C JS JH KD 2C".split()
PLAYED = "3S 3C 3D 3H 5S 5C 6D 6H 8S 8C 10D 10H JC QH QS QC AS AD 2S 2D".split()
ALL = [True, True, True]


def position(**changes):
    payload = {"my_hand": HAND, "played": PLAYED, "opponent_card_counts": [9, 7, 8], "eligible_opponents": ALL}
    payload.update(changes)
    return payload


def by_cards(result):
    return {" ".join(move["cards"]): move for move in result["moves"]}


def test_every_single_pair_and_triple_in_the_hand_is_analysed():
    result = analyse_position(position())
    assert result["ok"] is True
    assert result["unknown_count"] == 24
    assert [move["kind"] for move in result["moves"]] == ["single"] * 8 + ["pair"] * 2
    moves = by_cards(result)
    assert moves["4S 4H"]["probability"] == "11651881/11685817"
    assert moves["JS JH"]["probability"] == "1046/1265"
    assert moves["JS JH"]["total_allocations"] == "8,413,788,240"
    assert moves["JS JH"]["twos_warning"] is None
    # Everyone may respond and 2H is unseen, so every single can certainly be beaten.
    assert {moves[card]["probability"] for card in HAND} == {"1"}


def test_passed_opponents_change_the_answer():
    moves = by_cards(analyse_position(position(eligible_opponents=[True, False, True])))
    assert moves["JS JH"]["probability"] == "461/690"
    # Only 2H beats 2C; the eligible opponents hold 17 of the 24 unseen cards.
    assert moves["2C"]["probability"] == "17/24"


def test_response_is_plain_json():
    json.dumps(analyse_position(position()))  # fractions and big integers are sent as strings


def test_moves_sharing_a_strength_key_get_the_engines_own_answer():
    # Three 7s give three pairs and a triple; 7S 7H and 7C 7H share one calculation.
    hand = "7S 7C 7H 8H 9D 10S JS QH KD AC 2C 3S 5D".split()
    result = analyse_position(
        {"my_hand": hand, "played": [], "opponent_card_counts": [13, 13, 13], "eligible_opponents": ALL}
    )
    groups = [move for move in result["moves"] if move["kind"] != "single"]
    assert [" ".join(move["cards"]) for move in groups] == ["7S 7C", "7S 7H", "7C 7H", "7S 7C 7H"]
    for move in groups:
        direct = calculate_counter_probability(
            parse_cards(" ".join(hand)), [], (13, 13, 13), parse_cards(" ".join(move["cards"])), (True, True, True)
        )
        assert move["probability"] == str(direct.probability)
        assert move["kind"] == direct.move_kind
    assert 0 < float(by_cards(result)["7S 7C"]["percentage"]) < 100


def test_moves_made_of_twos_carry_the_chopping_warning():
    hand = "2S 2D 3S 4C 5D 6H 7S 8C 9D 10H JS QC KD".split()
    moves = by_cards(
        analyse_position({"my_hand": hand, "played": [], "opponent_card_counts": [13, 13, 13], "eligible_opponents": ALL})
    )
    assert moves["2S 2D"]["probability"] == "6/19"
    assert moves["2S 2D"]["total_allocations"] == "84,478,098,072,866,400"
    assert "2s can also be chopped" in moves["2S 2D"]["twos_warning"]
    assert moves["2D"]["twos_warning"] is not None
    assert moves["KD"]["twos_warning"] is None


def test_hand_without_pairs_lists_only_singles():
    hand = "3S 5D 7S 9C JS KD 2C".split()
    played = sorted(set(PLAYED) - set(hand))  # 19 cards, since 3S is in the hand
    result = analyse_position(
        {"my_hand": hand, "played": played, "opponent_card_counts": [9, 9, 8], "eligible_opponents": ALL}
    )
    assert result["ok"]
    assert [move["kind"] for move in result["moves"]] == ["single"] * 7


@pytest.mark.parametrize(
    "payload, message",
    [
        (position(opponent_card_counts=[9, 7, 7]), "inconsistent"),
        (position(my_hand=HAND + ["XX"]), "cannot parse"),
        (position(my_hand="4S 4H"), "list of card names"),
        (position(eligible_opponents=[1, 1, 1]), "True or False"),
        (position(opponent_card_counts=None), "sequence"),
        (position(my_hand=[]), "empty"),
        ([], "JSON object"),
    ],
)
def test_invalid_positions_return_a_message_instead_of_raising(payload, message):
    result = analyse_position(payload)
    assert result["ok"] is False
    assert message in result["error"]
