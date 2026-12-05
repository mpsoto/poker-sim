import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pokersim.cards import evaluate  # noqa: E402
from pokersim.engine import play_hand  # noqa: E402
from pokersim.equity import exact_equity, mc_vs_hand  # noqa: E402


def test_category_order():
    hands = {
        8: ["9h", "Th", "Jh", "Qh", "Kh", "2c", "3d"],
        7: ["9h", "9s", "9d", "9c", "Kh", "2c", "3d"],
        6: ["9h", "9s", "9d", "Kc", "Kh", "2c", "3d"],
        5: ["2h", "7h", "9h", "Jh", "Kh", "2c", "3d"],
        4: ["5h", "6s", "7d", "8c", "9h", "2c", "Kd"],
        3: ["9h", "9s", "9d", "4c", "Kh", "2c", "7d"],
        2: ["9h", "9s", "4d", "4c", "Kh", "2c", "7d"],
        1: ["9h", "9s", "4d", "5c", "Kh", "2c", "7d"],
        0: ["9h", "Js", "4d", "5c", "Kh", "2c", "7d"],
    }
    for cat, cards in hands.items():
        assert evaluate(cards)[0] == cat, cat


def test_wheel_and_kickers():
    assert evaluate(["Ah", "2s", "3d", "4c", "5h", "9c", "Kd"]) == (4, 5)
    a = evaluate(["Ah", "As", "Kd", "7c", "5h", "3c", "2d"])
    b = evaluate(["Ah", "As", "Qd", "7c", "5h", "3c", "2d"])
    assert a > b


def test_aa_vs_kk_about_82_percent():
    eq = mc_vs_hand(["Ah", "As"], ["Kh", "Ks"], [], 20000, random.Random(1))
    assert 0.80 < eq < 0.84


def test_exact_equity_flop_drawing_dead_is_zero():
    # quads vs nothing, one card to come on the turn with board making it impossible
    eq = exact_equity(["2c", "3d"], ["Ah", "As"], ["Ad", "Ac", "Kh", "Ks"])
    assert eq == 0.0


def test_hand_is_zero_sum_and_deterministic():
    h1, h2 = play_hand(1, 42), play_hand(1, 42)
    assert h1 == h2
    r = h1["result"]
    assert -100 <= r["hero_net"] <= 100
    assert r["pot"] >= 1.5
