"""The JSON API behind the browser page: the page keeps the game record, the server replays it.

The page stores the canonical game record in the browser: the same JSON that
``track.py`` saves (setup, rules and event log). Every request sends that record.
The server rebuilds the game with :class:`GameTracker`, which validates every
event, applies the requested action if there is one, and returns the new record
together with a *view*: everything the page displays. The server keeps no state of
its own, so a reload, a server restart or a second tab cannot get out of step.

A game's rules live in its record, so an old game is always replayed and analysed
under the rules it was recorded with, whatever the page's current settings are.

Every function returns a JSON-ready dict and never raises for bad input:
``{"ok": False, "error": ...}`` explains what is wrong.
"""

from collections.abc import Mapping
from fractions import Fraction
from itertools import combinations
from typing import Any

from core.cards import card_to_str, parse_card, rank_of, suit_of
from games.tien_len.combinations import (
    CHOPPING_DESCRIPTIONS,
    CONSECUTIVE_PAIRS,
    DEFAULT_CHOPPING,
    KIND_NAMES,
    STRAIGHT,
    Combination,
    chops,
    describe_category,
    ordinary_beats,
    recognise,
    top_strength,
)
from games.tien_len.tracker import (
    GameRules,
    GameSetup,
    GameState,
    GameTracker,
    Pass,
    Play,
    TrackerError,
    UnsupportedRuleError,
    rules_from_dict,
    rules_to_dict,
    turn_order_from_seating,
)
from games.tien_len.rules import TienLenRules
from probability.counters import LAST_SEQUENCE_RANK, counter_profile
from probability.tracker_analysis import card_ownership, counter_probability, counter_report, playability


def settings_info(payload: object = None) -> dict[str, Any]:
    """The default rules and the wording of every rule switch, so the page never duplicates them."""
    return {
        "ok": True,
        "defaults": rules_to_dict(GameRules()),
        "chopping": [{"key": key, "label": label} for key, label in CHOPPING_DESCRIPTIONS.items()],
    }


