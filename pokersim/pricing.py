"""The expected value of every legal action. The same algorithm as `priceActions` in web/engine.js; a test compares
the two number for number.

A function of what the hero can see: his cards, the board, who the opponent is and what he has done in this hand. Every
hand the opponent could hold is weighted by how likely he was to act that way with it (opponents.py). Boards still to come
are all enumerated on the turn and sampled on the flop (RUNOUTS of them); before the flop the equity of each hand against
each other hand is read from web/preflop.json. A bet or raise is priced against his chances of folding, calling and
raising back; after a raise back the hero calls or folds. When he acts after the hero (v.first), a check is priced against
his betting: the hero then folds, calls or raises, whichever is best. No chips are assumed to go in on later streets."""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np

from .cards import RANKS, SUITS, preflop_percentile
from .opponents import BY_ID, odds

RUNOUTS = 300
CLOSE = 0.02              # a gap within 2% of the pot counts as a tie
FLOOR = 0.001             # an action his rule makes impossible is still given this chance


def _tables():
    top = np.zeros((6, 8192), np.int64)
    straight, count = np.full(8192, -1, np.int64), np.zeros(8192, np.int64)
    for m in range(1, 8192):
        left, got = m, 0
        for i in range(1, 6):
            if left:
                b = 1 << (left.bit_length() - 1)
                got |= b
                left ^= b
            top[i, m] = got
        count[m] = bin(m).count("1")
        for h in range(12, 3, -1):
            if (m >> (h - 4)) & 31 == 31:
                straight[m] = h
                break
        else:
            if m & 0x100F == 0x100F:
                straight[m] = 3
    return top, straight, count


TOP, STRAIGHT, COUNT = _tables()


def card_id(c: str) -> int:
    return RANKS.index(c[0]) * 4 + SUITS.index(c[1])


def score(board: list, a, b):
    """Strength of each pair of cards (a[i], b[i]) with the board: one integer, higher wins."""
    a, b = np.asarray(a), np.asarray(b)
    one = two = three = four = np.zeros(a.shape, np.int64)
    suits = [np.zeros(a.shape, np.int64) for _ in range(4)]
    for c in [np.full(a.shape, x) for x in board] + [a, b]:
        r = 1 << (c >> 2)
        four, three, two, one = four | three & r, three | two & r, two | one & r, one | r
        suits = [m | np.where(c & 3 == i, r, 0) for i, m in enumerate(suits)]
    flush = np.zeros(a.shape, np.int64)
    for m in suits:
        flush = np.where(COUNT[m] >= 5, m, flush)
    t, p2 = TOP[1][three], TOP[2][two]
    return np.select(
        [(flush > 0) & (STRAIGHT[flush] >= 0), four > 0, (t > 0) & (two & ~t > 0), flush > 0, STRAIGHT[one] >= 0,
         t > 0, COUNT[two] >= 2, two > 0],
        [8 << 26 | STRAIGHT[flush], 7 << 26 | four << 13 | TOP[1][one & ~four], 6 << 26 | t << 13 | TOP[1][two & ~t],
         5 << 26 | TOP[5][flush], 4 << 26 | STRAIGHT[one], 3 << 26 | t << 13 | TOP[2][one & ~t],
         2 << 26 | p2 << 13 | TOP[1][one & ~p2], 1 << 26 | two << 13 | TOP[3][one & ~two]],
        TOP[5][one])


def _mulberry(seed: int):
    a = seed & 0xFFFFFFFF

    def f() -> float:
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((a ^ a >> 15) * (a | 1)) & 0xFFFFFFFF
        t ^= (t + (t ^ t >> 7) * (t | 61)) & 0xFFFFFFFF
        return (t ^ t >> 14) / 4294967296
    return f


def _boards(rest: list, board: list, seed: int) -> list:
    need = 5 - len(board)
    if need == 0:
        return [board]
    if need == 1:
        return [board + [c] for c in rest]
    r, out = _mulberry(seed), []
    for _ in range(RUNOUTS):
        a = list(rest)
        for i in range(need):
            j = i + int(r() * (len(a) - i))
            a[i], a[j] = a[j], a[i]
        out.append(board + a[:need])
    return out


