"""The question being asked, stated purely in terms of the cards the opponents hold.

The exact dynamic programme, the brute-force reference and the Monte Carlo
estimator all validate their inputs through :class:`CounterQuery`, so they are
guaranteed to answer exactly the same question.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from core.cards import card_to_str, cards_to_str
from core.validation import validate_cards, validate_flags, validate_hand_sizes
from games.tien_len.rules import DEFAULT_RULES, TienLenRules, same_rank_kind


@dataclass(frozen=True)
class CounterQuery:
    """Which cards the opponents hold between them, what is known about who holds what, and the move.

    unknown_cards:
        Every card that is neither in the main player's hand nor played: all cards
        the opponents hold now (U in the README), including any with a known owner.
    opponent_card_counts:
        How many cards each opponent holds; must add up to ``len(unknown_cards)``.
        Positions in this tuple identify the opponents in every mask below.
    proposed_move:
        The single, pair or triple the main player is considering.
    eligible_opponents:
        Gameplay eligibility: who may still respond this round. ``None`` means all.
        Ineligible opponents still hold their cards.
    target_opponents:
        Analytical targeting: whose counters the question is about. ``None`` means
        all. Only opponents that are both eligible and targeted count towards the
        event, so asking about one passed opponent needs ``eligible_opponents=None``.
    fixed_owners:
        Hard ownership facts, ``{card: opponent position}``. Each such card is dealt
        to that opponent in every allocation; the rest are dealt uniformly into the
        remaining slots.

    Constructing an instance validates and normalises every field, so code that
    receives a ``CounterQuery`` can trust it.
    """

    unknown_cards: Sequence[int]
    opponent_card_counts: Sequence[int]
    proposed_move: Sequence[int]
    eligible_opponents: Sequence[bool] | None = None
    rules: TienLenRules = DEFAULT_RULES
    fixed_owners: Mapping[int, int] | Sequence[tuple[int, int]] | None = None
    target_opponents: Sequence[bool] | None = None

    def __post_init__(self) -> None:
        unknown = validate_cards(self.unknown_cards, "unknown_cards")
        counts = validate_hand_sizes(self.opponent_card_counts, "opponent_card_counts")
        move = validate_cards(self.proposed_move, "proposed_move")
        if same_rank_kind(move) is None:
            raise ValueError(
                "proposed_move must be a single, a pair or a triple (one to three distinct cards of the same rank), "
                f"got [{cards_to_str(move)}]"
            )
        eligible = self._mask(self.eligible_opponents, len(counts), "eligible_opponents")
        target = self._mask(self.target_opponents, len(counts), "target_opponents")
        if not isinstance(self.rules, TienLenRules):
            raise TypeError(f"rules must be a TienLenRules instance, got {self.rules!r}")

        shared = set(move) & set(unknown)
        if shared:
            raise ValueError(
                "the proposed move belongs to the main player, so it cannot also be unknown: "
                f"{cards_to_str(sorted(shared))}"
            )
        if len(unknown) != sum(counts):
            raise ValueError(
                f"there are {len(unknown)} unknown cards but opponent_card_counts add up to {sum(counts)}"
            )

        fixed = self._fixed(self.fixed_owners, set(unknown), len(counts))
        for position, count in enumerate(counts):
            known = sum(1 for owner in fixed.values() if owner == position)
            if known > count:
                raise ValueError(
                    f"infeasible: opponent {position} holds {count} cards but {known} are fixed to them"
                )

        # The dataclass is frozen, so the normalised values are stored with object.__setattr__.
        object.__setattr__(self, "unknown_cards", unknown)
        object.__setattr__(self, "opponent_card_counts", counts)
        object.__setattr__(self, "proposed_move", move)
        object.__setattr__(self, "eligible_opponents", eligible)
        object.__setattr__(self, "target_opponents", target)
        object.__setattr__(self, "fixed_owners", tuple(sorted(fixed.items())))

    @staticmethod
    def _mask(flags: Sequence[bool] | None, length: int, name: str) -> tuple[bool, ...]:
        return (True,) * length if flags is None else validate_flags(flags, length, name)

    @staticmethod
    def _fixed(owners: object, unknown: set[int], num_opponents: int) -> dict[int, int]:
        if owners is None:
            return {}
        items = owners.items() if isinstance(owners, Mapping) else owners
        fixed: dict[int, int] = {}
        for card, owner in items:
            if isinstance(owner, bool) or not isinstance(owner, int) or not 0 <= owner < num_opponents:
                raise ValueError(f"fixed_owners: {owner!r} is not an opponent position 0..{num_opponents - 1}")
            if card not in unknown:
                raise ValueError(f"fixed_owners: {card_to_str(card)} is not one of the cards the opponents hold")
            if card in fixed and fixed[card] != owner:
                raise ValueError(f"fixed_owners: {card_to_str(card)} is fixed to two opponents")
            fixed[card] = owner
        return fixed

    @property
    def move_kind(self) -> str:
        """``'single'``, ``'pair'`` or ``'triple'``."""
        return same_rank_kind(self.proposed_move)

    @property
    def fixed_owner_map(self) -> dict[int, int]:
        return dict(self.fixed_owners)

    @property
    def counted_opponents(self) -> tuple[bool, ...]:
        """Opponents whose counters count towards the event: eligible and targeted."""
        return tuple(eligible and target for eligible, target in zip(self.eligible_opponents, self.target_opponents))

    @property
    def unknown_slots(self) -> tuple[int, ...]:
        """Each opponent's cards that are not fixed: the capacities for the genuinely unknown cards."""
        fixed = self.fixed_owner_map
        return tuple(
            count - sum(1 for owner in fixed.values() if owner == position)
            for position, count in enumerate(self.opponent_card_counts)
        )

    @property
    def genuinely_unknown(self) -> tuple[int, ...]:
        fixed = self.fixed_owner_map
        return tuple(card for card in self.unknown_cards if card not in fixed)
