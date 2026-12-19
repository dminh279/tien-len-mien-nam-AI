"""Plant known bugs in throwaway copies of the code and count how many tests catch each one.

Run from the repository root:

    python benchmarks/mutation_check.py

Each mutation replaces one exact piece of source text. The repository is copied
to a temporary folder for every mutation, so the working tree is never touched.
A mutation that no test catches is reported as surviving; README.md discusses
the survivors.
"""

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MUTATIONS = [
    ("Never reset a streak", "probability/counter_probability.py",
     "table.append(0)  # a missing rank (or too few cards) breaks the run",
     "table.append(min(streak, cap))"),
    ("Streak needs exactly the minimum cards (exactly one per rank; exactly two for pairs)", "probability/counters.py",
     'bin(mask).count("1") >= family.min_cards', 'bin(mask).count("1") == family.min_cards'),
    ("2s may extend a sequence", "probability/counters.py",
     "can_extend = rank <= LAST_SEQUENCE_RANK", "can_extend = True"),
    ("Ignore the top card's suit in sequences", "probability/counters.py",
     "run_combination(family.kind, length, rank, [cards[bit] for bit in top])",
     "run_combination(family.kind, length, rank, [rank * 4 + 3, rank * 4 + 2][:family.min_cards])"),
    ("DP ignores fixed owners", "probability/counter_probability.py",
     "allowed = [(fixed[card],) if card in fixed else range(num_opponents) for card in rank_cards]",
     "allowed = [range(num_opponents) for card in rank_cards]"),
    ("Report adds the overlapping categories", "probability/tracker_analysis.py",
     "any_eligible_opponent=eligible.probability,",
     "any_eligible_opponent=min(1, sum(c.probability for c in categories)) if categories else eligible.probability,"),
    ("Engine ignores the chopping settings", "probability/counters.py",
     "    wanted = frozenset(COUNTER_CATEGORIES) if categories is None else frozenset(categories)",
     "    chopping = ChoppingRules()\n    wanted = frozenset(COUNTER_CATEGORIES) if categories is None else frozenset(categories)"),
    ("Take one final streak state instead of summing all", "probability/counter_probability.py",
     "safe = sum(ways for key, ways in layer.items() if key[:m] == capacities)",
     "safe = layer.get(capacities + (0,) * len(slots), 0)"),
    ("Streak cap one too small", "probability/counters.py",
     "return max(self.lengths) - 1", "return max(self.lengths) - 2"),
    ("Useless-streak reset off by one", "probability/counter_probability.py",
     "if needs[t][streak] > capacities[i] - new[i]:", "if needs[t][streak] >= capacities[i] - new[i]:"),
    ("Runs ending at their earliest possible rank are missed", "probability/counters.py",
     "if can_extend and rank >= length - 1:", "if can_extend and rank >= length:"),
    ("Moves cache ignores the game's suit order", "ui/game_api.py",
     "return (move.kind, move.size, top_strength(move, comparison))", "return (move.kind, move.size, top_strength(move))"),
]


def run_suite(folder: Path) -> tuple[int, int]:
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=folder, capture_output=True, text=True,
    )
    summary = result.stdout.strip().splitlines()[-1] if result.stdout.strip() else result.stderr
    failed = int(match.group(1)) if (match := re.search(r"(\d+) failed", summary)) else 0
    passed = int(match.group(1)) if (match := re.search(r"(\d+) passed", summary)) else 0
    errors = int(match.group(1)) if (match := re.search(r"(\d+) error", summary)) else 0
    return failed + errors, passed


def main() -> None:
    ignore = shutil.ignore_patterns(".git", ".venv", "__pycache__", ".pytest_cache", ".claude")
    rows = []
    for name, relative, old, new in MUTATIONS:
        with tempfile.TemporaryDirectory() as temp:
            copy = Path(temp) / "repo"
            shutil.copytree(ROOT, copy, ignore=ignore)
            path = copy / relative
            source = path.read_text(encoding="utf-8")
            if source.count(old) != 1:
                raise SystemExit(f"mutation {name!r}: the text to replace occurs {source.count(old)} times in {relative}")
            path.write_text(source.replace(old, new), encoding="utf-8")
            failing, passing = run_suite(copy)
        rows.append((name, failing, passing))
        print(f"{name}: {failing} failing, {passing} passing", flush=True)
    print()
    print("| Planted bug | Tests failing |")
    print("|---|---|")
    for name, failing, _ in rows:
        print(f"| {name} | {failing if failing else 'none (survived)'} |")


if __name__ == "__main__":
    main()