def new_game(payload: object) -> dict[str, Any]:
    """Start a game from the setup form.

    ``{"hand": [13 cards], "names": [3 opponent names, clockwise from you],
    "clockwise": bool, "three_spades_rule": bool, "first_play_3s": bool,
    "starter": player number or null, "rules": optional rules object}``. ``rules``
    has the shape of a saved game's rules (suit order, pair comparison, chopping);
    the opening rules come from the two flags. You are player 0 and the opponents
    are 1, 2 and 3 in the order given. The starter is never assumed: it must be
    given unless an opening rule says you start because you hold 3S.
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
        rule_data = dict(rules_to_dict(GameRules()))
        if data.get("rules") is not None:
            rule_data.update(_mapping(data["rules"], "rules"))
        rule_data["three_of_spades_starts"] = _flag(data, "three_spades_rule", False)
        rule_data["first_play_must_include_three_of_spades"] = _flag(data, "first_play_3s", False)
        rules = rules_from_dict(rule_data)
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
    """Odds for one of your possible moves: ``{"game": record, "move": [cards]}``. Changes nothing.

    Every number comes from the exact engine under the game's own rules: the
    combined chance that an opponent who may respond now holds any counter, each
    kind of counter on its own (these overlap), and each opponent separately.
    """
    try:
        data = _mapping(payload, "the request")
        tracker = GameTracker.from_dict(_mapping(data.get("game"), "game"))
        move = _cards(data.get("move"), "move")
        state = tracker.state
        report = counter_report(state, move)
        status = playability(state, move)
    except (TrackerError, ValueError, TypeError) as error:
        return {"ok": False, "error": str(error)}
    setup = tracker.setup
    target = recognise(report.proposed_move)
    rules = setup.rules
    # Categories that would apply with every chopping relation switched on, but are switched off here.
    possible = counter_profile(target, rules.comparison, DEFAULT_CHOPPING, None).categories
    counted = [chance.category for chance in report.categories]
    switched_off = [describe_category(c, target) for c in ("chop_four_of_a_kind", "chop_three_pairs", "chop_four_pairs")
                    if c in possible and c not in counted]
    return {
        "ok": True,
        "report": {
            "cards": [card_to_str(card) for card in report.proposed_move],
            "kind": report.kind,
            "kind_name": KIND_NAMES[report.kind],
            "name": target.name(),
            "description": target.describe(),
            "playability": {"status": status.status, "message": status.message, "ends_game": status.ends_game},
            "categories": [
                {"category": c.category, "label": describe_category(c.category, target), "now": _chance(c.probability)}
                for c in report.categories
            ],
            "any_now": _chance(report.any_eligible_opponent),
            "none_now": _chance(report.no_eligible_counter),
            "any": _chance(report.any_opponent),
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
            "switched_off": switched_off,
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
        "sequences": _sequences(state),
        "rules": rules_to_dict(setup.rules),
    }


def _moves(state: GameState) -> list[dict[str, Any]]:
    """Every single, pair, triple and four of a kind in your hand with P(an opponent who may respond can counter it).

    Counters follow the game's rules, chops included. ``beats_table`` says whether
    the move could go on the current table; it is true when the table is empty or
    holds an observation-only play it cannot be compared with.
    """
    if state.is_finished:
        return []
    comparison = state.setup.rules.comparison
    moves = [Combination(kind, cards) for size in (1, 2, 3, 4) for cards in combinations(state.main_hand, size)
             if (kind := _same_rank_kind(cards))]
    moves.sort(key=lambda c: (c.size, top_strength(c, comparison), c.cards))
    # Two moves with the same kind, size and top card strength (under this game's suit order)
    # face exactly the same counters, so one DP run serves both.
    cache: dict[tuple, Fraction] = {}
    described = []
    for move in moves:
        key = counter_key(move, comparison)
        if key not in cache:
            cache[key] = counter_probability(state, move.cards).probability
        described.append(
            {
                "cards": [card_to_str(card) for card in move.cards],
                "kind": move.kind,
                "beats_table": _beats_table(state, move),
                "playable_now": playability(state, move.cards).status == "playable",
                **_chance(cache[key]),
            }
        )
    return described


def counter_key(move: Combination, comparison: TienLenRules) -> tuple:
    """Moves with equal keys face exactly the same counters in one position, so they share a DP run.

    Ordinary counters depend on the kind, the size and the top card's strength
    *under the game's suit order*; chops depend on the kind, size and top rank,
    which the key also contains. The rest of the query (unknown cards, hand sizes,
    fixed owners, masks, chopping rules) is the same for every move of one position.
    """
    return (move.kind, move.size, top_strength(move, comparison))


def _beats_table(state: GameState, move: Combination) -> bool:
    table = state.table
    if table is None or table.combination is None:
        return True
    rules = state.setup.rules
    return ordinary_beats(move, table.combination, rules.comparison) or chops(move, table.combination, rules.chopping)


def _same_rank_kind(cards: tuple[int, ...]) -> str | None:
    combination = recognise(cards)
    return combination.kind if combination is not None and len({rank_of(c) for c in cards}) == 1 else None


def _sequences(state: GameState) -> list[dict[str, Any]]:
    """Straights and consecutive pairs in your hand, one per length and top rank, without odds.

    Sequence odds need the larger streak DP, so the page asks for them on demand
    (by selecting the cards) instead of computing them after every action. Each
    entry uses the strongest cards at the top rank and the weakest below it.
    """
    if state.is_finished:
        return []
    comparison = state.setup.rules.comparison
    by_rank: dict[int, list[int]] = {}
    for card in state.main_hand:
        by_rank.setdefault(rank_of(card), []).append(card)
    for cards in by_rank.values():
        cards.sort(key=lambda c: comparison.suit_strength(suit_of(c)))
    found = []
    for kind, need in ((STRAIGHT, 1), (CONSECUTIVE_PAIRS, 2)):
        for end in range(LAST_SEQUENCE_RANK, 1, -1):
            for length in range(3, end + 2):
                ranks = range(end - length + 1, end + 1)
                if not all(len(by_rank.get(rank, ())) >= need for rank in ranks):
                    break
                chosen = [card for rank in ranks[:-1] for card in by_rank[rank][:need]] + by_rank[end][-need:]
                combination = recognise(chosen)
                found.append({"cards": [card_to_str(card) for card in combination.cards], "kind": kind,
                              "description": combination.describe()})
    found.sort(key=lambda item: (item["kind"] != STRAIGHT, len(item["cards"]), item["cards"]))
    return found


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
