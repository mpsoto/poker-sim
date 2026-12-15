"""Heads-up no-limit hold'em simulator that writes a teaching-oriented hand history.

Hero is on the button (small blind); villain is the big blind. Every hero decision
records the math behind it (equity vs a modelled range, pot odds, EV of calling),
and every street records hero's *true* equity against villain's actual cards, so a
replay can compare "what the math said" with "what was really going on".
"""
from __future__ import annotations

import math as _math
import random
from dataclasses import dataclass

from .cards import Deck, describe, evaluate, preflop_percentile
from .equity import Range, equity_vs_range, exact_equity

SB, BB = 0.5, 1.0
STACK = 100.0
STREETS = ["preflop", "flop", "turn", "river"]
MAX_BETS_PER_STREET = 3  # bet / raise / re-raise, then call or fold only


@dataclass
class View:
    street: str
    hole: list
    board: list
    pot: float          # everything in the middle, including this street's bets
    to_call: float
    my_bet: float       # what I have in this street already
    opp_bet: float
    stack: float        # chips behind
    can_raise: bool
    villain_range: Range | None = None


def r1(x: float) -> float:
    return round(x * 2) / 2  # half-big-blind granularity


class HeroBot:
    """Plays strictly by the math a student is learning, and explains itself."""

    def __init__(self, rng: random.Random, samples: int = 1200):
        self.rng, self.samples = rng, samples

    def decide(self, v: View):
        if v.street == "preflop" and v.my_bet == SB and v.opp_bet == BB:
            pct = preflop_percentile(v.hole)
            eq = mc_vs_hand_random(v.hole, self.rng)
            if pct <= 0.55:
                return ("raise", 2.5, dict(
                    equity=eq, range_label="any two cards", pot=v.pot, to_call=v.to_call,
                    required=v.to_call / (v.pot + v.to_call),
                    reason=f"Top {round(pct*100)}% hand: open-raise from the button."))
            return ("fold", 0, dict(
                equity=eq, range_label="any two cards", pot=v.pot, to_call=v.to_call,
                required=v.to_call / (v.pot + v.to_call),
                reason=f"Bottom {round((1-pct)*100)}% hand: fold the button."))

        eq = equity_vs_range(v.hole, v.board, v.villain_range, self.samples, self.rng)
        math = dict(equity=eq, range_label=v.villain_range.label(), pot=v.pot, to_call=v.to_call)

        if v.to_call > 0:
            req = v.to_call / (v.pot + v.to_call)
            ev_call = eq * (v.pot + v.to_call) - v.to_call
            math.update(required=req, ev_call=ev_call)
            if v.can_raise and eq > 0.72 and v.stack > v.to_call:
                size = min(r1(v.opp_bet * 3), v.my_bet + v.stack)
                math["reason"] = (f"{eq:.0%} equity is far above the {req:.0%} needed: "
                                  "raise for value.")
                return ("raise", size, math)
            if eq >= req:
                math["reason"] = f"{eq:.0%} equity beats the {req:.0%} the price demands: call."
                return ("call", v.opp_bet, math)
            math["reason"] = f"{eq:.0%} equity is short of the {req:.0%} needed: fold."
            return ("fold", 0, math)

        math.update(required=None)
        bet = min(r1(max(BB, 0.66 * v.pot)), v.stack)
        if eq > 0.60:
            math["reason"] = f"Ahead of most of his range ({eq:.0%}): bet ~2/3 pot for value."
            return ("bet", bet, math)
        if eq < 0.30 and self.rng.random() < 0.15:
            math["reason"] = f"Only {eq:.0%} at showdown, so a small share of bluffs: bet."
            return ("bet", bet, math)
        math["reason"] = f"{eq:.0%} is a medium hand: check and keep the pot small."
        return ("check", v.my_bet, math)


