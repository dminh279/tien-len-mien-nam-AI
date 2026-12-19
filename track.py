"""Interactive game tracker for Tiến Lên Miền Nam (Stages 1B and 1C).

    python track.py                    set up a new game by answering a few questions
    python track.py --load game.json   continue a saved game
    python track.py --rules rules.json use your own rule settings (suit order, chopping)

You enter your 13 cards, the opponents' names in seating order, the direction of
play and who starts. After that you only type what each player does; the tracker
works out whose turn it is, the table, passes, rounds, card counts, revealed cards
and the unknown-card pool.

Commands (type help during a game):
    7S 7H  or  play 7S 7H   the player whose turn it is plays these cards
    pass                     the player whose turn it is passes
    observe 7S 8S 9C 10D     record a play the tracker cannot validate (observation only)
    analyse 9S 9H            odds that opponents can counter this move of yours (nothing is played)
    hands                    what is known about each opponent's hand
    odds                     who is likely to hold the cards you have not seen
    rules                    this game's rules
    history, status, undo, reset, save FILE, load FILE, help, quit

This is a standalone analysis tool: it does not connect to any game platform.
Output is plain ASCII so it works in any Windows console.
"""

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, replace
from fractions import Fraction
from pathlib import Path

from core.cards import SUIT_LABELS, cards_to_str, parse_cards
from games.tien_len.combinations import CHOPPING_DESCRIPTIONS, DEFAULT_CHOPPING, describe_category, recognise
from games.tien_len.tracker import (
    THREE_OF_SPADES,
    GameRules,
    GameSetup,
    GameState,
    GameTracker,
    Pass,
    TrackerError,
    UnsupportedRuleError,
    rules_from_dict,
    rules_to_dict,
    turn_order_from_seating,
)
from probability.counters import counter_profile
from probability.tracker_analysis import card_ownership, counter_report, playability

HELP = """Commands:
  7S 7H  or  play 7S 7H   the player whose turn it is plays these cards
  pass                     the player whose turn it is passes
  B 7S 7H  /  C pass       the same, naming the player: refused if it is not their turn
  observe <cards>          record a play the tracker cannot validate (observation only)
  analyse <cards>          odds that opponents can counter this combination of yours, chops included
  hands                    what is known about each opponent's hand
  odds                     who is likely to hold the cards you have not seen
  rules                    this game's rules (fixed for the whole game)
  history                  every action so far
  status                   whose turn it is, the order of play from here, the table and card counts
  undo                     take back the last action
  reset                    start this game again from the deal
  save FILE / load FILE    save the game as JSON, or load one
  quit"""


def percent(value: Fraction) -> str:
    """A percentage that never rounds a non-zero value to 0% or a value below 1 to 100%."""
    if value == 0:
        return "0%"
    if value == 1:
        return "100%"
    shown = float(value) * 100
    if shown < 0.01:
        return "<0.01%"
    if shown > 99.99:
        return ">99.99%"
    return f"{shown:.2f}%"


