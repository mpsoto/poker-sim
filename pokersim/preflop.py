"""Preflop range lessons: charts for all 169 starting hands, and the spaced repetition that schedules them.

    python -m pokersim.preflop      # rebuild web/preflop.json (about four minutes)

The charts are data, read by both engines. Scheduling and picking are the same rules as the block of that name in
web/engine.js; a test runs both and compares them.

A spot is a chart and a hand. On an "open" chart you are on the button with the blinds in (raise to 2.5, call or fold);
on a "reraise" chart you raised to 2.5 and he made it 7.5 (call or fold); on a
"defend" chart you are in the big blind and he raised to 2.5 (raise to 7.5, call or fold). Values are big blinds against folding, and
assume no more chips go in after the last action shown."""
from __future__ import annotations

import json
from functools import lru_cache
from itertools import combinations
from pathlib import Path

import numpy as np

from .cards import RANKS, SUITS, preflop_percentile
from .opponents import OPPONENTS
from .pricing import card_id, ev_loss, round2, score

PATH = Path(__file__).resolve().parents[1] / "web" / "preflop.json"
HANDS = [RANKS[12 - min(i, j)] + RANKS[12 - max(i, j)] + ("" if i == j else "s" if i < j else "o")
         for i in range(13) for j in range(13)]  # the usual 13 x 13 grid: suited above the diagonal, offsuit below


def hand_name(a: str, b: str) -> str:
    hi, lo = sorted((a, b), key=lambda c: -RANKS.index(c[0]))
    return hi[0] + lo[0] + ("" if hi[0] == lo[0] else "s" if hi[1] == lo[1] else "o")


def equity_matrix(n_boards: int = 20000, seed: int = 1):
    """Combos, wins[i, j] and deals[i, j] over random boards."""
    combos = list(combinations([r + s for r in RANKS for s in SUITS], 2))
    ids = np.array([[card_id(a), card_id(b)] for a, b in combos])
    apart = ~((ids[:, None, :, None] == ids[None, :, None, :]).any(axis=(2, 3)))
    wins, deals = np.zeros(apart.shape, np.float32), np.zeros(apart.shape, np.float32)
    rng = np.random.default_rng(seed)
    for _ in range(n_boards):
        board = rng.choice(52, 5, replace=False)
        live = np.flatnonzero(~np.isin(ids, board).any(axis=1))
        s = score(board.tolist(), ids[live, 0], ids[live, 1])
        cell = np.ix_(live, live)
        wins[cell] += (s[:, None] > s[None, :]) + 0.5 * (s[:, None] == s[None, :])
        deals[cell] += 1
    return combos, np.where(apart, wins, 0), np.where(apart, deals, 0), apart


def build(n_boards: int = 20000) -> dict:
    combos, wins, deals, apart = equity_matrix(n_boards)
    names, pct = np.array([hand_name(*c) for c in combos]), np.array([preflop_percentile(list(c)) for c in combos])
    charts = []

    def against(rows, mask):
        """How often he holds a hand in `mask`, and the equity against it."""
        n = apart[rows][:, mask].sum()
        return n / apart[rows].sum(), float(wins[rows][:, mask].sum() / deals[rows][:, mask].sum()) if n else 0.0

    for o in OPPONENTS:
        up, flat = pct <= o["reraise"], (pct <= o["plays"]) & (pct > o["reraise"])
        hits, rest = pct <= o["attack"], pct > o["attack"]
        came, stays = pct <= o["open"], pct <= min(o["open"], o["plays_big"])
        opened, facing, defended = [], [], []
        for h in HANDS:
            rows = names == h
            (p_up, e_up), (p_flat, e_flat) = against(rows, up), against(rows, flat)
            (p_hit, e_hit), (p_rest, e_rest) = against(rows, hits), against(rows, rest)
            raise_ = ((1 - p_up - p_flat) * 1.5 + p_flat * (e_flat * 5 - 2) + p_up * max(-2, e_up * 15 - 7))
            call = p_rest * (e_rest * 2 - 0.5) + p_hit * max(-0.5, e_hit * 6 - 2.5)
            opened.append({"fold": 0, "call": round2(call), "raise": round2(raise_)})
            (p_came, e_came), (p_stays, e_stays) = against(rows, came), against(rows, stays)
            stay = p_stays / p_came                        # the rest of his raising hands fold to 7.5
            defended.append({"fold": 0, "call": round2(e_came * 5 - 1.5),
                             "raise": round2((1 - stay) * 3.5 + stay * (e_stays * 15 - 6.5))})
            facing.append({"fold": 0, "call": round2(e_up * 15 - 5)})
        charts += [{"id": o["id"] + "-open", "kind": "open", "opp": o["id"], "pot": 2, "ev": opened},
                   {"id": o["id"] + "-reraise", "kind": "reraise", "opp": o["id"], "pot": 15, "ev": facing},
                   {"id": o["id"] + "-defend", "kind": "defend", "opp": o["id"], "pot": 5, "ev": defended}]
    # equity of every hand against every other, in 1/10000: row i holds hands 0..i, the rest follow by symmetry
    group = np.array([HANDS.index(n) for n in names])
    one = np.zeros((169, len(combos)), np.float64)
    one[group, np.arange(len(combos))] = 1
    met = one @ deals @ one.T
    eq = np.where(met > 0, one @ wins @ one.T / np.maximum(met, 1), 0.5)
    table = [[int(eq[i, j] * 10000 + 0.5) for j in range(i + 1)] for i in range(169)]
    return {"eq": table, "hands": HANDS, "opponents": list(OPPONENTS), "charts": charts}



