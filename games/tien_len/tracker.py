"""Stage 1B and 1C: an event-sourced tracker for one game of Tiến Lên Miền Nam.

Canonical data
--------------
* :class:`GameSetup`: the four players, their cyclic turn order, who starts, the
  main player's 13 cards and the rules. It never changes during a game.
* An ordered event log of :class:`Play` and :class:`Pass` events, each naming the
  player responsible.

Everything else is *derived* by replaying the log from the setup: whose turn it
is, the table, round leadership, who has passed, each player's revealed cards and
remaining count, and the pool of unknown cards. State is never edited in place, so
undo (drop the last event and replay) restores turn ownership, passes, round
leadership and ownership facts exactly, and a saved log reloads to the same game.

Round rules (standard pass lockout)
-----------------------------------
* The player leading an empty table must play; passing is not allowed.
* A player who passes cannot act again in that round, even after a later play.
* The latest successful player leads the round. When every other player has
  passed, they win the round: the table clears, passes reset, and they lead next.
* The game ends when the first player empties their hand. Only the winner is
  modelled, not second to fourth places.

Hard facts versus soft evidence
-------------------------------
The tracker records hard facts only: who revealed which card, the main player's
hand, and (under the 3♠ opening rule) that the starting opponent was dealt 3♠.
Passes and choices of combination are kept in the event log as evidence for
future behavioural models, but never turned into ownership constraints.
"""

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from core.cards import FULL_DECK, SPADES, card_to_str, cards_to_str, make_card, parse_card
from core.validation import validate_cards
from games.tien_len.combinations import (
    DEFAULT_CHOPPING,
    ChoppingRules,
    Combination,
    chops,
    ordinary_beats,
    recognise,
)
from games.tien_len.rules import DEFAULT_RULES, TienLenRules

NUM_PLAYERS = 4
CARDS_PER_PLAYER = 13
THREE_OF_SPADES = make_card(0, SPADES)
SAVE_FORMAT = "tien-len-tracker/1"


class TrackerError(ValueError):
    """An action, setup or saved history the tracker cannot accept."""


class IllegalActionError(TrackerError):
    """The action breaks a supported rule or contradicts what is known about the cards."""


class UnsupportedRuleError(TrackerError):
    """The tracker cannot validate this play with the rules it supports.

    It may still be legal on some platform. Record it with ``observe_only=True``
    to keep the history going; it is then stored as an unverified observation.
    """


@dataclass(frozen=True)
class GameRules:
    """Rules for one game.

    three_of_spades_starts:
        Whoever holds 3♠ takes the first turn. Common for the first game of a
        session, not for later deals, so it is off by default.
    first_play_must_include_three_of_spades:
        The first combination of the game must contain 3♠. The starter cannot pass
        on the empty table, so this too means the starter holds 3♠; setups that
        contradict it are rejected, and the fact is used like the 3♠-starts rule.

    Chopping after passing or out of turn, which some house rules allow, is not
    supported: the tracker follows strict turn order with pass lockout.
    """

    comparison: TienLenRules = DEFAULT_RULES
    chopping: ChoppingRules = DEFAULT_CHOPPING
    three_of_spades_starts: bool = False
    first_play_must_include_three_of_spades: bool = False

    @property
    def starter_holds_three_of_spades(self) -> bool:
        """True if the opening rules imply that whoever takes the first turn holds 3♠."""
        return self.three_of_spades_starts or self.first_play_must_include_three_of_spades


