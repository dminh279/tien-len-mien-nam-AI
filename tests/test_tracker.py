"""Stage 1B: turn progression, ownership, reconstruction, undo, replay and saving."""

import json

import pytest

from core.cards import parse_cards
from games.tien_len.combinations import ChoppingRules
from games.tien_len.tracker import (
    CARDS_PER_PLAYER,
    THREE_OF_SPADES,
    GameRules,
    GameSetup,
    GameTracker,
    HandReconstruction,
    IllegalActionError,
    Pass,
    Play,
    TrackerError,
    UnsupportedRuleError,
    initial_state,
    turn_order_from_seating,
)

HAND = parse_cards("3S 4C 5D 6H 7S 8C 9D 10H JS QC KD AH 2S")  # holds 3S
HAND_WITHOUT_3S = parse_cards("4S 5C 6D 7H 8S 9C 10D JH QS KC AD 2H 3C")
NAMES = ("You", "A", "B", "C")
YOU, A, B, C = 0, 1, 2, 3


def cards(text):
    return tuple(parse_cards(text))


def new_tracker(hand=HAND, order=(0, 1, 2, 3), start=YOU, rules=None):
    setup = GameSetup.create(hand, turn_order=order, starting_player_id=start, rules=rules or GameRules(),
                             player_names=NAMES)
    return GameTracker(setup)


def unseen(hand=HAND):
    """Cards not in the main player's hand, lowest first."""
    return [card for card in range(52) if card not in hand]


# --- Turn progression -----------------------------------------------------------------------


@pytest.mark.parametrize("start", [YOU, A, B, C])
def test_turns_follow_the_cyclic_order_from_any_starting_player(start):
    tracker = new_tracker(start=start)
    tracker.play(start, cards("3S") if start == YOU else cards("3C"))
    seen = []
    for _ in range(3):
        seen.append(tracker.state.current_player_id)
        tracker.pass_turn(tracker.state.current_player_id)
    assert seen == [(start + step) % 4 for step in (1, 2, 3)]  # wraps around after the last seat
    state = tracker.state
    assert (state.current_player_id, state.table, state.round_number) == (start, None, 2)


def test_a_different_cyclic_order():
    tracker = new_tracker(order=(0, 3, 1, 2), start=B)
    tracker.play(B, cards("3C"))
    seen = []
    for _ in range(3):
        seen.append(tracker.state.current_player_id)
        tracker.pass_turn(tracker.state.current_player_id)
    assert seen == [YOU, C, A]


def test_seating_and_direction_give_one_cyclic_order():
    assert turn_order_from_seating((0, 1, 2, 3)) == (0, 1, 2, 3)
    assert turn_order_from_seating((0, 1, 2, 3), clockwise=False) == (0, 3, 2, 1)


def test_pass_lockout_example_from_the_specification():
    # A plays 4S, B passes, C plays 8D, you pass, A passes: C wins the round and leads.
    tracker = new_tracker(start=A)
    tracker.play(A, cards("4S"))
    tracker.pass_turn(B)
    tracker.play(C, cards("8D"))
    state = tracker.state
    assert state.current_player_id == YOU  # B is skipped: C's play does not bring B back
    assert state.passed == {B} and state.table.player_id == C
    with pytest.raises(IllegalActionError, match="turn"):
        tracker.pass_turn(B)
    tracker.pass_turn(YOU)
    tracker.pass_turn(A)
    state = tracker.state
    assert (state.round_number, state.current_player_id, state.table, state.passed) == (2, C, None, frozenset())
    assert all(state.may_respond(player) for player in (YOU, A, B, C))