# ---- Spaced repetition. srs maps "chart:hand" to [box, due day]; a miss goes back to box 0 and is due at once ----
INTERVALS = (0, 1, 3, 7, 16, 35)  # days until a spot returns, by box
MAX_DUE = 8                       # of a set of ten; the rest are new
MIN_CLASS = 5                     # an answer is quizzed on a chart only if at least this many hands have it


@lru_cache(maxsize=1)
def load() -> dict:
    return json.loads(PATH.read_text())


def best(ev: dict) -> str:
    return max(ev, key=ev.get)


@lru_cache(maxsize=1)
def deck() -> list:
    """The quizzed charts: [chart id, {answer: [[key, gap], ...]}]. Near-ties are left out, and so are charts with only one
    real answer."""
    out = []
    for c in load()["charts"]:
        by: dict = {}
        for h, ev in zip(load()["hands"], c["ev"]):
            a = best(ev)
            gap = min(ev[a] - x for b, x in ev.items() if b != a)
            if all(b == a or ev_loss(ev, b, c["pot"]) > 0 for b in ev):
                by.setdefault(a, []).append([f"{c['id']}:{h}", gap / c["pot"]])
        by = {a: by[a] for a in ("fold", "call", "raise") if len(by.get(a, [])) >= MIN_CLASS}
        if len(by) > 1:
            out.append([c["id"], by])
    return out


def review(srs: dict, key: str, ok: bool, day: int) -> dict:
    box = min(srs.get(key, [0, 0])[0] + 1, len(INTERVALS) - 1) if ok else 0
    return {**srs, key: [box, day + INTERVALS[box]]}


def pick_set(srs: dict, r, day: int, size: int = 10) -> list:
    """Spots for one lesson: those due first (at most MAX_DUE), then new ones, close decisions more often. r() is
    uniform on [0, 1)."""
    seen = sorted(srs, key=lambda k: (srs[k][1], k))
    due = [k for k in seen if srs[k][1] <= day]
    out = due[:MAX_DUE]
    while len(out) < size:
        fresh = []
        for _, by in deck():
            left = [x for x in ([s for s in v if s[0] not in srs and s[0] not in out] for v in by.values()) if x]
            if left:
                fresh.append(left)
        if not fresh:
            break
        answers = fresh[int(r() * len(fresh))]
        spots = answers[int(r() * len(answers))]
        weights = [1 / (0.05 + gap) for _, gap in spots]
        x, i = r() * sum(weights, 0.0), 0
        while i < len(spots) - 1 and x >= weights[i]:
            x -= weights[i]
            i += 1
        out.append(spots[i][0])
    out += [k for k in seen if k not in out][:size - len(out)]
    for i in range(len(out) - 1, 0, -1):
        j = int(r() * (i + 1))
        out[i], out[j] = out[j], out[i]
    return out


if __name__ == "__main__":
    PATH.write_text(json.dumps(build(), separators=(",", ":")) + "\n")
    print("wrote", PATH)
