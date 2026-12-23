"""Preflop lessons: the charts make sense, agree with live grading, and the review schedule is the same in both engines."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from pokersim import bankroll as B
from pokersim import preflop as P
from pokersim.engine import View, legal_actions, size_for
from pokersim.pricing import _mulberry, ev_loss, price_actions

ROOT = Path(__file__).resolve().parents[1]
T = P.load()
CHART = {c["id"]: dict(zip(T["hands"], c["ev"])) for c in T["charts"]}


def test_charts_cover_every_hand_and_say_sensible_things():
    assert len(set(T["hands"])) == 169 and T["opponents"] == list(P.OPPONENTS)
    assert all(len(c["ev"]) == 169 for c in T["charts"])
    for c in CHART.values():
        assert P.best(c["AA"]) == P.best(c["KK"]) == ("raise" if "raise" in c["AA"] else "call")
    raises = {o: sum(P.best(ev) == "raise" for ev in CHART[o + "-defend"].values()) for o in ("tight", "fighter")}
    assert raises["fighter"] > raises["tight"]                          # raise more often against wide opens
    calls = {o: sum(P.best(ev) == "call" for ev in CHART[o + "-reraise"].values()) for o in ("tight", "table", "fighter")}
    assert calls["tight"] < calls["table"] < calls["fighter"]          # the wider he re-raises, the more hands call
    assert P.best(CHART["fighter-open"]["72o"]) == "fold" and P.best(CHART["fighter-reraise"]["72o"]) == "fold"
    assert P.build(3)["hands"] == T["hands"]                           # the builder still runs


def test_charts_agree_with_live_grading():
    for o in P.OPPONENTS:
        for hand in T["hands"]:
            hole = [hand[0] + "s", hand[1] + ("s" if hand[2:] == "s" else "h")]
            for chart, v, hist in (("open", View("preflop", hole, [], 1.5, 0.5, 0.5, 1, 99.5, True), ()),
                                   ("reraise", View("preflop", hole, [], 10, 5, 2.5, 7.5, 97.5, False, None, 3), ((0, 1.5, 4, True, "raise"),)),
                                   ("defend", View("preflop", hole, [], 3.5, 1.5, 1, 2.5, 99, True, None, 2), ((0, 0.5, 1.5, True, "raise"),))):
                p = price_actions(v, [(a, size_for(a, v)) for a in legal_actions(v)], o["id"], hist)
                ev = CHART[f"{o['id']}-{chart}"][hand]
                assert ev_loss(p["evs"], P.best(ev), v.pot + v.to_call) <= 0.05, (o["id"], chart, hand)


def test_deck_has_one_right_answer_and_real_choices():
    deck = P.deck()
    assert "fighter-open" in dict(deck) and "table-reraise" in dict(deck)
    for chart, by in deck:
        assert len(by) > 1 and all(len(v) >= P.MIN_CLASS for v in by.values())
        pot = next(c["pot"] for c in T["charts"] if c["id"] == chart)
        for answer, spots in by.items():
            for key, _ in spots:
                ev = CHART[chart][key.split(":")[1]]
                assert [a for a in ev if ev_loss(ev, a, pot) == 0] == [answer]


def test_review_schedule():
    s = P.review({}, "a", True, 10)
    assert s == {"a": [1, 11]}
    for day in (11, 14, 21, 37, 72, 107):
        s = P.review(s, "a", True, day)
    assert s == {"a": [5, 142]}
    assert P.review(s, "a", False, 50) == {"a": [0, 50]}               # a miss is due at once
    missed = P.review(P.review({}, "table-reraise:K8s", False, 10), "table-reraise:AA", True, 10)
    today, tomorrow = P.pick_set(missed, _mulberry(1), 10), P.pick_set(missed, _mulberry(1), 11)
    assert "table-reraise:K8s" in today and "table-reraise:AA" not in today and "table-reraise:AA" in tomorrow
    assert len(set(today)) == len(set(tomorrow)) == 10


def test_only_the_levels_own_lesson_counts_but_any_refills():
    two = {**B.new_state(), "level": 2, "chips": 10, "drill": 1}
    odds, pre = B.refill(two, 9, "d", "odds"), B.refill(two, 9, "d", "preflop")
    assert odds["ok"] and odds["state"]["drill"] == 1 and pre["ok"] and pre["state"]["drill"] == 2
    assert B.refill(B.new_state(), 9, "d", "preflop")["state"]["drill"] == 0


JS = """
const E = require("./web/engine.js"), T = require("./web/preflop.json"), deck = E.preflopDeck(T);
const log = []; let srs = {};
for (let day = 100; day < 180; day++) {
  const r = E.rng(day), set = E.pickSet(deck, srs, r, day); log.push(set);
  for (const k of set) srs = E.review(srs, k, r() < 0.8, day);
}
const two = { ...E.newState(), level: 2, chips: 10, drill: 1 };
console.log(JSON.stringify({ deck, log, srs, refills: ["odds", "preflop"].map(l => E.refill(two, 9, "d", l)) }));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_schedule_matches_the_javascript_engine():
    run = subprocess.run(["node", "-e", JS], cwd=ROOT, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    js, srs, log = json.loads(run.stdout), {}, []
    for day in range(100, 180):
        r = _mulberry(day)
        log.append(P.pick_set(srs, r, day))
        for k in log[-1]:
            srs = P.review(srs, k, r() < 0.8, day)
    assert js["log"] == log and js["srs"] == srs and [c for c, _ in js["deck"]] == [c for c, _ in P.deck()]
    two = {**B.new_state(), "level": 2, "chips": 10, "drill": 1}
    assert js["refills"] == [B.refill(two, 9, "d", x) for x in ("odds", "preflop")]
