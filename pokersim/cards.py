"""Cards, deck and a fast-enough 7-card hand evaluator."""
from __future__ import annotations

import random
from collections import Counter
from itertools import combinations

RANKS = "23456789TJQKA"
SUITS = "shdc"  # spades, hearts, diamonds, clubs
SUIT_SYMBOL = {"s": "♠", "h": "♥", "d": "♦", "c": "♣"}

Card = str  # e.g. "As", "Td"


def rank_of(card: Card) -> int:
    return RANKS.index(card[0]) + 2


def full_deck() -> list[Card]:
    return [r + s for r in RANKS for s in SUITS]


class Deck:
    def __init__(self, rng: random.Random, exclude: set[Card] | None = None):
        self.cards = [c for c in full_deck() if not exclude or c not in exclude]
        rng.shuffle(self.cards)

    def deal(self, n: int) -> list[Card]:
        out, self.cards = self.cards[:n], self.cards[n:]
        return out


CATEGORY_NAMES = [
    "High card", "Pair", "Two pair", "Three of a kind", "Straight",
    "Flush", "Full house", "Four of a kind", "Straight flush",
]


def _straight_high(ranks: set[int]) -> int:
    """Highest card of the best straight in `ranks`, or 0."""
    if 14 in ranks:
        ranks = ranks | {1}
    run, best = 0, 0
    for r in range(1, 15):
        if r in ranks:
            run += 1
            if run >= 5:
                best = r
        else:
            run = 0
    return best


def evaluate(cards: list[Card]) -> tuple:
    """Score the best 5-card hand from 5-7 cards. Higher tuple wins."""
    ranks = [rank_of(c) for c in cards]
    suits = Counter(c[1] for c in cards)
    flush_suit = next((s for s, n in suits.items() if n >= 5), None)

    if flush_suit:
        fr = sorted((rank_of(c) for c in cards if c[1] == flush_suit), reverse=True)
        sf = _straight_high(set(fr))
        if sf:
            return (8, sf)

    counts = Counter(ranks)
    groups = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
    if groups[0][1] == 4:
        quad = groups[0][0]
        kicker = max(r for r in ranks if r != quad)
        return (7, quad, kicker)
    trips = sorted((r for r, n in counts.items() if n >= 3), reverse=True)
    pairs = sorted((r for r, n in counts.items() if n == 2), reverse=True)
    if trips and (len(trips) > 1 or pairs):
        t = trips[0]
        p = max(([trips[1]] if len(trips) > 1 else []) + pairs)
        return (6, t, p)
    if flush_suit:
        return (5, *fr[:5])
    st = _straight_high(set(ranks))
    if st:
        return (4, st)
    if trips:
        t = trips[0]
        kick = sorted((r for r in ranks if r != t), reverse=True)[:2]
        return (3, t, *kick)
    if len(pairs) >= 2:
        hi, lo = pairs[:2]
        kick = max(r for r in ranks if r not in (hi, lo))
        return (2, hi, lo, kick)
    if pairs:
        p = pairs[0]
        kick = sorted((r for r in ranks if r != p), reverse=True)[:3]
        return (1, p, *kick)
    return (0, *sorted(ranks, reverse=True)[:5])


def describe(cards: list[Card]) -> str:
    return CATEGORY_NAMES[evaluate(cards)[0]]


# ---------- Preflop hand strength (Chen formula) for range modelling ----------

def chen_score(c1: Card, c2: Card) -> float:
    r1, r2 = sorted((rank_of(c1), rank_of(c2)), reverse=True)
    base = {14: 10, 13: 8, 12: 7, 11: 6}.get(r1, r1 / 2)
    if r1 == r2:
        return max(5, base * 2)
    score = base
    if c1[1] == c2[1]:
        score += 2
    gap = r1 - r2 - 1
    score -= {0: 0, 1: 1, 2: 2, 3: 4}.get(gap, 5)
    if gap <= 1 and r1 < 12:
        score += 1
    return score


def _build_percentiles() -> dict[frozenset, float]:
    """Map each 2-card combo to its percentile (0 = best) among all 1326 combos."""
    combos = list(combinations(full_deck(), 2))
    combos.sort(key=lambda hc: chen_score(*hc), reverse=True)
    n = len(combos)
    out: dict[frozenset, float] = {}
    i = 0
    while i < n:  # ties share the percentile of the group's end
        j = i
        s = chen_score(*combos[i])
        while j < n and chen_score(*combos[j]) == s:
            j += 1
        for k in range(i, j):
            out[frozenset(combos[k])] = j / n
        i = j
    return out


PREFLOP_PERCENTILE = _build_percentiles()


def preflop_percentile(hole: list[Card]) -> float:
    return PREFLOP_PERCENTILE[frozenset(hole)]
