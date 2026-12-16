"""Tiến Lên Miền Nam rules for ordinary same-rank combinations: singles, pairs and triples.

One, two or three cards of the same rank form a single, a pair or a triple. In
ordinary play such a combination can only be beaten by a combination of the same
kind that is stronger: a higher rank, or the same rank with a stronger highest suit.

Every rule choice that varies between Tiến Lên implementations is collected in
:class:`TienLenRules`, so it can be changed in one place.

Special chopping combinations (for example four of a kind or consecutive pairs
beating 2s) and multi-rank combinations (straights, consecutive pairs) are
deliberately absent. Their rules differ between platforms, and they are planned,
separate extensions.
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

SINGLE = "single"
PAIR = "pair"
TRIPLE = "triple"
SAME_RANK_KINDS = {1: SINGLE, 2: PAIR, 3: TRIPLE}
"""The kind of combination formed by one, two or three distinct cards of one rank."""

RANK_OF_TWOS = RANK_LABELS.index("2")
"""2s are the highest rank, and the rank that special chopping combinations target."""


@dataclass(frozen=True)
class TienLenRules:
    """Configurable rule options for comparing singles, pairs and triples.

    suit_order:
        Suit indices from weakest to strongest. The default ♠ < ♣ < ♦ < ♥ is the
        usual Tiến Lên Miền Nam order and matches the card encoding.
    same_rank_pairs_compare_by_suit:
        If True (the default), a pair can beat a pair of the same rank when its
        highest card has a stronger suit, so 7♣7♥ beats 7♠7♦. If False, only a
        pair of strictly higher rank can beat a pair. The option affects pairs
        only: singles of one rank are always compared by suit (that is how 7♥
        beats 7♦), and two triples of one rank cannot exist at the same time.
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


def same_rank_kind(cards: Sequence[int]) -> str | None:
    """``'single'``, ``'pair'`` or ``'triple'`` for one to three distinct cards of one rank, otherwise None."""
    if not 1 <= len(cards) <= 3:
        return None
    checked = [validate_card(card) for card in cards]
    if len(set(checked)) != len(checked) or len({rank_of(card) for card in checked}) != 1:
        return None
    return SAME_RANK_KINDS[len(checked)]


def is_pair(cards: Sequence[int]) -> bool:
    """True if ``cards`` is exactly two distinct cards of the same rank."""
    return same_rank_kind(cards) == PAIR


def _require_move(cards: Sequence[int], name: str) -> tuple[str, tuple[int, ...]]:
    cards = tuple(cards)
    for card in cards:
        validate_card(card)
    kind = same_rank_kind(cards)
    if kind is None:
        raise ValueError(
            f"{name} must be a single, a pair or a triple (one to three distinct cards of the same rank), "
            f"got [{cards_to_str(cards)}]"
        )
    return kind, cards


def _strength(cards: Sequence[int], rules: TienLenRules) -> tuple[int, int]:
    return (rank_of(cards[0]), max(rules.suit_strength(suit_of(card)) for card in cards))


def move_strength(cards: Sequence[int], rules: TienLenRules = DEFAULT_RULES) -> tuple[int, int]:
    """Comparison key of a single, pair or triple: (rank index, suit strength of its highest card).

    Raw card IDs are not compared, because the configured suit order may differ
    from the encoding order.
    """
    _, cards = _require_move(cards, "move")
    return _strength(cards, rules)


def beats(challenger: Sequence[int], target: Sequence[int], rules: TienLenRules = DEFAULT_RULES) -> bool:
    """True if ``challenger`` may be played on top of ``target`` in ordinary play.

    * Only the same kind can be played: a single on a single, a pair on a pair,
      a triple on a triple.
    * A higher rank wins, whatever the suits.
    * Within one rank, the stronger highest suit wins. For pairs this applies only
      when ``rules.same_rank_pairs_compare_by_suit`` is on.
    """
    challenger_kind, challenger = _require_move(challenger, "challenger")
    target_kind, target = _require_move(target, "target")
    if set(challenger) & set(target):
        raise ValueError("the two combinations share a card, which is impossible in a real deal")
    if challenger_kind != target_kind:
        return False
    challenger_rank, challenger_suit = _strength(challenger, rules)
    target_rank, target_suit = _strength(target, rules)
    if challenger_rank != target_rank:
        return challenger_rank > target_rank
    if target_kind == PAIR and not rules.same_rank_pairs_compare_by_suit:
        return False
    return challenger_suit > target_suit


def hand_contains_beating_move(hand: Iterable[int], target: Sequence[int], rules: TienLenRules = DEFAULT_RULES) -> bool:
    """True if some cards of ``hand`` form a combination of ``target``'s kind that beats it.

    This is the literal definition: try every subset of the hand with as many
    cards as ``target``. It is used both for one rank's cards (inside the dynamic
    programme) and for whole hands (inside the brute-force reference).
    """
    kind, target = _require_move(target, "target")
    return any(
        same_rank_kind(cards) == kind and beats(cards, target, rules) for cards in combinations(hand, len(target))
    )
