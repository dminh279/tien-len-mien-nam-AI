"""Recognising and comparing every Tiến Lên Miền Nam combination.

The game tracker and the probability engine both use this module, so they agree
on what each combination is and on what may be played on what
(:func:`counter_category`).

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

SAME_RANK_KIND_BY_SIZE = {1: SINGLE, 2: PAIR, 3: TRIPLE, 4: FOUR_OF_A_KIND}
_SAME_RANK_KIND = SAME_RANK_KIND_BY_SIZE

# Kinds of counter, as reported by counter_category. A counter of the same kind and
# size that is stronger is "ordinary"; the others are the special chopping combinations.
ORDINARY = "ordinary"
CHOP_FOUR_OF_A_KIND = "chop_four_of_a_kind"
CHOP_THREE_PAIRS = "chop_three_pairs"
CHOP_FOUR_PAIRS = "chop_four_pairs"
COUNTER_CATEGORIES = (ORDINARY, CHOP_FOUR_OF_A_KIND, CHOP_THREE_PAIRS, CHOP_FOUR_PAIRS)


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

    def name(self) -> str:
        """The kind in words, e.g. 'pair', '4-card straight' or '3 consecutive pairs'."""
        if self.kind == CONSECUTIVE_PAIRS:
            return f"{self.size // 2} consecutive pairs"
        if self.kind == STRAIGHT:
            return f"{self.size}-card straight"
        return self.kind.replace("_", " ")

    def describe(self) -> str:
        return f"{self.name()} {cards_to_str(self.cards)}"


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


NO_CHOPPING = ChoppingRules(enabled=False)
"""Ordinary play only: no combination chops anything."""

CHOPPING_DESCRIPTIONS = {
    "enabled": "Allow chopping (special combinations may beat 2s and other chops)",
    "three_pairs_chop_single_two": "Three consecutive pairs chop a single 2",
    "four_of_a_kind_chops_single_two": "Four of a kind chops a single 2",
    "four_of_a_kind_chops_pair_of_twos": "Four of a kind chops a pair of 2s",
    "four_of_a_kind_chops_three_pairs": "Four of a kind chops three consecutive pairs",
    "four_pairs_chop_single_two": "Four consecutive pairs chop a single 2",
    "four_pairs_chop_pair_of_twos": "Four consecutive pairs chop a pair of 2s",
    "four_pairs_chop_four_of_a_kind": "Four consecutive pairs chop four of a kind",
    "four_pairs_chop_three_pairs": "Four consecutive pairs chop three consecutive pairs",
}
"""One line per ChoppingRules field, for settings screens and printed rules."""

KIND_NAMES = {
    SINGLE: "single",
    PAIR: "pair",
    TRIPLE: "triple",
    FOUR_OF_A_KIND: "four of a kind",
    STRAIGHT: "straight",
    CONSECUTIVE_PAIRS: "consecutive pairs",
}


def describe_category(category: str, target: Combination) -> str:
    """A short label for a counter category, e.g. 'Stronger straight' or 'Four of a kind (chop)'."""
    if category == ORDINARY:
        return f"Stronger {KIND_NAMES[target.kind]}" if target.kind != SINGLE else "Higher single"
    return {
        CHOP_FOUR_OF_A_KIND: "Four of a kind (chop)",
        CHOP_THREE_PAIRS: "Three consecutive pairs (chop)",
        CHOP_FOUR_PAIRS: "Four consecutive pairs (chop)",
    }[category]


def chop_category(challenger: Combination) -> str:
    """The counter category of a chopping combination: four of a kind, three or four consecutive pairs."""
    if challenger.kind == FOUR_OF_A_KIND:
        return CHOP_FOUR_OF_A_KIND
    if challenger.kind == CONSECUTIVE_PAIRS and challenger.size in (6, 8):
        return CHOP_THREE_PAIRS if challenger.size == 6 else CHOP_FOUR_PAIRS
    raise ValueError(f"{challenger.describe()} is not a chopping combination")


def counter_category(
    challenger: Combination,
    target: Combination,
    rules: TienLenRules = DEFAULT_RULES,
    chopping: ChoppingRules = DEFAULT_CHOPPING,
) -> str | None:
    """How ``challenger`` may be played on ``target``: ``ORDINARY``, a ``CHOP_*`` category, or None.

    This is the single rule the game tracker and the probability engine share:
    a combination is a legal counter exactly when this returns a category.
    """
    if ordinary_beats(challenger, target, rules):
        return ORDINARY
    if chops(challenger, target, chopping):
        return chop_category(challenger)
    return None
