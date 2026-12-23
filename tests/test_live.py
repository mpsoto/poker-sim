"""Hero plays live: the engine pauses for the hero's choices, prices mistakes, and the play-money bankroll follows
the same rules in Python and in JavaScript."""
import json
import random
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from pokersim import bankroll as B
from pokersim.engine import View, legal_actions, play_hand, size_for
from pokersim.equity import Range
from pokersim.pricing import ev_loss, price_actions, reason
from pokersim.session import to_web

ROOT = Path(__file__).resolve().parents[1]


def hero_acts(hand):
    return [e["action"] for e in hand["events"] if e["actor"] == "hero"]


def play_out(hand_id, seed, pick, stack=100.0):
    choices = []
    while True:
        r = play_hand(hand_id, seed, choices, stack)
        if not r.get("pending"):
            return r
        choices.append(pick([o["action"] for o in r["view"]["options"]], r))


def test_live_hand_pauses_and_hides_villain():
    p = play_hand(1, 42, [])
    assert p["pending"] and p["events"] == [] and p["board"] == []
    assert p["view"] == {"street": "preflop", "pot": 1.5, "to_call": 0.5, "stack": 99.5, "options": [
        {"action": "fold", "to": 0}, {"action": "call", "to": 1.0}, {"action": "raise", "to": 2.5}]}

    def passive(options, r):
        assert "villain" not in r and "runout" not in r and "street_truth" not in r
        assert all("true_equity" not in d for d in r["decisions"])
        assert len(r["board"]) == {"preflop": 0, "flop": 3, "turn": 4, "river": 5}[r["view"]["street"]]
        return "call" if "call" in options else "check"

    for s in range(1, 9):
        full = play_out(s, s * 11, passive)
        assert full["live"] and full["stack"] == 100 and full["result"]["folded"] != "hero"
        assert all(d["chosen"] == full["events"][d["event"]]["action"] for d in full["decisions"])
        web = to_web(full)
        assert web["live"] and web["stack"] == 100 and all(d["you"] == w["chosen"] and d["loss"] == w["ev_loss"]
                                                           for d, w in zip(web["decisions"], full["decisions"]))


def test_following_the_math_replays_the_bot_hand():
    for s in range(1, 9):
        bot = play_hand(s, s * 7 + 1)
        live = play_hand(s, s * 7 + 1, hero_acts(bot))
        assert live["events"] == bot["events"] and live["result"] == bot["result"]
        assert all(d["ev_loss"] >= 0 and (d["chosen"] != d["action"] or d["ev_loss"] == 0) for d in live["decisions"])
        assert "live" not in bot and all("chosen" not in d for d in bot["decisions"])
        assert "you" not in to_web(bot)["decisions"][0] and "live" not in to_web(bot)


VIEWS = [
    # street, hole, board, pot, to_call, my_bet, opp_bet, stack, can_raise, range
    ("preflop", ["7c", "2d"], [], 1.5, 0.5, 0.5, 1, 99.5, True, (1.0, False)),
    ("preflop", ["Ah", "Ks"], [], 10, 5, 2.5, 7.5, 97.5, True, (0.08, False)),
    ("preflop", ["Jd", "9d"], [], 1.5, 0.5, 0.5, 1, 9.5, True, (1.0, False)),
    ("preflop", ["Jd", "9d"], [], 1.5, 0.5, 0.5, 1, 4.5, True, (1.0, False)),
    ("flop", ["Ah", "Kh"], ["Ks", "7d", "2c"], 5, 0, 0, 0, 97.5, True, (0.55, False)),
    ("flop", ["9h", "8h"], ["7h", "6h", "2c"], 8.5, 3.5, 0, 3.5, 97.5, True, (0.55, True)),
    ("turn", ["Qh", "Jd"], ["Ks", "7d", "2c", "2d"], 20, 8, 0, 8, 80, True, (0.55, True)),
    ("river", ["Ah", "Ad"], ["Ks", "7d", "2c", "2d", "9s"], 20, 0, 0, 0, 80, True, (0.55, False)),
    ("river", ["4h", "3d"], ["Ks", "7d", "2c", "2d", "9s"], 30, 10, 0, 10, 12, True, (0.55, True)),
]


