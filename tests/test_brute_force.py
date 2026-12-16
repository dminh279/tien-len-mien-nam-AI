from math import factorial

import pytest

from core.cards import parse_cards
from probability.brute_force import brute_force_pair_counter_counts, iter_allocations


@pytest.mark.parametrize("sizes", [(0, 0, 0), (2, 2, 0), (3, 3, 0), (2, 1, 3), (1, 1, 1, 1), (5,)])
def test_iter_allocations_lists_every_partition_exactly_once(sizes):
    cards = list(range(sum(sizes)))
    allocations = list(iter_allocations(cards, sizes))
    expected = factorial(sum(sizes))
    for size in sizes:
        expected //= factorial(size)
    assert len(allocations) == expected
    assert len(set(allocations)) == expected
    for hands in allocations:
        assert [len(hand) for hand in hands] == list(sizes)
        assert sorted(card for hand in hands for card in hand) == cards


def test_brute_force_on_test_case_1():
    counts = brute_force_pair_counter_counts(parse_cards("KS KH AS AH"), (2, 2, 0), parse_cards("4S 4H"))
    assert (counts.total_allocations, counts.safe_allocations, counts.unsafe_allocations) == (6, 4, 2)


def test_brute_force_refuses_huge_enumerations():
    unknown = list(range(8, 47))  # 39 cards, none of them 4S (4) or 4H (7)
    with pytest.raises(ValueError, match="dynamic programme"):
        brute_force_pair_counter_counts(unknown, (13, 13, 13), parse_cards("4S 4H"))