@dataclass(frozen=True)
class GameSetup:
    """Fixed facts about one game. Player IDs are the sorted members of ``turn_order``.

    ``turn_order`` is cyclic: after ``turn_order[i]`` comes ``turn_order[i + 1]``,
    and after the last seat comes the first. Seating and the starting player are
    separate: ``starting_player_id`` can be anyone.
    """

    turn_order: tuple[int, ...]
    main_player_id: int
    main_hand: tuple[int, ...]
    starting_player_id: int
    rules: GameRules = field(default_factory=GameRules)
    player_names: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        order = tuple(self.turn_order)
        if len(order) != NUM_PLAYERS or any(isinstance(p, bool) or not isinstance(p, int) for p in order):
            raise TrackerError(f"turn_order must list {NUM_PLAYERS} integer player IDs, got {self.turn_order!r}")
        if len(set(order)) != NUM_PLAYERS:
            raise TrackerError(f"turn_order lists a player twice: {self.turn_order!r}")
        if self.main_player_id not in order:
            raise TrackerError(f"main_player_id {self.main_player_id} is not in turn_order {order}")
        if self.starting_player_id not in order:
            raise TrackerError(f"starting_player_id {self.starting_player_id} is not in turn_order {order}")
        try:
            hand = validate_cards(self.main_hand, "main_hand")
        except (TypeError, ValueError) as error:
            raise TrackerError(str(error)) from None
        if len(hand) != CARDS_PER_PLAYER:
            raise TrackerError(f"the main player must start with {CARDS_PER_PLAYER} cards, got {len(hand)}")
        if not isinstance(self.rules, GameRules):
            raise TrackerError(f"rules must be a GameRules instance, got {self.rules!r}")
        if self.rules.starter_holds_three_of_spades:
            by_rule = self.rules.three_of_spades_starts
            if THREE_OF_SPADES in hand and self.starting_player_id != self.main_player_id:
                raise TrackerError(
                    "you hold 3S, so under the 3S opening rule you must start" if by_rule
                    else "the first play must include 3S and you hold it, so you must start"
                )
            if THREE_OF_SPADES not in hand and self.starting_player_id == self.main_player_id:
                raise TrackerError(
                    "under the 3S opening rule the player holding 3S starts, and you do not hold it" if by_rule
                    else "the first play must include 3S, so the starter holds it, and you do not hold it"
                )
        ids = tuple(sorted(order))
        names = self.player_names
        if names is None:
            names = tuple("You" if p == self.main_player_id else f"Player {p}" for p in ids)
        names = tuple(str(name) for name in names)
        if len(names) != NUM_PLAYERS:
            raise TrackerError(f"player_names must give {NUM_PLAYERS} names, one per player ID in ascending order")
        object.__setattr__(self, "turn_order", order)
        object.__setattr__(self, "main_hand", hand)
        object.__setattr__(self, "player_names", names)

    @classmethod
    def create(
        cls,
        main_hand: Iterable[int],
        turn_order: Sequence[int] = (0, 1, 2, 3),
        main_player_id: int = 0,
        starting_player_id: int | None = None,
        rules: GameRules | None = None,
        player_names: Sequence[str] | None = None,
    ) -> "GameSetup":
        """Build a setup. Under the 3♠ rule the starter is found automatically if you hold 3♠."""
        rules = rules or GameRules()
        hand = tuple(main_hand)
        if starting_player_id is None:
            if rules.starter_holds_three_of_spades and THREE_OF_SPADES in hand:
                starting_player_id = main_player_id
            else:
                raise TrackerError("say who takes the first turn (it cannot be worked out from your hand)")
        return cls(tuple(turn_order), main_player_id, hand, starting_player_id, rules,
                   tuple(player_names) if player_names is not None else None)

    @property
    def player_ids(self) -> tuple[int, ...]:
        return tuple(sorted(self.turn_order))

    @property
    def opponent_ids(self) -> tuple[int, ...]:
        """Opponents in ascending ID order. Probability masks use this order, whatever the turn order."""
        return tuple(p for p in self.player_ids if p != self.main_player_id)

    def name(self, player_id: int) -> str:
        return self.player_names[self.player_ids.index(player_id)]

    @property
    def original_owner_facts(self) -> dict[int, int]:
        """Hard facts about the deal: card -> player who was dealt it.

        The main player's 13 cards, plus 3♠ for the starting opponent when an
        opening rule implies the starter holds it and the main player does not.
        """
        facts = {card: self.main_player_id for card in self.main_hand}
        if self.rules.starter_holds_three_of_spades and THREE_OF_SPADES not in facts:
            facts[THREE_OF_SPADES] = self.starting_player_id
        return facts


def turn_order_from_seating(seating: Sequence[int], clockwise: bool = True) -> tuple[int, ...]:
    """Turn order for players listed clockwise around the table.

    Play passes to the next seat clockwise, or to the previous one when
    ``clockwise`` is False. Either way the result is one unambiguous cyclic order.
    """
    seats = tuple(seating)
    return seats if clockwise else (seats[0],) + tuple(reversed(seats[1:]))


