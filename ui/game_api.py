"""The JSON API behind the browser page: the page keeps the game record, the server replays it.

The page stores the canonical game record in the browser: the same JSON that
``track.py`` saves (setup plus event log). Every request sends that record. The
server rebuilds the game with :class:`GameTracker`, which validates every event,
applies the requested action if there is one, and returns the new record together
with a *view*: everything the page displays. The server keeps no state of its own,
so a reload, a server restart or a second tab cannot get out of step.

Every function returns a JSON-ready dict and never raises for bad input:
``{"ok": False, "error": ...}`` explains what is wrong.
"""

from collections.abc import Mapping
from fractions import Fraction
from itertools import combinations
from typing import Any

from core.cards import card_to_str, parse_card, rank_of
from games.tien_len.combinations import chops, ordinary_beats, recognise
from games.tien_len.rules import RANK_OF_TWOS, move_strength, same_rank_kind
from games.tien_len.tracker import (
    GameRules,
    GameSetup,
    GameState,
    GameTracker,
    Pass,
    Play,
    TrackerError,
    UnsupportedRuleError,
    turn_order_from_seating,
)
from probability.counter_probability import TWOS_WARNING
from probability.tracker_analysis import card_ownership, counter_probability, counter_report


def new_game(payload: object) -> dict[str, Any]:
    """Start a game from the setup form.

    ``{"hand": [13 cards], "names": [3 opponent names, clockwise from you],
    "clockwise": bool, "three_spades_rule": bool, "first_play_3s": bool,
    "starter": player number or null}``. You are player 0 and the opponents are
    1, 2 and 3 in the order given. The starter is never assumed: it must be given
    unless the 3S rule says you start because you hold 3S.
    """
    try:
        data = _mapping(payload, "the request")
        hand = _cards(data.get("hand"), "hand")
        names = data.get("names")
        if not isinstance(names, list) or len(names) != 3 or not all(isinstance(n, str) and n.strip() for n in names):
            raise TrackerError("give the three opponents' names")
        names = [name.strip() for name in names]
        if len({name.lower() for name in names} | {"you"}) != 4:
            raise TrackerError("the opponents' names must differ from each other and from 'You'")
        starter = data.get("starter")
        if starter is not None and (isinstance(starter, bool) or not isinstance(starter, int)):
            raise TrackerError("starter must be a player number")
        three_spades = _flag(data, "three_spades_rule", False)
        rules = GameRules(
            three_of_spades_starts=three_spades,
            first_play_must_include_three_of_spades=_flag(data, "first_play_3s", False),
        )
        setup = GameSetup.create(
            hand,
            turn_order=turn_order_from_seating((0, 1, 2, 3), _flag(data, "clockwise", True)),
            main_player_id=0,
            starting_player_id=starter,
            rules=rules,
            player_names=("You", *names),
        )
        tracker = GameTracker(setup)
    except (TrackerError, ValueError, TypeError) as error:
        return {"ok": False, "error": str(error)}
    return {"ok": True, "game": tracker.to_dict(), "view": build_view(tracker)}


def game_update(payload: object) -> dict[str, Any]:
    """Validate a game record and optionally apply one action to it.

    ``{"game": record, "action": null | {"type": "play" | "pass", "player": n,
    "cards": [...], "observe_only": bool}}``. A rejected action leaves the record
    unchanged; ``unsupported`` says whether it could be recorded as observation-only.
    """
    try:
        data = _mapping(payload, "the request")
        tracker = GameTracker.from_dict(_mapping(data.get("game"), "game"))
        action = data.get("action")
        if action is not None:
            tracker.record(_event(_mapping(action, "action")))
    except UnsupportedRuleError as error:
        return {"ok": False, "error": str(error), "unsupported": True}
    except (TrackerError, ValueError, TypeError) as error:
        return {"ok": False, "error": str(error), "unsupported": False}
    return {"ok": True, "game": tracker.to_dict(), "view": build_view(tracker)}


def move_report(payload: object) -> dict[str, Any]:
    """Per-opponent odds for one of your moves: ``{"game": record, "move": [cards]}``. Changes nothing."""
    try:
        data = _mapping(payload, "the request")
        tracker = GameTracker.from_dict(_mapping(data.get("game"), "game"))
        move = _cards(data.get("move"), "move")
        report = counter_report(tracker.state, move)
    except (TrackerError, ValueError, TypeError) as error:
        return {"ok": False, "error": str(error)}
    setup = tracker.setup
    return {
        "ok": True,
        "report": {
            "cards": [card_to_str(card) for card in report.proposed_move],
            "kind": report.kind,
            "opponents": [
                {
                    "id": threat.player_id,
                    "name": setup.name(threat.player_id),
                    "may_respond": threat.may_respond,
                    "holds": _chance(threat.holds),
                    "now": _chance(threat.holds_and_may_respond),
                }
                for threat in report.per_opponent
            ],
            "any": _chance(report.any_opponent),
            "any_now": _chance(report.any_eligible_opponent),
            "note": _playability_note(tracker.state, report.proposed_move),
            "twos_warning": TWOS_WARNING if rank_of(report.proposed_move[0]) == RANK_OF_TWOS else None,
        },
    }


