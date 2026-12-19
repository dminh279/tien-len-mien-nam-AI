"""Reproducible runtime benchmark for the exact DP, with brute force where feasible.

Run from the repository root:

    python benchmarks/benchmark_pair_probability.py

Every scenario is dealt from a fixed seed, so each run analyses exactly the same
game states. Timings depend on the machine; README.md records one run together
with the machine and Python version it ran on.
"""

import platform
import random
import statistics
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import TypeVar

# Let the script run directly (python benchmarks/...) by putting the repository root on the path.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.cards import cards_to_str  # noqa: E402
from games.tien_len.rules import SAME_RANK_KINDS, move_strength, same_rank_kind  # noqa: E402
from probability.brute_force import brute_force_counter_counts  # noqa: E402
from probability.counter_probability import calculate_counter_probability  # noqa: E402
from probability.counters import analyse_rank, counter_profile  # noqa: E402

DP_REPEATS = 15
BRUTE_FORCE_LIMIT = 300_000  # allocations; beyond this a single brute-force run takes too long to time
ALL = (True, True, True)
SIZE_OF_KIND = {kind: size for size, kind in SAME_RANK_KINDS.items()}
T = TypeVar("T")


@dataclass(frozen=True)
class Scenario:
    stage: str
    my_hand_size: int
    opponent_card_counts: tuple[int, int, int]
    eligible_opponents: tuple[bool, bool, bool]
    seed: int
    kind: str = "pair"  # "single", "pair" or "triple"
    proposed: str = "weakest"  # propose the "weakest" or "strongest" move of that kind in the hand


SCENARIOS = (
    Scenario("early (opening lead)", 13, (13, 13, 13), ALL, seed=1),
    Scenario("early (opening lead)", 13, (13, 13, 13), ALL, seed=1, proposed="strongest"),
    Scenario("early", 11, (12, 11, 12), ALL, seed=2, proposed="strongest"),
    Scenario("mid", 8, (9, 7, 8), (True, False, True), seed=3),
    Scenario("mid", 7, (7, 6, 5), ALL, seed=4, proposed="strongest"),
    Scenario("late", 6, (5, 5, 4), ALL, seed=5),
    Scenario("late", 5, (5, 4, 3), (True, True, False), seed=6),
    Scenario("late", 4, (3, 2, 4), ALL, seed=7),
    # Seeds for the single and triple rows were picked so that P(can beat) is strictly between
    # 0 and 1; many deals give exactly 0 or 1 for these kinds, which exercises the DP less.
    Scenario("mid", 8, (9, 7, 8), (True, False, True), seed=1, kind="single", proposed="strongest"),
    Scenario("late", 4, (3, 2, 4), (True, False, True), seed=1, kind="single", proposed="strongest"),
    Scenario("early (opening lead)", 13, (13, 13, 13), ALL, seed=4, kind="triple"),
    Scenario("late", 6, (5, 5, 4), ALL, seed=3, kind="triple"),
    # Every allocation is safe here, so no DP state is ever cut off: the largest state space for 13-13-13.
    Scenario("stress: nobody eligible", 13, (13, 13, 13), (False, False, False), seed=1),
)


def deal(scenario: Scenario) -> tuple[list[int], list[int], tuple[int, ...]]:
    """Deal a reproducible game state: (my_hand, played_cards, proposed_move).

    The deck is shuffled with the scenario's seed, stepping the seed by 1000 until
    the main player's hand holds a move of the requested kind. The opponents' real
    hands are hidden, so only their sizes matter; every other card counts as
    played. The proposed move is the weakest or strongest of that kind in the hand.
    """
    size = SIZE_OF_KIND[scenario.kind]
    seed = scenario.seed
    while True:
        deck = list(range(52))
        random.Random(seed).shuffle(deck)
        hand = sorted(deck[: scenario.my_hand_size])
        moves = [move for move in combinations(hand, size) if same_rank_kind(move) == scenario.kind]
        if moves:
            break
        seed += 1000
    hidden = deck[scenario.my_hand_size : scenario.my_hand_size + sum(scenario.opponent_card_counts)]
    played = sorted(set(deck) - set(hand) - set(hidden))
    choose = max if scenario.proposed == "strongest" else min
    return hand, played, choose(moves, key=move_strength)


def timed(function: Callable[[], T], repeats: int) -> tuple[T, float]:
    """Run ``function`` ``repeats`` times; return its value and the median wall-clock time in seconds.

    The engine caches rule probes and rank analyses; they are cleared before every run so that
    each timing is a cold, first-time query, comparable with engines that had no cache.
    """
    timings = []
    for _ in range(repeats):
        counter_profile.cache_clear()
        analyse_rank.cache_clear()
        start = time.perf_counter()
        value = function()
        timings.append(time.perf_counter() - start)
    return value, statistics.median(timings)


def format_count(number: int) -> str:
    return f"{number:,}" if number < 10**7 else f"{number:.3e}"


def main() -> None:
    print(f"Python {platform.python_version()} on {platform.platform()}, CPU: {platform.processor() or 'unknown'}")
    print(f"DP time: median of {DP_REPEATS} runs. Brute force: one run, only up to {BRUTE_FORCE_LIMIT:,} allocations.")
    print()
    print(
        "| Stage | Unknown cards | Opponent sizes | Eligible | Proposed move (in hand) | Allocations "
        "| Reachable DP states (max per layer) | DP time | Brute-force time | Counts agree | P(can beat) |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for scenario in SCENARIOS:
        hand, played, move = deal(scenario)

        def exact():
            return calculate_counter_probability(
                hand, played, scenario.opponent_card_counts, move, scenario.eligible_opponents
            )

        result, dp_seconds = timed(exact, DP_REPEATS)

        if result.total_allocations <= BRUTE_FORCE_LIMIT:

            def brute():
                return brute_force_counter_counts(
                    result.unknown_cards,
                    result.opponent_card_counts,
                    result.proposed_move,
                    result.eligible_opponents,
                    max_allocations=BRUTE_FORCE_LIMIT,
                )

            reference, brute_seconds = timed(brute, 1)
            same = (reference.total_allocations, reference.safe_allocations) == (
                result.total_allocations,
                result.safe_allocations,
            )
            brute_text, agree_text = f"{brute_seconds * 1000:,.0f} ms", "yes" if same else "NO"
        else:
            brute_text, agree_text = "not run (too many allocations)", "n/a"

        eligible = " ".join("y" if flag else "n" for flag in result.eligible_opponents)
        sizes = "-".join(str(size) for size in result.opponent_card_counts)
        states = f"{result.reachable_dp_states:,} ({max(result.dp_layer_sizes)})"
        if result.probability in (0, 1):
            probability_text = f"exactly {result.probability}"
        else:
            probability_text = f"{result.percentage:.4f}%"
        print(
            f"| {scenario.stage} | {result.unknown_card_count} | {sizes} | {eligible} "
            f"| {cards_to_str(move)} ({scenario.proposed} {scenario.kind}) "
            f"| {format_count(result.total_allocations)} | {states} | {dp_seconds * 1000:.2f} ms "
            f"| {brute_text} | {agree_text} | {probability_text} |"
        )


if __name__ == "__main__":
    main()