@dataclass(frozen=True)
class Play:
    """A player put ``cards`` on the table. ``observe_only`` plays skip combination checks."""

    player_id: int
    cards: tuple[int, ...]
    observe_only: bool = False

    def __post_init__(self) -> None:
        try:
            object.__setattr__(self, "cards", validate_cards(self.cards, "cards"))
        except (TypeError, ValueError) as error:
            raise IllegalActionError(str(error)) from None


@dataclass(frozen=True)
class Pass:
    player_id: int


Event = Play | Pass


@dataclass(frozen=True)
class TableCombination:
    """What lies on the table: the latest successful play of the current round."""

    player_id: int
    cards: tuple[int, ...]
    combination: Combination | None  # None if an unrecognised play was recorded observation-only
    verified: bool

    def describe(self) -> str:
        text = self.combination.describe() if self.combination else f"unrecognised {cards_to_str(self.cards)}"
        return text if self.verified else f"{text} (observation only)"


@dataclass(frozen=True)
class HandReconstruction:
    """What is known about one opponent's hand. Original hand and current hand are different things.

    revealed_cards:        cards they have played, in order: confirmed members of their original hand,
                           no longer in their current hand.
    known_current_cards:   cards they must still hold (hard facts, e.g. 3♠ under the opening rule).
    unknown_slots:         remaining cards not known individually.
    possible_unknown_cards: unseen cards that could fill those slots.
    """

    player_id: int
    revealed_cards: tuple[int, ...]
    known_current_cards: tuple[int, ...]
    remaining_count: int
    unknown_slots: int
    possible_unknown_cards: tuple[int, ...]

    @property
    def confirmed_original_cards(self) -> tuple[int, ...]:
        return tuple(sorted(self.revealed_cards + self.known_current_cards))

    @property
    def original_hand(self) -> tuple[int, ...] | None:
        """The full original hand if it is determined, otherwise None.

        It is determined when every remaining card is known, or when every unseen
        card must be theirs because no other opponent has an unknown slot left.
        """
        if self.unknown_slots == 0:
            return self.confirmed_original_cards
        if self.unknown_slots == len(self.possible_unknown_cards) and self._only_candidate:
            return tuple(sorted(self.confirmed_original_cards + self.possible_unknown_cards))
        return None

    _only_candidate: bool = False


