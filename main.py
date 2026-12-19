"""Command-line interface for the counter-probability engine.

Full game state (the unknown cards are derived for you):

    python main.py --hand "4S 4H 9H 2S" --played "3D 3H ..." --opponents 5 4 3 --move "4S 4H" --eligible y n y

Unknown cards given directly, handy for checking small worked examples:

    python main.py --unknown "KS KH AS AH" --opponents 2 2 0 --move "4S 4H"

The move can be a single, a pair or a triple (``--pair`` is accepted as another
name for ``--move``). Run without arguments to be prompted for each input.

This is a standalone analysis tool: it does not connect to, read from or play
on any game platform. Output is plain ASCII so it works in any Windows console.
"""

import argparse
import sys
from collections.abc import Sequence
from fractions import Fraction

from core.cards import cards_to_str, parse_cards
from games.tien_len.combinations import DEFAULT_CHOPPING, describe_category, recognise
from probability.counter_probability import (
    TWOS_WARNING,
    CounterResult,
    calculate_counter_probability,
    calculate_counter_probability_from_unknown,
)
from probability.monte_carlo import MonteCarloEstimate, estimate_counter_probability

_YES = {"y", "yes", "true", "1"}
_NO = {"n", "no", "false", "0"}


def parse_yes_no(text: str) -> bool:
    answer = text.strip().lower()
    if answer in _YES:
        return True
    if answer in _NO:
        return False
    raise ValueError(f"expected y or n for eligibility, got {text!r}")


def parse_counts(text: str) -> list[int]:
    tokens = text.replace(",", " ").split()
    if not all(token.isdigit() for token in tokens):
        raise ValueError(f"opponent card counts must be whole numbers, got {text!r}")
    return [int(token) for token in tokens]


def format_percentage(probability: Fraction) -> str:
    percent = float(probability) * 100
    if probability in (0, 1):
        return f"{percent:.0f}%"
    if percent < 0.0001:
        return f"{percent:.3e}%"
    return f"{percent:.4f}%"


def format_result(result: CounterResult) -> str:
    combination = recognise(result.proposed_move)
    kind = combination.name()
    lines = [f"Proposed move: {cards_to_str(result.proposed_move)} ({kind})", ""]
    for number, (count, eligible) in enumerate(zip(result.opponent_card_counts, result.eligible_opponents), start=1):
        if count == 0:
            status = "finished"
        elif eligible:
            status = "may respond"
        else:
            status = "may not respond this round (still holds cards)"
        lines.append(f"Opponent {number}: {count} cards, {status}")
    chops_counted = result.chopping is not None
    if chops_counted:
        counted = ", ".join(describe_category(category, combination).lower() for category in result.categories)
        event = ["Event: At least one eligible opponent possesses", f"a counter: {counted}."]
    else:
        event = ["Event: At least one eligible opponent possesses", f"a stronger ordinary {kind}."]
    lines += [
        f"Unknown cards ({result.unknown_card_count}): {cards_to_str(result.unknown_cards) or '-'}",
        "",
        *event,
        "",
        f"Total possible allocations: {result.total_allocations:,}",
        f"Safe allocations: {result.safe_allocations:,}",
        f"Counter-containing allocations: {result.unsafe_allocations:,}",
        "",
        f"Exact probability: {result.probability}",
        f"Percentage: {format_percentage(result.probability)}",
        "",
        "Assumption: Uniform distribution of unknown cards.",
        "",
        "Note: This measures whether an opponent can beat",
        f"the {kind}, not whether they will choose to do so.",
        "",
        *(["The standard chopping combinations are included (--chopping)."] if chops_counted
          else ["Special chopping combinations are not included.", "(Add --chopping to count them.)"]),
    ]
    if TWOS_WARNING in result.limitations:
        lines += ["", "Warning: " + TWOS_WARNING]
    return "\n".join(lines)


