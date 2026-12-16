"""Input validation shared by the game and probability layers.

The checks are deliberately strict. A probability computed from an inconsistent
state is worse than no answer, so bad input raises immediately with a message
that says what is wrong.
"""

from collections.abc import Iterable, Sequence

from core.cards import cards_to_str, validate_card


def validate_cards(cards: Iterable[int], name: str) -> tuple[int, ...]:
    """Check every card ID, reject duplicates, and return the cards sorted."""
    if isinstance(cards, (str, bytes)):
        raise TypeError(f"{name} must be a collection of card IDs, not a string; use core.cards.parse_cards first")
    checked: list[int] = []
    for card in cards:
        try:
            checked.append(validate_card(card))
        except (TypeError, ValueError) as error:
            raise type(error)(f"{name}: {error}") from None

    seen: set[int] = set()
    duplicates: set[int] = set()
    for card in checked:
        if card in seen:
            duplicates.add(card)
        seen.add(card)
    if duplicates:
        raise ValueError(f"{name} contains duplicate cards: {cards_to_str(sorted(duplicates))}")
    return tuple(sorted(checked))


def validate_hand_sizes(sizes: Sequence[int], name: str) -> tuple[int, ...]:
    """Check a sequence of per-opponent hand sizes: at least one, each a non-negative int."""
    if isinstance(sizes, (str, bytes)) or not isinstance(sizes, Sequence):
        raise TypeError(f"{name} must be a sequence of integers, got {sizes!r}")
    if len(sizes) == 0:
        raise ValueError(f"{name} must describe at least one opponent")
    for index, size in enumerate(sizes):
        if isinstance(size, bool) or not isinstance(size, int):
            raise TypeError(f"{name}[{index}] must be an integer, got {size!r}")
        if size < 0:
            raise ValueError(f"{name}[{index}] is negative ({size}); hand sizes cannot be negative")
    return tuple(sizes)


def validate_flags(flags: Sequence[bool], expected_length: int, name: str) -> tuple[bool, ...]:
    """Check a sequence of booleans with one entry per opponent.

    Only real ``bool`` values are accepted, so that ``0``/``1`` or strings such as
    ``"no"`` (which is truthy) cannot be misread.
    """
    if isinstance(flags, (str, bytes)) or not isinstance(flags, Sequence):
        raise TypeError(f"{name} must be a sequence of booleans, got {flags!r}")
    if len(flags) != expected_length:
        raise ValueError(f"{name} has {len(flags)} entries but there are {expected_length} opponents")
    for index, flag in enumerate(flags):
        if not isinstance(flag, bool):
            raise TypeError(f"{name}[{index}] must be True or False, got {flag!r}")
    return tuple(flags)