@dataclass(frozen=True)
class GameState:
    """The game after some number of events. Built by :func:`apply_event`; never edited in place."""

    setup: GameSetup
    revealed: tuple[tuple[int, ...], ...]  # per player, aligned with setup.player_ids, in play order
    current_player_id: int | None
    table: TableCombination | None
    passed: frozenset[int]
    round_number: int
    winner_id: int | None
    events_applied: int

    # ---- derived information -------------------------------------------------------------

    def revealed_cards(self, player_id: int) -> tuple[int, ...]:
        return self.revealed[self.setup.player_ids.index(player_id)]

    def remaining_count(self, player_id: int) -> int:
        return CARDS_PER_PLAYER - len(self.revealed_cards(player_id))

    @property
    def is_finished(self) -> bool:
        return self.winner_id is not None

    @property
    def played_cards(self) -> frozenset[int]:
        return frozenset(card for cards in self.revealed for card in cards)

    @property
    def main_hand(self) -> tuple[int, ...]:
        """The main player's current hand, known exactly."""
        played = set(self.revealed_cards(self.setup.main_player_id))
        return tuple(card for card in self.setup.main_hand if card not in played)

    @property
    def unknown_pool(self) -> tuple[int, ...]:
        """U = deck - main player's current hand - played cards: every card an opponent holds now."""
        return tuple(sorted(FULL_DECK - set(self.main_hand) - self.played_cards))

    @property
    def fixed_owners(self) -> dict[int, int]:
        """Hard facts about current ownership: unplayed card -> opponent who must hold it."""
        played = self.played_cards
        main = self.setup.main_player_id
        return {
            card: owner
            for card, owner in self.setup.original_owner_facts.items()
            if owner != main and card not in played
        }

    def known_current_cards(self, player_id: int) -> tuple[int, ...]:
        return tuple(sorted(card for card, owner in self.fixed_owners.items() if owner == player_id))

    @property
    def genuinely_unknown(self) -> tuple[int, ...]:
        """Cards an opponent holds whose owner is not known."""
        fixed = self.fixed_owners
        return tuple(card for card in self.unknown_pool if card not in fixed)

    def unknown_slots(self, player_id: int) -> int:
        """Remaining cards of an opponent that are not individually known."""
        return self.remaining_count(player_id) - len(self.known_current_cards(player_id))

    def may_respond(self, player_id: int) -> bool:
        """True if the player could still act in the current round: not passed, holds cards, game on."""
        return not self.is_finished and player_id not in self.passed and self.remaining_count(player_id) > 0

    def reconstruction(self, player_id: int) -> HandReconstruction:
        if player_id == self.setup.main_player_id:
            raise TrackerError("the main player's hand is known exactly; reconstruction is for opponents")
        slots = self.unknown_slots(player_id)
        unknown = self.genuinely_unknown
        others_with_slots = [
            p for p in self.setup.opponent_ids if p != player_id and self.unknown_slots(p) > 0
        ]
        return HandReconstruction(
            player_id=player_id,
            revealed_cards=self.revealed_cards(player_id),
            known_current_cards=self.known_current_cards(player_id),
            remaining_count=self.remaining_count(player_id),
            unknown_slots=slots,
            possible_unknown_cards=unknown if slots > 0 else (),
            _only_candidate=not others_with_slots,
        )

    def check_invariants(self) -> None:
        """Raise TrackerError if the derived information is inconsistent. Run after every event."""
        setup = self.setup
        all_revealed = [card for cards in self.revealed for card in cards]
        if len(all_revealed) != len(set(all_revealed)):
            raise TrackerError("internal error: a card was revealed twice")
        main = set(setup.main_hand)
        for player, cards in zip(setup.player_ids, self.revealed):
            if player == setup.main_player_id and not set(cards) <= main:
                raise TrackerError("internal error: the main player revealed a card they never held")
            if player != setup.main_player_id and set(cards) & main:
                raise TrackerError("internal error: an opponent revealed one of the main player's cards")
        hand, played, pool = set(self.main_hand), self.played_cards, set(self.unknown_pool)
        if hand & played or hand & pool or played & pool or len(hand | played | pool) != 52:
            raise TrackerError("internal error: the 52 cards are not split into hand, played and unknown")
        opponents = setup.opponent_ids
        if len(pool) != sum(self.remaining_count(p) for p in opponents):
            raise TrackerError("internal error: unknown cards do not match the opponents' remaining counts")
        if any(self.unknown_slots(p) < 0 for p in opponents):
            raise TrackerError("internal error: an opponent has more known cards than cards left")
        if len(self.genuinely_unknown) != sum(self.unknown_slots(p) for p in opponents):
            raise TrackerError("internal error: genuinely unknown cards do not match the unknown slots")
        if self.is_finished:
            if self.remaining_count(self.winner_id) != 0 or self.current_player_id is not None:
                raise TrackerError("internal error: inconsistent finished game")
        else:
            if self.current_player_id in self.passed:
                raise TrackerError("internal error: the current player has passed")
            if self.table is None and self.passed:
                raise TrackerError("internal error: passes recorded on an empty table")


def initial_state(setup: GameSetup) -> GameState:
    return GameState(
        setup=setup,
        revealed=((),) * NUM_PLAYERS,
        current_player_id=setup.starting_player_id,
        table=None,
        passed=frozenset(),
        round_number=1,
        winner_id=None,
        events_applied=0,
    )


def _next_player(setup: GameSetup, after: int, skip: frozenset[int]) -> int | None:
    order = setup.turn_order
    start = order.index(after)
    for step in range(1, NUM_PLAYERS + 1):
        candidate = order[(start + step) % NUM_PLAYERS]
        if candidate not in skip:
            return candidate
    return None


