"""The expected value of every legal action. The same algorithm as `priceActions` in web/engine.js; a test compares
the two number for number.

A pure function of what the hero can see. It enumerates every hand in villain's range over the possible boards (all
of them on the turn and river, a fixed sample of RUNOUTS on the flop and four times that before it), and assumes
villain folds by this bot's own calling rule, re-raises only an opening raise (with the best RERAISE of hands), and that no more chips go in on later
streets."""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from .cards import RANKS, SUITS, preflop_percentile
from .equity import Range

RUNOUTS = 300
RERAISE = 0.08            # villain re-raises an opening raise with this share of hands
CLOSE = 0.02              # a gap within 2% of the pot counts as a tie
LAY, NOISE = 0.05, 0.06   # villain calls when equity against a random hand, +/- NOISE, plus LAY beats the price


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
    for _ in range((4 if need == 5 else 1) * RUNOUTS):
        a = list(rest)
        for i in range(need):
            j = i + int(r() * (len(a) - i))
            a[i], a[j] = a[j], a[i]
        out.append(board + a[:need])
    return out


@lru_cache(maxsize=256)
def _price(street, hole, board, pot, to_call, my_bet, opp_bet, stack, sizes, top_pct, needs_piece) -> dict:
    rng_model, me, on = Range(top_pct, needs_piece), [card_id(c) for c in hole], [card_id(c) for c in board]
    seed = 17
    for c in me + on:
        seed = (seed * 31 + c) & 0xFFFFFFFF
    rest = [c for c in range(52) if c not in me and c not in on]
    pairs = [(x, y) for i, x in enumerate(rest) for y in rest[i + 1:]]
    name = [RANKS[c // 4] + SUITS[c % 4] for c in range(52)]
    hands = [[name[x], name[y]] for x, y in pairs]
    pct = np.array([preflop_percentile(h) for h in hands])
    keep = np.array([rng_model.contains(h, list(board)) for h in hands])
    if not keep.any():
        keep[:] = True
    a, b = np.array(pairs).T
    win, strength, seen = np.zeros(len(a)), np.zeros(len(a)), np.zeros(len(a))
    for full in _boards(rest, on, seed):
        live = ~(np.isin(a, full) | np.isin(b, full))
        his, mine = score(full, a[live], b[live]), int(score(full, me[0], me[1]))
        order = np.sort(his)
        seen[live] += 1
        win[live] += np.where(mine > his, 1.0, np.where(mine == his, 0.5, 0.0))
        strength[live] += (np.searchsorted(order, his, "left") + np.searchsorted(order, his, "right")) / 2 / len(his)
    keep &= seen > 0
    won, s, pct = win[keep] / seen[keep], strength[keep] / seen[keep], pct[keep]
    eq, evs, fold_pct = float(won.mean()), {}, None
    for action, to in sizes:
        if action == "fold":
            evs[action] = 0.0
        elif action == "check":
            evs[action] = eq * pot
        elif action == "call":
            evs[action] = eq * (pot + to_call) - to_call
        else:  # a bet or a raise: he folds some hands, the rest see it through
            put, his = to - my_bet, to - opp_bet
            need = his / (pot + put + his)
            if street == "preflop":
                go = ((pct <= 0.55) | ((his <= 1.5) & (pct <= 0.7))).astype(float)
            else:
                go = np.clip((s + LAY + NOISE - need) / (2 * NOISE), 0, 1)
            # after an opening raise his best hands re-raise to three times it; the hero then calls or folds
            top = my_bet + stack
            up = (pct <= RERAISE) & (street == "preflop" and opp_bet == 1 and to < top)
            go = np.where(up, 0, go)
            share, p_up = float(go.mean()), float(up.mean())
            fold_pct = 1 - share - p_up
            evs[action] = fold_pct * pot
            if share:
                evs[action] += share * (float((go * won).sum() / go.sum()) * (pot + put + his) - put)
            if p_up:
                t3 = min(round(to * 3 * 2) / 2, top)
                evs[action] += p_up * max(-put, float(won[up].mean()) * 2 * t3 - (t3 - my_bet))
    return dict(equity=eq, evs=evs, fold_pct=fold_pct, best=max(evs, key=evs.get))


def price_actions(v, sizes: list) -> dict:
    """equity, evs (big blinds, by action), fold_pct (how often he folds to the bet or raise) and best, for a View and
    its legal (action, size) pairs."""
    r = v.villain_range
    return _price(v.street, tuple(v.hole), tuple(v.board), v.pot, v.to_call, v.my_bet, v.opp_bet, v.stack, tuple(sizes),
                  r.top_pct, r.needs_piece)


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
