"""Generic card representation shared by every game in the project.

Each of the 52 cards is an integer ``card_id`` in ``0..51``::

    rank_index = card_id // 4    # 0 -> "3", 1 -> "4", ..., 11 -> "A", 12 -> "2"
    suit_index = card_id % 4     # 0 -> spades, 1 -> clubs, 2 -> diamonds, 3 -> hearts

The encoding gives every card a stable identity. It does not decide how strong a
card or a combination is: strength is a game rule (see
``games/tien_len/rules.py``). The rank order 3 < 4 < ... < K < A < 2 was chosen to
match Tiến Lên, so with the default Tiến Lên suit order a larger ``card_id`` is
also a stronger single card. That shortcut is not valid for combinations, or for
other games such as Phỏm, which is why comparisons live in the rules modules.

Human-readable form is the rank followed by a suit letter: ``3S``, ``10D``,
``KC``, ``2H``. The parser also accepts ``T`` for ten, lower case, and the suit
symbols ♠ ♣ ♦ ♥.
"""

from collections.abc import Iterable

NUM_RANKS = 13
NUM_SUITS = 4
DECK_SIZE = NUM_RANKS * NUM_SUITS

RANK_LABELS = ("3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A", "2")
SUIT_LABELS = ("S", "C", "D", "H")
SUIT_SYMBOLS = ("♠", "♣", "♦", "♥")

SPADES, CLUBS, DIAMONDS, HEARTS = range(NUM_SUITS)

FULL_DECK = frozenset(range(DECK_SIZE))

_RANK_FROM_TEXT = {label: index for index, label in enumerate(RANK_LABELS)} | {"T": RANK_LABELS.index("10")}
_SUIT_FROM_TEXT = {label: index for index, label in enumerate(SUIT_LABELS)} | {
    symbol: index for index, symbol in enumerate(SUIT_SYMBOLS)
}


def validate_card(card: object) -> int:
    """Return ``card`` unchanged if it is a valid card ID, otherwise raise.

    ``bool`` is rejected explicitly. In Python ``True == 1``, so without this
    check ``True`` would silently be accepted as card 1 (3♣).
    """
    if isinstance(card, bool) or not isinstance(card, int):
        raise TypeError(f"card IDs must be integers in 0..{DECK_SIZE - 1}, got {card!r}")
    if not 0 <= card < DECK_SIZE:
        raise ValueError(f"card ID {card} is outside 0..{DECK_SIZE - 1}")
    return card


def make_card(rank_index: int, suit_index: int) -> int:
    """Card ID for a rank index (0 = '3' ... 12 = '2') and a suit index (0 = S ... 3 = H)."""
    if not 0 <= rank_index < NUM_RANKS:
        raise ValueError(f"rank index {rank_index} is outside 0..{NUM_RANKS - 1}")
    if not 0 <= suit_index < NUM_SUITS:
        raise ValueError(f"suit index {suit_index} is outside 0..{NUM_SUITS - 1}")
    return rank_index * NUM_SUITS + suit_index


def rank_of(card: int) -> int:
    """Rank index of a card: 0 for '3', 1 for '4', ..., 11 for 'A', 12 for '2'."""
    return validate_card(card) // NUM_SUITS


def suit_of(card: int) -> int:
    """Suit index of a card: 0 spades, 1 clubs, 2 diamonds, 3 hearts."""
    return validate_card(card) % NUM_SUITS


def card_to_str(card: int) -> str:
    """Human-readable form, e.g. ``card_to_str(0) == '3S'`` and ``card_to_str(51) == '2H'``."""
    return RANK_LABELS[rank_of(card)] + SUIT_LABELS[suit_of(card)]


def cards_to_str(cards: Iterable[int]) -> str:
    """Space-separated human-readable cards, in the order given."""
    return " ".join(card_to_str(card) for card in cards)


def parse_card(text: str) -> int:
    """Parse one card such as ``'4H'``, ``'10D'``, ``'td'`` or ``'K♣'``."""
    token = text.strip().upper()
    rank_text, suit_text = token[:-1], token[-1:]
    if rank_text not in _RANK_FROM_TEXT or suit_text not in _SUIT_FROM_TEXT:
        raise ValueError(
            f"cannot parse card {text!r}: expected a rank (3-10, J, Q, K, A, 2) "
            "followed by a suit (S, C, D, H), for example '10D' or 'KC'"
        )
    return make_card(_RANK_FROM_TEXT[rank_text], _SUIT_FROM_TEXT[suit_text])


def parse_cards(text: str) -> list[int]:
    """Parse cards separated by spaces and/or commas, e.g. ``'4S 4H, 10D'``.

    Order and duplicates are preserved so that validation can report duplicates
    instead of silently dropping them.
    """
    return [parse_card(token) for token in text.replace(",", " ").split()]


def group_by_rank(cards: Iterable[int]) -> tuple[tuple[int, ...], ...]:
    """Split cards by rank: entry ``r`` holds the given cards of rank index ``r``, ascending."""
    groups: list[list[int]] = [[] for _ in range(NUM_RANKS)]
    for card in sorted(cards):
        groups[rank_of(card)].append(card)
    return tuple(tuple(group) for group in groups)
