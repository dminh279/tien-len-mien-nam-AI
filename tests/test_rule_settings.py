"""Stage 1D.5: rule settings, their validation and persistence, and the tracker and engine obeying them."""

import json
from dataclasses import replace

import pytest

from core.cards import parse_cards
from games.tien_len.combinations import DEFAULT_CHOPPING
from games.tien_len.rules import TienLenRules
from games.tien_len.tracker import (
    THREE_OF_SPADES,
    GameRules,
    GameSetup,
    GameTracker,
    TrackerError,
    UnsupportedRuleError,
    rules_from_dict,
    rules_to_dict,
)
from main import main as one_off_main
from probability.tracker_analysis import counter_probability, counter_report, playability
from track import main as track_main

HAND = parse_cards("3C 4S 5C 6D 7H 8S 9C 9D 10D JH QS KC 2H")  # no 3S
HAND_WITH_3S = parse_cards("3S 4C 5D 6H 7S 8C 9D 10H JS QC KD AH 2S")
NO_ACES = parse_cards("3S 4C 5D 6H 7S 8C 9D 10H JS QC KD 2S 2C")  # an opponent may hold all four aces
YOU, A, B, C = 0, 1, 2, 3
NAMES = ("You", "A", "B", "C")
CUSTOM = GameRules(
    comparison=TienLenRules(suit_order=(3, 2, 1, 0), same_rank_pairs_compare_by_suit=False),
    chopping=replace(DEFAULT_CHOPPING, four_of_a_kind_chops_single_two=False),
)


def cards(text):
    return tuple(parse_cards(text))


def game(hand=HAND, rules=None, starter=YOU):
    return GameTracker(GameSetup.create(hand, starting_player_id=starter, rules=rules, player_names=NAMES))


# ---- the rules object -------------------------------------------------------------------------


def test_rules_round_trip_through_json():
    data = json.loads(json.dumps(rules_to_dict(CUSTOM)))
    assert rules_from_dict(data) == CUSTOM
    assert rules_from_dict(rules_to_dict(GameRules())) == GameRules()


@pytest.mark.parametrize(
    "change, message",
    [
        (dict(suit_order=[0, 1, 2]), "suit_order"),
        (dict(suit_order=[0, 1, 1, 3]), "suit_order"),
        (dict(suit_order=[0, 1, 2, True]), "suit"),
        (dict(same_rank_pairs_compare_by_suit="yes"), "true or false"),
        (dict(chopping={"enabled": True, "fives_chop_everything": True}), "unknown chopping"),
        (dict(chopping=["enabled"]), "JSON object"),
    ],
)
def test_invalid_rules_are_rejected_with_a_reason(change, message):
    with pytest.raises(TrackerError, match=message):
        rules_from_dict({**rules_to_dict(GameRules()), **change})


def test_missing_rule_fields_are_reported():
    data = rules_to_dict(GameRules())
    del data["three_of_spades_starts"]
    with pytest.raises(TrackerError, match="missing"):
        rules_from_dict(data)


# ---- opening rules: contradictions and deductions ----------------------------------------------


def test_the_first_play_rule_implies_the_starter_holds_three_of_spades():
    rules = GameRules(first_play_must_include_three_of_spades=True)
    with pytest.raises(TrackerError, match="do not hold it"):
        GameSetup.create(HAND, starting_player_id=YOU, rules=rules)  # you could never open with 3S
    with pytest.raises(TrackerError, match="must start"):
        GameSetup.create(HAND_WITH_3S, starting_player_id=B, rules=rules)  # B could never open with your 3S
    setup = GameSetup.create(HAND, starting_player_id=B, rules=rules)
    assert setup.original_owner_facts[THREE_OF_SPADES] == B  # a hard fact, as under the 3S-starts rule
    assert GameSetup.create(HAND_WITH_3S, rules=rules).starting_player_id == YOU  # worked out, not assumed


def test_the_three_of_spades_starts_rule_still_behaves_as_before():
    rules = GameRules(three_of_spades_starts=True)
    with pytest.raises(TrackerError, match="must start"):
        GameSetup.create(HAND_WITH_3S, starting_player_id=A, rules=rules)
    assert GameSetup.create(HAND, starting_player_id=C, rules=rules).original_owner_facts[THREE_OF_SPADES] == C
    with pytest.raises(TrackerError, match="first turn"):
        GameSetup.create(HAND, rules=GameRules())  # no rule decides: the starter must be given


# ---- saved games keep their rules ----------------------------------------------------------------


def custom_game():
    tracker = game(rules=CUSTOM)
    tracker.play(YOU, cards("3C"))
    tracker.play(A, cards("4D"))
    return tracker


def test_save_and_load_preserve_the_rules_and_the_analysis():
    tracker = custom_game()
    loaded = GameTracker.from_json(tracker.to_json())
    assert loaded.setup.rules == CUSTOM
    move = cards("2H")
    assert counter_probability(loaded.state, move).probability == counter_probability(tracker.state, move).probability
    # Hearts are the weakest suit in the saved rules, so any other 2 beats 2H there; under the
    # default rules nothing beats 2H in ordinary play. The saved rules really are the ones in use.
    assert counter_probability(loaded.state, move).probability == 1
    default = game()
    default.play(YOU, cards("3C"))
    default.play(A, cards("4D"))
    assert counter_probability(default.state, move).probability < 1


def test_the_custom_suit_order_drives_legality():
    # Hearts are the weakest suit here and spades the strongest.
    tracker = custom_game()  # 4D is on the table
    with pytest.raises(TrackerError, match="does not beat"):
        tracker.play(B, cards("4H"))
    tracker.play(B, cards("4C"))  # clubs beat diamonds in this order
    assert tracker.state.table.player_id == B


