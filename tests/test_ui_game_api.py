"""The browser page's API: setup, turn-by-turn actions and odds, all through the tracker."""

import json
from fractions import Fraction

import pytest

from core.cards import card_to_str, parse_cards
from games.tien_len.combinations import recognise
from games.tien_len.rules import TienLenRules
from games.tien_len.tracker import GameTracker
from probability.tracker_analysis import counter_probability, counter_report
from ui.game_api import counter_key, game_update, move_report, new_game, settings_info

HAND = "3C 4S 5C 6D 7H 8S 9C 9D 10D JH QS KC 2H".split()  # no 3S
HAND_WITH_3S = "3S 4C 5D 6H 7S 8C 9D 10H JS QC KD AH 2S".split()
HAND_WITH_RUNS = "3S 4C 5D 7S 7C 8S 8D 9S 9H JH QS KC 2H".split()
YOU, LAN, MINH, TUAN = 0, 1, 2, 3


def setup(**changes):
    payload = {
        "hand": HAND,
        "names": ["Lan", "Minh", "Tuan"],
        "clockwise": True,
        "three_spades_rule": False,
        "first_play_3s": False,
        "starter": MINH,
    }
    payload.update(changes)
    return new_game(payload)


def act(game, kind, player, cards=None, observe_only=False):
    action = {"type": kind, "player": player}
    if cards is not None:
        action.update(cards=cards, observe_only=observe_only)
    return game_update({"game": game, "action": action})


def test_new_game_follows_seating_direction_and_starter():
    result = setup()
    view = result["view"]
    assert result["ok"]
    assert view["turn_order"] == [0, 1, 2, 3]
    assert view["order_from_here"] == [MINH, TUAN, YOU, LAN]
    assert view["current"] == MINH and view["can_pass"] is False
    view = setup(clockwise=False, starter=YOU)["view"]
    assert view["turn_order"] == [0, 3, 2, 1] and view["order_from_here"] == [YOU, TUAN, MINH, LAN]


def test_the_starter_is_never_assumed():
    result = setup(starter=None)
    assert not result["ok"] and "who takes the first turn" in result["error"]
    result = setup(hand=HAND_WITH_3S, three_spades_rule=True, starter=None)
    assert result["ok"] and result["view"]["current"] == YOU  # you hold 3S
    result = setup(three_spades_rule=True, starter=TUAN)
    assert result["ok"] and result["view"]["fixed"] == {"3S": TUAN}  # Tuan started, so Tuan holds 3S
    assert not setup(three_spades_rule=True, starter=YOU)["ok"]  # you do not hold 3S


@pytest.mark.parametrize(
    "changes, message",
    [
        (dict(hand=HAND[:12]), "13 cards"),
        (dict(names=["Lan", "Lan", "Tuan"]), "differ"),
        (dict(names=["Lan", "you", "Tuan"]), "differ"),
        (dict(names=["Lan", "Minh"]), "three"),
        (dict(clockwise="yes"), "true or false"),
        (dict(starter=True), "player number"),
        (dict(hand=["XX"] + HAND[1:]), "cannot parse"),
    ],
)
def test_invalid_setups_are_explained(changes, message):
    result = setup(**changes)
    assert not result["ok"] and message in result["error"]


def test_actions_follow_the_turn_order():
    game = setup()["game"]
    result = act(game, "play", MINH, ["5H"])
    assert result["ok"] and result["view"]["current"] == TUAN and result["view"]["table"]["player"] == MINH
    wrong = act(result["game"], "pass", LAN)
    assert not wrong["ok"] and "Tuan's turn" in wrong["error"] and wrong["unsupported"] is False
    result = act(result["game"], "pass", TUAN)
    assert result["view"]["current"] == YOU and result["view"]["players"][TUAN]["passed"]
    result = act(result["game"], "play", YOU, ["9C"])
    view = result["view"]
    assert view["order_from_here"] == [LAN, MINH, TUAN, YOU]  # Tuan passed but keeps their seat
    assert [item["type"] for item in view["history"]] == ["play", "pass", "play"]


def test_unsupported_plays_can_be_recorded_as_observation_only():
    game = setup(starter=YOU)["game"]
    rejected = act(game, "play", YOU, ["3C", "5C"])
    assert not rejected["ok"] and rejected["unsupported"] is True
    recorded = act(game, "play", YOU, ["3C", "5C"], observe_only=True)
    assert recorded["ok"] and recorded["view"]["table"]["verified"] is False


def test_undo_is_resending_a_shorter_record():
    start = setup()
    after = act(start["game"], "play", MINH, ["5H"])
    shorter = dict(after["game"], events=after["game"]["events"][:-1])
    undone = game_update({"game": shorter})
    assert undone["ok"] and undone["view"] == start["view"]


