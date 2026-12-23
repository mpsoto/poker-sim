"""The opponents, and how likely each is to fold, call or raise. The same numbers and rules as the block of that name in
web/engine.js; a test compares them.

open / enter: on the button, the best share of hands he raises to 2.5 with / the share he does not fold.
plays / plays_big: share of hands he continues with preflop, for up to 1.5 bb more / for more than that.
reraise: the best share of hands, which he re-raises. attack: share he raises to 3 with after you just call.
After the flop he goes by his equity against a random hand: he bets above `bet` (and `bluff` of the time below it), raises
above `raise`, and calls when equity plus `lay` meets the price. Many hands
tie in the preflop ranking, so only some shares are possible; these are, and a test deals hands to check."""
from __future__ import annotations

import numpy as np

OPPONENTS = (
    {"id": "table", "name": "A loose regular", "about": "calls a lot, rarely raises", "open": 0.24, "enter": 0.789,
     "plays": 0.672, "plays_big": 0.52,
     "reraise": 0.067, "attack": 0.0, "bet": 0.62, "bluff": 0.10, "raise": 0.82, "lay": 0.05},
    {"id": "tight", "name": "A tight player", "about": "folds a lot; believe his raises", "open": 0.25495, "enter": 0.5,
     "plays": 0.41, "plays_big": 0.18,
     "reraise": 0.044, "attack": 0.18, "bet": 0.70, "bluff": 0.03, "raise": 0.88, "lay": -0.08},
    {"id": "fighter", "name": "A fighter", "about": "raises and bluffs a lot", "open": 0.77, "enter": 0.77,
     "plays": 0.77, "plays_big": 0.64,
     "reraise": 0.25495, "attack": 0.64, "bet": 0.58, "bluff": 0.35, "raise": 0.75, "lay": 0.05},
)
BY_ID = {o["id"]: o for o in OPPONENTS}
NOISE = 0.06  # his estimate of his own equity is off by up to this much


def opponent_for(level: int, u: float) -> str:
    """Who sits down at a level: the regular, then the tight player, then any of the three (u is uniform on [0, 1))."""
    return OPPONENTS[level - 1 if level < 3 else int(u * 3)]["id"]


def _above(s, line):
    return np.clip((s + NOISE - line) / (2 * NOISE), 0, 1)


def odds(o: dict, preflop: bool, to_call: float, pot: float, can_raise: bool, pct, s):
    """(fold, call or check, bet or raise) chances for hands with preflop percentile pct and equity s against a random
    hand. pot includes the bet he faces."""
    if preflop and to_call == 0.5:  # first in, on the button
        up, go = (pct <= o["open"]).astype(float), (pct <= o["enter"]).astype(float)
    elif preflop:
        up = (pct <= (o["reraise"] if to_call > 0 else o["attack"])) & can_raise
        go = up | (pct <= o["plays_big"]) | (to_call <= 1.5) & (pct <= o["plays"]) | (to_call == 0)
        up, go = up.astype(float), go.astype(float)
    elif to_call == 0:
        b = _above(s, o["bet"])
        up, go = b + (1 - b) * o["bluff"], np.ones(len(s))
    else:
        up = _above(s, o["raise"]) if can_raise else np.zeros(len(s))
        go = np.maximum(up, _above(s, to_call / (pot + to_call) - o["lay"]))
    return 1 - go, go - up, up