def apply_event(state: GameState, event: Event) -> GameState:
    """Validate ``event`` against ``state`` and return the resulting state. ``state`` is unchanged."""
    setup = state.setup
    if not isinstance(event, (Play, Pass)):
        raise TrackerError(f"unknown event {event!r}")
    if event.player_id not in setup.player_ids:
        raise IllegalActionError(f"there is no player {event.player_id}")
    if state.is_finished:
        raise IllegalActionError(f"the game is over: {setup.name(state.winner_id)} has already finished")
    if event.player_id != state.current_player_id:
        raise IllegalActionError(
            f"it is {setup.name(state.current_player_id)}'s turn, not {setup.name(event.player_id)}'s "
            "(playing out of turn, as some house rules allow for chops, is not supported)"
        )
    if isinstance(event, Pass):
        return _apply_pass(state, event)
    return _apply_play(state, event)


def _apply_pass(state: GameState, event: Pass) -> GameState:
    setup = state.setup
    if state.table is None:
        who = "you lead" if event.player_id == setup.main_player_id else f"{setup.name(event.player_id)} leads"
        raise IllegalActionError(f"{who} this round and cannot pass on an empty table")
    passed = state.passed | {event.player_id}
    leader = state.table.player_id
    if all(p in passed for p in setup.player_ids if p != leader):
        # Everyone else has passed: the leader wins the round and leads the next one.
        return replace(
            state,
            table=None,
            passed=frozenset(),
            current_player_id=leader,
            round_number=state.round_number + 1,
            events_applied=state.events_applied + 1,
        )
    return replace(
        state,
        passed=passed,
        current_player_id=_next_player(setup, event.player_id, passed),
        events_applied=state.events_applied + 1,
    )


def _apply_play(state: GameState, event: Play) -> GameState:
    setup = state.setup
    player = event.player_id
    if not event.cards:
        raise IllegalActionError("a play needs at least one card")
    _check_ownership(state, player, event.cards)
    combination = recognise(event.cards)
    if not event.observe_only:
        _check_legality(state, event.cards, combination)

    index = setup.player_ids.index(player)
    revealed = state.revealed[:index] + (state.revealed[index] + event.cards,) + state.revealed[index + 1 :]
    table = TableCombination(player, event.cards, combination, verified=not event.observe_only)
    if len(revealed[index]) == CARDS_PER_PLAYER:
        return replace(
            state,
            revealed=revealed,
            table=table,
            current_player_id=None,
            winner_id=player,
            events_applied=state.events_applied + 1,
        )
    next_player = _next_player(setup, player, state.passed)
    if next_player is None or next_player == player:
        raise TrackerError("internal error: no player can respond after a play")
    return replace(
        state,
        revealed=revealed,
        table=table,
        current_player_id=next_player,
        events_applied=state.events_applied + 1,
    )


def _check_ownership(state: GameState, player: int, cards: tuple[int, ...]) -> None:
    """Hard facts: the player must be able to hold every card. Enforced even for observation-only plays."""
    setup = state.setup
    name = setup.name(player)
    already = [card for card in cards if card in state.played_cards]
    if already:
        raise IllegalActionError(f"already played: {cards_to_str(already)}")
    remaining = state.remaining_count(player)
    if len(cards) > remaining:
        raise IllegalActionError(f"{name} has only {remaining} cards left")
    if player == setup.main_player_id:
        missing = [card for card in cards if card not in state.main_hand]
        if missing:
            raise IllegalActionError(f"you do not hold {cards_to_str(missing)}")
        return
    facts = setup.original_owner_facts
    theirs_not = [card for card in cards if facts.get(card, player) != player]
    if theirs_not:
        owners = ", ".join(f"{card_to_str(card)} belongs to {setup.name(facts[card])}" for card in theirs_not)
        raise IllegalActionError(f"{name} cannot play that: {owners}")
    unknown_needed = sum(1 for card in cards if card not in facts)
    slots = state.unknown_slots(player)
    if unknown_needed > slots:
        known = cards_to_str(state.known_current_cards(player))
        raise IllegalActionError(
            f"{name} has {remaining} cards left and {remaining - slots} of them are known ({known}), "
            f"so they cannot also hold {unknown_needed} other cards"
        )


