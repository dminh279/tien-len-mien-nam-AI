import builtins

from core.cards import FULL_DECK, cards_to_str, parse_cards
from main import main

MY_HAND = "4S 4H 9H 2S"
ONE_COUNTER = parse_cards("KS KH 3S 3C 5S 6S 7S 8S 9S 10S JS QS")
PLAYED = cards_to_str(sorted(FULL_DECK - set(parse_cards(MY_HAND)) - set(ONE_COUNTER)))


def run(capsys, *args):
    code = main(list(args))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_unknown_mode_reproduces_test_case_1(capsys):
    code, out, _ = run(capsys, "--unknown", "KS KH AS AH", "--opponents", "2", "2", "0", "--pair", "4S 4H")
    assert code == 0
    assert "Proposed move: 4S 4H" in out
    assert "Total possible allocations: 6" in out
    assert "Safe allocations: 4" in out
    assert "Counter-containing allocations: 2" in out
    assert "Exact probability: 1/3" in out
    assert "Percentage: 33.3333%" in out
    assert "Special chopping combinations are not included." in out


def test_game_state_mode_with_a_passed_opponent(capsys):
    code, out, _ = run(
        capsys,
        "--hand", MY_HAND,
        "--played", PLAYED,
        "--opponents", "5", "4", "3",
        "--pair", "4S 4H",
        "--eligible", "y", "n", "y",
    )
    assert code == 0
    assert "Opponent 2: 4 cards, may not respond this round" in out
    assert "Exact probability: 13/66" in out


def test_invalid_input_reports_an_error_and_exit_code_2(capsys):
    code, out, err = run(capsys, "--unknown", "KS KH", "--opponents", "1", "1", "1", "--pair", "4S 4H")
    assert code == 2
    assert "Error:" in err
    assert out == ""


def test_conflicting_sources_are_rejected(capsys):
    code, _, err = run(capsys, "--unknown", "KS KH", "--hand", MY_HAND, "--opponents", "2", "0", "0", "--pair", "4S 4H")
    assert code == 2
    assert "not both" in err


def test_interactive_mode(monkeypatch, capsys):
    answers = iter([MY_HAND, PLAYED, "5 4 3", "4S 4H", ""])
    monkeypatch.setattr(builtins, "input", lambda prompt="": next(answers))
    code = main([])
    out = capsys.readouterr().out
    assert code == 0
    assert "Exact probability: 19/66" in out


def test_monte_carlo_option(capsys):
    code, out, _ = run(
        capsys,
        "--unknown", "KS KH AS AH",
        "--opponents", "2", "2", "0",
        "--pair", "4S 4H",
        "--monte-carlo", "2000",
        "--seed", "3",
    )
    assert code == 0
    assert "Monte Carlo cross-check" in out
    assert "(seed 3)" in out


def test_pair_of_twos_prints_the_chopping_warning(capsys):
    code, out, _ = run(capsys, "--unknown", "2C 2H KS", "--opponents", "2", "1", "0", "--pair", "2S 2D")
    assert code == 0
    assert "Warning: The proposed move is made of 2s" in out


def test_single_move(capsys):
    code, out, _ = run(
        capsys,
        "--unknown", "7H 9C KS 3C 4D 5H 6S 3D 4S",
        "--opponents", "3", "4", "2",
        "--move", "7D",
        "--eligible", "y", "n", "y",
    )
    assert code == 0
    assert "Proposed move: 7D (single)" in out
    assert "a stronger ordinary single." in out
    assert "Exact probability: 20/21" in out  # 1 - C(6, 5) / C(9, 5)


def test_triple_move(capsys):
    code, out, _ = run(
        capsys,
        "--unknown", "KS KC KD 3S 3C 6D 7H 8S 9C 10D JH QS",
        "--opponents", "5", "4", "3",
        "--move", "5S 5C 5D",
    )
    assert code == 0
    assert "Proposed move: 5S 5C 5D (triple)" in out
    assert "Exact probability: 3/44" in out


def test_moves_that_are_not_a_single_pair_or_triple_are_rejected(capsys):
    code, _, err = run(capsys, "--unknown", "KS KH", "--opponents", "2", "0", "0", "--move", "4S 5S")
    assert code == 2
    assert "single, a pair or a triple" in err