def test_corrupted_records_are_rejected():
    game = setup()["game"]
    game["events"] = [{"type": "pass", "player": MINH}]  # passing on an empty table
    result = game_update({"game": game})
    assert not result["ok"] and "event 1" in result["error"]
    assert not game_update({"game": "nope"})["ok"]
    assert not game_update([])["ok"]
    assert not act(setup()["game"], "jump", MINH)["ok"]


def test_view_reports_reconstruction_and_ownership():
    game = setup(three_spades_rule=True, starter=TUAN)["game"]
    view = act(game, "play", TUAN, ["5H"])["view"]
    tuan = view["players"][TUAN]
    assert tuan["revealed"] == ["5H"] and tuan["known"] == ["3S"]
    assert tuan["unknown_slots"] == 11 and tuan["original_known"] == 2 and tuan["original_hand"] is None
    assert view["played_by"] == {"5H": TUAN}
    assert view["unknown_count"] == 37
    assert {share["id"]: share["exact"] for share in view["ownership"]} == {LAN: "13/37", MINH: "13/37", TUAN: "11/37"}


def test_moves_and_report_match_the_engine():
    after = act(setup()["game"], "play", MINH, ["5H"])
    moves = {" ".join(move["cards"]): move for move in after["view"]["moves"]}
    assert moves["9C 9D"]["kind"] == "pair"
    result = move_report({"game": after["game"], "move": ["9C", "9D"]})
    assert result["ok"]
    report = result["report"]
    assert report["any_now"]["exact"] == moves["9C 9D"]["exact"]
    direct = counter_report(GameTracker.from_dict(after["game"]).state, parse_cards("9C 9D"))
    assert [o["holds"]["exact"] for o in report["opponents"]] == [str(t.holds) for t in direct.per_opponent]
    assert report["playability"] == {
        "status": "not_your_turn", "message": "It is Tuan's turn, so this is hypothetical.", "ends_game": False,
    }
    assert not move_report({"game": after["game"], "move": ["3S"]})["ok"]  # not your card


def test_moves_say_whether_they_beat_the_table():
    led = act(setup(starter=TUAN)["game"], "play", TUAN, ["10H"])  # your turn next, 10H on the table
    view = led["view"]
    assert view["current"] == YOU
    beats = {" ".join(move["cards"]): move["beats_table"] for move in view["moves"]}
    assert beats["9C"] is False and beats["JH"] is True and beats["2H"] is True
    assert beats["9C 9D"] is False  # a pair cannot go on a single
    report = move_report({"game": led["game"], "move": ["9C"]})["report"]
    assert report["playability"]["status"] == "does_not_beat"
    assert report["playability"]["message"] == "This does not beat the table (single 10H), so it cannot be played now."
    playable = move_report({"game": led["game"], "move": ["JH"]})["report"]["playability"]
    assert playable == {"status": "playable", "message": None, "ends_game": False}
    assert all(move["beats_table"] for move in setup(starter=YOU)["view"]["moves"])  # empty table


def test_responses_are_plain_json():
    after = act(setup()["game"], "play", MINH, ["5H"])
    json.dumps(after)
    json.dumps(move_report({"game": after["game"], "move": ["9C", "9D"]}))


# ---- Stage 1D: rules, every combination, categories --------------------------------------------


def test_settings_info_gives_the_python_defaults():
    info = settings_info()
    assert info["ok"] and info["defaults"]["chopping"]["four_of_a_kind_chops_single_two"] is True
    assert [item["key"] for item in info["chopping"]][0] == "enabled" and len(info["chopping"]) == 9


def test_new_games_take_their_rules_from_the_settings_and_keep_them():
    rules = {"suit_order": [3, 2, 1, 0], "same_rank_pairs_compare_by_suit": False,
             "chopping": {"enabled": False}}
    result = setup(rules=rules)
    assert result["ok"]
    saved = result["game"]["setup"]["rules"]
    assert saved["suit_order"] == [3, 2, 1, 0] and saved["chopping"]["enabled"] is False
    assert result["view"]["rules"] == saved
    # The record carries the rules, so the game replays under them whatever the defaults are now.
    assert game_update({"game": result["game"]})["view"]["rules"]["suit_order"] == [3, 2, 1, 0]


@pytest.mark.parametrize(
    "rules, message",
    [
        ({"suit_order": [0, 1, 2]}, "suit_order"),
        ({"suit_order": [0, 0, 1, 2]}, "suit_order"),
        ({"chopping": {"four_pairs_chop_everything": True}}, "unknown chopping"),
        ({"chopping": {"enabled": "yes"}}, "true or false"),
        ("strict", "JSON object"),
    ],
)
def test_invalid_rule_settings_are_explained(rules, message):
    result = setup(rules=rules)
    assert not result["ok"] and message in result["error"]