def test_round_leader_is_the_latest_successful_player():
    tracker = new_tracker(start=YOU)
    tracker.play(YOU, cards("3S"))
    tracker.play(A, cards("5S"))
    assert tracker.state.table.player_id == A
    tracker.play(B, cards("6S"))
    tracker.pass_turn(C)
    tracker.play(YOU, cards("2S"))
    assert tracker.state.table.player_id == YOU
    tracker.pass_turn(A)
    tracker.pass_turn(B)  # C passed earlier this round, so the round ends here
    assert tracker.state.current_player_id == YOU and tracker.state.round_number == 2


def test_out_of_turn_actions_and_passes_on_an_empty_table_are_rejected():
    tracker = new_tracker(start=YOU)
    with pytest.raises(IllegalActionError, match="cannot pass on an empty table"):
        tracker.pass_turn(YOU)
    with pytest.raises(IllegalActionError, match="turn"):
        tracker.play(A, cards("5S"))
    tracker.play(YOU, cards("3S"))
    with pytest.raises(IllegalActionError, match="turn"):
        tracker.pass_turn(C)
    assert len(tracker.events) == 1  # rejected actions leave no trace


def play_out(tracker, player, hand_cards):
    """``player`` leads each card as a single and everyone else passes, until the hand is empty."""
    for number, card in enumerate(hand_cards):
        tracker.play(player, (card,))
        if number < len(hand_cards) - 1:
            for _ in range(3):
                tracker.pass_turn(tracker.state.current_player_id)


def test_game_ends_when_the_first_player_empties_their_hand():
    tracker = new_tracker(start=A)
    a_cards = unseen()[:CARDS_PER_PLAYER]
    play_out(tracker, A, a_cards)
    state = tracker.state
    assert state.is_finished and state.winner_id == A and state.current_player_id is None
    assert state.reconstruction(A).original_hand == tuple(sorted(a_cards))  # fully reconstructed
    assert state.reconstruction(B).original_hand is None  # the others stay incomplete
    with pytest.raises(IllegalActionError, match="over"):
        tracker.pass_turn(B)


# --- Ownership and reconstruction --------------------------------------------------------


def test_revealed_cards_are_attributed_and_reconstructed():
    tracker = new_tracker(start=A)
    tracker.play(A, cards("4S"))
    tracker.play(B, cards("5S"))
    tracker.play(C, cards("6S"))
    tracker.pass_turn(YOU)
    tracker.play(A, cards("8S"))
    state = tracker.state
    assert state.revealed_cards(A) == cards("4S 8S") and state.revealed_cards(B) == cards("5S")
    info = state.reconstruction(A)
    assert info.revealed_cards == cards("4S 8S")
    assert info.remaining_count == 11 and len(info.confirmed_original_cards) == 2
    assert info.original_hand is None
    for card in cards("4S 8S 5S 6S"):
        assert card not in state.unknown_pool and card not in state.main_hand
    assert len(state.unknown_pool) == 11 + 12 + 12


def test_cards_cannot_be_played_twice_or_taken_from_the_main_player():
    tracker = new_tracker(start=A)
    tracker.play(A, cards("4S"))
    with pytest.raises(IllegalActionError, match="already played"):
        tracker.play(B, cards("4S"))
    with pytest.raises(IllegalActionError, match="belongs to You"):
        tracker.play(B, cards("5D"))  # 5D is in your hand
    tracker.pass_turn(B)
    tracker.pass_turn(C)
    with pytest.raises(IllegalActionError, match="do not hold"):
        tracker.play(YOU, cards("5S"))


def test_three_of_spades_rule_fixes_ownership_and_slots():
    rules = GameRules(three_of_spades_starts=True)
    tracker = new_tracker(hand=HAND_WITHOUT_3S, start=B, rules=rules)
    state = tracker.state
    assert state.fixed_owners == {THREE_OF_SPADES: B}
    assert state.known_current_cards(B) == (THREE_OF_SPADES,)
    assert state.unknown_slots(B) == 12 and state.unknown_slots(A) == 13
    assert len(state.genuinely_unknown) == 38
    tracker.play(B, cards("4H"))  # B need not lead 3S unless the first-play rule is on
    tracker.pass_turn(C)
    tracker.pass_turn(YOU)
    with pytest.raises(IllegalActionError, match="3S belongs to B"):
        tracker.play(A, (THREE_OF_SPADES,))


