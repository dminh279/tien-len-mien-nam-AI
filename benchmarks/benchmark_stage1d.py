"""Reproducible timings for the Stage 1D engine: every counter category, early to late game.

Run from the repository root:

    python benchmarks/benchmark_stage1d.py

Positions come from fixed seeds, so every run measures the same queries. For each
query the table gives the number of unknown cards, the number of reachable DP
states (summed over the 14 layers), the largest layer, the median time, the peak
memory the query allocated (tracemalloc, measured in a separate run because
tracing slows Python down), and, for small positions, whether brute force agrees.

The last table compares ordinary singles, pairs and triples with the engine as it
was before Stage 1D, loaded from git (commit 10319d0).
"""

import importlib.util
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.cards import parse_cards  # noqa: E402
from games.tien_len.combinations import DEFAULT_CHOPPING, ChoppingRules  # noqa: E402
from probability.brute_force import brute_force_counter_counts  # noqa: E402
from probability.counter_probability import calculate_counter_probability_from_unknown, solve_counter  # noqa: E402
from probability.counters import analyse_rank, counter_profile  # noqa: E402
from probability.query import CounterQuery  # noqa: E402

REPEATS = 7
OFF = ChoppingRules(**{name: False for name in ChoppingRules.__dataclass_fields__})
ONLY_THREE_PAIRS = replace(OFF, enabled=True, three_pairs_chop_single_two=True)
HAND = parse_cards("3S 4S 5S 6S 7S 8S 9S 9C 9D 9H 10H 2D 2H")  # runs, four nines and two 2s
PAIRS_HAND = parse_cards("4S 4C 5S 5C 6S 6C 7S 7C JH QD KS 2D 2H")  # four consecutive pairs
# One card of every rank: the opponents hold three of each, so no run is blocked and the straight
# streaks are as varied as they can be. The hardest case for straights.
SPREAD_HAND = parse_cards("3S 4C 5D 6H 7S 8C 9D 10H JS QC KD AH 2S")


def position(hand, played, counts, seed=0):
    """Unknown cards and hand sizes after ``played`` random other cards are gone."""
    rng = random.Random(seed)
    others = [card for card in range(52) if card not in set(hand)]
    rng.shuffle(others)
    unknown = sorted(others[played:])
    assert len(unknown) == sum(counts), (len(unknown), counts)
    return unknown, counts


def clear_caches():
    """Forget cached rule probes and rank analyses, so every timing is a cold, first-time query."""
    counter_profile.cache_clear()
    analyse_rank.cache_clear()


def median_ms(function):
    timings = []
    for _ in range(REPEATS):
        clear_caches()
        start = time.perf_counter()
        function()
        timings.append(time.perf_counter() - start)
    return statistics.median(timings) * 1000


def peak_kib(function):
    clear_caches()
    tracemalloc.start()
    function()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return peak / 1024


