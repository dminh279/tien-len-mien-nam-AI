"""Stage 1C and 1D: probability questions about a tracked game.

This module turns a :class:`games.tien_len.tracker.GameState` into exact DP
queries. Nothing here changes the game: states are immutable, so hypothetical
questions cannot leak into the real history.

* Opponents are always listed in ascending player-ID order
  (``setup.opponent_ids``). Every mask uses that order, whatever the turn order.
* The cards the opponents hold are ``U = deck - your hand - played cards``. Hard
  facts (cards whose owner is known) are passed to the DP as fixed owners.
* Eligibility comes from the game: an opponent may respond if they still hold
  cards and have not passed in the current round. The tracker follows strict turn
  order with pass lockout for chops too, so the same mask applies to chopping
  combinations.
* Targeting is separate: it chooses whose counters the question is about.
* The counters counted are the ones the game's own rules allow: ordinary play plus
  the chopping relations enabled in ``setup.rules.chopping``. A saved game keeps its
  rules, so its analysis never changes with later settings.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

from core.cards import cards_to_str
from games.tien_len.combinations import chops, ordinary_beats, recognise
from games.tien_len.tracker import THREE_OF_SPADES, GameState, TrackerError
from probability.counter_probability import CounterResult, calculate_counter_probability_from_unknown


def eligibility_mask(state: GameState) -> tuple[bool, ...]:
    """Who may still respond in the current round, in ascending opponent-ID order."""
    return tuple(state.may_respond(player) for player in state.setup.opponent_ids)


def _checked_move(state: GameState, move: Iterable[int]) -> tuple[int, ...]:
    move = tuple(sorted(move))
    missing = [card for card in move if card not in state.main_hand]
    if missing:
        raise TrackerError(f"you do not hold {cards_to_str(missing)}")
    if recognise(move) is None:
        raise TrackerError(
            f"{cards_to_str(move)} is not a combination: choose a single, pair, triple, four of a kind, "
            "straight or consecutive pairs"
        )
    return move


def counter_probability(
    state: GameState,
    move: Iterable[int],
    targets: Iterable[int] | None = None,
    respect_eligibility: bool = True,
    categories: Iterable[str] | None = None,
) -> CounterResult:
    """Exact P(a targeted opponent holds a counter to ``move``) under the game's rules.

    ``targets`` lists player IDs (all opponents if None). With
    ``respect_eligibility`` only opponents who may still respond this round count,
    which answers "can someone counter this right now?". Without it, the question
    is "does the targeted opponent hold a counter at all?", which also covers
    opponents who have passed and may use their cards in a later round.
    ``categories`` restricts the question to some kinds of counter.
    """
    move = _checked_move(state, move)
    opponents = state.setup.opponent_ids
    position = {player: index for index, player in enumerate(opponents)}
    target_ids = set(opponents if targets is None else targets)
    unknown_targets = target_ids - set(opponents)
    if unknown_targets:
        raise TrackerError(f"not an opponent: {sorted(unknown_targets)}")
    rules = state.setup.rules
    return calculate_counter_probability_from_unknown(
        state.unknown_pool,
        [state.remaining_count(player) for player in opponents],
        move,
        eligibility_mask(state) if respect_eligibility else None,
        rules.comparison,
        fixed_owners={card: position[owner] for card, owner in state.fixed_owners.items()},
        target_opponents=tuple(player in target_ids for player in opponents),
        chopping=rules.chopping,
        categories=categories,
    )


@dataclass(frozen=True)
class OpponentThreat:
    """One opponent's relation to a proposed move.

    holds:                 P(they hold any applicable counter), whether or not they may respond
                           now. A passed opponent can still hold one for later.
    holds_and_may_respond: the same, counted only if they may respond in this round
                           (0 for an opponent who has passed).
    """

    player_id: int
    may_respond: bool
    holds: Fraction
    holds_and_may_respond: Fraction


@dataclass(frozen=True)
class CategoryChance:
    """P(an opponent who may respond now holds a counter of one category). Categories overlap."""

    category: str
    probability: Fraction


@dataclass(frozen=True)
class CounterReport:
    """Individual and combined answers for one proposed move.

    Never sum the individual values: several opponents can hold a counter at once,
    and one opponent can hold counters of several categories at once. The combined
    values are computed directly as unions.
    """

    proposed_move: tuple[int, ...]
    kind: str
    per_opponent: tuple[OpponentThreat, ...]
    any_opponent: Fraction
    any_eligible_opponent: Fraction
    total_allocations: int
    categories: tuple[CategoryChance, ...] = ()

    @property
    def no_eligible_counter(self) -> Fraction:
        return 1 - self.any_eligible_opponent


def counter_report(state: GameState, move: Iterable[int], breakdown: bool = True) -> CounterReport:
    """Per-opponent, per-category and combined P(can counter) for the main player's ``move``.

    Every number comes from the same exact DP with a different target mask or
    category filter. Whether an opponent *will* play a counter is not modelled.
    """
    move = _checked_move(state, move)
    threats = []
    for player in state.setup.opponent_ids:
        holds = counter_probability(state, move, targets=[player], respect_eligibility=False).probability
        may_respond = state.may_respond(player)
        # Targeting a single opponent: the eligible version is the same event when they may
        # respond, and impossible when they have passed.
        threats.append(OpponentThreat(player, may_respond, holds, holds if may_respond else Fraction(0)))
    anyone = counter_probability(state, move, respect_eligibility=False)
    eligible = counter_probability(state, move, respect_eligibility=True)
    categories = ()
    if breakdown:
        if len(eligible.categories) == 1:
            categories = (CategoryChance(eligible.categories[0], eligible.probability),)
        else:
            categories = tuple(
                CategoryChance(category, counter_probability(state, move, categories=[category]).probability)
                for category in eligible.categories
            )
    return CounterReport(
        proposed_move=move,
        kind=anyone.move_kind,
        per_opponent=tuple(threats),
        any_opponent=anyone.probability,
        any_eligible_opponent=eligible.probability,
        total_allocations=anyone.total_allocations,
        categories=categories,
    )


@dataclass(frozen=True)
class Playability:
    """Whether the main player could play ``move`` right now, and why not.

    status: ``"playable"``, ``"not_your_turn"``, ``"game_over"``, ``"does_not_beat"``,
            ``"opening_rule"`` or ``"unknown_table"`` (an observation-only play is on
            the table, so the tracker cannot judge).
    ends_game: playing it would empty your hand, which ends the game at once: nobody
            gets to respond, whatever the probabilities say.
    """

    status: str
    message: str | None
    ends_game: bool


def playability(state: GameState, move: Iterable[int]) -> Playability:
    """Classify ``move`` against the current position without changing anything."""
    move = _checked_move(state, move)
    setup = state.setup
    ends_game = len(move) == len(state.main_hand)
    if state.is_finished:
        return Playability("game_over", "The game is over, so this is hypothetical.", False)
    if state.current_player_id != setup.main_player_id:
        return Playability(
            "not_your_turn", f"It is {setup.name(state.current_player_id)}'s turn, so this is hypothetical.", ends_game
        )
    combination = recognise(move)
    if setup.rules.first_play_must_include_three_of_spades and not state.played_cards and THREE_OF_SPADES not in move:
        return Playability("opening_rule", "The first play of the game must include 3S, so this cannot be played now.", ends_game)
    table = state.table
    if table is not None:
        if table.combination is None:
            return Playability(
                "unknown_table", "The table holds an observation-only play, so the tracker cannot judge this move.", ends_game
            )
        rules = setup.rules
        if not (ordinary_beats(combination, table.combination, rules.comparison)
                or chops(combination, table.combination, rules.chopping)):
            return Playability(
                "does_not_beat", f"This does not beat the table ({table.describe()}), so it cannot be played now.", ends_game
            )
    return Playability("playable", None, ends_game)


def card_ownership(state: GameState) -> dict[int, dict[int, Fraction]]:
    """P(opponent holds card) for every card the opponents hold, under the uniform model with hard facts.

    A card with a known owner: 1 for that opponent, 0 for the others. Every
    genuinely unknown card has the same distribution: opponent p holds it with
    probability m_p / M, where m_p is p's unknown slots and M the number of
    genuinely unknown cards. Without further evidence the model cannot say that
    one unknown card is more likely than another to be in a given hand.
    """
    opponents = state.setup.opponent_ids
    fixed = state.fixed_owners
    unknown_count = len(state.genuinely_unknown)
    shares = {player: state.unknown_slots(player) for player in opponents}
    table: dict[int, dict[int, Fraction]] = {}
    for card in state.unknown_pool:
        owner = fixed.get(card)
        if owner is not None:
            table[card] = {player: Fraction(int(player == owner)) for player in opponents}
        else:
            table[card] = {player: Fraction(shares[player], unknown_count) for player in opponents}
    return table