def test_a_chop_is_legal_only_when_its_rule_is_on_and_undo_restores_the_position():
    for allowed in (True, False):
        rules = GameRules(chopping=replace(DEFAULT_CHOPPING, four_of_a_kind_chops_single_two=allowed))
        tracker = game(NO_ACES, rules)
        tracker.play(YOU, cards("2S"))
        if allowed:
            tracker.play(A, cards("AS AC AD AH"))
            assert tracker.state.table.combination.kind == "four_of_a_kind"
            tracker.undo()
            assert tracker.state.table.player_id == YOU and tracker.state.current_player_id == A
            assert tracker.replay() == tracker.state
        else:
            with pytest.raises(UnsupportedRuleError):
                tracker.play(A, cards("AS AC AD AH"))
            assert len(tracker.events) == 1  # nothing was recorded


def test_the_engine_counts_only_the_chops_the_game_allows():
    switched_off = GameRules(chopping=replace(DEFAULT_CHOPPING, four_of_a_kind_chops_pair_of_twos=False))
    with_quads = counter_probability(game(NO_ACES).state, cards("2S 2C"))
    without = counter_probability(game(NO_ACES, switched_off).state, cards("2S 2C"))
    assert "chop_four_of_a_kind" in with_quads.categories and "chop_four_of_a_kind" not in without.categories
    assert without.probability < with_quads.probability
    assert without.total_allocations == with_quads.total_allocations  # the denominator never moves
    no_chops = counter_probability(game(NO_ACES, GameRules(chopping=replace(DEFAULT_CHOPPING, enabled=False))).state, cards("2S 2C"))
    assert no_chops.categories == ("ordinary",)


# ---- playability and the analysis leaving the game alone ----------------------------------------


def test_playability_distinguishes_every_situation():
    tracker = game(HAND_WITH_3S, GameRules(three_of_spades_starts=True, first_play_must_include_three_of_spades=True))
    state = tracker.state
    assert playability(state, cards("4C")).status == "opening_rule"
    assert playability(state, cards("3S")).status == "playable"
    tracker.play(YOU, cards("3S"))
    assert playability(tracker.state, cards("4C")).status == "not_your_turn"
    tracker.play(A, cards("5S"))
    for player in (B, C):
        tracker.pass_turn(player)
    assert tracker.state.current_player_id == YOU
    assert playability(tracker.state, cards("4C")).status == "does_not_beat"
    assert playability(tracker.state, cards("7S 8C 9D")).status == "does_not_beat"
    assert playability(tracker.state, cards("6H")).status == "playable"


def test_analysis_never_changes_the_game():
    tracker = custom_game()
    before_state, before_events = tracker.state, tracker.events
    counter_report(tracker.state, cards("9C 9D"))
    counter_report(tracker.state, cards("5C 6D 7H"))  # a straight
    playability(tracker.state, cards("2H"))
    assert tracker.state == before_state and tracker.events == before_events


# ---- the command lines ------------------------------------------------------------------------


def run_tracker(commands, argv):
    lines = iter(commands)
    output = []
    code = track_main(list(argv), ask=lambda prompt: next(lines), write=output.append)
    return code, "\n".join(output)


def test_track_uses_a_rules_file_and_prints_the_rules(tmp_path):
    rules_file = tmp_path / "rules.json"
    rules_file.write_text(json.dumps({"suit_order": [3, 2, 1, 0], "chopping": {"enabled": False}}), encoding="utf-8")
    hand = "3S 4C 5D 7S 7C 8S 8D 9S 9H JH QS KC 2H"
    code, out = run_tracker(["rules", "analyse 2H", "quit"], ["--hand", hand, "--start", "You", "--rules", str(rules_file)])
    assert code == 0
    assert "Suit order (weakest first): H < D < C < S" in out
    assert "Allow chopping (special combinations may beat 2s and other chops): off" in out
    assert "Four of a kind (chop)" not in out.split("If you play 2H")[1].split("Not counted")[0]
    assert "Not counted, because this game's rules switch them off" in out


def test_a_bad_rules_file_is_explained(tmp_path):
    rules_file = tmp_path / "rules.json"
    rules_file.write_text(json.dumps({"suit_order": [0, 0, 1, 2]}), encoding="utf-8")
    code, out = run_tracker([], ["--hand", "3S 4C 5D 7S 7C 8S 8D 9S 9H JH QS KC 2H", "--start", "You", "--rules", str(rules_file)])
    assert code == 2 and "suit_order" in out


def test_analyse_in_the_tracker_covers_sequences_and_chops():
    hand = "3S 4C 5D 7S 7C 8S 8D 9S 9H JH QS KC 2H"
    code, out = run_tracker(["analyse 7S 7C 8S 8D 9S 9H", "analyse 3S 4C 5D", "quit"], ["--hand", hand, "--start", "You"])
    assert code == 0
    assert "If you play 7S 7C 8S 8D 9S 9H (3 consecutive pairs) now:" in out
    assert "Four consecutive pairs (chop)" in out and "These kinds of counter overlap" in out
    assert "If you play 3S 4C 5D (3-card straight) now:" in out and "Stronger straight" in out


def test_main_counts_chops_only_when_asked(capsys):
    args = ["--unknown", "7S 7C 7D 7H 8S 8H 9S 9H 3C JD", "--opponents", "8", "2", "0", "--move", "2H"]
    assert one_off_main(args) == 0
    assert "Exact probability: 0" in capsys.readouterr().out
    assert one_off_main(args + ["--chopping"]) == 0
    assert "Exact probability: 29/45" in capsys.readouterr().out