def scenarios():
    early = position(HAND, 0, (13, 13, 13))
    early_pairs = position(PAIRS_HAND, 0, (13, 13, 13))
    spread = position(SPREAD_HAND, 0, (13, 13, 13))
    mid = position(HAND, 19, (8, 7, 5), seed=1)
    late = position(HAND, 30, (4, 3, 2), seed=2)
    three_c_fixed = {parse_cards("3C")[0]: 0}
    rows = [
        ("Early", "single 7S, ordinary only (fast path)", early, "7S", None, {}),
        ("Early", "pair 9C 9D, ordinary only (fast path)", early, "9C 9D", None, {}),
        ("Early", "triple 9C 9D 9H, ordinary only", early, "9C 9D 9H", None, {}),
        ("Early", "single 2H, chopping off (fast path)", early, "2H", OFF, {}),
        ("Early", "single 2H, only three pairs chop", early, "2H", ONLY_THREE_PAIRS, {}),
        ("Early", "single 2H, every chop", early, "2H", DEFAULT_CHOPPING, {}),
        ("Early", "single 2H, every chop, one target", early, "2H", DEFAULT_CHOPPING, {"target_opponents": (True, False, False)}),
        ("Early", "single 2H, every chop, 3C fixed", early, "2H", DEFAULT_CHOPPING, {"fixed_owners": three_c_fixed}),
        ("Early", "pair 2D 2H, every chop", early, "2D 2H", DEFAULT_CHOPPING, {}),
        ("Early", "four of a kind 9s, every chop", early, "9S 9C 9D 9H", DEFAULT_CHOPPING, {}),
        ("Early", "3-card straight 7S 8S 9S", early, "7S 8S 9S", DEFAULT_CHOPPING, {}),
        ("Early", "5-card straight 3S..7S", early, "3S 4S 5S 6S 7S", DEFAULT_CHOPPING, {}),
        ("Early", "7-card straight 3S..9S (all four 9s yours)", early, "3S 4S 5S 6S 7S 8S 9S", DEFAULT_CHOPPING, {}),
        ("Early", "3-card straight, spread hand", spread, "3S 4C 5D", DEFAULT_CHOPPING, {}),
        ("Early", "5-card straight, spread hand", spread, "3S 4C 5D 6H 7S", DEFAULT_CHOPPING, {}),
        ("Early", "8-card straight, spread hand", spread, "3S 4C 5D 6H 7S 8C 9D 10H", DEFAULT_CHOPPING, {}),
        ("Early", "10-card straight, spread hand", spread, "3S 4C 5D 6H 7S 8C 9D 10H JS QC", DEFAULT_CHOPPING, {}),
        ("Early", "three pairs 4-5-6, every chop", early_pairs, "4S 4C 5S 5C 6S 6C", DEFAULT_CHOPPING, {}),
        ("Early", "four pairs 4-5-6-7, every chop", early_pairs, "4S 4C 5S 5C 6S 6C 7S 7C", DEFAULT_CHOPPING, {}),
        ("Mid", "single 2H, every chop", mid, "2H", DEFAULT_CHOPPING, {}),
        ("Mid", "four of a kind 9s, every chop", mid, "9S 9C 9D 9H", DEFAULT_CHOPPING, {}),
        ("Mid", "5-card straight 3S..7S", mid, "3S 4S 5S 6S 7S", DEFAULT_CHOPPING, {}),
        ("Late", "single 2H, every chop", late, "2H", DEFAULT_CHOPPING, {}),
        ("Late", "pair 9C 9D, every chop", late, "9C 9D", DEFAULT_CHOPPING, {}),
        ("Late", "3-card straight 7S 8S 9S", late, "7S 8S 9S", DEFAULT_CHOPPING, {}),
    ]
    return rows


