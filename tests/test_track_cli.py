"""The command-line tracker, driven with scripted input."""

from core.cards import parse_cards
from track import main

HAND = "3S 3C 5D 5H 7S 7C 7H 9D JS QH KD AC 2C"


def run(commands, argv=("--hand", HAND, "--three-spades-rule")):
    lines = iter(commands)
    output = []

    def ask(prompt):
        output.append(prompt)
        return next(lines)

    code = main(list(argv), ask=ask, write=output.append)
    return code, "\n".join(output)


def test_a_short_game_with_analysis_hands_odds_history_and_undo(tmp_path):
    save = tmp_path / "game.json"
    code, out = run([
        "3S", "5S", "pass", "9S",
        "analyse 5D 5H",
        "2C", "pass", "pass",
        "hands", "odds", "history",
        f"save {save}",
        "undo",
        "quit",
    ])
    assert code == 0
    assert "Your 13 cards" not in out  # flags were used, so no setup questions
    assert "You hold 3S, so you start." in out  # the 3S rule decides the starter, and says so
    assert "B passes." in out and "C plays 9S." in out
    assert "If you play 5D 5H (pair) now:" in out
    assert "no (passed)" in out
    assert "Everyone else passed: You win round 1 and lead." in out
    assert "ROUND 2" in out
    assert "A: 12 cards left, 12 of them unknown" in out
    assert "original hand: 1 of 13 known (5S) + 12 unknown" in out
    assert "37 unseen cards have an unknown owner" in out
    assert "  7  round 1   C    pass" in out
    assert save.exists()
    assert "Undid: C passes." in out


def test_load_continues_a_saved_game(tmp_path):
    save = tmp_path / "game.json"
    run(["3S", "5S", f"save {save}", "quit"])
    code, out = run(["status", "quit"], argv=("--load", str(save)))
    assert code == 0
    assert "Table: single 5S, played by A" in out
    assert "B's turn >" in out


def test_interactive_setup_with_an_opponent_holding_three_of_spades():
    answers = [
        "4S 5C 6D 7H 8S 9C 10D JH QS KC AD 2H 3C",  # your cards (no 3S)
        "Lan Minh Tuan",  # opponents clockwise from you
        "n",  # play goes counterclockwise
        "y",  # 3S rule
        "Minh",  # who started
        "n",  # first play need not include 3S
        "hands",
        "quit",
    ]
    code, out = run(answers, argv=())
    assert code == 0
    assert "Current turn: Minh" in out
    assert "known to hold now: 3S" in out  # Minh holds 3S under the opening rule
    # Counterclockwise: after Minh comes Lan, then you, then Tuan.
    order = [line[2:].split()[0] for line in out.splitlines() if line.startswith(("> ", "  ")) and "card" in line][:4]
    assert order == ["You", "Tuan", "Minh", "Lan"]


def test_unsupported_plays_explain_observation_mode_and_errors_are_reported():
    code, out = run(["3S 5D", "observe 3S 5D", "XX", "pass", "pass", "quit"])
    assert "Not recorded:" in out and "observe <the same cards>" in out
    assert "You play 3S 5D (observation only)." in out
    assert "Error: cannot parse card 'XX'" in out
    assert code == 0


def test_order_of_play_is_shown_and_the_starter_is_asked_not_assumed():
    code, out = run(["B", "status", "quit"], argv=("--hand", "3C 4S 5C 6D 7H 8S 9C 9D 10D JH QS KC 2H"))
    assert code == 0
    assert "Who takes the first turn [You/A/B/C]: " in out
    assert "Order of play: You -> A -> B -> C -> back to You. B starts the game." in out
    assert "Order of play from here: B -> C -> You -> A" in out


def test_counterclockwise_order_is_shown():
    code, out = run(["quit"], argv=("--hand", HAND, "--counterclockwise", "--start", "You"))
    assert "Order of play: You -> C -> B -> A -> back to You. You start the game." in out
    assert "Order of play from here: You -> C -> B -> A" in out


def test_naming_the_player_is_checked_against_the_turn_order():
    code, out = run(
        ["C 5H", "B 5H", "C pass", "A pass", "quit"],
        argv=("--hand", "3C 4S 5C 6D 7H 8S 9C 9D 10D JH QS KC 2H", "--start", "B"),
    )
    assert "Error: it is B's turn, not C's. Order of play from here: B -> C -> You -> A." in out
    assert "B plays 5H." in out and "C passes." in out
    assert "Order of play from here: You -> A -> B -> C (passed)" in out
    assert "Error: it is your turn, not A's." in out


def test_cannot_pass_when_leading():
    code, out = run(["pass", "quit"])
    assert "Error: you lead this round and cannot pass on an empty table" in out


def test_game_over_is_reported():
    # A leads every round with a single and everyone else passes, until A runs out of cards.
    hand = parse_cards(HAND)
    a_cards = [card for card in range(52) if card not in hand][:13]
    from core.cards import card_to_str

    commands = []
    for number, card in enumerate(a_cards):
        commands.append(card_to_str(card))
        if number < 12:
            commands += ["pass", "pass", "pass"]
    commands += ["pass", "quit"]
    code, out = run(commands, argv=("--hand", HAND, "--start", "A"))
    assert "GAME OVER: A played their last card and wins." in out
    assert "Error: the game is over" in out