def build_view(tracker: GameTracker) -> dict[str, Any]:
    """Everything the page shows about the current position, derived from the tracker."""
    state = tracker.state
    setup = tracker.setup
    main = setup.main_player_id
    order = setup.turn_order
    first = setup.starting_player_id if state.is_finished else state.current_player_id
    start = order.index(first)
    players = []
    for player in setup.player_ids:
        entry: dict[str, Any] = {
            "id": player,
            "name": setup.name(player),
            "is_main": player == main,
            "remaining": state.remaining_count(player),
            "passed": player in state.passed,
            "revealed": [card_to_str(card) for card in state.revealed_cards(player)],
        }
        if player != main:
            info = state.reconstruction(player)
            original = info.original_hand
            entry.update(
                known=[card_to_str(card) for card in info.known_current_cards],
                unknown_slots=info.unknown_slots,
                original_known=len(info.confirmed_original_cards),
                original_hand=[card_to_str(card) for card in original] if original is not None else None,
            )
        players.append(entry)
    table = state.table
    unknown = state.genuinely_unknown
    shares = []
    if unknown:
        distribution = card_ownership(state)[unknown[0]]
        shares = [
            {"id": player, "name": setup.name(player), "slots": state.unknown_slots(player), **_chance(distribution[player])}
            for player in setup.opponent_ids
        ]
    return {
        "round": state.round_number,
        "current": state.current_player_id,
        "winner": state.winner_id,
        "main": main,
        "starter": setup.starting_player_id,
        "turn_order": list(order),
        "order_from_here": list(order[start:] + order[:start]),
        "players": players,
        "table": None
        if table is None
        else {
            "player": table.player_id,
            "cards": [card_to_str(card) for card in table.cards],
            "description": table.describe(),
            "verified": table.verified,
        },
        "can_pass": table is not None and not state.is_finished,
        "main_hand": [card_to_str(card) for card in state.main_hand],
        "played_by": {card_to_str(card): player for player in setup.player_ids for card in state.revealed_cards(player)},
        "fixed": {card_to_str(card): owner for card, owner in state.fixed_owners.items()},
        "unknown_count": len(unknown),
        "ownership": shares,
        "history": [
            {
                "number": record.number,
                "round": record.round_number,
                "player": record.event.player_id,
                "type": "pass" if isinstance(record.event, Pass) else "play",
                "cards": [] if isinstance(record.event, Pass) else [card_to_str(c) for c in record.event.cards],
                "observe_only": isinstance(record.event, Play) and record.event.observe_only,
                "left": record.cards_left_after,
            }
            for record in tracker.history()
        ],
        "moves": _moves(state),
        "rules": {
            "three_of_spades_starts": setup.rules.three_of_spades_starts,
            "first_play_must_include_three_of_spades": setup.rules.first_play_must_include_three_of_spades,
        },
    }


def _moves(state: GameState) -> list[dict[str, Any]]:
    """Every single, pair and triple in your hand with P(an opponent who may respond now can beat it).

    ``beats_table`` says whether the move could go on the current table; it is
    true when the table is empty or holds an observation-only play it cannot be
    compared with.
    """
    if state.is_finished:
        return []
    moves = [cards for size in (1, 2, 3) for cards in combinations(state.main_hand, size) if same_rank_kind(cards)]
    moves.sort(key=lambda move: (len(move), move_strength(move), move))
    # Two moves of the same kind and strength are beaten by exactly the same combinations.
    cache: dict[tuple[int, tuple[int, int]], Fraction] = {}
    described = []
    for move in moves:
        key = (len(move), move_strength(move))
        if key not in cache:
            cache[key] = counter_probability(state, move).probability
        described.append(
            {
                "cards": [card_to_str(card) for card in move],
                "kind": same_rank_kind(move),
                "beats_table": _beats_table(state, move),
                **_chance(cache[key]),
            }
        )
    return described


def _beats_table(state: GameState, move: tuple[int, ...]) -> bool:
    table = state.table
    if table is None or table.combination is None:
        return True
    combination = recognise(move)
    rules = state.setup.rules
    return ordinary_beats(combination, table.combination, rules.comparison) or chops(
        combination, table.combination, rules.chopping
    )


def _playability_note(state: GameState, move: tuple[int, ...]) -> str | None:
    if state.is_finished:
        return "The game is over, so this is hypothetical."
    if state.current_player_id != state.setup.main_player_id:
        return f"It is {state.setup.name(state.current_player_id)}'s turn, so this is hypothetical."
    if not _beats_table(state, move):
        return f"This does not beat the table ({state.table.describe()}), so it cannot be played now."
    return None


def _chance(value: Fraction) -> dict[str, Any]:
    return {"exact": str(value), "percentage": float(value * 100)}


def _mapping(value: object, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise TrackerError(f"{name} must be a JSON object")
    return value


def _flag(data: Mapping[str, Any], key: str, default: bool) -> bool:
    value = data.get(key, default)
    if not isinstance(value, bool):
        raise TrackerError(f"{key} must be true or false")
    return value


def _cards(value: object, name: str) -> list[int]:
    if not isinstance(value, list) or not all(isinstance(text, str) for text in value):
        raise TrackerError(f"{name} must be a list of card names such as '4S'")
    return [parse_card(text) for text in value]


def _event(action: Mapping[str, Any]) -> Play | Pass:
    player = action.get("player")
    if isinstance(player, bool) or not isinstance(player, int):
        raise TrackerError("the action needs a player number")
    kind = action.get("type")
    if kind == "pass":
        return Pass(player)
    if kind == "play":
        return Play(player, tuple(_cards(action.get("cards"), "cards")), _flag(action, "observe_only", False))
    raise TrackerError(f"unknown action type {kind!r}")