@lru_cache(maxsize=1)
def _equities():
    rows = json.loads((Path(__file__).resolve().parents[1] / "web" / "preflop.json").read_text())["eq"]
    low = np.array([r + [0] * (169 - len(r)) for r in rows]) / 10000
    return np.where(np.tri(169, dtype=bool), low, 1 - low.T)


def _hand_index(a: int, b: int) -> int:
    """Where two cards sit in the 13 x 13 grid, aces first: suited above the diagonal, offsuit below."""
    hi, lo = 12 - max(a >> 2, b >> 2), 12 - min(a >> 2, b >> 2)
    return hi * 13 + lo if a & 3 == b & 3 else lo * 13 + hi


@lru_cache(maxsize=40)
def _table(hole: tuple, board: tuple):
    """For every hand the villain could hold: its two cards, preflop percentile, the hero's equity against it, and its own
    equity against a random hand."""
    me, on = [card_id(c) for c in hole], [card_id(c) for c in board]
    seed = 17
    for c in me + on:
        seed = (seed * 31 + c) & 0xFFFFFFFF
    rest = [c for c in range(52) if c not in me and c not in on]
    name = [RANKS[c // 4] + SUITS[c % 4] for c in range(52)]
    pairs = [(x, y) for i, x in enumerate(rest) for y in rest[i + 1:]]
    pct = np.array([preflop_percentile([name[x], name[y]]) for x, y in pairs])
    a, b = np.array(pairs).T
    if not board:
        mine, table = _hand_index(me[0], me[1]), _equities()
        return a * 52 + b, pct, table[mine, [_hand_index(x, y) for x, y in pairs]], np.zeros(len(a))
    win, strength, seen = np.zeros(len(a)), np.zeros(len(a)), np.zeros(len(a))
    for full in _boards(rest, on, seed):
        live = ~(np.isin(a, full) | np.isin(b, full))
        his, mine = score(full, a[live], b[live]), int(score(full, me[0], me[1]))
        order = np.sort(his)
        seen[live] += 1
        win[live] += np.where(mine > his, 1.0, np.where(mine == his, 0.5, 0.0))
        strength[live] += (np.searchsorted(order, his, "left") + np.searchsorted(order, his, "right")) / 2 / len(his)
    return a * 52 + b, pct, win / seen, strength / seen


@lru_cache(maxsize=256)
def _price(preflop, hole, board, pot, to_call, my_bet, opp_bet, stack, n_bets, first, sizes, opp, hist) -> dict:
    o = BY_ID[opp]
    ids, pct, eqs, s = _table(hole, board)
    w = np.ones(len(ids))
    for n, faced, was, could_raise, action in hist:       # what he has done so far says what he is likely to hold
        then, past = None, s
        if n:
            then, _, _, past = _table(hole, board[:n])
            past = past[np.searchsorted(then, ids)]
        chance = odds(o, n == 0, faced, was, could_raise, pct, past)[dict(fold=0, call=1, check=1, bet=2, **{"raise": 2})[action]]
        w = w * (np.maximum(chance, FLOOR) if n else chance)
    if not w.sum():
        w = np.ones(len(ids))
    w = w / w.sum()
    top = my_bet + stack
    eq, evs, fold_pct = float((w * eqs).sum()), {}, None

    def put_in(q, pot, my, his0, to, bets):
        """The value of putting chips in while he still gets to act, over the hands weighted by q; and how often he folds."""
        put, his = to - my, to - his0
        f, c, u = (q * x for x in odds(o, preflop, his, pot + put, bets + (his > 0) < 3 and to < top, pct, s))
        t3 = min(round(to * 3 * 2) / 2, top)
        back = max(-put * u.sum(), (u * eqs).sum() * (pot - my - his0 + 2 * t3) - (t3 - my) * u.sum())
        return float(f.sum() * pot + (c * eqs).sum() * (pot + put + his) - c.sum() * put + back), float(f.sum())

    for action, to in sizes:
        if action == "fold":
            evs[action] = 0.0
        elif action == "check" and not first:
            evs[action] = eq * pot
        elif action == "check":  # he checks behind, or bets and the hero does what is best
            b = dict(sizes)["bet"]
            _, quiet, bet = (w * x for x in odds(o, False, 0, pot, True, pct, s))
            evs[action] = float((quiet * eqs).sum() * pot) + max(
                0.0, float((bet * eqs).sum() * (pot + 2 * b) - bet.sum() * b),
                put_in(bet, pot + b, 0, b, min(round(b * 3 * 2) / 2, top), 1)[0] if b < top else 0.0)
        elif action == "call" and not (preflop and opp_bet == 1):
            evs[action] = eq * (pot + to_call) - to_call
        else:  # a bet, a raise, or just calling the big blind
            evs[action], folds = put_in(w, pot, my_bet, opp_bet, to, n_bets)
            if to > opp_bet:
                fold_pct = folds
    return dict(equity=eq, evs=evs, fold_pct=fold_pct, best=max(evs, key=evs.get))


def price_actions(v, sizes: list, opp: str = "table", hist: tuple = ()) -> dict:
    """equity, evs (big blinds, by action), fold_pct (how often he folds to the bet or raise) and best, for a View and
    its legal (action, size) pairs. hist: his actions so far, as (board cards out, what he faced, the pot, whether he could
    raise, action)."""
    return _price(v.street == "preflop", tuple(v.hole), tuple(v.board), v.pot, v.to_call, v.my_bet, v.opp_bet, v.stack,
                  v.n_bets, v.first, tuple(sizes), opp, tuple(hist))


def range_text(opp: str, hist: tuple = ()) -> str:
    """His likely hands in words."""
    o, top, low, after = BY_ID[opp], 1.0, 0.0, []
    p = lambda x: f"{math.floor(x * 100 + 0.5)}%"
    for n, faced, _, could_raise, action in hist:
        first = faced == 0.5
        if n:
            done = dict(check="checked", call="called on", bet="bet", **{"raise": "raised"})[action]
            after.append(f"{done} the {({3: 'flop', 4: 'turn', 5: 'river'})[n]}")
        elif action == "raise":
            top = min(top, o["open"] if first else o["reraise"] if faced else o["attack"])
        elif action == "call":
            top = min(top, o["enter"] if first else o["plays"] if faced <= 1.5 else o["plays_big"])
            if could_raise:
                low = max(low, o["open"] if first else o["reraise"])
        else:
            low = o["attack"]
    if top < 1:
        pre = f"his best {p(top)} of hands" + (f", without the top {p(low)} he would raise" if low else "")
    else:
        pre = f"hands outside his best {p(low)}" if low else "any two cards"
    return pre + ("; he " + ", ".join(after) if after else "")


VERB = dict(fold="Folding", check="Checking", call="Calling", bet="Betting", **{"raise": "Raising"})


def reason(p: dict) -> str:
    verb = VERB.get
    f = lambda x: f"{math.floor(x * 10 + 0.5) / 10:.1f}"
    evs, best = p["evs"], p["best"]
    nxt = max((a for a in evs if a != best), key=evs.get)
    folds = "" if p["fold_pct"] is None else (f" He folds about {math.floor(p['fold_pct'] * 100 + 0.5)}% of his range "
                                              f"to a {'bet' if 'bet' in evs else 'raise'}.")
    return (f"{verb(best)} is worth about {f(evs[best])} bb, against {f(evs[nxt])} for {verb(nxt).lower()}, "
            f"the next best.{folds}")


def round2(x: float) -> float:
    return math.floor(x * 100 + 0.5) / 100  # rounds halves up, as the JavaScript engine does


def ev_loss(evs: dict, action: str, pot: float) -> float:
    """Expected big blinds given up against the best action. A gap under CLOSE of the pot counts as nothing."""
    gap = max(evs.values()) - evs[action]
    return 0 if gap <= CLOSE * pot else round2(gap)
