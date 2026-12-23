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
from pokersim.cards import full_deck
from pokersim.engine import VillainBot, View, legal_actions, play_hand, size_for
from pokersim.opponents import OPPONENTS, opponent_for
from pokersim.pricing import ev_loss, price_actions, range_text, reason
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


CHECKED, BET, CALLED = (3, 0, 5, True, "check"), (3, 0, 5, True, "bet"), (0, 1.5, 4, True, "call")
VIEWS = [
    # street, hole, board, pot, to_call, my_bet, opp_bet, stack, can_raise, n_bets, his actions so far
    ("preflop", ["7c", "2d"], [], 1.5, 0.5, 0.5, 1, 99.5, True, 1, []),
    ("preflop", ["Ah", "Ks"], [], 10, 5, 2.5, 7.5, 97.5, False, 3, [(0, 1.5, 4, True, "raise")]),
    ("preflop", ["9d", "8d"], [], 4, 2, 1, 3, 99, True, 2, [(0, 0, 2, True, "raise")]),
    ("preflop", ["Jd", "9d"], [], 1.5, 0.5, 0.5, 1, 4.5, True, 1, []),
    ("flop", ["Ah", "Kh"], ["Ks", "7d", "2c"], 5, 0, 0, 0, 97.5, True, 0, [CALLED, CHECKED]),
    ("flop", ["9h", "8h"], ["7h", "6h", "2c"], 8.5, 3.5, 0, 3.5, 97.5, True, 1, [CALLED, BET]),
    ("turn", ["Qh", "Jd"], ["Ks", "7d", "2c", "2d"], 20, 8, 0, 8, 80, True, 1, [CALLED, CHECKED, (4, 0, 12, True, "bet")]),
    ("river", ["Ah", "Ad"], ["Ks", "7d", "2c", "2d", "9s"], 20, 0, 0, 0, 80, True, 0, [CALLED, CHECKED, (5, 0, 20, True, "check")]),
    ("river", ["4h", "3d"], ["Ks", "7d", "2c", "2d", "9s"], 30, 10, 0, 10, 12, True, 1, [CALLED, (5, 0, 20, True, "bet")]),
    ("river", ["Kh", "Td"], ["Ks", "7d", "2c", "2d", "9s"], 30, 10, 0, 10, 60, True, 1, [CALLED, BET, (5, 0, 20, True, "bet")]),
]
OPENED, LIMPED = (0, 0.5, 1.5, True, "raise"), (0, 0.5, 1.5, True, "call")
VIEWS = [v + (False,) for v in VIEWS] + [
    # the big blind; the last value says whether he acts after the hero
    ("preflop", ["9d", "8d"], [], 3.5, 1.5, 1, 2.5, 99, True, 2, [OPENED], False),
    ("preflop", ["Ah", "Qd"], [], 2, 0, 1, 1, 99, True, 1, [LIMPED], False),
    ("flop", ["Ah", "Kh"], ["Ks", "7d", "2c"], 5, 0, 0, 0, 97.5, True, 0, [OPENED], True),
    ("flop", ["9h", "8h"], ["7h", "6h", "2c"], 8.5, 3.5, 0, 3.5, 97.5, True, 1, [OPENED, BET], False),
    ("turn", ["Qh", "Jd"], ["Ks", "7d", "2c", "2d"], 15, 0, 0, 0, 5.5, True, 0, [LIMPED, (3, 3, 8, True, "call")], True),
    ("river", ["4h", "3d"], ["Ks", "7d", "2c", "2d", "9s"], 30, 0, 0, 0, 60, True, 0, [OPENED, CHECKED], True),
]


def price(row, opp="table"):
    *v, n_bets, hist, first = row
    v = View(*v, None, n_bets, first)
    return price_actions(v, [(a, size_for(a, v)) for a in legal_actions(v)], opp, hist)