def _check_legality(state: GameState, cards: tuple[int, ...], combination: Combination | None) -> None:
    rules = state.setup.rules
    if rules.first_play_must_include_three_of_spades and not state.played_cards and THREE_OF_SPADES not in cards:
        raise IllegalActionError("under the opening rule the first play must include 3S")
    if combination is None:
        raise UnsupportedRuleError(
            f"{cards_to_str(cards)} is not a combination the tracker recognises. If your platform allows it, "
            "record it as observation-only."
        )
    table = state.table
    if table is None:
        return
    if table.combination is None:
        raise UnsupportedRuleError(
            "the table holds an unrecognised observation-only play, so this play cannot be checked; "
            "record it as observation-only"
        )
    if ordinary_beats(combination, table.combination, rules.comparison):
        return
    if chops(combination, table.combination, rules.chopping):
        return
    if combination.kind == table.combination.kind and combination.size == table.combination.size:
        raise IllegalActionError(f"{combination.describe()} does not beat {table.combination.describe()}")
    raise UnsupportedRuleError(
        f"{combination.describe()} cannot be played on {table.combination.describe()} under the supported "
        "rules (ordinary play and the enabled chopping rules). If your platform allows it, record it as "
        "observation-only."
    )


def replay(setup: GameSetup, events: Iterable[Event]) -> list[GameState]:
    """All states of a game: ``states[k]`` is the state after the first ``k`` events."""
    states = [initial_state(setup)]
    for number, event in enumerate(events, start=1):
        try:
            state = apply_event(states[-1], event)
        except TrackerError as error:
            raise type(error)(f"event {number}: {error}") from None
        state.check_invariants()
        states.append(state)
    return states


@dataclass(frozen=True)
class EventRecord:
    """An event with metadata derived by replay."""

    number: int
    event: Event
    round_number: int
    cards_left_after: int


