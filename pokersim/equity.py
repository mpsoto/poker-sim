"""Equity: exact enumeration vs a known hand, Monte Carlo vs a modelled range."""
from __future__ import annotations

import random
from dataclasses import dataclass
from itertools import combinations

from .cards import Card, evaluate, full_deck, preflop_percentile


@dataclass
class Range:
    """A simple opponent-range model.

    top_pct: villain's hand is within this top fraction of preflop hands.
    needs_piece: villain has at least a pair or a 4-card flush/straight draw on the
    current board (applied after he bets or raises postflop).
    """
    top_pct: float = 1.0
    needs_piece: bool = False

    def label(self) -> str:
        s = f"top {round(self.top_pct * 100)}% of hands"
        return s + (", connected to board" if self.needs_piece else "")

    def contains(self, hole: list[Card], board: list[Card]) -> bool:
        if preflop_percentile(hole) > self.top_pct:
            return False
        if self.needs_piece and board:
            return has_piece(hole, board)
        return True


def has_piece(hole: list[Card], board: list[Card]) -> bool:
    cards = hole + board
    board_ranks = {c[0] for c in board}
    if hole[0][0] == hole[1][0] or any(h[0] in board_ranks for h in hole):
        return True  # pocket pair or a pair using a hole card
    suits = [c[1] for c in cards]
    if any(suits.count(s) >= 4 and any(h[1] == s for h in hole) for s in "shdc"):
        return True
    ranks = {"23456789TJQKA".index(c[0]) + 2 for c in cards}
    if 14 in ranks:
        ranks.add(1)
    return any(all(r + i in ranks for i in range(4)) for r in range(1, 12))


def exact_equity(hero: list[Card], villain: list[Card], board: list[Card]) -> float:
    """Exact hero equity (ties count half) by enumerating every runout.
    Preflop (1.7M runouts) falls back to a large Monte Carlo sample."""
    used = set(hero + villain + board)
    rest = [c for c in full_deck() if c not in used]
    need = 5 - len(board)
    if need == 5:
        return mc_vs_hand(hero, villain, board, 6000, random.Random(7))
    wins = 0.0
    total = 0
    for run in combinations(rest, need):
        b = board + list(run)
        h, v = evaluate(hero + b), evaluate(villain + b)
        wins += 1.0 if h > v else 0.5 if h == v else 0.0
        total += 1
    return wins / total


def mc_vs_hand(hero, villain, board, n, rng) -> float:
    used = set(hero + villain + board)
    rest = [c for c in full_deck() if c not in used]
    need = 5 - len(board)
    wins = 0.0
    for _ in range(n):
        b = board + rng.sample(rest, need)
        h, v = evaluate(hero + b), evaluate(villain + b)
        wins += 1.0 if h > v else 0.5 if h == v else 0.0
    return wins / n


def equity_vs_range(hero: list[Card], board: list[Card], rng_model: Range,
                    n: int, rng: random.Random) -> float:
    """Monte Carlo equity against a range: sample villain hands from the range,
    then a random runout."""
    used = set(hero + board)
    rest = [c for c in full_deck() if c not in used]
    candidates = [list(hc) for hc in combinations(rest, 2)
                  if rng_model.contains(list(hc), board)]
    if not candidates:  # model too tight; fall back to any hand
        candidates = [list(hc) for hc in combinations(rest, 2)]
    need = 5 - len(board)
    wins = 0.0
    for _ in range(n):
        v = rng.choice(candidates)
        pool = [c for c in rest if c not in v]
        b = board + rng.sample(pool, need)
        h, vv = evaluate(hero + b), evaluate(v + b)
        wins += 1.0 if h > vv else 0.5 if h == vv else 0.0
    return wins / n