class TrackerShell:
    """Reads commands, updates a GameTracker and prints what changed. ``write`` receives each line."""

    def __init__(self, tracker: GameTracker, write: Callable[[str], None] = print) -> None:
        self.tracker = tracker
        self.write = write

    @property
    def state(self) -> GameState:
        return self.tracker.state

    def name(self, player_id: int) -> str:
        return self.tracker.setup.name(player_id)

    def says(self, player_id: int, verb: str, ending: str = "s") -> str:
        """'You play' for the main player, 'A plays' for anyone else."""
        if player_id == self.tracker.setup.main_player_id:
            return f"You {verb}"
        return f"{self.name(player_id)} {verb}{ending}"

    # ---- display -------------------------------------------------------------------------

    def order_text(self) -> str:
        """The order of play starting from the player whose turn it is, e.g. 'B -> C -> You (passed) -> A'."""
        state = self.state
        order = state.setup.turn_order
        first = state.current_player_id if not state.is_finished else state.setup.starting_player_id
        start = order.index(first)
        rotated = order[start:] + order[:start]
        return " -> ".join(self.name(p) + (" (passed)" if p in state.passed else "") for p in rotated)

    def setup_summary(self) -> str:
        setup = self.tracker.setup
        cycle = " -> ".join(self.name(p) for p in setup.turn_order)
        return (
            f"Order of play: {cycle} -> back to {self.name(setup.turn_order[0])}. "
            f"{self.says(setup.starting_player_id, 'start')} the game."
        )

    def status_text(self) -> str:
        state = self.state
        setup = state.setup
        lines = [f"ROUND {state.round_number}"]
        if state.is_finished:
            if state.winner_id == setup.main_player_id:
                lines.append("GAME OVER: you played your last card and win.")
            else:
                lines.append(f"GAME OVER: {self.name(state.winner_id)} played their last card and wins.")
        else:
            lines.append(f"Current turn: {self.name(state.current_player_id)}")
            lines.append(f"Order of play from here: {self.order_text()}")
            if state.passed:
                lines.append("(Players who passed are skipped until someone wins the round.)")
        if state.table is None:
            if not state.is_finished:
                lines.append(f"Table: empty, {self.says(state.current_player_id, 'lead')}")
        else:
            lines.append(f"Table: {state.table.describe()}, played by {self.name(state.table.player_id)}")
        lines.append("")
        width = max(len(name) for name in setup.player_names)
        for player in setup.turn_order:
            marker = ">" if player == state.current_player_id else " "
            note = "  passed" if player in state.passed else ""
            cards = state.remaining_count(player)
            lines.append(f"{marker} {self.name(player):<{width}}  {cards:>2} card{'s' if cards != 1 else ''}{note}")
        lines.append(f"\nYour hand: {cards_to_str(state.main_hand) or '-'}")
        return "\n".join(lines)

    def hands_text(self) -> str:
        state = self.state
        lines = []
        for player in state.setup.opponent_ids:
            info = state.reconstruction(player)
            known = cards_to_str(info.known_current_cards) or "-"
            lines.append(f"{self.name(player)}: {info.remaining_count} cards left, {info.unknown_slots} of them unknown")
            lines.append(f"  played ({len(info.revealed_cards)}): {cards_to_str(info.revealed_cards) or '-'}")
            lines.append(f"  known to hold now: {known}")
            original = info.original_hand
            if original is not None:
                lines.append(f"  original hand fully known: {cards_to_str(original)}")
            else:
                confirmed = len(info.confirmed_original_cards)
                lines.append(
                    f"  original hand: {confirmed} of 13 known ({cards_to_str(info.confirmed_original_cards) or '-'}) "
                    f"+ {13 - confirmed} unknown"
                )
        return "\n".join(lines)

    def odds_text(self) -> str:
        state = self.state
        opponents = state.setup.opponent_ids
        unknown = state.genuinely_unknown
        lines = []
        if unknown:
            table = card_ownership(state)
            shares = table[unknown[0]]
            parts = ", ".join(
                f"{self.name(p)} {state.unknown_slots(p)}/{len(unknown)} ({percent(shares[p])})" for p in opponents
            )
            lines.append(f"{len(unknown)} unseen cards have an unknown owner. Each of them is with: {parts}.")
            lines.append("(Every unknown card has the same odds: without more evidence the model cannot tell them apart.)")
        else:
            lines.append("No unseen card has an unknown owner.")
        fixed = state.fixed_owners
        if fixed:
            known = ", ".join(f"{cards_to_str([card])} with {self.name(owner)}" for card, owner in sorted(fixed.items()))
            lines.append(f"Known for certain: {known}.")
        return "\n".join(lines)

    def history_text(self) -> str:
        records = self.tracker.history()
        if not records:
            return "No actions yet."
        width = max(len(name) for name in self.tracker.setup.player_names)
        lines = []
        for record in records:
            event = record.event
            who = self.name(event.player_id)
            if isinstance(event, Pass):
                action = "pass"
            else:
                action = f"play {cards_to_str(event.cards)}" + ("  (observation only)" if event.observe_only else "")
            lines.append(
                f"{record.number:>3}  round {record.round_number:<2}  {who:<{width}}  {action:<28} {record.cards_left_after} left"
            )
        return "\n".join(lines)

    def analyse_text(self, cards: list[int]) -> str:
        """Odds that opponents can counter one of your combinations, per kind of counter and per opponent."""
        state = self.state
        report = counter_report(state, cards)
        status = playability(state, cards)
        target = recognise(report.proposed_move)
        lines = [f"If you play {cards_to_str(report.proposed_move)} ({target.name()}) now:"]
        if status.status == "playable":
            lines.append("  You can play this now.")
        else:
            lines.append(f"  ({status.message})")
        if status.ends_game:
            lines.append("  Playing it empties your hand and ends the game, so nobody gets to respond;")
            lines.append("  the numbers below only say whether opponents hold a counter.")
        lines.append("  Counter                              an opponent who may respond now holds one")
        for chance in report.categories:
            lines.append(f"    {describe_category(chance.category, target):<34} {percent(chance.probability):>9}")
        lines.append(f"    {'Any applicable counter':<34} {percent(report.any_eligible_opponent):>9}  ({report.any_eligible_opponent})")
        lines.append(f"    {'No applicable counter':<34} {percent(report.no_eligible_counter):>9}")
        if len(report.categories) > 1:
            lines.append("  (These kinds of counter overlap, so they do not add up to the combined value.)")
        rules = state.setup.rules
        possible = counter_profile(target, rules.comparison, DEFAULT_CHOPPING, None).categories
        counted = {chance.category for chance in report.categories}
        switched_off = [describe_category(c, target) for c in sorted(possible - counted)]
        if switched_off:
            lines.append(f"  Not counted, because this game's rules switch them off: {', '.join(switched_off)}.")
        width = max(len(name) for name in state.setup.player_names)
        lines.append(f"  {'':<{width}}  holds a counter   may respond now   can counter now")
        for threat in report.per_opponent:
            respond = "yes" if threat.may_respond else "no (passed)"
            lines.append(
                f"  {self.name(threat.player_id):<{width}}  {percent(threat.holds):>15}"
                f"   {respond:<15}   {percent(threat.holds_and_may_respond)}"
            )
        lines.append(f"  At least one opponent holds a counter (counting those who passed): {percent(report.any_opponent)}")
        lines.append("  These are chances that someone CAN counter it, not that they WILL.")
        return "\n".join(lines)

    def rules_text(self) -> str:
        """This game's rules, which stay fixed for the whole game."""
        return describe_rules(self.tracker.setup.rules)

    # ---- commands ------------------------------------------------------------------------

    def handle(self, line: str) -> bool:
        """Run one command. Returns False when the user wants to quit."""
        text = line.strip()
        if not text:
            return True
        command, _, rest = text.partition(" ")
        command = command.lower()
        try:
            if command in ("quit", "exit", "q"):
                return False
            if command in ("help", "?"):
                self.write(HELP)
            elif command == "status":
                self.write(self.status_text())
            elif command == "pass":
                self._act(lambda player: self.tracker.pass_turn(player))
            elif command in ("play", "observe"):
                cards = parse_cards(rest)
                self._act(lambda player: self.tracker.play(player, cards, observe_only=command == "observe"))
            elif command in ("analyse", "analyze"):
                self.write(self.analyse_text(parse_cards(rest)))
            elif command == "rules":
                self.write(self.rules_text())
            elif command == "hands":
                self.write(self.hands_text())
            elif command == "odds":
                self.write(self.odds_text())
            elif command == "history":
                self.write(self.history_text())
            elif command == "undo":
                event = self.tracker.undo()
                self.write(f"Undid: {self._describe_event(event)}")
                self.write(self.status_text())
            elif command == "reset":
                self.tracker.reset()
                self.write("The game is back at the deal.")
                self.write(self.status_text())
            elif command == "save":
                Path(rest.strip()).write_text(self.tracker.to_json(), encoding="utf-8")
                self.write(f"Saved {len(self.tracker.events)} actions to {rest.strip()}.")
            elif command == "load":
                self.tracker = GameTracker.from_json(Path(rest.strip()).read_text(encoding="utf-8"))
                self.write(f"Loaded {len(self.tracker.events)} actions from {rest.strip()}.")
                self.write(self.status_text())
            elif self._player_named(command) is not None and rest.strip():
                self._act_for(self._player_named(command), rest.strip())  # e.g. "B 5H" or "C pass"
            else:
                cards = parse_cards(text)  # bare cards mean "the player whose turn it is plays these"
                self._act(lambda player: self.tracker.play(player, cards))
        except UnsupportedRuleError as error:
            self.write(f"Not recorded: {error}")
            self.write("If this really happened, type: observe <the same cards>")
        except (TrackerError, ValueError, TypeError, OSError) as error:
            self.write(f"Error: {error}")
        return True

    def _player_named(self, word: str) -> int | None:
        for player in self.tracker.setup.player_ids:
            if self.name(player).lower() == word.lower():
                return player
        return None

    def _act_for(self, player: int, remainder: str) -> None:
        """An action with the player named, e.g. 'B 5H', 'B play 5H', 'C pass' or 'A observe 3S 5D'."""
        verb, _, cards_text = remainder.partition(" ")
        verb = verb.lower()
        if verb == "pass" and not cards_text.strip():
            self._act(lambda p: self.tracker.pass_turn(p), expected=player)
        elif verb in ("play", "observe"):
            cards = parse_cards(cards_text)
            self._act(lambda p: self.tracker.play(p, cards, observe_only=verb == "observe"), expected=player)
        else:
            cards = parse_cards(remainder)
            self._act(lambda p: self.tracker.play(p, cards), expected=player)

    def _turn_of(self, player: int) -> str:
        return "your turn" if player == self.tracker.setup.main_player_id else f"{self.name(player)}'s turn"

    def _act(self, action: Callable[[int], GameState], expected: int | None = None) -> None:
        state = self.state
        if state.is_finished:
            raise TrackerError(f"the game is over: {self.name(state.winner_id)} has finished")
        player = state.current_player_id
        if expected is not None and expected != player:
            named = "yours" if expected == state.setup.main_player_id else f"{self.name(expected)}'s"
            raise TrackerError(
                f"it is {self._turn_of(player)}, not {named}. Order of play from here: {self.order_text()}. "
                "If the table really went differently, undo back to where it went wrong."
            )
        before_round = state.round_number
        action(player)
        event = self.tracker.events[-1]
        self.write(self._describe_event(event))
        after = self.state
        if after.round_number != before_round and not after.is_finished:
            leader = after.current_player_id
            self.write(f"Everyone else passed: {self.says(leader, 'win')} round {before_round} and {'lead' if leader == self.tracker.setup.main_player_id else 'leads'}.")
        self.write(self.status_text())

    def _describe_event(self, event: object) -> str:
        if isinstance(event, Pass):
            return f"{self.says(event.player_id, 'pass', 'es')}."
        tag = " (observation only)" if event.observe_only else ""
        return f"{self.says(event.player_id, 'play')} {cards_to_str(event.cards)}{tag}."


