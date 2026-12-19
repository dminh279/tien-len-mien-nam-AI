"""Stage 1C: probability queries on a tracked game."""

from fractions import Fraction

import pytest

from core.cards import parse_cards
from games.tien_len.tracker import THREE_OF_SPADES, GameRules, GameSetup, GameTracker, TrackerError
from probability.counter_probability import calculate_counter_probability_from_unknown
from probability.tracker_analysis import card_ownership, counter_probability, counter_report, eligibility_mask

HAND_WITHOUT_3S = parse_cards("4S 5C 6D 7H 8S 9C 10D JH QS KC AD 2H 3C")
YOU, A, B, C = 0, 1, 2, 3


def cards(text):
    return tuple(parse_cards(text))


def tracked_game():
    """B started under the 3S rule, so B is known to hold 3S. In round 2 you and B have passed."""
    setup = GameSetup.create(HAND_WITHOUT_3S, starting_player_id=B, rules=GameRules(three_of_spades_starts=True),
                             player_names=("You", "A", "B", "C"))
    tracker = GameTracker(setup)
    tracker.play(B, cards("5H"))
    tracker.play(C, cards("6S"))
    tracker.pass_turn(YOU)
    tracker.pass_turn(A)
    tracker.pass_turn(B)  # C wins round 1 and leads round 2
    tracker.play(C, cards("4H"))
    tracker.pass_turn(YOU)
    tracker.play(A, cards("9H"))
    tracker.pass_turn(B)
    return tracker


def test_eligibility_is_derived_from_the_game():
    tracker = tracked_game()
    state = tracker.state
    assert state.passed == {YOU, B}
    assert eligibility_mask(state) == (True, False, True)  # opponents A, B, C in ID order


def test_queries_match_the_engine_with_the_same_hard_facts():
    state = tracked_game().state
    move = cards("8S")
    result = counter_probability(state, move)
    direct = calculate_counter_probability_from_unknown(
        state.unknown_pool,
        [state.remaining_count(p) for p in (A, B, C)],
        move,
        (True, False, True),
        fixed_owners={THREE_OF_SPADES: 1},
    )
    assert (result.total_allocations, result.safe_allocations) == (direct.total_allocations, direct.safe_allocations)


def test_report_separates_holding_from_being_able_to_respond():
    state = tracked_game().state
    report = counter_report(state, cards("QS"))
    by_player = {threat.player_id: threat for threat in report.per_opponent}
    assert by_player[B].may_respond is False and by_player[B].holds > 0
    assert by_player[B].holds_and_may_respond == 0
    for player in (A, C):
        assert by_player[player].holds_and_may_respond == by_player[player].holds
    individual = [threat.holds for threat in report.per_opponent]
    assert max(individual) <= report.any_opponent <= sum(individual)
    assert report.any_eligible_opponent <= report.any_opponent
    # Each individual value is the same DP with a one-opponent target.
    for threat in report.per_opponent:
        targeted = counter_probability(state, cards("QS"), targets=[threat.player_id], respect_eligibility=False)
        assert targeted.probability == threat.holds


def test_targets_never_change_gameplay_eligibility_or_the_game():
    tracker = tracked_game()
    before_state, before_events = tracker.state, tracker.events
    counter_probability(tracker.state, cards("QS"), targets=[B], respect_eligibility=False)
    counter_report(tracker.state, cards("QS"))
    card_ownership(tracker.state)
    assert tracker.state == before_state and tracker.events == before_events
    assert eligibility_mask(tracker.state) == (True, False, True)


def test_known_cards_are_passed_to_the_engine():
    # B is known to hold 3S. A single 3C is beaten by 3D, 3H or any higher card, never by 3S;
    # the tracker's answer must equal the engine run with the same fixed owner and target.
    state = tracked_game().state
    with_fixed = counter_probability(state, cards("3C"), targets=[B], respect_eligibility=False)
    direct = calculate_counter_probability_from_unknown(
        state.unknown_pool, [state.remaining_count(p) for p in (A, B, C)], cards("3C"),
        fixed_owners={THREE_OF_SPADES: 1}, target_opponents=(False, True, False),
    )
    assert with_fixed.probability == direct.probability


def test_card_ownership_probabilities():
    state = tracked_game().state
    table = card_ownership(state)
    assert set(table) == set(state.unknown_pool)
    assert table[THREE_OF_SPADES] == {A: 0, B: 1, C: 0}
    unknown = state.genuinely_unknown
    for card in unknown:
        assert table[card] == {p: Fraction(state.unknown_slots(p), len(unknown)) for p in (A, B, C)}
    for card, shares in table.items():
        assert sum(shares.values()) == 1
    for player in (A, B, C):
        assert sum(shares[player] for shares in table.values()) == state.remaining_count(player)


def test_invalid_analysis_requests():
    state = tracked_game().state
    with pytest.raises(TrackerError, match="do not hold"):
        counter_report(state, cards("2S"))
    with pytest.raises(TrackerError, match="not a combination"):
        counter_report(state, cards("4S 5C"))  # two ranks, but no straight
    counter_report(state, cards("4S 5C 6D"))  # a straight: supported since Stage 1D
    with pytest.raises(TrackerError, match="not an opponent"):
        counter_probability(state, cards("QS"), targets=[YOU])
