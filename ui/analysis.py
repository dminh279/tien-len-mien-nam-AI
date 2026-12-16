"""Turn a position from the browser interface into JSON-ready probabilities.

This module holds no HTTP code, so it can be tested directly. Cards are given
as text such as ``"4S"`` or ``"10D"``.

Request::

    {"my_hand": ["4S", "4H", ...], "played": [...],
     "opponent_card_counts": [9, 7, 8], "eligible_opponents": [true, false, true]}

Response::

    {"ok": true, "unknown_count": 24, "moves": [...], "assumptions": [...], "limitations": [...]}
    {"ok": false, "error": "what is wrong with the position"}

``moves`` lists every single, pair and triple in the main player's hand
(singles first, then pairs, then triples, each weakest first) with the exact
probability that at least one eligible opponent holds a stronger combination of
the same kind. Allocation counts are sent as formatted strings because they can
exceed 2**53, beyond which JavaScript numbers lose precision.
"""

from collections.abc import Mapping
from itertools import combinations
from typing import Any

from core.cards import card_to_str, parse_card
from games.tien_len.game_state import make_player_view
from games.tien_len.rules import DEFAULT_RULES, move_strength, same_rank_kind
from probability.counter_probability import (
    ASSUMPTIONS,
    LIMITATIONS,
    TWOS_WARNING,
    CounterResult,
    calculate_counter_probability_from_unknown,
)


def analyse_position(payload: object) -> dict[str, Any]:
    """Validate a position and compute P(can beat) for every single, pair and triple in the hand.

    Invalid input never raises; it produces ``{"ok": False, "error": ...}`` so the
    interface can show the message.
    """
    try:
        if not isinstance(payload, Mapping):
            raise TypeError("the request must be a JSON object")
        view = make_player_view(
            _parse_card_names(payload.get("my_hand", []), "my_hand"),
            _parse_card_names(payload.get("played", []), "played"),
            payload.get("opponent_card_counts"),
            payload.get("eligible_opponents"),
        )
    except (TypeError, ValueError) as error:
        return {"ok": False, "error": str(error)}

    moves = [
        cards for size in (1, 2, 3) for cards in combinations(view.my_hand, size) if same_rank_kind(cards) is not None
    ]
    moves.sort(key=lambda move: (len(move), move_strength(move, DEFAULT_RULES), move))

    # Two moves of the same kind and strength (rank and highest suit) are beaten by
    # exactly the same opponent combinations, so they share one calculation.
    results: dict[tuple[int, tuple[int, int]], CounterResult] = {}
    described = []
    for move in moves:
        key = (len(move), move_strength(move, DEFAULT_RULES))
        if key not in results:
            results[key] = calculate_counter_probability_from_unknown(
                view.unknown_cards, view.opponent_card_counts, move, view.eligible_opponents
            )
        described.append(_describe_move(move, results[key]))

    return {
        "ok": True,
        "unknown_count": len(view.unknown_cards),
        "moves": described,
        "assumptions": list(ASSUMPTIONS),
        "limitations": list(LIMITATIONS),
    }


def _parse_card_names(names: object, field: str) -> list[int]:
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise TypeError(f"{field} must be a list of card names such as '4S'")
    return [parse_card(name) for name in names]


def _describe_move(move: tuple[int, ...], result: CounterResult) -> dict[str, Any]:
    return {
        "cards": [card_to_str(card) for card in move],
        "kind": result.move_kind,
        "probability": str(result.probability),
        "percentage": result.percentage,
        "total_allocations": f"{result.total_allocations:,}",
        "counter_allocations": f"{result.unsafe_allocations:,}",
        "twos_warning": TWOS_WARNING if TWOS_WARNING in result.limitations else None,
    }