def test_contradictory_opening_rules_are_rejected_before_play():
    # The first play must include 3S, so the starter holds it: you cannot start without it,
    # and an opponent cannot start while you hold it.
    assert "do not hold it" in setup(first_play_3s=True, starter=YOU)["error"]
    assert "must start" in setup(hand=HAND_WITH_3S, first_play_3s=True, starter=TUAN)["error"]
    result = setup(first_play_3s=True, starter=TUAN)
    assert result["ok"] and result["view"]["fixed"] == {"3S": TUAN}


def test_reports_cover_every_combination_with_categories():
    game = setup(starter=YOU)["game"]  # your lead, so every move is playable
    straight = move_report({"game": game, "move": ["7H", "8S", "9C"]})["report"]
    assert straight["kind"] == "straight" and straight["description"] == "3-card straight 7H 8S 9C"
    assert [c["category"] for c in straight["categories"]] == ["ordinary"]
    assert straight["categories"][0]["label"] == "Stronger straight"
    assert straight["categories"][0]["now"] == straight["any_now"]
    assert Fraction(straight["none_now"]["exact"]) == 1 - Fraction(straight["any_now"]["exact"])
    two = move_report({"game": game, "move": ["2H"]})["report"]
    assert [c["category"] for c in two["categories"]] == [
        "ordinary", "chop_four_of_a_kind", "chop_three_pairs", "chop_four_pairs",
    ]
    parts = [Fraction(c["now"]["exact"]) for c in two["categories"]]
    combined = Fraction(two["any_now"]["exact"])
    assert max(parts) <= combined < sum(parts)  # the categories overlap, so adding them overcounts
    assert combined == counter_probability(GameTracker.from_dict(game).state, parse_cards("2H")).probability
    assert not move_report({"game": game, "move": ["7H", "9C"]})["ok"]  # not a combination


def test_switched_off_chops_are_listed_and_not_counted():
    rules = {"chopping": {"four_of_a_kind_chops_single_two": False, "three_pairs_chop_single_two": False}}
    game = setup(starter=YOU, rules=rules)["game"]
    report = move_report({"game": game, "move": ["2H"]})["report"]
    assert [c["category"] for c in report["categories"]] == ["ordinary", "chop_four_pairs"]
    assert report["switched_off"] == ["Four of a kind (chop)", "Three consecutive pairs (chop)"]


def test_a_move_that_empties_your_hand_is_marked_as_ending_the_game():
    tracker = GameTracker.from_dict(setup(starter=YOU)["game"])
    hand = list(tracker.state.main_hand)
    for card in hand[:-1]:  # play twelve singles in a row while everyone passes
        tracker.play(YOU, [card])
        for opponent in (LAN, MINH, TUAN):
            tracker.pass_turn(opponent)
    report = move_report({"game": tracker.to_dict(), "move": [card_to_str(hand[-1])]})["report"]
    assert report["playability"] == {"status": "playable", "message": None, "ends_game": True}


def test_the_moves_cache_key_follows_the_game_suit_order():
    # With hearts weakest and spades strongest, 9S 9H and 9C 9H differ in strength although their
    # strongest card under the default order is the same (9H). An earlier key used the default order,
    # so the two shared one cached value.
    nines_sh, nines_ch = recognise(parse_cards("9S 9H")), recognise(parse_cards("9C 9H"))
    assert counter_key(nines_sh, TienLenRules(suit_order=(3, 2, 1, 0))) != counter_key(nines_ch, TienLenRules(suit_order=(3, 2, 1, 0)))
    assert counter_key(nines_sh, TienLenRules()) == counter_key(nines_ch, TienLenRules())  # same counters: shared


def test_moves_list_respects_a_custom_suit_order():
    hand = "3C 4S 5C 6D 7H 8S 9S 9C 9H 10D JH QS 2H".split()
    game = setup(hand=hand, starter=YOU, rules={"suit_order": [3, 2, 1, 0]})["game"]
    view = game_update({"game": game})["view"]
    state = GameTracker.from_dict(game).state
    for move in view["moves"]:
        expected = counter_probability(state, parse_cards(" ".join(move["cards"]))).probability
        assert Fraction(move["exact"]) == expected


def test_sequences_in_the_hand_are_listed_without_odds():
    sequences = setup(hand=HAND_WITH_RUNS, starter=YOU)["view"]["sequences"]
    descriptions = [item["description"] for item in sequences]
    assert "3-card straight 3S 4C 5D" in descriptions
    assert "3 consecutive pairs 7S 7C 8S 8D 9S 9H" in descriptions
    assert all("exact" not in item for item in sequences)
