"""Play-money bankroll, levels and the lesson drill. The same rules as the block of that name in web/engine.js;
a test runs both and compares them.

One currency, never sold and never redeemable. A state is a plain dict so it reads the same in both languages:
    {"v": 2, "level": 1, "chips": 400, "window": [...], "hands": 0, "refills": {"day": "", "n": 0}, "live": None, "drill": 0, "srs": {}}
drill is the highest level at which that level's lesson set has been passed; srs is the review schedule (preflop.py).
"""
from __future__ import annotations

import math

from .engine import r1, round2

# bb: chips per big blind at that level
LEVELS = (
    {"n": 1, "name": "Pot odds", "bb": 2}, {"n": 2, "name": "Preflop ranges", "bb": 4},
    {"n": 3, "name": "Equity against ranges", "bb": 10}, {"n": 4, "name": "Bet sizing", "bb": 20},
    {"n": 5, "name": "Range construction", "bb": 50}, {"n": 6, "name": "Exploitation", "bb": 100},
)
RULES = {"startChips": 400, "tableStack": 100, "minStack": 10, "window": 100, "advanceLoss": 0.1, "drillSize": 10,
         "drillPass": 8, "refillsPerDay": 3}


def new_state() -> dict:
    return {"v": 2, "level": 1, "chips": RULES["startChips"], "window": [], "hands": 0,
            "refills": {"day": "", "n": 0}, "live": None, "drill": 0, "srs": {}}


def level_of(s: dict) -> dict:
    return LEVELS[s["level"] - 1]


def floor_of(s: dict) -> float:
    """A refill tops the bankroll up to one full table stack."""
    return RULES["tableStack"] * level_of(s)["bb"]


def hand_stack(s: dict) -> float:
    """Big blinds the hero sits down with: up to 100, never more than the bankroll covers, 0 when under the minimum."""
    bb = math.floor(s["chips"] / level_of(s)["bb"] * 2) / 2
    return 0 if bb < RULES["minStack"] else min(RULES["tableStack"], bb)


def settle(s: dict, hero_net: float, losses: list) -> dict:
    """After a hand: move the chips, remember the graded decisions, and go up a level when the last `window` of
    them lost `advanceLoss` big blinds or less each on average and a lesson set was passed at this level. Returns {"state", "leveled"}."""
    state = {**s, "chips": round2(max(0, s["chips"] + hero_net * level_of(s)["bb"])),
             "window": (list(s["window"]) + list(losses))[-RULES["window"]:], "hands": s["hands"] + 1, "live": None}
    leveled = False
    if (state["level"] < len(LEVELS) and state["drill"] >= state["level"] and len(state["window"]) == RULES["window"]
            and sum(state["window"], 0.0) / RULES["window"] <= RULES["advanceLoss"]):
        state["level"] += 1
        state["window"] = []
        state["chips"] = max(state["chips"], floor_of(state))
        leveled = True
    return {"state": state, "leveled": leveled}


def hand_losses(hand: dict) -> list:
    """The graded decisions of a hand the hero played (the engine's record)."""
    return [d["ev_loss"] for d in hand["decisions"] if d.get("ev_loss") is not None]


def drill_answer(pot: float, call: float, eq: float) -> str:
    return "call" if eq >= call / (pot + call) else "fold"


def drill_spot(rng) -> dict:
    """A drill spot: the pot (with villain's bet in it), the bet to call, and the hero's equity given exactly."""
    before = rng.choice([4, 6, 8, 10, 12, 15, 20, 30])
    call = r1(before * rng.choice([1 / 3, 1 / 2, 2 / 3, 1, 1.5]))
    pot = before + call
    side = -1 if rng.random() < 0.5 else 1
    gap = 0.04 + rng.random() * 0.16
    eq = round2(min(0.95, max(0.05, call / (pot + call) + side * gap)))
    return {"pot": pot, "call": call, "eq": eq, "answer": drill_answer(pot, call, eq)}


def seat_for(hand: int) -> str:
    """Which seat the hero has: the button on odd hands, the big blind on even ones."""
    return "button" if hand % 2 else "big"


def lesson_of(s: dict) -> str:
    """The lesson that counts towards the next level: pot odds at level 1, preflop ranges from level 2."""
    return "odds" if s["level"] == 1 else "preflop"


def refill(s: dict, correct: int, day: str, lesson: str = "odds") -> dict:
    """A passed set of this level's lesson counts towards the next level, and any passed set refills the bankroll to the
    level's floor a limited number of times a day.
    Returns {"state", "ok", "why"}; why is "score", "full", "cap" or ""."""
    n = s["refills"]["n"] if s["refills"]["day"] == day else 0
    if correct < RULES["drillPass"]:
        return {"state": s, "ok": False, "why": "score"}
    if lesson == lesson_of(s):
        s = {**s, "drill": s["level"]}
    if s["chips"] >= floor_of(s):
        return {"state": s, "ok": False, "why": "full"}
    if n >= RULES["refillsPerDay"]:
        return {"state": s, "ok": False, "why": "cap"}
    return {"state": {**s, "chips": floor_of(s), "refills": {"day": day, "n": n + 1}}, "ok": True, "why": ""}
