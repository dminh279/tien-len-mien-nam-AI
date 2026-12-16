"""The main player's view of a four-player Tiến Lên Miền Nam game.

Known to the main player: their own hand, every card played so far, how many
cards each opponent holds, and which opponents may still respond in the current
round. Unknown: which opponent holds which of the remaining cards.

    unknown_cards = deck - my_hand - played_cards

and the game must satisfy ``len(unknown_cards) == sum(opponent_card_counts)``.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from core.cards import DECK_SIZE, FULL_DECK, cards_to_str
from core.validation import validate_cards, validate_flags, validate_hand_sizes

NUM_PLAYERS = 4
NUM_OPPONENTS = NUM_PLAYERS - 1
CARDS_PER_PLAYER = 13


@dataclass(frozen=True)
class PlayerView:
    """Validated information available to the main player. Build it with :func:`make_player_view`.

    ``eligible_opponents[i]`` says whether opponent ``i`` may respond in the
    current round. An ineligible opponent (for example one who has passed)
    still holds ``opponent_card_counts[i]`` of the unknown cards.
    """

    my_hand: tuple[int, ...]
    played_cards: tuple[int, ...]
    opponent_card_counts: tuple[int, ...]
    eligible_opponents: tuple[bool, ...]
    unknown_cards: tuple[int, ...]


def make_player_view(
    my_hand: Iterable[int],
    played_cards: Iterable[int],
    opponent_card_counts: Sequence[int],
    eligible_opponents: Sequence[bool],
) -> PlayerView:
    """Validate a game state from the main player's point of view and derive the unknown cards.

    Raises ``TypeError`` or ``ValueError`` for invalid card IDs, duplicate
    cards, cards that are both in the hand and played, hand sizes that are
    negative or larger than 13, the wrong number of opponents, a game that is
    already over, and card counts that do not add up to 52.
    """
    hand = validate_cards(my_hand, "my_hand")
    played = validate_cards(played_cards, "played_cards")
    counts = validate_hand_sizes(opponent_card_counts, "opponent_card_counts")
    if len(counts) != NUM_OPPONENTS:
        raise ValueError(f"a {NUM_PLAYERS}-player game has {NUM_OPPONENTS} opponents, got {len(counts)} hand sizes")
    eligible = validate_flags(eligible_opponents, NUM_OPPONENTS, "eligible_opponents")

    in_both = set(hand) & set(played)
    if in_both:
        raise ValueError(f"cards cannot be both in my_hand and already played: {cards_to_str(sorted(in_both))}")
    if not hand:
        raise ValueError("my_hand is empty: the main player has already finished")
    if len(hand) > CARDS_PER_PLAYER:
        raise ValueError(f"my_hand has {len(hand)} cards, but each player is dealt only {CARDS_PER_PLAYER}")
    for index, count in enumerate(counts):
        if count > CARDS_PER_PLAYER:
            raise ValueError(f"opponent {index + 1} cannot hold {count} cards; each player is dealt only {CARDS_PER_PLAYER}")
    if sum(counts) == 0:
        raise ValueError("every opponent has 0 cards, so the game is already over")

    unknown = tuple(sorted(FULL_DECK - set(hand) - set(played)))
    if len(unknown) != sum(counts):
        raise ValueError(
            f"inconsistent card counts: {DECK_SIZE} cards - {len(hand)} in my_hand - {len(played)} played "
            f"leaves {len(unknown)} unknown cards, but opponent_card_counts add up to {sum(counts)}"
        )
    return PlayerView(hand, played, counts, eligible, unknown)