def test_an_opponent_whose_remaining_cards_are_all_known_cannot_play_anything_else():
    rules = GameRules(three_of_spades_starts=True)
    tracker = new_tracker(hand=HAND_WITHOUT_3S, start=B, rules=rules)
    b_cards = [card for card in unseen(HAND_WITHOUT_3S) if card != THREE_OF_SPADES][:12]
    play_out(tracker, B, b_cards)
    for _ in range(3):
        tracker.pass_turn(tracker.state.current_player_id)
    state = tracker.state
    assert state.current_player_id == B and state.remaining_count(B) == 1 and state.unknown_slots(B) == 0
    other = next(card for card in state.genuinely_unknown)
    with pytest.raises(IllegalActionError, match="cannot also hold"):
        tracker.play(B, (other,))
    assert state.reconstruction(B).original_hand == tuple(sorted(b_cards + [THREE_OF_SPADES]))
    tracker.play(B, (THREE_OF_SPADES,))
    assert tracker.state.winner_id == B


def test_remaining_counts_and_invariants_after_every_action():
    tracker = new_tracker(start=YOU)
    actions = [Play(YOU, cards("3S")), Play(A, cards("5S")), Pass(B), Play(C, cards("9S")),
               Play(YOU, cards("2S")), Pass(A), Pass(C)]
    for action in actions:
        tracker.record(action)
        tracker.state.check_invariants()
    state = tracker.state
    assert [state.remaining_count(player) for player in (YOU, A, B, C)] == [11, 12, 13, 12]
    assert state.round_number == 2 and state.current_player_id == YOU


def test_reconstruction_by_elimination():
    info = HandReconstruction(1, cards("4S"), (), 2, 2, cards("5S 6S"), _only_candidate=True)
    assert info.original_hand == cards("4S 5S 6S")
    assert HandReconstruction(1, cards("4S"), (), 2, 2, cards("5S 6S 7S")).original_hand is None


# --- Opening rules -------------------------------------------------------------------------


def test_holder_of_three_of_spades_starts_automatically():
    setup = GameSetup.create(HAND, rules=GameRules(three_of_spades_starts=True))
    assert setup.starting_player_id == YOU
    with pytest.raises(TrackerError, match="must start"):
        GameSetup.create(HAND, starting_player_id=A, rules=GameRules(three_of_spades_starts=True))


def test_without_three_of_spades_the_starting_opponent_must_be_given():
    rules = GameRules(three_of_spades_starts=True)
    with pytest.raises(TrackerError, match="say who"):
        GameSetup.create(HAND_WITHOUT_3S, rules=rules)
    with pytest.raises(TrackerError, match="do not hold it"):
        GameSetup.create(HAND_WITHOUT_3S, starting_player_id=YOU, rules=rules)
    setup = GameSetup.create(HAND_WITHOUT_3S, starting_player_id=C, rules=rules)
    assert setup.original_owner_facts[THREE_OF_SPADES] == C


def test_first_play_must_include_three_of_spades_when_configured():
    rules = GameRules(three_of_spades_starts=True, first_play_must_include_three_of_spades=True)
    tracker = new_tracker(hand=HAND_WITHOUT_3S, start=A, rules=rules)
    with pytest.raises(IllegalActionError, match="must include 3S"):
        tracker.play(A, cards("4H"))
    tracker.play(A, cards("3S 4D 5H"))  # a straight containing 3S is fine
    assert tracker.state.fixed_owners == {}


def test_without_the_opening_rule_anyone_may_start_and_nothing_is_fixed():
    tracker = new_tracker(hand=HAND_WITHOUT_3S, start=YOU)
    assert tracker.state.fixed_owners == {}
    tracker.play(YOU, cards("8S"))
    assert tracker.state.current_player_id == A