def old_engine():
    """The pre-Stage-1D counter_probability module, loaded from git into a temporary module."""
    source = subprocess.run(["git", "show", "10319d0:probability/counter_probability.py"], cwd=ROOT,
                            capture_output=True, text=True, check=True).stdout
    folder = Path(tempfile.mkdtemp())
    path = folder / "old_counter_probability.py"
    path.write_text(source, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("old_counter_probability", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    print(f"Python {platform.python_version()} on {platform.platform()}, CPU: {platform.processor() or 'unknown'}")
    print()
    print("| Position | Query | Unknown | States (peak layer) | Median time | Peak memory | Brute force |")
    print("|---|---|---|---|---|---|---|")
    for stage, name, (unknown, counts), move, chopping, options in scenarios():
        query = CounterQuery(unknown, counts, parse_cards(move), chopping=chopping, **options)
        result = solve_counter(query)
        timing = median_ms(lambda: solve_counter(query))
        memory = peak_kib(lambda: solve_counter(query))
        check = "-"
        if result.total_allocations <= 50_000:
            brute = brute_force_counter_counts(unknown, counts, parse_cards(move), chopping=chopping, **options)
            check = "agrees" if (brute.total_allocations, brute.safe_allocations) == (result.total_allocations, result.safe_allocations) else "DIFFERS"
        states = f"{result.reachable_dp_states:,} ({result.peak_layer_size:,})"
        print(f"| {stage} | {name} | {len(unknown)} | {states} | {timing:.1f} ms | {memory:,.0f} KiB | {check} |")

    print()
    print("Effect of the streak optimisations (capping is always on; this switches the useless-streak reset")
    print("and the skipping of opponents too short of cards)")
    print()
    print("| Query (start of game) | States without | Time without | States with | Time with | Same result |")
    print("|---|---|---|---|---|---|")
    early = position(HAND, 0, (13, 13, 13))
    early_pairs = position(PAIRS_HAND, 0, (13, 13, 13))
    spread = position(SPREAD_HAND, 0, (13, 13, 13))
    for name, (unknown, counts), move in (
        ("single 2H, every chop", early, "2H"),
        ("5-card straight, spread hand", spread, "3S 4C 5D 6H 7S"),
        ("8-card straight, spread hand", spread, "3S 4C 5D 6H 7S 8C 9D 10H"),
        ("10-card straight, spread hand", spread, "3S 4C 5D 6H 7S 8C 9D 10H JS QC"),
        ("four pairs 4-5-6-7", early_pairs, "4S 4C 5S 5C 6S 6C 7S 7C"),
    ):
        query = CounterQuery(unknown, counts, parse_cards(move), chopping=DEFAULT_CHOPPING)
        raw, fast = solve_counter(query, normalise=False), solve_counter(query)
        raw_ms = median_ms(lambda: solve_counter(query, normalise=False))
        fast_ms = median_ms(lambda: solve_counter(query))
        same = "yes" if raw.safe_allocations == fast.safe_allocations else "NO"
        print(f"| {name} | {raw.reachable_dp_states:,} | {raw_ms:.0f} ms | {fast.reachable_dp_states:,} | {fast_ms:.0f} ms | {same} |")

    print()
    print("Whole reports on a tracked game at its start (every DP run behind one 'analyse', cold caches)")
    print()
    print("| Move | DP runs | Median time |")
    print("|---|---|---|")
    from games.tien_len.tracker import GameSetup, GameTracker
    from probability.tracker_analysis import counter_report

    for hand, move in ((HAND, "2H"), (HAND, "9C 9D"), (HAND, "3S 4S 5S 6S 7S"), (PAIRS_HAND, "4S 4C 5S 5C 6S 6C")):
        state = GameTracker(GameSetup.create(hand, starting_player_id=0)).state
        report = counter_report(state, parse_cards(move))
        runs = 3 + 2 + (len(report.categories) if len(report.categories) > 1 else 0)
        print(f"| {move} | {runs} | {median_ms(lambda: counter_report(state, parse_cards(move))):.0f} ms |")

    print()
    print("Ordinary singles, pairs and triples: Stage 1C engine (git 10319d0) against the current one")
    print()
    print("| Position | Move | Before | Now | Same result |")
    print("|---|---|---|---|---|")
    old = old_engine()
    for stage, (unknown, counts) in (("Early", position(HAND, 0, (13, 13, 13))), ("Mid", position(HAND, 19, (8, 7, 5), seed=1))):
        for move in ("7S", "9C 9D", "9C 9D 9H"):
            cards = parse_cards(move)
            before = old.calculate_counter_probability_from_unknown(unknown, counts, cards)
            now = calculate_counter_probability_from_unknown(unknown, counts, cards)
            old_ms = median_ms(lambda: old.calculate_counter_probability_from_unknown(unknown, counts, cards))
            new_ms = median_ms(lambda: calculate_counter_probability_from_unknown(unknown, counts, cards))
            same = "yes" if (before.total_allocations, before.safe_allocations) == (now.total_allocations, now.safe_allocations) else "NO"
            print(f"| {stage} | {move} | {old_ms:.2f} ms | {new_ms:.2f} ms | {same} |")


if __name__ == "__main__":
    main()
