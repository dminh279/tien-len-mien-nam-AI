"""Random complete games: the tracker's hard facts must always agree with the true hidden hands.

A seeded simulator deals four real hands and plays legal moves (singles, pairs,
triples and short straights), sometimes passing even when it could play, as real
players do. Only the main player's hand is given to the tracker. After every
event we check that everything the tracker claims to know is true of the actual
deal. These are test tools, not a strategy.
"""

import random
from itertools import combinations

import pytest

from games.tien_len.combinations import STRAIGHT, ordinary_beats, recognise
from games.tien_len.tracker import THREE_OF_SPADES, GameRules, GameSetup, GameTracker, initial_state
from probability.tracker_analysis import card_ownership, counter_report

ORDERS = [(0, 1, 2, 3), (0, 3, 2, 1), (2, 0, 3, 1)]


def candidate_moves(hand):
    """Singles, pairs, triples and 3-card straights that can be made from ``hand``."""
    moves = []
    for size in (1, 2, 3):
        for cards in combinations(sorted(hand), size):
            combination = recognise(cards)
            if combination is not None:
                moves.append(combination)
    for cards in combinations(sorted(hand), 3):
        combination = recognise(cards)
        if combination is not None and combination.kind == STRAIGHT:
            moves.append(combination)
    return moves


def choose(rng, hand, state, must_include=None):
    moves = candidate_moves(hand)
    if must_include is not None:
        moves = [move for move in moves if must_include in move.cards]
    table = state.table
    if table is None:
        return rng.choice(moves).cards
    playable = [move for move in moves if ordinary_beats(move, table.combination, state.setup.rules.comparison)]
    if not playable or rng.random() < 0.25:  # sometimes pass even when able: passes prove nothing
        return None
    return min(playable, key=lambda move: max(move.cards)).cards


def assert_facts_match_the_deal(state, hands, main):
    opponents = [p for p in hands if p != main]
    assert set(state.main_hand) == set(hands[main])
    assert set(state.unknown_pool) == set().union(*(hands[p] for p in opponents))
    for player in hands:
        assert state.remaining_count(player) == len(hands[player])
    for card, owner in state.fixed_owners.items():
        assert card in hands[owner]
    for player in opponents:
        assert set(state.known_current_cards(player)) <= hands[player]


def play_random_game(seed):
    rng = random.Random(seed)
    deck = list(range(52))
    rng.shuffle(deck)
    hands = {player: set(deck[13 * player : 13 * player + 13]) for player in range(4)}
    main = rng.randrange(4)
    order = rng.choice(ORDERS)
    three_spades_rule = rng.random() < 0.5
    first_play_rule = three_spades_rule and rng.random() < 0.5
    holder = next(player for player, hand in hands.items() if THREE_OF_SPADES in hand)
    start = holder if three_spades_rule else rng.randrange(4)
    rules = GameRules(three_of_spades_starts=three_spades_rule, first_play_must_include_three_of_spades=first_play_rule)
    tracker = GameTracker(GameSetup.create(sorted(hands[main]), turn_order=order, main_player_id=main,
                                           starting_player_id=start, rules=rules))
    while not tracker.state.is_finished:
        state = tracker.state
        player = state.current_player_id
        must = THREE_OF_SPADES if first_play_rule and not state.played_cards else None
        move = choose(rng, hands[player], state, must)
        if move is None:
            tracker.pass_turn(player)
        else:
            tracker.play(player, move)
            hands[player] -= set(move)
        assert_facts_match_the_deal(tracker.state, hands, main)
    return tracker, hands, main


@pytest.mark.parametrize("seed", range(40))
def test_random_games_keep_every_hard_fact_true(seed):
    tracker, hands, main = play_random_game(seed)
    state = tracker.state
    winner = state.winner_id
    assert len(hands[winner]) == 0
    assert state.reconstruction(winner).original_hand is not None if winner != main else True
    # The saved log reproduces the same game.
    assert GameTracker.from_json(tracker.to_json()).state == state
    assert tracker.replay() == state


@pytest.mark.parametrize("seed", range(5))
def test_undoing_every_action_returns_to_the_deal(seed):
    tracker, _, _ = play_random_game(1000 + seed)
    states = [GameTracker(tracker.setup, tracker.events[:k]).state for k in range(len(tracker.events) + 1)]
    while tracker.events:
        tracker.undo()
        assert tracker.state == states[len(tracker.events)]
    assert tracker.state == initial_state(tracker.setup)


@pytest.mark.parametrize("seed", range(8))
def test_analysis_is_coherent_during_random_games(seed):
    rng = random.Random(2000 + seed)
    tracker, _, main = play_random_game(2000 + seed)
    events = tracker.events
    for cut in sorted(rng.sample(range(len(events)), min(4, len(events)))):
        state = GameTracker(tracker.setup, events[:cut]).state
        moves = [move for move in candidate_moves(state.main_hand) if move.kind != STRAIGHT]
        if not moves:
            continue
        report = counter_report(state, rng.choice(moves).cards)
        individual = [threat.holds for threat in report.per_opponent]
        assert 0 <= report.any_eligible_opponent <= report.any_opponent <= 1
        assert max(individual) <= report.any_opponent <= sum(individual) or report.any_opponent == 0
        table = card_ownership(state)
        for player in state.setup.opponent_ids:
            assert sum(shares[player] for shares in table.values()) == state.remaining_count(player)