def test_pricing_rewards_betting_strength_and_folding_air():
    assert price(VIEWS[4])["best"] == "bet" and price(VIEWS[7])["best"] == "bet"
    assert ev_loss(price(VIEWS[7])["evs"], "check", 20) > 1
    assert price(VIEWS[8])["best"] == "fold" and price(VIEWS[8])["evs"]["call"] < -5


def test_pricing_follows_the_opponent():
    call = {o["id"]: price(VIEWS[9], o["id"])["evs"]["call"] for o in OPPONENTS}
    assert call["fighter"] > call["table"] > call["tight"]             # three bets mean less from a bluffer
    folds = {o["id"]: price(VIEWS[0], o["id"])["fold_pct"] for o in OPPONENTS}
    assert folds["tight"] > 0.5 > folds["table"] > folds["fighter"]


def test_opponents_play_like_their_numbers():
    rng, deck = random.Random(1), full_deck()
    for o in OPPONENTS:
        bot = VillainBot(rng, o["id"])
        view = lambda street, board, pot, call, bet: View(street, rng.sample([c for c in deck if c not in board], 2), board, pot, call, 0, bet, 98, True)
        share = lambda n, make, *acts: sum(bot.decide(make())[0] in acts for _ in range(n)) / n
        opened, limped = lambda: view("preflop", [], 4, 1.5, 2.5), lambda: view("preflop", [], 2, 0, 1)
        assert abs(share(3000, opened, "call", "raise") - o["plays"]) < 0.03
        assert abs(share(3000, opened, "raise") - o["reraise"]) < 0.03
        assert abs(share(3000, limped, "raise") - o["attack"]) < 0.03
        button = lambda: View("preflop", rng.sample(deck, 2), [], 1.5, 0.5, 0.5, 1, 99.5, True)
        assert abs(share(3000, button, "raise") - o["open"]) < 0.03
        assert abs(share(3000, button, "raise", "call") - o["enter"]) < 0.03
    river = ["Ks", "7d", "2c", "2d", "9s"]
    bets = [sum(VillainBot(rng, o["id"]).decide(View("river", rng.sample([c for c in deck if c not in river], 2), river, 5, 0, 0, 0, 90, True))[0] == "bet"
                for _ in range(400)) / 400 for o in OPPONENTS]
    assert bets[1] < bets[0] < bets[2]                                 # tight, regular, fighter


def test_checking_first_is_worth_what_he_does_next():
    row = VIEWS[-1]                                                    # nothing on the river, first to act
    last = price(row[:-1] + (False,), "fighter")["evs"]["check"]
    assert price(row, "fighter")["evs"]["check"] < last                # his bluffs take the pot away from a hand that must fold
    strong = ("river", ["Ah", "Ad"]) + row[2:]
    assert price(strong, "fighter")["evs"]["check"] > price(strong[:-1] + (False,), "fighter")["evs"]["check"]
    assert price(strong, "fighter")["evs"]["check"] > price(strong, "tight")["evs"]["check"]


def test_big_blind_hands_play_by_the_rules():
    rng, walks = random.Random(5), 0
    for i in range(24):
        opp, choices = OPPONENTS[i % 3]["id"], []
        r = play_hand(i, i * 31 + 1, choices, opp=opp, seat="big")
        while r.get("pending"):
            assert "villain" not in r and r["seat"] == "big"
            options = [x["action"] for x in r["view"]["options"]]
            assert options[0] == ("fold" if r["view"]["to_call"] else "check") and not (r["view"]["street"] == "preflop" and "bet" in options)
            choices.append(rng.choice(options[-2:]))
            r = play_hand(i, i * 31 + 1, choices, opp=opp, seat="big")
        first = {}
        for e in r["events"]:
            first.setdefault(e["street"], e["actor"])
        assert first.pop("preflop") == "villain" and set(first.values()) <= {"hero"}
        spent = dict(hero=0.0, villain=0.0)
        for street in {e["street"] for e in r["events"]}:
            for who, blind in (("hero", 1), ("villain", 0.5)):
                spent[who] += max([e["to"] for e in r["events"] if e["street"] == street and e["actor"] == who] + [blind if street == "preflop" else 0])
        assert sum(spent.values()) == pytest.approx(r["result"]["pot"])
        if not r["decisions"]:
            walks += 1
            assert r["result"]["hero_net"] == 0.5
    assert walks
    assert [B.seat_for(n) for n in (1, 2, 3)] == ["button", "big", "button"]