# --- Unsupported rules and observation-only plays -----------------------------------------


def test_unrecognised_play_needs_observation_mode():
    tracker = new_tracker(start=YOU)
    with pytest.raises(UnsupportedRuleError, match="observation-only"):
        tracker.play(YOU, cards("3S 5D"))
    tracker.play(YOU, cards("3S 5D"), observe_only=True)
    state = tracker.state
    assert state.table.verified is False and state.table.combination is None
    with pytest.raises(UnsupportedRuleError):
        tracker.play(A, cards("4S 6S"))  # nothing can be checked against an unrecognised table
    tracker.play(A, cards("4S 6S"), observe_only=True)
    assert tracker.events[-1].observe_only


def test_observation_mode_still_enforces_ownership():
    tracker = new_tracker(start=A)
    with pytest.raises(IllegalActionError, match="belongs to You"):
        tracker.play(A, cards("3S 5D"), observe_only=True)


def test_lower_combination_of_the_same_kind_is_illegal_not_unsupported():
    tracker = new_tracker(start=A)
    tracker.play(A, cards("9S"))
    with pytest.raises(IllegalActionError, match="does not beat"):
        tracker.play(B, cards("5S"))
    with pytest.raises(UnsupportedRuleError, match="supported"):
        tracker.play(B, cards("JC JD"))  # a pair on a single: unsupported, not necessarily illegal


def test_chopping_a_two_with_three_consecutive_pairs():
    hand = parse_cards("3S 3C 4D 4H 5S 5C 9D 10H JS QC KD AH 2S")
    tracker = new_tracker(hand=hand, start=A)
    tracker.play(A, cards("2H"))
    tracker.pass_turn(B)
    tracker.pass_turn(C)
    tracker.play(YOU, cards("3S 3C 4D 4H 5S 5C"))
    assert tracker.state.table.combination.kind == "consecutive_pairs"
    no_chops = GameRules(chopping=ChoppingRules(enabled=False))
    tracker = new_tracker(hand=hand, start=A, rules=no_chops)
    tracker.play(A, cards("2H"))
    tracker.pass_turn(B)
    tracker.pass_turn(C)
    with pytest.raises(UnsupportedRuleError):
        tracker.play(YOU, cards("3S 3C 4D 4H 5S 5C"))


# --- Undo, reset, replay, save and load ----------------------------------------------------


def sample_game():
    tracker = new_tracker(start=YOU)
    for action in [Play(YOU, cards("3S")), Play(A, cards("5S")), Pass(B), Play(C, cards("9S")),
                   Play(YOU, cards("2S")), Pass(A), Pass(C), Play(YOU, cards("4C"))]:
        tracker.record(action)
    return tracker


def test_undo_restores_every_previous_state():
    tracker = sample_game()
    states = [GameTracker(tracker.setup, tracker.events[:k]).state for k in range(len(tracker.events) + 1)]
    for expected in reversed(states[:-1]):
        tracker.undo()
        assert tracker.state == expected
    with pytest.raises(TrackerError, match="nothing to undo"):
        tracker.undo()


def test_undo_of_a_round_ending_pass_restores_the_round():
    tracker = sample_game()
    tracker.undo()  # your lead in round 2
    tracker.undo()  # C's pass that ended round 1
    state = tracker.state
    assert state.round_number == 1 and state.current_player_id == C
    assert state.passed == {A, B} and state.table.cards == cards("2S")


def test_undo_of_the_winning_move_reopens_the_game():
    tracker = new_tracker(start=A)
    play_out(tracker, A, unseen()[:CARDS_PER_PLAYER])
    assert tracker.state.is_finished
    tracker.undo()
    state = tracker.state
    assert not state.is_finished and state.current_player_id == A and state.remaining_count(A) == 1