# ---- rules ---------------------------------------------------------------------------------


def describe_rules(rules: GameRules) -> str:
    """A game's rules in plain words, one line per setting."""
    comparison = rules.comparison
    yes_no = {True: "yes", False: "no"}
    lines = [
        f"Suit order (weakest first): {' < '.join(SUIT_LABELS[suit] for suit in comparison.suit_order)}",
        f"A pair can beat a pair of the same rank with a stronger top suit: {yes_no[comparison.same_rank_pairs_compare_by_suit]}",
        f"Whoever holds 3S starts: {yes_no[rules.three_of_spades_starts]}",
        f"The first play must include 3S: {yes_no[rules.first_play_must_include_three_of_spades]}",
        "Chopping:",
    ]
    chopping = asdict(rules.chopping)
    for key, label in CHOPPING_DESCRIPTIONS.items():
        setting = "on" if chopping[key] else "off"
        if key != "enabled" and chopping[key] and not chopping["enabled"]:
            setting = "on, but chopping as a whole is off"
        lines.append(f"  {label}: {setting}")
    lines.append("Chopping after passing or out of turn: not supported (strict turn order and pass lockout).")
    lines.append("These rules are fixed for the whole game and saved with it.")
    return "\n".join(lines)


def load_rules(path: str) -> GameRules:
    """Rule settings from a JSON file shaped like a saved game's "rules"; missing entries keep their defaults."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise TrackerError(f"{path} is not valid JSON ({error})") from None
    if not isinstance(data, dict):
        raise TrackerError(f"{path} must hold a JSON object")
    chopping = data.get("chopping", {})
    if not isinstance(chopping, dict):
        raise TrackerError("rules.chopping must be a JSON object")
    defaults = rules_to_dict(GameRules())
    return rules_from_dict({**defaults, **data, "chopping": {**defaults["chopping"], **chopping}})


def with_opening_rules(base: GameRules, three_spades: bool, first_play_3s: bool) -> GameRules:
    """``base`` with the opening rules switched on where the command line or the questions ask for them."""
    return replace(
        base,
        three_of_spades_starts=base.three_of_spades_starts or three_spades,
        first_play_must_include_three_of_spades=base.first_play_must_include_three_of_spades or first_play_3s,
    )


# ---- setting up a game ---------------------------------------------------------------------


def ask_yes_no(ask: Callable[[str], str], question: str, default: bool) -> bool:
    while True:
        answer = ask(f"{question} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
        if not answer:
            return default
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False


def choose_starter(
    ask: Callable[[str], str],
    write: Callable[[str], None],
    player_names: Sequence[str],
    three_spades: bool,
    you_hold_three_spades: bool,
) -> int:
    """Who takes the first turn. Never guessed: worked out from the 3S rule or asked."""
    if three_spades and you_hold_three_spades:
        write("You hold 3S, so you start.")
        return 0
    question = "Who started? They hold 3S" if three_spades else "Who takes the first turn"
    options = list(player_names[1:]) if three_spades else list(player_names)
    while True:
        answer = ask(f"{question} [{'/'.join(options)}]: ").strip().lower()
        for player, name in enumerate(player_names):
            if name.lower() == answer and name in options:
                return player


def setup_interactively(
    ask: Callable[[str], str], write: Callable[[str], None], base_rules: GameRules | None = None
) -> GameSetup:
    base_rules = base_rules or GameRules()
    write("New game. Cards are written as rank + suit, e.g. 3S 4H 10D KC 2H (suits S C D H).")
    while True:
        try:
            hand = parse_cards(ask("Your 13 cards: "))
            if len(hand) == 13:
                break
            write(f"That is {len(hand)} cards; you start with 13.")
        except ValueError as error:
            write(f"Error: {error}")
    names = ask("Opponents' names in seating order, going clockwise from you [A B C]: ").split() or ["A", "B", "C"]
    if len(names) != 3:
        write("Using A B C (three names are needed).")
        names = ["A", "B", "C"]
    clockwise = ask_yes_no(ask, f"Does play go clockwise, so {names[0]} plays after you?", True)
    three_spades = ask_yes_no(ask, "Use the 3S opening rule (whoever holds 3S starts)?", base_rules.three_of_spades_starts)
    first_play_rule = False
    player_names = ("You", *names)
    starter = choose_starter(ask, write, player_names, three_spades, THREE_OF_SPADES in hand)
    if three_spades:
        first_play_rule = ask_yes_no(ask, "Must the first play include 3S?", base_rules.first_play_must_include_three_of_spades)
    rules = replace(base_rules, three_of_spades_starts=three_spades, first_play_must_include_three_of_spades=first_play_rule)
    return GameSetup.create(
        hand,
        turn_order=turn_order_from_seating((0, 1, 2, 3), clockwise),
        main_player_id=0,
        starting_player_id=starter,
        rules=rules,
        player_names=player_names,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Track a game of Tien Len Mien Nam and analyse your moves.")
    parser.add_argument("--load", metavar="FILE", help="continue a saved game")
    parser.add_argument("--hand", help="your 13 cards (skips the setup questions together with --start)")
    parser.add_argument("--names", nargs=3, metavar="NAME", help="opponents in seating order clockwise from you")
    parser.add_argument("--counterclockwise", action="store_true", help="play goes counterclockwise")
    parser.add_argument("--start", metavar="NAME", help="who takes the first turn (You or an opponent's name)")
    parser.add_argument("--three-spades-rule", action="store_true", help="whoever holds 3S starts")
    parser.add_argument("--first-play-3s", action="store_true", help="the first play must include 3S")
    parser.add_argument(
        "--rules", metavar="FILE",
        help="rule settings as JSON, shaped like a saved game's \"rules\": suit order, pair comparison, chopping",
    )
    return parser


def setup_from_arguments(
    args: argparse.Namespace, ask: Callable[[str], str], write: Callable[[str], None], base_rules: GameRules | None = None
) -> GameSetup:
    names = ("You", *(args.names or ["A", "B", "C"]))
    rules = with_opening_rules(base_rules or GameRules(), args.three_spades_rule, args.first_play_3s)
    hand = parse_cards(args.hand)
    if args.start is not None:
        lowered = [name.lower() for name in names]
        if args.start.lower() not in lowered:
            raise TrackerError(f"--start must be one of {', '.join(names)}")
        starter = lowered.index(args.start.lower())
    else:
        starter = choose_starter(ask, write, names, rules.starter_holds_three_of_spades, THREE_OF_SPADES in hand)
    return GameSetup.create(
        hand,
        turn_order=turn_order_from_seating((0, 1, 2, 3), not args.counterclockwise),
        starting_player_id=starter,
        rules=rules,
        player_names=names,
    )


def main(
    argv: Sequence[str] | None = None,
    ask: Callable[[str], str] = input,
    write: Callable[[str], None] = print,
) -> int:
    args = build_parser().parse_args(sys.argv[1:] if argv is None else list(argv))
    try:
        if args.load:
            # A saved game keeps its own rules: --rules is not applied to it.
            tracker = GameTracker.from_json(Path(args.load).read_text(encoding="utf-8"))
        else:
            base_rules = load_rules(args.rules) if args.rules else GameRules()
            if args.hand:
                tracker = GameTracker(setup_from_arguments(args, ask, write, base_rules))
            else:
                tracker = GameTracker(setup_interactively(ask, write, base_rules))
    except (TrackerError, ValueError, OSError) as error:
        write(f"Error: {error}")
        return 2
    except (EOFError, KeyboardInterrupt):
        return 1
    shell = TrackerShell(tracker, write)
    write(shell.setup_summary())
    write(shell.status_text())
    write("Type each player's cards (or pass) when it is their turn; you may name them, e.g. 'B 5H'. Type help for more.")
    while True:
        state = shell.state
        if state.is_finished:
            prompt = "game over > "
        elif state.current_player_id == state.setup.main_player_id:
            prompt = "Your turn > "
        else:
            prompt = f"{shell.name(state.current_player_id)}'s turn > "
        try:
            line = ask(prompt)
        except (EOFError, KeyboardInterrupt):
            write("")
            return 0
        if not shell.handle(line):
            return 0


if __name__ == "__main__":
    sys.exit(main())
