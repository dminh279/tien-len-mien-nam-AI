"""Stage 1C: probability questions about a tracked game.

This module turns a :class:`games.tien_len.tracker.GameState` into exact DP
queries. Nothing here changes the game: states are immutable, so hypothetical
questions cannot leak into the real history.

* Opponents are always listed in ascending player-ID order
  (``setup.opponent_ids``). Every mask uses that order, whatever the turn order.
* The cards the opponents hold are ``U = deck - your hand - played cards``. Hard
  facts (cards whose owner is known) are passed to the DP as fixed owners.
* Eligibility comes from the game: an opponent may respond if they still hold
  cards and have not passed in the current round.
* Targeting is separate: it chooses whose counters the question is about.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

from core.cards import cards_to_str
from games.tien_len.rules import same_rank_kind
from games.tien_len.tracker import GameState, TrackerError
from probability.counter_probability import CounterResult, calculate_counter_probability_from_unknown


def eligibility_mask(state: GameState) -> tuple[bool, ...]:
    """Who may still respond in the current round, in ascending opponent-ID order."""
    return tuple(state.may_respond(player) for player in state.setup.opponent_ids)


def counter_probability(
    state: GameState,
    move: Iterable[int],
    targets: Iterable[int] | None = None,
    respect_eligibility: bool = True,
) -> CounterResult:
    """Exact P(a targeted opponent holds a stronger combination of the same kind as ``move``).

    ``targets`` lists player IDs (all opponents if None). With
    ``respect_eligibility`` only opponents who may still respond this round count,
    which answers "can someone beat this right now?". Without it, the question is
    "does the targeted opponent hold a stronger one at all?", which also covers
    opponents who have passed and may use their cards in a later round.
    """
    move = tuple(sorted(move))
    missing = [card for card in move if card not in state.main_hand]
    if missing:
        raise TrackerError(f"you do not hold {cards_to_str(missing)}")
    if same_rank_kind(move) is None:
        raise TrackerError(
            f"{cards_to_str(move)}: only singles, pairs and triples can be analysed so far "
            "(straights, four of a kind and consecutive pairs are Stage 1D)"
        )
    opponents = state.setup.opponent_ids
    position = {player: index for index, player in enumerate(opponents)}
    target_ids = set(opponents if targets is None else targets)
    unknown_targets = target_ids - set(opponents)
    if unknown_targets:
        raise TrackerError(f"not an opponent: {sorted(unknown_targets)}")
    return calculate_counter_probability_from_unknown(
        state.unknown_pool,
        [state.remaining_count(player) for player in opponents],
        move,
        eligibility_mask(state) if respect_eligibility else None,
        state.setup.rules.comparison,
        fixed_owners={card: position[owner] for card, owner in state.fixed_owners.items()},
        target_opponents=tuple(player in target_ids for player in opponents),
    )


@dataclass(frozen=True)
class OpponentThreat:
    """One opponent's relation to a proposed move.

    holds:                 P(they hold a stronger combination of the same kind), whether or not
                           they may respond now. A passed opponent can still hold one for later.
    holds_and_may_respond: the same, counted only if they may respond in this round
                           (0 for an opponent who has passed).
    """

    player_id: int
    may_respond: bool
    holds: Fraction
    holds_and_may_respond: Fraction


@dataclass(frozen=True)
class CounterReport:
    """Individual and combined answers for one proposed move. Never sum the individual values:
    several opponents can hold a stronger combination at once."""

    proposed_move: tuple[int, ...]
    kind: str
    per_opponent: tuple[OpponentThreat, ...]
    any_opponent: Fraction
    any_eligible_opponent: Fraction
    total_allocations: int


def counter_report(state: GameState, move: Iterable[int]) -> CounterReport:
    """Per-opponent and combined P(can beat) for the main player's ``move`` in the current position.

    Every number comes from the same exact DP with a different target mask. Whether
    an opponent *will* play a counter is not modelled.
    """
    move = tuple(sorted(move))
    threats = []
    for player in state.setup.opponent_ids:
        holds = counter_probability(state, move, targets=[player], respect_eligibility=False).probability
        may_respond = state.may_respond(player)
        # Targeting a single opponent: the eligible version is the same event when they may
        # respond, and impossible when they have passed.
        threats.append(OpponentThreat(player, may_respond, holds, holds if may_respond else Fraction(0)))
    anyone = counter_probability(state, move, respect_eligibility=False)
    eligible = counter_probability(state, move, respect_eligibility=True)
    return CounterReport(
        proposed_move=move,
        kind=anyone.move_kind,
        per_opponent=tuple(threats),
        any_opponent=anyone.probability,
        any_eligible_opponent=eligible.probability,
        total_allocations=anyone.total_allocations,
    )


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