class VillainBot:
    """A loose, slightly sticky regular: plays by rough equity vs a random hand."""

    def __init__(self, rng: random.Random):
        self.rng = rng

    def decide(self, v: View):
        if v.street == "preflop":
            pct = preflop_percentile(v.hole)
            if v.to_call == 0:
                return ("check", v.my_bet, None)
            if v.can_raise and pct <= 0.08:
                return ("raise", min(r1(v.opp_bet * 3), v.my_bet + v.stack), None)
            if pct <= 0.55 or (v.to_call <= 1.5 and pct <= 0.7):
                return ("call", v.opp_bet, None)
            return ("fold", 0, None)

        eq = mc_vs_hand_random(v.hole, self.rng, v.board, n=250) + self.rng.uniform(-0.06, 0.06)
        if v.to_call > 0:
            req = v.to_call / (v.pot + v.to_call)
            if v.can_raise and eq > 0.82 and v.stack > v.to_call:
                return ("raise", min(r1(v.opp_bet * 3), v.my_bet + v.stack), None)
            return ("call", v.opp_bet, None) if eq + 0.05 >= req else ("fold", 0, None)
        bet = min(r1(max(BB, 0.66 * v.pot)), v.stack)
        if eq > 0.62 or self.rng.random() < 0.10:
            return ("bet", bet, None)
        return ("check", v.my_bet, None)


def mc_vs_hand_random(hole, rng, board=None, n=400):
    """Equity vs one uniformly random hand (used for preflop context and by villain)."""
    from .cards import full_deck
    board = board or []
    used = set(hole + board)
    rest = [c for c in full_deck() if c not in used]
    wins = 0.0
    need = 5 - len(board)
    for _ in range(n):
        draw = rng.sample(rest, 2 + need)
        vil, b = draw[:2], board + draw[2:]
        h, vv = evaluate(hole + b), evaluate(vil + b)
        wins += 1.0 if h > vv else 0.5 if h == vv else 0.0
    return wins / n


def legal_actions(v: View) -> list:
    """What the hero may do."""
    if v.to_call > 0:
        return ["fold", "call", "raise"] if v.can_raise and v.stack > v.to_call else ["fold", "call"]
    return ["check", "bet"] if v.stack > 0 else ["check"]


def size_for(action: str, v: View) -> float:
    """The fixed size each action is played for (the same sizes the bots use)."""
    if action == "fold":
        return 0
    if action == "check":
        return v.my_bet
    if action == "call":
        return v.opp_bet
    if action == "bet":
        return min(r1(max(BB, 0.66 * v.pot)), v.stack)
    if v.street == "preflop" and v.my_bet == SB and v.opp_bet == BB:
        return min(2.5, v.my_bet + v.stack)
    return min(r1(v.opp_bet * 3), v.my_bet + v.stack)


def round2(x: float) -> float:
    return _math.floor(x * 100 + 0.5) / 100  # rounds halves up, as the JavaScript engine does


def ev_loss(ev_call, action: str):
    """Expected big blinds given up against the better of calling and folding. None when no bet is priced
    (a check, a bet, the first raise before the flop). A raise is graded as a call: fold equity is not modelled."""
    if ev_call is None:
        return None
    return round2(max(0, ev_call) - (0 if action == "fold" else ev_call))