def test_who_sits_down():
    assert {opponent_for(1, u) for u in (0, 0.5, 0.99)} == {"table"} and opponent_for(2, 0.9) == "tight"
    assert [opponent_for(n, u) for n, u in ((3, 0), (4, 0.4), (6, 0.99))] == ["table", "tight", "fighter"]


PRICE_JS = """
const E = require("./web/engine.js");
const rows = JSON.parse(require("fs").readFileSync(0, "utf8")), out = {};
for (const o of E.OPPONENTS) out[o.id] = rows.map(([street, hole, board, pot, toCall, myBet, oppBet, stack, canRaise, nBets, hist, first]) => {
  const p = E.priceActions({ street, hole, board, pot, toCall, myBet, oppBet, stack, canRaise, nBets, first }, o.id, hist);
  return { ...p, why: E.priceReason(p), range: E.rangeText(o.id, hist) };
});
const seats = [1, 2, 3, 6].map(n => [0, 0.4, 0.99].map(u => E.opponentFor(n, u)));
console.log(JSON.stringify({ opponents: E.OPPONENTS, out, seats }));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_opponents_and_pricing_match_the_javascript_engine():
    run = subprocess.run(["node", "-e", PRICE_JS], input=json.dumps(VIEWS), cwd=ROOT, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    js = json.loads(run.stdout)
    assert js["opponents"] == list(OPPONENTS)
    assert js["seats"] == [[opponent_for(n, u) for u in (0, 0.4, 0.99)] for n in (1, 2, 3, 6)]
    for o in OPPONENTS:
        for row, x in zip(VIEWS, js["out"][o["id"]]):
            py = price(row, o["id"])
            assert x["best"] == py["best"] and x["why"] == reason(py) and x["range"] == range_text(o["id"], row[-2])
            assert x["eq"] == pytest.approx(py["equity"], abs=1e-9)
            assert x["evs"] == pytest.approx(py["evs"], abs=1e-9), (o["id"], row)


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


def test_a_new_street_is_shown_before_the_hero_is_asked():
    """In the big blind the hero acts first after the flop, so no event has revealed the street yet. The steps a waiting
    hand shows must also be the first steps of the same hand once he has acted."""
    html = (ROOT / "web" / "template.html").read_text()
    fns = "".join(re.search(rf"^function {f}\(.*?^\}}", html, re.S | re.M).group(0) + "\n" for f in ("buildSteps", "askSteps"))
    js = fns + """
      const E = require(process.argv[1]), N = { preflop: 0, flop: 3, turn: 4, river: 5 }; let asked = 0;
      for (const seat of ["button", "big"]) for (let i = 0; i < 12; i++) {
        const choices = []; let before = null;
        for (;;) {
          const r = E.playHand(i, i * 7919 + 3, { choices, seat }), h = { events: r.events, decisions: r.decisions };
          const steps = r.pending ? askSteps(h, r.view) : buildSteps(h);
          if (before && before.some((t, k) => t !== steps[k].t + (steps[k].street || ""))) throw new Error("steps moved " + seat + i);
          if (!r.pending) break;
          const dealt = steps.filter(s => s.t === "deal").map(s => N[s.street]).pop() || 0;
          if (dealt !== r.board.length) throw new Error(`asked with ${dealt} of ${r.board.length} cards shown ${seat}${i}`);
          before = steps.slice(0, -1).map(s => s.t + (s.street || "")); asked++;
          choices.push(r.view.call ? "call" : "check");
        }
      }
      console.log(asked);"""
    run = subprocess.run(["node", "-e", js, str(ROOT / "web" / "engine.js")], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert int(run.stdout) > 40
