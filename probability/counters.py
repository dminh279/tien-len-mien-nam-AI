"""What counts as a counter to a proposed move, in the form the dynamic programme needs (Stage 1D).

The dynamic programme deals the unknown cards one rank at a time (3, 4, ..., A, 2).
To keep only *safe* partial deals it must recognise, as early as possible, that an
opponent has received a counter. Counters come in two shapes:

* **Same-rank counters**: a single, pair, triple or four of a kind lies inside one
  rank, so whether an opponent's cards at that rank contain one is decided there.
* **Sequence counters**: a straight or consecutive pairs spans several ranks. A run
  of ``L`` consecutive ranks ending at rank ``e`` is a counter or not depending only
  on ``L``, ``e`` and the cards the opponent holds at ``e``: ordinary comparison looks
  at the top card only, and chopping looks only at the shape. The ranks before ``e``
  merely have to be present, which the DP records as a *streak* (see
  ``counter_probability.py``).

Neither predicate restates the rules. Both build real
:class:`~games.tien_len.combinations.Combination` objects and ask
:func:`~games.tien_len.combinations.counter_category`, the function the game tracker
relies on too, so the engine and the tracker cannot disagree about what beats what.
Which shapes can counter a target at all is found the same way, by probing the rule
functions (:func:`counter_profile`).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations

from core.cards import NUM_SUITS
from games.tien_len.combinations import (
    CONSECUTIVE_PAIRS,
    COUNTER_CATEGORIES,
    ORDINARY,
    SAME_RANK_KIND_BY_SIZE,
    STRAIGHT,
    ChoppingRules,
    Combination,
    chop_category,
    chops,
    counter_category,
)
from games.tien_len.rules import RANK_OF_TWOS, TienLenRules

LAST_SEQUENCE_RANK = RANK_OF_TWOS - 1
"""2s never join a straight or consecutive pairs, so a sequence ends at an ace at the latest."""

MIN_CARDS_PER_RANK = {STRAIGHT: 1, CONSECUTIVE_PAIRS: 2}
"""How many cards of a rank an opponent needs for that rank to extend a run."""

LONGEST_RUN = {STRAIGHT: LAST_SEQUENCE_RANK + 1, CONSECUTIVE_PAIRS: 6}
"""Longest sequences worth probing: 3 to A for straights; six pairs already need 12 of 13 cards."""


@dataclass(frozen=True)
class SequenceFamily:
    """Sequence counters of one kind: runs of the listed lengths (in ranks) can counter the target."""

    kind: str
    lengths: tuple[int, ...]

    @property
    def min_cards(self) -> int:
        return MIN_CARDS_PER_RANK[self.kind]

    @property
    def cap(self) -> int:
        """Largest streak value the DP needs to remember (see ``counter_probability.py``)."""
        return max(self.lengths) - 1


@dataclass(frozen=True)
class CounterProfile:
    """Which combinations can counter ``target`` under the rules, restricted to ``categories``."""

    target: Combination
    rules: TienLenRules
    chopping: ChoppingRules
    categories: frozenset[str]  # categories that count and can occur for this target
    same_rank_sizes: tuple[int, ...]  # subset sizes worth testing inside one rank
    families: tuple[SequenceFamily, ...]  # sequence counters, at most one family per kind

    def category(self, combination: Combination) -> str | None:
        """The counter category of ``combination`` if it counts for this question, else None."""
        found = counter_category(combination, self.target, self.rules, self.chopping)
        return found if found in self.categories else None

    @property
    def uses_streaks(self) -> bool:
        return bool(self.families)


def same_rank_combination(cards: Sequence[int]) -> Combination:
    """The single, pair, triple or four of a kind formed by distinct cards of one rank (not re-validated)."""
    return Combination(SAME_RANK_KIND_BY_SIZE[len(cards)], tuple(sorted(cards)))


def run_combination(kind: str, length: int, end_rank: int, top_cards: Sequence[int]) -> Combination:
    """A run of ``length`` ranks ending at ``end_rank`` whose top-rank cards are ``top_cards``.

    The lower ranks get stand-in cards (the lowest suits). Ordinary comparison of
    sequences looks only at the top rank's cards, and chopping only at the shape,
    so which lower cards the opponent really holds cannot change the answer. Tests
    confirm this against whole-hand enumeration.
    """
    per_rank = MIN_CARDS_PER_RANK[kind]
    lower = [rank * NUM_SUITS + suit for rank in range(end_rank - length + 1, end_rank) for suit in range(per_rank)]
    return Combination(kind, tuple(sorted(lower + list(top_cards))))


def _probe_chops(
    target: Combination, chopping: ChoppingRules, wanted: frozenset[str]
) -> tuple[set[int], dict[str, set[int]], set[str]]:
    """Shapes that can chop ``target`` in a wanted category, found by asking ``chops`` itself.

    Every same-rank size at every rank and every sequence length at every end rank is
    tried with stand-in cards. Chopping depends on shapes, not suits, but trying every
    rank keeps this correct even for a rule that looked at the challenger's rank.
    Returns the same-rank sizes, the run lengths per sequence kind, and the
    categories found.
    """
    same_rank: set[int] = set()
    runs: dict[str, set[int]] = {STRAIGHT: set(), CONSECUTIVE_PAIRS: set()}
    found: set[str] = set()

    def chop_counts(combination: Combination) -> bool:
        if not chops(combination, target, chopping) or chop_category(combination) not in wanted:
            return False
        found.add(chop_category(combination))
        return True

    for size in range(1, NUM_SUITS + 1):
        if any([chop_counts(same_rank_combination([rank * NUM_SUITS + s for s in range(size)])) for rank in range(RANK_OF_TWOS + 1)]):
            same_rank.add(size)
    for kind, longest in LONGEST_RUN.items():
        per_rank = MIN_CARDS_PER_RANK[kind]
        for length in range(3, longest + 1):
            if any([chop_counts(run_combination(kind, length, end, [end * NUM_SUITS + s for s in range(per_rank)]))
                    for end in range(length - 1, LAST_SEQUENCE_RANK + 1)]):
                runs[kind].add(length)
    return same_rank, runs, found


@lru_cache(maxsize=1024)
def counter_profile(
    target: Combination,
    rules: TienLenRules,
    chopping: ChoppingRules,
    categories: frozenset[str] | None = None,
) -> CounterProfile:
    """Which shapes can counter ``target``: ordinary ones of its own shape, plus the enabled chops.

    ``categories=None`` means every category. Ordinary play needs the same kind and
    the same number of cards (``ordinary_beats``), so the only ordinary shape is the
    target's own; whether a particular combination of that shape is stronger is
    decided card by card later.
    """
    wanted = frozenset(COUNTER_CATEGORIES) if categories is None else frozenset(categories)
    unknown = wanted - set(COUNTER_CATEGORIES)
    if unknown:
        raise ValueError(f"unknown counter categories: {sorted(unknown)}; choose from {COUNTER_CATEGORIES}")
    chop_wanted = wanted - {ORDINARY}
    if chop_wanted and chopping.enabled:
        same_rank, runs, present = _probe_chops(target, chopping, chop_wanted)
    else:
        same_rank, runs, present = set(), {STRAIGHT: set(), CONSECUTIVE_PAIRS: set()}, set()
    if ORDINARY in wanted:
        present.add(ORDINARY)
        if target.kind in (STRAIGHT, CONSECUTIVE_PAIRS):
            runs[target.kind].add(target.size // MIN_CARDS_PER_RANK[target.kind])
        else:
            same_rank.add(target.size)
    families = tuple(SequenceFamily(kind, tuple(sorted(lengths))) for kind, lengths in runs.items() if lengths)
    return CounterProfile(target, rules, chopping, frozenset(present), tuple(sorted(same_rank)), families)


@dataclass(frozen=True)
class RankAnalysis:
    """Counters an opponent could hold at one rank, for every subset of that rank's unknown cards.

    Subsets are bit masks over ``cards`` (bit j set: the opponent holds ``cards[j]``).

    same_rank[mask]:          categories of same-rank counters among those cards.
    extends[f][mask]:         whether those cards extend a run of family ``f`` (enough cards, not 2s).
    run_ends[f][mask][i]:     categories of a run of family ``f`` with length ``f.lengths[i]`` that
                              ends at this rank, using these cards at the top. Only meaningful if
                              the run's earlier ranks are present, which the DP's streak ensures.
    """

    rank: int
    cards: tuple[int, ...]
    same_rank: tuple[frozenset[str], ...]
    extends: tuple[tuple[bool, ...], ...]
    run_ends: tuple[tuple[tuple[frozenset[str], ...], ...], ...]


def _members(cards: Sequence[int], mask: int) -> list[int]:
    return [card for bit, card in enumerate(cards) if mask >> bit & 1]


@lru_cache(maxsize=8192)
def analyse_rank(rank: int, cards: tuple[int, ...], profile: CounterProfile) -> RankAnalysis:
    """Evaluate every subset of one rank's unknown cards against ``profile`` (at most 16 subsets).

    Cached: the several DP runs of one report share the profile and the cards.
    """
    cards = tuple(cards)
    masks = range(1 << len(cards))

    # Same-rank counters: classify each small subset once, then take unions.
    subset_category: dict[int, str] = {}
    for mask in masks:
        chosen = _members(cards, mask)
        if len(chosen) in profile.same_rank_sizes:
            found = profile.category(same_rank_combination(chosen))
            if found:
                subset_category[mask] = found
    same_rank = tuple(
        frozenset(found for sub, found in subset_category.items() if sub & mask == sub) for mask in masks
    )

    extends, run_ends = [], []
    for family in profile.families:
        can_extend = rank <= LAST_SEQUENCE_RANK
        extends.append(tuple(can_extend and bin(mask).count("1") >= family.min_cards for mask in masks))
        per_length = []
        for length in family.lengths:
            top_category: dict[int, str] = {}
            if can_extend and rank >= length - 1:
                for top in combinations(range(len(cards)), family.min_cards):
                    top_mask = sum(1 << bit for bit in top)
                    found = profile.category(run_combination(family.kind, length, rank, [cards[bit] for bit in top]))
                    if found:
                        top_category[top_mask] = found
            per_length.append(
                tuple(frozenset(found for top, found in top_category.items() if top & mask == top) for mask in masks)
            )
        # Regroup as run_ends[mask][length index].
        run_ends.append(tuple(tuple(per_length[i][mask] for i in range(len(family.lengths))) for mask in masks))
    return RankAnalysis(rank, cards, same_rank, tuple(extends), tuple(run_ends))


def counted(categories: Iterable[str], ordinary_counts: bool, chop_counts: bool) -> bool:
    """Whether any of ``categories`` counts for an opponent with these eligibilities."""
    return any((ordinary_counts if category == ORDINARY else chop_counts) for category in categories)
