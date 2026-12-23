"""A simulated session, summarised: results, the hands worth studying, and each hand in the form the web
replayer reads. Pure functions over `engine.play_hand`; the Streamlit app and run.py only display what these return.
"""
from __future__ import annotations

from .engine import play_hand
from .lessons import rank_lessons, score_hand

START_HERE = (
    {"title": "How to Win at Texas Hold'em Poker", "course": "MIT 15.S50, January 2016, Will Ma",
     "what": "The poker and maths concepts needed to play hold'em well. Start here if you are new to the game.",
     "url": "https://ocw.mit.edu/courses/15-s50-how-to-win-at-texas-holdem-poker-january-iap-2016/",
     "first": "https://ocw.mit.edu/courses/15-s50-how-to-win-at-texas-holdem-poker-january-iap-2016/resources/lecture-1-overview-and-introduction/",
     "first_label": "Lecture 1: Overview and Introduction"},
    {"title": "Poker Theory and Analytics", "course": "MIT 15.S50, January 2015, Kevin Desmond and guests",
     "what": "Poker theory and its use in investment management and trading. Watch it second.",
     "url": "https://ocw.mit.edu/courses/15-s50-poker-theory-and-analytics-january-iap-2015/",
     "first": "https://ocw.mit.edu/courses/15-s50-poker-theory-and-analytics-january-iap-2015/resources/introduction-to-poker-theory",
     "first_label": "Introduction to Poker Theory"},
)


def simulate(n_hands: int = 60, seed: int = 1, top: int = 5) -> dict:
    """Play `n_hands` heads-up hands (hero on the button every hand) and summarise them.

    Returns hands (the engine's records), net and bb_per_100 for the hero, running (cumulative net after each
    hand), lessons (the `top` most instructive hands with a reason each) and showdown_pct."""
    if n_hands < 1:
        raise ValueError("n_hands must be 1 or more")
    hands = [play_hand(i + 1, seed * 100_000 + i) for i in range(n_hands)]
    running, total = [], 0.0
    for h in hands:
        total += h["result"]["hero_net"]
        running.append(round(total, 2))
    return {"hands": hands, "net": round(total, 2), "bb_per_100": round(total / n_hands * 100, 1), "running": running,
            "lessons": rank_lessons(hands, top), "seed": seed,
            "showdown_pct": sum(1 for h in hands if h["result"]["showdown"]) / n_hands,
            "won_pct": sum(1 for h in hands if h["result"]["hero_net"] > 0) / n_hands}


def decision_rows(hand: dict) -> list:
    """One row per hero decision: what the math said, what the price demanded, and what was actually true."""
    rows = []
    for d in hand["decisions"]:
        need = d.get("required")
        rows.append({"street": d["street"], "action": d["action"], "pot": d.get("pot"), "to_call": d.get("to_call"),
                     "equity_vs_range": d["equity"], "equity_needed": need, "true_equity": d["true_equity"],
                     "ev_of_calling": d.get("ev_call"), "villain_range": d.get("range_label", ""),
                     "edge": None if need is None else d["equity"] - need, "reason": d.get("reason", "")})
    return rows


def to_web(hand: dict) -> dict:
    """The hand in the compact form web/template.html replays (the same shape web/engine.js produces)."""
    r3 = lambda x: None if x is None else round(float(x), 3)
    lesson = hand.get("lesson") or score_hand(hand)[1]
    if not lesson:
        folded = hand["result"]["folded"]
        lesson = (f"{'You' if folded == 'hero' else 'Villain'} folded {hand['events'][-1]['street']}" if folded
                  else "A routine hand")
    live = {"live": True, "stack": hand["stack"], "opp": hand["opp"]} if hand.get("live") else {}
    return {
        **live, **({"seat": hand["seat"]} if "seat" in hand else {}),
        "id": hand["id"], "lesson": lesson, "hero": list(hand["hero"]["hole"]), "villain": list(hand["villain"]["hole"]),
        "runout": list(hand["runout"]),
        "events": [{"s": e["street"], "a": e["actor"], "act": e["action"], "to": e["to"], "pot": e["pot_after"]}
                   for e in hand["events"]],
        "decisions": [{"ev": d["event"], "s": d["street"], "eq": r3(d["equity"]), "req": r3(d.get("required")),
                       "evc": None if d.get("ev_call") is None else round(d["ev_call"], 2), "pot": d.get("pot"),
                       "call": d.get("to_call"), "rng": d.get("range_label", ""), "act": d["action"],
                       "why": d.get("reason", ""), "truth": r3(d["true_equity"]),
                       **({"you": d["chosen"], "loss": d["ev_loss"], "evs": d["evs"]} if "chosen" in d else {})} for d in hand["decisions"]],
        "truth": [{"s": t["street"], "eq": r3(t["true_equity"])} for t in hand["street_truth"]],
        "result": dict(hand["result"]),
    }


def lesson_hands(session: dict) -> list:
    """The session's most instructive hands, best first, ready for the replayer."""
    by_id = {h["id"]: h for h in session["hands"]}
    out = []
    for item in session["lessons"]:
        hand = dict(by_id[item["id"]])
        hand["lesson"] = item["why"]
        out.append(to_web(hand))
    return out