def format_monte_carlo(estimate: MonteCarloEstimate, exact: Fraction) -> str:
    low, high = estimate.wilson_interval()
    inside = low <= float(exact) <= high
    lines = [
        "Monte Carlo cross-check (secondary; the exact value above is authoritative):",
        f"  Simulated deals: {estimate.trials:,} (seed {estimate.seed})",
        f"  Deals with a counter: {estimate.counter_trials:,}",
        f"  Estimate: {estimate.probability * 100:.3f}% "
        f"(standard error {estimate.standard_error * 100:.3f} percentage points)",
        f"  95% Wilson interval: {low * 100:.3f}% to {high * 100:.3f}%",
        f"  Exact value inside the interval: {'yes' if inside else 'no'}",
    ]
    if not inside:
        lines.append("  (A 95% interval misses the true value in about 1 run in 20.)")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Exact probability that at least one eligible opponent holds a stronger combination of the kind "
            "you propose, or with --chopping any legal counter including chops (Tien Len Mien Nam)."
        ),
        epilog=(
            "Cards are written as rank + suit, e.g. 3S 4H 10D KC 2H (suits S C D H). "
            "Run with no arguments to be prompted for each input."
        ),
    )
    parser.add_argument("--hand", help="your current cards, including the proposed move")
    parser.add_argument("--played", help="every card played so far (default: none)")
    parser.add_argument("--unknown", help="give the unknown cards directly instead of --hand and --played")
    parser.add_argument(
        "--opponents", type=int, nargs="+", metavar="N", help="cards remaining for each opponent, e.g. --opponents 5 4 3"
    )
    parser.add_argument(
        "--move", "--pair", dest="move",
        help="the combination you are considering, e.g. '7D', '4S 4H' or '7S 8C 9D' (any recognised combination)",
    )
    parser.add_argument(
        "--chopping", action="store_true",
        help="also count the standard chopping combinations (four of a kind, three or four consecutive pairs)",
    )
    parser.add_argument(
        "--eligible", nargs="+", metavar="Y/N", help="whether each opponent may still respond this round (default: all y)"
    )
    parser.add_argument(
        "--monte-carlo", type=int, metavar="TRIALS", help="also estimate the probability by simulating this many deals"
    )
    parser.add_argument("--seed", type=int, help="random seed for --monte-carlo (default: random, and printed)")
    return parser


def prompt_for_arguments() -> argparse.Namespace:
    print("Enter cards as rank + suit, e.g. 3S 4H 10D KC 2H (suits S C D H).")
    hand = input("Your current hand (including the move you want to check): ")
    played = input("Cards played so far (blank if none): ")
    opponents = input("Cards remaining for opponents 1, 2 and 3 (e.g. 5 4 3): ")
    move = input("Proposed move, a single, pair or triple (e.g. 7D or 4S 4H): ")
    eligible = input("May each opponent still respond this round? (e.g. y n y; blank = all y): ")
    return argparse.Namespace(
        hand=hand,
        played=played,
        unknown=None,
        opponents=parse_counts(opponents),
        move=move,
        eligible=eligible.replace(",", " ").split() or None,
        monte_carlo=None,
        seed=None,
        chopping=False,
    )


def run_calculation(args: argparse.Namespace) -> CounterResult:
    if args.opponents is None:
        raise ValueError("give the opponents' remaining card counts with --opponents")
    if args.move is None:
        raise ValueError("give the proposed single, pair or triple with --move")
    move = parse_cards(args.move)
    eligible = None if args.eligible is None else [parse_yes_no(token) for token in args.eligible]
    chopping = DEFAULT_CHOPPING if getattr(args, "chopping", False) else None

    if args.unknown is not None:
        if args.hand is not None or args.played is not None:
            raise ValueError("use either --unknown or --hand/--played, not both")
        return calculate_counter_probability_from_unknown(
            parse_cards(args.unknown), args.opponents, move, eligible, chopping=chopping
        )

    if args.hand is None:
        raise ValueError("give your hand with --hand (or the unknown cards with --unknown)")
    if eligible is None:
        eligible = [True] * len(args.opponents)
    return calculate_counter_probability(
        parse_cards(args.hand), parse_cards(args.played or ""), args.opponents, move, eligible, chopping=chopping
    )


def main(argv: Sequence[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    try:
        args = build_parser().parse_args(argv) if argv else prompt_for_arguments()
        result = run_calculation(args)
        print(format_result(result))
        if args.monte_carlo is not None:
            estimate = estimate_counter_probability(
                result.unknown_cards,
                result.opponent_card_counts,
                result.proposed_move,
                result.eligible_opponents,
                result.rules,
                trials=args.monte_carlo,
                seed=args.seed,
                chopping=result.chopping,
            )
            print()
            print(format_monte_carlo(estimate, result.probability))
    except (ValueError, TypeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
