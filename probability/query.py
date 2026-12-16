"""The question being asked, stated purely in terms of the unknown cards.

The exact dynamic programme, the brute-force reference and the Monte Carlo
estimator all validate their inputs through :class:`CounterQuery`, so they are
guaranteed to answer exactly the same question.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from core.cards import cards_to_str
from core.validation import validate_cards, validate_flags, validate_hand_sizes
from games.tien_len.rules import DEFAULT_RULES, TienLenRules, same_rank_kind


@dataclass(frozen=True)
class CounterQuery:
    """Which unknown cards are dealt to opponents of which sizes, and which move is proposed.

    unknown_cards:
        Every card that is neither in the main player's hand nor played.
    opponent_card_counts:
        How many of the unknown cards each opponent holds; must add up to
        ``len(unknown_cards)``. Any number of opponents is accepted here; the
        four-player Tiến Lên constraints are checked in ``games/tien_len/game_state.py``.
    proposed_move:
        The single, pair or triple the main player is considering. It is in the
        main player's hand, so none of its cards may be unknown.
    eligible_opponents:
        Which opponents may respond. ``None`` means all of them. Ineligible
        opponents still receive their share of the unknown cards.

    Constructing an instance validates and normalises every field (cards are
    stored sorted, sequences as tuples), so code that receives a ``CounterQuery``
    can trust it.
    """

    unknown_cards: Sequence[int]
    opponent_card_counts: Sequence[int]
    proposed_move: Sequence[int]
    eligible_opponents: Sequence[bool] | None = None
    rules: TienLenRules = DEFAULT_RULES

    def __post_init__(self) -> None:
        unknown = validate_cards(self.unknown_cards, "unknown_cards")
        counts = validate_hand_sizes(self.opponent_card_counts, "opponent_card_counts")
        move = validate_cards(self.proposed_move, "proposed_move")
        if same_rank_kind(move) is None:
            raise ValueError(
                "proposed_move must be a single, a pair or a triple (one to three distinct cards of the same rank), "
                f"got [{cards_to_str(move)}]"
            )
        if self.eligible_opponents is None:
            eligible = (True,) * len(counts)
        else:
            eligible = validate_flags(self.eligible_opponents, len(counts), "eligible_opponents")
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

        # The dataclass is frozen, so the normalised values are stored with object.__setattr__.
        object.__setattr__(self, "unknown_cards", unknown)
        object.__setattr__(self, "opponent_card_counts", counts)
        object.__setattr__(self, "proposed_move", move)
        object.__setattr__(self, "eligible_opponents", eligible)

    @property
    def move_kind(self) -> str:
        """``'single'``, ``'pair'`` or ``'triple'``."""
        return same_rank_kind(self.proposed_move)
