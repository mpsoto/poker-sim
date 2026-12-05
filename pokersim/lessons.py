"""Pick the hands from a run that teach the most, and say why."""
from __future__ import annotations


def score_hand(h: dict) -> tuple[float, str]:
    post = [d for d in h["decisions"] if d["street"] != "preflop"]
    if not post:
        return 0.0, ""
    facing = [d for d in post if d.get("required") is not None]
    close = min((abs(d["equity"] - d["required"]) for d in facing), default=1.0)
    gaps = [abs(d["equity"] - d["true_equity"]) for d in post]
    misread = max(gaps)
    score = (0.4 * len(post)
             + (1.5 * (1 - close / 0.08) if close < 0.08 else 0)
             + 2.0 * misread
             + min(h["result"]["pot"], 60) / 30
             + (1.0 if h["result"]["showdown"] else 0))

    if close < 0.08:
        d = min(facing, key=lambda d: abs(d["equity"] - d["required"]))
        why = (f"Close call on the {d['street']}: {d['equity']:.0%} equity "
               f"vs {d['required']:.0%} needed")
    elif misread > 0.35:
        d = post[gaps.index(misread)]
        why = (f"Range vs reality on the {d['street']}: math said {d['equity']:.0%}, "
               f"the actual hand was {d['true_equity']:.0%}")
    else:
        why = f"A {len(post)}-decision hand with a {h['result']['pot']:.0f}bb pot"
    return score, why


def rank_lessons(hands: list[dict], top: int = 5) -> list[dict]:
    scored = []
    for h in hands:
        s, why = score_hand(h)
        if s > 0:
            scored.append(dict(id=h["id"], score=round(s, 2), why=why))
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top]
