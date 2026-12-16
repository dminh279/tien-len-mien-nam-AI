"""Tiến Lên Miền Nam rules needed for Stage 1A: comparing ordinary pairs.

Every rule choice that varies between Tiến Lên implementations is collected in
:class:`TienLenRules`, so it can be changed in one place.

Only ordinary pair-versus-pair comparison is implemented. Special chopping
combinations (for example four of a kind or consecutive pairs beating a pair of
2s) are deliberately absent: their rules differ between platforms and they are
a planned, separate extension.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import combinations

from core.cards import (
    CLUBS,
    DIAMONDS,
    HEARTS,
    NUM_SUITS,
    RANK_LABELS,
    SPADES,
    cards_to_str,
    rank_of,
    suit_of,
    validate_card,
)

RANK_OF_TWOS = RANK_LABELS.index("2")
"""2s are the highest rank, and the only rank that special chopping combinations target."""


@dataclass(frozen=True)
class TienLenRules:
    """Configurable rule options that affect ordinary pair comparisons.

    suit_order:
        Suit indices from weakest to strongest. The default ♠ < ♣ < ♦ < ♥ is the
        usual Tiến Lên Miền Nam order and matches the card encoding.
    same_rank_pairs_compare_by_suit:
        If True (the default), a pair can beat a pair of the same rank when its
        highest card has a stronger suit, so 7♣7♥ beats 7♠7♦. If False, only a
        pair of strictly higher rank can beat a pair.
    """

    suit_order: tuple[int, ...] = (SPADES, CLUBS, DIAMONDS, HEARTS)
    same_rank_pairs_compare_by_suit: bool = True

    def __post_init__(self) -> None:
        if sorted(self.suit_order) != list(range(NUM_SUITS)):
            raise ValueError(f"suit_order must list each suit index 0..{NUM_SUITS - 1} exactly once, got {self.suit_order!r}")

    def suit_strength(self, suit_index: int) -> int:
        """0 for the weakest suit up to 3 for the strongest."""
        return self.suit_order.index(suit_index)


DEFAULT_RULES = TienLenRules()


def is_pair(cards: Sequence[int]) -> bool:
    """True if ``cards`` is exactly two distinct cards of the same rank."""
    if len(cards) != 2:
        return False
    first, second = (validate_card(card) for card in cards)
    return first != second and rank_of(first) == rank_of(second)


def _require_pair(cards: Sequence[int], name: str) -> tuple[int, int]:
    for card in cards:
        validate_card(card)
    if not is_pair(cards):
        raise ValueError(f"{name} must be two distinct cards of the same rank, got [{cards_to_str(cards)}]")
    return (cards[0], cards[1])


def pair_strength(pair: Sequence[int], rules: TienLenRules = DEFAULT_RULES) -> tuple[int, int]:
    """Comparison key of a pair: (rank index, suit strength of its highest card).

    A pair beats another pair exactly when its key is larger (with the
    same-rank option enabled). Comparing raw card IDs is not used, because the
    configured suit order may differ from the encoding order.
    """
    first, second = _require_pair(pair, "pair")
    highest_suit = max(rules.suit_strength(suit_of(first)), rules.suit_strength(suit_of(second)))
    return (rank_of(first), highest_suit)


def pair_beats(challenger: Sequence[int], target: Sequence[int], rules: TienLenRules = DEFAULT_RULES) -> bool:
    """True if the pair ``challenger`` may be played on top of the pair ``target``.

    * A pair of higher rank beats a pair of lower rank, whatever the suits.
    * For two pairs of the same rank, the pair whose highest card has the
      stronger suit wins (unless ``rules.same_rank_pairs_compare_by_suit`` is off).
    """
    challenger_rank, challenger_suit = pair_strength(challenger, rules)
    target_rank, target_suit = pair_strength(target, rules)
    if set(challenger) & set(target):
        raise ValueError("the two pairs share a card, which is impossible in a real deal")
    if challenger_rank != target_rank:
        return challenger_rank > target_rank
    return rules.same_rank_pairs_compare_by_suit and challenger_suit > target_suit


def hand_contains_beating_pair(hand: Iterable[int], target: Sequence[int], rules: TienLenRules = DEFAULT_RULES) -> bool:
    """True if some two cards of ``hand`` form a pair that beats ``target``.

    This is the literal definition: try every 2-card subset of the hand. It is
    used both for one rank's cards (inside the dynamic programme) and for whole
    hands (inside the brute-force reference).
    """
    return any(is_pair(cards) and pair_beats(cards, target, rules) for cards in combinations(hand, 2))
