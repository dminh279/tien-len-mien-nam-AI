"""Recognising and comparing every Tiến Lên Miền Nam combination the game tracker may meet.

The probability engine only needs singles, pairs and triples (see ``rules.py``).
The game tracker follows real games, so it also recognises four of a kind,
straights and consecutive pairs, and knows the common chopping rules.

* single, pair, triple, four of a kind: one to four cards of one rank.
* straight (sảnh): three or more cards of consecutive ranks, one card per rank.
* consecutive pairs (đôi thông): three or more pairs of consecutive ranks.

2s are the highest rank and never take part in a straight or in consecutive pairs.

Ordinary play: a combination beats one of the same kind and the same number of
cards whose highest card is weaker. Singles, pairs and triples use exactly the
comparison of ``rules.beats``, so the tracker and the probability engine agree.

Chopping (chặt): some special combinations may beat 2s and other special
combinations. The relations differ between platforms, so each one can be switched
off in :class:`ChoppingRules`.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from core.cards import cards_to_str, rank_of, suit_of
from core.validation import validate_cards
from games.tien_len.rules import DEFAULT_RULES, PAIR, RANK_OF_TWOS, SINGLE, TRIPLE, TienLenRules, beats

FOUR_OF_A_KIND = "four_of_a_kind"
STRAIGHT = "straight"
CONSECUTIVE_PAIRS = "consecutive_pairs"

_SAME_RANK_KIND = {1: SINGLE, 2: PAIR, 3: TRIPLE, 4: FOUR_OF_A_KIND}


@dataclass(frozen=True)
class Combination:
    """A recognised combination. ``cards`` are sorted by card ID."""

    kind: str
    cards: tuple[int, ...]

    @property
    def size(self) -> int:
        return len(self.cards)

    @property
    def top_rank(self) -> int:
        return max(rank_of(card) for card in self.cards)

    def describe(self) -> str:
        if self.kind == CONSECUTIVE_PAIRS:
            name = f"{self.size // 2} consecutive pairs"
        elif self.kind == STRAIGHT:
            name = f"{self.size}-card straight"
        else:
            name = self.kind.replace("_", " ")
        return f"{name} {cards_to_str(self.cards)}"


def recognise(cards: Sequence[int]) -> Combination | None:
    """The combination formed by ``cards``, or None if they form no recognised combination."""
    checked = validate_cards(cards, "cards")
    if not checked:
        return None
    ranks = [rank_of(card) for card in checked]
    distinct = sorted(set(ranks))
    if len(distinct) == 1:
        return Combination(_SAME_RANK_KIND[len(checked)], checked)
    if RANK_OF_TWOS in distinct or distinct != list(range(distinct[0], distinct[0] + len(distinct))):
        return None  # 2s never join a sequence, and the ranks must be consecutive
    per_rank = {ranks.count(rank) for rank in distinct}
    if per_rank == {1} and len(distinct) >= 3:
        return Combination(STRAIGHT, checked)
    if per_rank == {2} and len(distinct) >= 3:
        return Combination(CONSECUTIVE_PAIRS, checked)
    return None


def top_strength(combination: Combination, rules: TienLenRules = DEFAULT_RULES) -> tuple[int, int]:
    """(rank, suit strength) of the combination's highest card under the configured suit order."""
    top = combination.top_rank
    return (top, max(rules.suit_strength(suit_of(card)) for card in combination.cards if rank_of(card) == top))


def ordinary_beats(challenger: Combination, target: Combination, rules: TienLenRules = DEFAULT_RULES) -> bool:
    """True if ``challenger`` beats ``target`` in ordinary play: same kind, same size, stronger top card."""
    if challenger.kind != target.kind or challenger.size != target.size:
        return False
    if challenger.kind in (SINGLE, PAIR, TRIPLE):
        return beats(challenger.cards, target.cards, rules)
    return top_strength(challenger, rules) > top_strength(target, rules)


@dataclass(frozen=True)
class ChoppingRules:
    """Which special combinations may chop which targets, when played in turn.

    The defaults follow common Tiến Lên Miền Nam rules. Chopping a chop with a
    bigger combination of the same kind (four of a kind on four of a kind, and so
    on) is ordinary play and needs no switch. Chopping out of turn, which some
    house rules allow, is not supported by the tracker.
    """

    enabled: bool = True
    three_pairs_chop_single_two: bool = True
    four_of_a_kind_chops_single_two: bool = True
    four_of_a_kind_chops_pair_of_twos: bool = True
    four_of_a_kind_chops_three_pairs: bool = True
    four_pairs_chop_single_two: bool = True
    four_pairs_chop_pair_of_twos: bool = True
    four_pairs_chop_four_of_a_kind: bool = True
    four_pairs_chop_three_pairs: bool = True


DEFAULT_CHOPPING = ChoppingRules()


def chops(challenger: Combination, target: Combination, chopping: ChoppingRules = DEFAULT_CHOPPING) -> bool:
    """True if ``challenger`` may chop ``target`` under the enabled chopping relations."""
    if not chopping.enabled:
        return False
    single_two = target.kind == SINGLE and target.top_rank == RANK_OF_TWOS
    pair_of_twos = target.kind == PAIR and target.top_rank == RANK_OF_TWOS
    three_pairs = target.kind == CONSECUTIVE_PAIRS and target.size == 6
    if challenger.kind == CONSECUTIVE_PAIRS and challenger.size == 6:
        return single_two and chopping.three_pairs_chop_single_two
    if challenger.kind == FOUR_OF_A_KIND:
        return (
            (single_two and chopping.four_of_a_kind_chops_single_two)
            or (pair_of_twos and chopping.four_of_a_kind_chops_pair_of_twos)
            or (three_pairs and chopping.four_of_a_kind_chops_three_pairs)
        )
    if challenger.kind == CONSECUTIVE_PAIRS and challenger.size == 8:
        return (
            (single_two and chopping.four_pairs_chop_single_two)
            or (pair_of_twos and chopping.four_pairs_chop_pair_of_twos)
            or (target.kind == FOUR_OF_A_KIND and chopping.four_pairs_chop_four_of_a_kind)
            or (three_pairs and chopping.four_pairs_chop_three_pairs)
        )
    return False
