import pytest

from core.cards import FULL_DECK, parse_cards
from games.tien_len.game_state import make_player_view

# A consistent late-game state: 4 cards in my hand, 12 unknown, 36 played.
MY_HAND = parse_cards("4S 4H 9H 2S")
UNKNOWN = parse_cards("KS KH 3S 3C 5S 6S 7S 8S 9S 10S JS QS")
PLAYED = sorted(FULL_DECK - set(MY_HAND) - set(UNKNOWN))
ALL = (True, True, True)


def test_unknown_cards_are_deck_minus_hand_minus_played():
    view = make_player_view(MY_HAND, PLAYED, (5, 4, 3), ALL)
    assert view.unknown_cards == tuple(sorted(UNKNOWN))
    assert view.my_hand == tuple(sorted(MY_HAND))
    assert len(view.played_cards) == 36
    assert view.opponent_card_counts == (5, 4, 3)


def test_start_of_game_is_valid():
    view = make_player_view(list(range(13)), [], (13, 13, 13), ALL)
    assert len(view.unknown_cards) == 39


def test_opponents_who_have_finished_are_allowed():
    view = make_player_view(MY_HAND, PLAYED, (7, 5, 0), (True, True, False))
    assert view.opponent_card_counts == (7, 5, 0)


@pytest.mark.parametrize(
    "changes, error, message",
    [
        (dict(my_hand=MY_HAND + [52]), ValueError, "outside"),
        (dict(my_hand=MY_HAND + [True]), TypeError, "integers"),
        (dict(my_hand=MY_HAND + [MY_HAND[0]]), ValueError, "duplicate"),
        (dict(played_cards=PLAYED + [PLAYED[0]]), ValueError, "duplicate"),
        (dict(played_cards=PLAYED + [MY_HAND[0]]), ValueError, "both"),
        (dict(opponent_card_counts=(5, 4, 4)), ValueError, "inconsistent"),
        (dict(opponent_card_counts=(5, 4, 2)), ValueError, "inconsistent"),
        (dict(opponent_card_counts=(5, 4, -1)), ValueError, "negative"),
        (dict(opponent_card_counts=(5, 7)), ValueError, "3 opponents"),
        (dict(opponent_card_counts=(5, 4, 3, 0)), ValueError, "3 opponents"),
        (dict(opponent_card_counts=(5.0, 4, 3)), TypeError, "integer"),
        (dict(eligible_opponents=(True, False)), ValueError, "entries"),
        (dict(eligible_opponents=(1, 0, 1)), TypeError, "True or False"),
    ],
)
def test_invalid_states_are_rejected(changes, error, message):
    arguments = dict(my_hand=MY_HAND, played_cards=PLAYED, opponent_card_counts=(5, 4, 3), eligible_opponents=ALL)
    arguments.update(changes)
    with pytest.raises(error, match=message):
        make_player_view(**arguments)


def test_hand_larger_than_a_deal_is_impossible():
    with pytest.raises(ValueError, match="dealt only 13"):
        make_player_view(list(range(14)), [], (13, 13, 12), ALL)


def test_opponent_with_more_than_thirteen_cards_is_impossible():
    with pytest.raises(ValueError, match="cannot hold 14"):
        make_player_view(list(range(12)), [], (14, 13, 13), ALL)


def test_game_with_no_opponent_cards_left_is_over():
    with pytest.raises(ValueError, match="already over"):
        make_player_view(list(range(13)), list(range(13, 52)), (0, 0, 0), ALL)


def test_empty_hand_is_rejected():
    with pytest.raises(ValueError, match="empty"):
        make_player_view([], list(range(13)), (13, 13, 13), ALL)
