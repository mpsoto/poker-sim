"""Hero plays live: the engine pauses for the hero's choices, prices mistakes, and the play-money bankroll follows
the same rules in Python and in JavaScript."""
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from pokersim import bankroll as B
from pokersim.engine import ev_loss, play_hand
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
        assert all(d["chosen"] == d["action"] and d["ev_loss"] in (0, None) for d in live["decisions"])
        assert "live" not in bot and all("chosen" not in d for d in bot["decisions"])
        assert "you" not in to_web(bot)["decisions"][0] and "live" not in to_web(bot)


def test_mistakes_priced_illegal_refused_short_stacks():
    assert ev_loss(None, "check") is None
    assert ev_loss(2.5, "fold") == 2.5 and ev_loss(2.5, "call") == 0
    assert ev_loss(-1.25, "call") == 1.25 and ev_loss(-1.25, "raise") == 1.25 and ev_loss(-1.25, "fold") == 0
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
    assert not B.settle({**s, "window": [0.1] * 18}, 0, [0.1])["leveled"]
    up = B.settle({**s, "chips": 50, "window": [0.3] * 20}, 0, [0.3])
    assert up["leveled"] and up["state"]["level"] == 2 and up["state"]["window"] == [] and up["state"]["chips"] == 400
    assert not B.settle({**s, "window": [0.31] * 20}, 0, [0.31])["leveled"]
    assert not B.settle({**s, "level": 6, "window": [0] * 20}, 0, [0])["leveled"]
    broke = {**B.new_state(), "chips": 10}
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
           answer: E.drillAnswer(c.pot, c.call, c.eq), loss: E.evLoss(c.evc, c.act) };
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
                      "window": [round(rng.choice([0, 0, 0.1, 0.3, 0.6, 2.75]), 2) for _ in range(rng.choice([0, 5, 19, 20]))],
                      "hands": rng.randint(0, 50), "refills": {"day": rng.choice(["", "2026-12-15"]), "n": rng.randint(0, 4)}},
            "net": rng.choice([-100, -37.5, -0.5, 0, 1.25, 42, 100]), "losses": [rng.choice([0, 0.05, 1.2])] * rng.randint(0, 3),
            "correct": rng.randint(5, 10), "day": "2026-12-15",
            "pot": rng.choice([4.5, 9, 16, 30]), "call": rng.choice([1.5, 3, 8, 30]), "eq": round(rng.random(), 2),
            "evc": rng.choice([None, round(rng.uniform(-9, 9), 4)]), "act": rng.choice(["fold", "call", "raise"])})
    run = subprocess.run(["node", "-e", JS], input=json.dumps(cases), cwd=ROOT, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    js = json.loads(run.stdout)
    assert js["levels"] == list(B.LEVELS) and js["rules"] == B.RULES and js["state"] == B.new_state()
    for c, row in zip(cases, js["rows"]):
        s = {**B.new_state(), **c["state"]}
        mine = {"stack": B.hand_stack(s), "floor": B.floor_of(s), "settle": B.settle(s, c["net"], c["losses"]),
                "refill": B.refill(s, c["correct"], c["day"]), "answer": B.drill_answer(c["pot"], c["call"], c["eq"]),
                "loss": ev_loss(c["evc"], c["act"])}
        assert mine == row, c