class GameTracker:
    """One game: its setup and its ordered event log, with the current state derived from both."""

    def __init__(self, setup: GameSetup, events: Iterable[Event] = ()) -> None:
        self.setup = setup
        self._events: list[Event] = []
        self._states = [initial_state(setup)]
        for event in events:
            self.record(event)

    @property
    def state(self) -> GameState:
        return self._states[-1]

    @property
    def events(self) -> tuple[Event, ...]:
        return tuple(self._events)

    def record(self, event: Event) -> GameState:
        """Validate and append one event. The game is unchanged if the event is rejected."""
        state = apply_event(self.state, event)
        state.check_invariants()
        self._events.append(event)
        self._states.append(state)
        return state

    def play(self, player_id: int, cards: Iterable[int], observe_only: bool = False) -> GameState:
        return self.record(Play(player_id, tuple(cards), observe_only))

    def pass_turn(self, player_id: int) -> GameState:
        return self.record(Pass(player_id))

    def undo(self) -> Event:
        """Remove the last event and rebuild the state from the setup by replay."""
        if not self._events:
            raise TrackerError("there is nothing to undo")
        event = self._events.pop()
        self._states = replay(self.setup, self._events)
        return event

    def reset(self) -> None:
        self._events.clear()
        self._states = [initial_state(self.setup)]

    def replay(self) -> GameState:
        """Rebuild every state from the setup and the log, and confirm the result is unchanged."""
        states = replay(self.setup, self._events)
        if states[-1] != self.state:
            raise TrackerError("internal error: replay produced a different state")
        self._states = states
        return self.state

    def history(self) -> list[EventRecord]:
        return [
            EventRecord(number, event, self._states[number - 1].round_number,
                        self._states[number].remaining_count(event.player_id))
            for number, event in enumerate(self._events, start=1)
        ]

    # ---- saving and loading --------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        setup = self.setup
        return {
            "format": SAVE_FORMAT,
            "setup": {
                "turn_order": list(setup.turn_order),
                "main_player_id": setup.main_player_id,
                "main_hand": [card_to_str(card) for card in setup.main_hand],
                "starting_player_id": setup.starting_player_id,
                "player_names": list(setup.player_names),
                "rules": rules_to_dict(setup.rules),
            },
            "events": [_event_to_dict(event) for event in self._events],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "GameTracker":
        """Rebuild a game from :meth:`to_dict` output, validating every event. Raises TrackerError."""
        try:
            if data.get("format") != SAVE_FORMAT:
                raise TrackerError(f"not a saved game in format {SAVE_FORMAT!r}")
            saved = data["setup"]
            rules = rules_from_dict(saved["rules"])
            setup = GameSetup(
                turn_order=tuple(saved["turn_order"]),
                main_player_id=saved["main_player_id"],
                main_hand=tuple(parse_card(text) for text in saved["main_hand"]),
                starting_player_id=saved["starting_player_id"],
                rules=rules,
                player_names=tuple(saved["player_names"]),
            )
            events = [_event_from_dict(item) for item in data["events"]]
        except TrackerError:
            raise
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise TrackerError(f"corrupted saved game: {error}") from None
        tracker = cls(setup)
        tracker._events = events
        tracker._states = replay(setup, events)
        return tracker

    @classmethod
    def from_json(cls, text: str) -> "GameTracker":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as error:
            raise TrackerError(f"corrupted saved game: not valid JSON ({error})") from None
        if not isinstance(data, Mapping):
            raise TrackerError("corrupted saved game: expected a JSON object")
        return cls.from_dict(data)


def _boolean(value: object) -> bool:
    if not isinstance(value, bool):
        raise TrackerError(f"expected true or false, got {value!r}")
    return value


def rules_to_dict(rules: GameRules) -> dict[str, Any]:
    """The JSON form of a game's rules: the ``rules`` object of a saved game, and of the page's settings."""
    return {
        "suit_order": list(rules.comparison.suit_order),
        "same_rank_pairs_compare_by_suit": rules.comparison.same_rank_pairs_compare_by_suit,
        "three_of_spades_starts": rules.three_of_spades_starts,
        "first_play_must_include_three_of_spades": rules.first_play_must_include_three_of_spades,
        "chopping": asdict(rules.chopping),
    }


def rules_from_dict(data: Mapping[str, Any]) -> GameRules:
    """Rebuild :class:`GameRules` from :func:`rules_to_dict` output, checking every field. Raises TrackerError."""
    try:
        if not isinstance(data, Mapping):
            raise TrackerError("rules must be a JSON object")
        chopping = data["chopping"]
        if not isinstance(chopping, Mapping):
            raise TrackerError("rules.chopping must be a JSON object")
        unknown = set(chopping) - set(ChoppingRules.__dataclass_fields__)
        if unknown:
            raise TrackerError(f"unknown chopping rules: {', '.join(sorted(unknown))}")
        suit_order = data["suit_order"]
        if not isinstance(suit_order, list) or any(isinstance(s, bool) or not isinstance(s, int) for s in suit_order):
            raise TrackerError("suit_order must list the four suit numbers 0..3")
        return GameRules(
            comparison=TienLenRules(
                suit_order=tuple(suit_order),
                same_rank_pairs_compare_by_suit=_boolean(data["same_rank_pairs_compare_by_suit"]),
            ),
            chopping=ChoppingRules(**{key: _boolean(value) for key, value in chopping.items()}),
            three_of_spades_starts=_boolean(data["three_of_spades_starts"]),
            first_play_must_include_three_of_spades=_boolean(data["first_play_must_include_three_of_spades"]),
        )
    except KeyError as error:
        raise TrackerError(f"rules are missing {error}") from None
    except ValueError as error:
        if isinstance(error, TrackerError):
            raise
        raise TrackerError(str(error)) from None


def _event_to_dict(event: Event) -> dict[str, Any]:
    if isinstance(event, Pass):
        return {"type": "pass", "player": event.player_id}
    return {
        "type": "play",
        "player": event.player_id,
        "cards": [card_to_str(card) for card in event.cards],
        "observe_only": event.observe_only,
    }


def _event_from_dict(item: Mapping[str, Any]) -> Event:
    kind = item["type"]
    player = item["player"]
    if isinstance(player, bool) or not isinstance(player, int):
        raise TrackerError(f"event player must be an integer, got {player!r}")
    if kind == "pass":
        return Pass(player)
    if kind == "play":
        return Play(player, tuple(parse_card(text) for text in item["cards"]), _boolean(item["observe_only"]))
    raise TrackerError(f"unknown event type {kind!r}")