def test_undo_restores_fixed_ownership_of_a_known_card():
    tracker = new_tracker(hand=HAND_WITHOUT_3S, start=B, rules=GameRules(three_of_spades_starts=True))
    tracker.play(B, (THREE_OF_SPADES,))
    assert tracker.state.fixed_owners == {}
    tracker.undo()
    assert tracker.state.fixed_owners == {THREE_OF_SPADES: B}


def test_reset_and_replay():
    tracker = sample_game()
    final = tracker.state
    assert tracker.replay() == final
    tracker.reset()
    assert tracker.state == initial_state(tracker.setup) and tracker.events == ()


def test_save_and_load_reproduce_the_game_exactly():
    tracker = sample_game()
    loaded = GameTracker.from_json(tracker.to_json())
    assert loaded.state == tracker.state and loaded.events == tracker.events
    assert GameTracker(tracker.setup, tracker.events).state == tracker.state


def test_save_and_load_keep_rules_and_observation_plays():
    rules = GameRules(three_of_spades_starts=True, chopping=ChoppingRules(four_pairs_chop_three_pairs=False))
    tracker = new_tracker(hand=HAND_WITHOUT_3S, order=(0, 3, 2, 1), start=B, rules=rules)
    tracker.play(B, cards("3S 6C"), observe_only=True)
    loaded = GameTracker.from_json(tracker.to_json())
    assert loaded.setup == tracker.setup and loaded.state == tracker.state


@pytest.mark.parametrize(
    "corrupt, message",
    [
        (lambda data: data.update(format="something-else"), "format"),
        (lambda data: data["events"].insert(0, {"type": "pass", "player": 0}), "event 1"),
        (lambda data: data["events"].append({"type": "play", "player": 1, "cards": ["5S"], "observe_only": False}), "event 9"),
        (lambda data: data["events"].append({"type": "jump", "player": 1}), "unknown event type"),
        (lambda data: data["events"][1].update(cards=["XX"]), "corrupted"),
        (lambda data: data["setup"].update(main_hand=["3S"]), "13 cards"),
        (lambda data: data["setup"].pop("turn_order"), "corrupted"),
        (lambda data: data["events"][0].update(player=True), "integer"),
    ],
)
def test_corrupted_histories_are_rejected(corrupt, message):
    data = sample_game().to_dict()
    corrupt(data)
    with pytest.raises(TrackerError, match=message):
        GameTracker.from_json(json.dumps(data))


def test_invalid_json_is_rejected():
    with pytest.raises(TrackerError, match="not valid JSON"):
        GameTracker.from_json("{not json")


def test_history_metadata():
    records = sample_game().history()
    assert [record.number for record in records] == list(range(1, 9))
    assert [record.round_number for record in records] == [1, 1, 1, 1, 1, 1, 1, 2]
    assert records[-1].cards_left_after == 10


# --- Setup validation -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "changes, message",
    [
        (dict(main_hand=HAND[:12]), "13 cards"),
        (dict(turn_order=(0, 1, 2, 2)), "twice"),
        (dict(turn_order=(0, 1, 2)), "4 integer"),
        (dict(main_player_id=7), "main_player_id"),
        (dict(starting_player_id=9), "starting_player_id"),
        (dict(player_names=("You", "A")), "player_names"),
    ],
)
def test_invalid_setups_are_rejected(changes, message):
    arguments = dict(turn_order=(0, 1, 2, 3), main_player_id=0, main_hand=HAND, starting_player_id=0)
    arguments.update(changes)
    with pytest.raises(TrackerError, match=message):
        GameSetup(**arguments)


def test_main_player_need_not_be_player_zero():
    setup = GameSetup.create(HAND, turn_order=(5, 6, 7, 8), main_player_id=7, starting_player_id=5)
    tracker = GameTracker(setup)
    assert setup.opponent_ids == (5, 6, 8)
    tracker.play(5, cards("4S"))
    assert tracker.state.current_player_id == 6
