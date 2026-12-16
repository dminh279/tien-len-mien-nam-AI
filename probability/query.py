"""The Stage 1A question, stated purely in terms of the unknown cards.

The exact dynamic programme, the brute-force reference and the Monte Carlo
estimator all validate their inputs through :class:`PairCounterQuery`, so they
are guaranteed to answer exactly the same question.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from core.cards import cards_to_str
from core.validation import validate_cards, validate_flags, validate_hand_sizes
from games.tien_len.rules import DEFAULT_RULES, TienLenRules, is_pair


@dataclass(frozen=True)
class PairCounterQuery:
    """Which unknown cards are dealt to opponents of which sizes, and which pair is proposed.

    unknown_cards:
        Every card that is neither in the main player's hand nor played.
    opponent_card_counts:
        How many of the unknown cards each opponent holds; must add up to
        ``len(unknown_cards)``. Any number of opponents is accepted here; the
        four-player Tiến Lên constraints are checked in ``games/tien_len/game_state.py``.
    proposed_pair:
        The pair the main player is considering. It is in the main player's
        hand, so it must not be among the unknown cards.
    eligible_opponents:
        Which opponents may respond. ``None`` means all of them. Ineligible
        opponents still receive their share of the unknown cards.

    Constructing an instance validates and normalises every field (cards are
    stored sorted, sequences as tuples), so code that receives a
    ``PairCounterQuery`` can trust it.
    """

    unknown_cards: Sequence[int]
    opponent_card_counts: Sequence[int]
    proposed_pair: Sequence[int]
    eligible_opponents: Sequence[bool] | None = None
    rules: TienLenRules = DEFAULT_RULES

    def __post_init__(self) -> None:
        unknown = validate_cards(self.unknown_cards, "unknown_cards")
        counts = validate_hand_sizes(self.opponent_card_counts, "opponent_card_counts")
        pair = validate_cards(self.proposed_pair, "proposed_pair")
        if not is_pair(pair):
            raise ValueError(f"proposed_pair must be two distinct cards of the same rank, got [{cards_to_str(pair)}]")
        if self.eligible_opponents is None:
            eligible = (True,) * len(counts)
        else:
            eligible = validate_flags(self.eligible_opponents, len(counts), "eligible_opponents")
        if not isinstance(self.rules, TienLenRules):
            raise TypeError(f"rules must be a TienLenRules instance, got {self.rules!r}")

        shared = set(pair) & set(unknown)
        if shared:
            raise ValueError(
                "the proposed pair belongs to the main player, so it cannot also be unknown: "
                f"{cards_to_str(sorted(shared))}"
            )
        if len(unknown) != sum(counts):
            raise ValueError(
                f"there are {len(unknown)} unknown cards but opponent_card_counts add up to {sum(counts)}"
            )

        # The dataclass is frozen, so the normalised values are stored with object.__setattr__.
        object.__setattr__(self, "unknown_cards", unknown)
        object.__setattr__(self, "opponent_card_counts", counts)
        object.__setattr__(self, "proposed_pair", pair)
        object.__setattr__(self, "eligible_opponents", eligible)