def play_hand(hand_id: int, seed: int, choices: list | None = None, stack: float = STACK) -> dict:
    """Play one hand. With `choices` (the hero's actions so far, in order) the hero bot still works out the math at
    every hero decision, so the same seed deals the same hand, but the action taken is the hero's. When the choices
    run out the function returns dict(pending=True, view=...) with what the hero can see and no villain cards.
    `stack` is both stacks in big blinds."""
    live, n_hero = choices is not None, 0
    STACK = stack
    rng = random.Random(seed)
    deck = Deck(rng)
    hero_hole, vil_hole = deck.deal(2), deck.deal(2)
    runout = deck.deal(5)
    hero, villain = HeroBot(rng), VillainBot(rng)
    stacks = {"hero": STACK - SB, "villain": STACK - BB}
    pot_prev = 0.0  # chips from finished streets
    vrange = Range()
    events, decisions, truth = [], [], []
    board: list = []
    folded = None

    for street in STREETS:
        board = {"preflop": [], "flop": runout[:3], "turn": runout[:4], "river": runout}[street]
        truth.append(dict(street=street, board=list(board),
                          true_equity=exact_equity(hero_hole, vil_hole, board)))
        if street == "preflop":
            bets = {"hero": SB, "villain": BB}
            order = ["hero", "villain"]
            n_bets = 1
        else:
            bets = {"hero": 0.0, "villain": 0.0}
            order = ["villain", "hero"]
            n_bets = 0
        if min(stacks.values()) <= 0:
            continue  # someone is all-in: just run the board out

        acted: set = set()
        turn = 0
        while True:
            me = order[turn % 2]
            opp = order[(turn + 1) % 2]
            pot_now = pot_prev + bets["hero"] + bets["villain"]
            view = View(street, hero_hole if me == "hero" else vil_hole, list(board),
                        pot_now, bets[opp] - bets[me], bets[me], bets[opp], stacks[me],
                        n_bets < MAX_BETS_PER_STREET and stacks[opp] > 0,
                        Range(vrange.top_pct, vrange.needs_piece) if me == "hero" else None)
            bot = hero if me == "hero" else villain
            action, to, math = bot.decide(view)
            advice, mine = action, {}
            if me == "hero" and live:
                legal = legal_actions(view)
                if n_hero >= len(choices):
                    return dict(pending=True, id=hand_id, seed=seed, stack=STACK, hero=dict(hole=hero_hole),
                                board=list(board), events=events,
                                decisions=[{k: x for k, x in d.items() if k != "true_equity"} for d in decisions],
                                view=dict(street=street, pot=pot_now, to_call=view.to_call, stack=view.stack,
                                          options=[dict(action=a, to=size_for(a, view)) for a in legal]))
                action = choices[n_hero]
                n_hero += 1
                if action not in legal:
                    raise ValueError(f"{action} is not allowed here: {', '.join(legal)}")
                mine = dict(chosen=action, ev_loss=ev_loss(math.get("ev_call"), action))
                to = size_for(action, view)
            to = min(to, bets[me] + stacks[me]) if action not in ("fold",) else 0
            ev = dict(street=street, actor=me, action=action, to=to, pot_before=pot_now,
                      board=list(board))
            events.append(ev)
            if math is not None:
                math.update(event=len(events) - 1, street=street, board=list(board),
                            action=advice, amount=to,
                            true_equity=truth[-1]["true_equity"], **mine)
                decisions.append(math)

            if action == "fold":
                ev["pot_after"] = pot_now
                folded = me
                break
            put = to - bets[me]
            stacks[me] -= put
            bets[me] = to
            ev["pot_after"] = pot_prev + bets["hero"] + bets["villain"]
            if action in ("bet", "raise"):
                n_bets += 1
                acted = {me}
                if me == "villain":
                    if street == "preflop":
                        vrange.top_pct = 0.10
                    else:
                        vrange.needs_piece = True
            else:
                acted.add(me)
                if me == "villain" and action == "call":
                    if street == "preflop":
                        vrange.top_pct = 0.55
                    else:
                        vrange.needs_piece = True
                if len(acted) == 2 and bets["hero"] == bets["villain"]:
                    break
            turn += 1
        pot_prev += bets["hero"] + bets["villain"]
        if folded:
            break

    # settle
    hero_invested = STACK - stacks["hero"]
    if folded:
        winner = "villain" if folded == "hero" else "hero"
        showdown = False
    else:
        h, v = evaluate(hero_hole + runout), evaluate(vil_hole + runout)
        winner = "hero" if h > v else "villain" if v > h else "split"
        showdown = True
    if winner == "hero":
        hero_net = pot_prev - hero_invested
    elif winner == "split":
        hero_net = pot_prev / 2 - hero_invested
    else:
        hero_net = -hero_invested

    return dict(
        **(dict(live=True) if live else {}),
        id=hand_id, seed=seed, blinds=[SB, BB], stack=STACK,
        hero=dict(hole=hero_hole, position="BTN/SB"),
        villain=dict(hole=vil_hole, position="BB"),
        runout=runout, final_board=board, events=events, decisions=decisions,
        street_truth=truth,
        result=dict(winner=winner, showdown=showdown, folded=folded, pot=pot_prev,
                    hero_net=round(hero_net, 2),
                    hero_hand=describe(hero_hole + runout) if showdown else None,
                    villain_hand=describe(vil_hole + runout) if showdown else None),
    )