def price(row):
    v = View(*row[:-1], Range(*row[-1]))
    return price_actions(v, [(a, size_for(a, v)) for a in legal_actions(v)])


def test_pricing_rewards_betting_strength_and_folding_air():
    p = [price(r) for r in VIEWS]
    assert p[4]["best"] == "bet" and p[7]["best"] == "bet"             # strong hands: checking gives something up
    assert ev_loss(p[7]["evs"], "check", 20) > 1
    assert p[8]["best"] == "fold" and p[8]["evs"]["call"] < -5         # no pair on the river facing a bet
    assert all(set(x["evs"]) >= {"fold"} or set(x["evs"]) == {"check", "bet"} for x in p)


PRICE_JS = """
const E = require("./web/engine.js");
const rows = JSON.parse(require("fs").readFileSync(0, "utf8"));
console.log(JSON.stringify(rows.map(([street, hole, board, pot, toCall, myBet, oppBet, stack, canRaise, [top, piece]]) => {
  const p = E.priceActions({ street, hole, board, pot, toCall, myBet, oppBet, stack, canRaise, range: { top, piece } });
  return { ...p, why: E.priceReason(p) };
})));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_pricing_matches_the_javascript_engine():
    run = subprocess.run(["node", "-e", PRICE_JS], input=json.dumps(VIEWS), cwd=ROOT, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    for row, js in zip(VIEWS, json.loads(run.stdout)):
        py = price(row)
        assert js["best"] == py["best"] and js["why"] == reason(py) and js["eq"] == pytest.approx(py["equity"], abs=1e-9)
        assert js["evs"] == pytest.approx(py["evs"], abs=1e-9), row


def test_mistakes_priced_illegal_refused_short_stacks():
    evs = {"fold": 0, "call": 2.5, "raise": 4}
    assert [ev_loss(evs, a, 10) for a in evs] == [4, 1.5, 0]
    assert ev_loss({"check": 1.0, "bet": 1.15}, "check", 10) == 0    # within 2% of the pot: a tie
    with pytest.raises(ValueError, match="not allowed"):
        play_hand(1, 42, ["check"])
    lost = 0.0
    for s in range(1, 13):
        h = play_out(s, s * 13, lambda o, r: "raise" if "raise" in o else "bet" if "bet" in o else "call", 12.5)
        assert abs(h["result"]["hero_net"]) <= 12.5 and h["result"]["pot"] <= 25
        lost += sum(B.hand_losses(h))
    assert lost > 0


def test_bankroll_rules():
    s = B.new_state()
    assert (s["level"], s["chips"], B.hand_stack(s), B.floor_of(s)) == (1, 400, 100, 200)
    assert B.hand_stack({**s, "chips": 61}) == 30.5 and B.hand_stack({**s, "chips": 19}) == 0
    s = B.settle(s, -100, [1.5])["state"]
    assert (s["chips"], s["hands"], s["window"]) == (200, 1, [1.5])
    assert B.settle(s, -150, [])["state"]["chips"] == 0
    s["drill"] = 1
    assert not B.settle({**s, "window": [0.1] * 98}, 0, [0.1])["leveled"]
    assert not B.settle({**s, "drill": 0, "window": [0] * 100}, 0, [0])["leveled"]    # no lesson set passed yet
    up = B.settle({**s, "chips": 50, "window": [0] * 100}, 0, [0])
    assert up["leveled"] and up["state"]["level"] == 2 and up["state"]["window"] == [] and up["state"]["chips"] == 400
    assert not B.settle({**s, "window": [0.11] * 100}, 0, [0.11])["leveled"]
    assert not B.settle({**s, "level": 6, "drill": 6, "window": [0] * 100}, 0, [0])["leveled"]
    broke = {**B.new_state(), "chips": 10}
    assert B.refill(B.new_state(), 10, "2026-12-15")["state"]["drill"] == 1    # counts even when nothing is added
    assert B.refill(broke, 7, "2026-12-15")["state"]["drill"] == 0
    assert B.refill(broke, 7, "2026-12-15")["why"] == "score" and B.refill(B.new_state(), 10, "2026-12-15")["why"] == "full"
    b = broke
    for i in (1, 2, 3):
        r = B.refill({**b, "chips": 10}, 8, "2026-12-15")
        assert r["ok"] and r["state"]["chips"] == 200 and r["state"]["refills"]["n"] == i
        b = r["state"]
    assert B.refill({**b, "chips": 10}, 10, "2026-12-15")["why"] == "cap"
    assert B.refill({**b, "chips": 10}, 10, "2026-12-16")["ok"]
    rng = random.Random(5)
    for _ in range(300):
        d = B.drill_spot(rng)
        need = d["call"] / (d["pot"] + d["call"])
        assert d["call"] > 0 and 0.05 <= d["eq"] <= 0.95 and abs(d["eq"] - need) >= 0.03
        assert d["answer"] == ("call" if d["eq"] >= need else "fold")


JS = """
const E = require("./web/engine.js");
const cases = JSON.parse(require("fs").readFileSync(0, "utf8"));
const out = { levels: E.LEVELS, rules: E.RULES, state: E.newState(), rows: cases.map(c => {
  const s = { ...E.newState(), ...c.state };
  return { stack: E.handStack(s), floor: E.floorOf(s), settle: E.settle(s, c.net, c.losses), refill: E.refill(s, c.correct, c.day),
           answer: E.drillAnswer(c.pot, c.call, c.eq), loss: E.evLoss(c.evs, c.act, c.pot) };
}) };
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_bankroll_rules_match_the_javascript_engine():
    rng = random.Random(7)
    cases = []
    for _ in range(400):
        level = rng.randint(1, 6)
        cases.append({
            "state": {"level": level, "chips": rng.choice([0, 7.5, 19, 61, 199.5, 400, 2500, 12000.25]),
                      "window": [round(rng.choice([0, 0, 0, 0, 0, 0.1, 0.6]), 2) for _ in range(rng.choice([0, 5, 99, 100]))],
                      "drill": rng.randint(0, 6),
                      "hands": rng.randint(0, 50), "refills": {"day": rng.choice(["", "2026-12-15"]), "n": rng.randint(0, 4)}},
            "net": rng.choice([-100, -37.5, -0.5, 0, 1.25, 42, 100]), "losses": [rng.choice([0, 0.05, 1.2])] * rng.randint(0, 3),
            "correct": rng.randint(5, 10), "day": "2026-12-15",
            "pot": rng.choice([4.5, 9, 16, 30]), "call": rng.choice([1.5, 3, 8, 30]), "eq": round(rng.random(), 2),
            "evs": {"fold": 0, "call": round(rng.uniform(-9, 9), 4), "raise": round(rng.uniform(-9, 9), 4)}, "act": rng.choice(["fold", "call", "raise"])})
    run = subprocess.run(["node", "-e", JS], input=json.dumps(cases), cwd=ROOT, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    js = json.loads(run.stdout)
    assert js["levels"] == list(B.LEVELS) and js["rules"] == B.RULES and js["state"] == B.new_state()
    for c, row in zip(cases, js["rows"]):
        s = {**B.new_state(), **c["state"]}
        mine = {"stack": B.hand_stack(s), "floor": B.floor_of(s), "settle": B.settle(s, c["net"], c["losses"]),
                "refill": B.refill(s, c["correct"], c["day"]), "answer": B.drill_answer(c["pot"], c["call"], c["eq"]),
                "loss": ev_loss(c["evs"], c["act"], c["pot"])}
        assert mine == row, c


def test_replay_offers_a_call_against_a_preflop_reraise():
    """The replay quiz must offer the action the math recommends."""
    html = (ROOT / "web" / "template.html").read_text()
    fn = re.search(r"^function options\(d\)\{.*?^\}", html, re.S | re.M).group(0)
    js = fn + """
      const E = require(process.argv[1]), bad = []; let reraised = 0;
      for (let i = 0; i < 150; i++) for (const d of E.playHand(i, i * 7919 + 1).decisions) {
        if (d.s === "preflop" && d.call > 0.5) reraised++;
        if (!options(d).includes(d.act)) bad.push([i, d.s, d.act]);
      }
      console.log(JSON.stringify({reraised, bad}));"""
    out = json.loads(subprocess.run(["node", "-e", js, str(ROOT / "web" / "engine.js")], capture_output=True, text=True, check=True).stdout)
    assert out["reraised"] > 0 and out["bad"] == []
