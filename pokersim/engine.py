"""Heads-up no-limit hold'em simulator that writes a teaching-oriented hand history.

Hero is on the button (small blind) unless seated in the big blind. Every hero decision
records the math behind it (equity vs a modelled range, pot odds, EV of calling),
and every street records hero's *true* equity against villain's actual cards, so a
replay can compare "what the math said" with "what was really going on".
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from .cards import Deck, describe, evaluate, preflop_percentile
from .equity import Range, equity_vs_range, exact_equity
from .opponents import BY_ID
from .pricing import ev_loss, price_actions, range_text, reason, round2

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
    n_bets: int = 1     # bets this street so far (the big blind counts as one)
    first: bool = False  # villain acts after me on this street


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
        pre = v.street == "preflop"  # in the big blind after he just called
        bet = size_for("raise", v) if pre else min(r1(max(BB, 0.66 * v.pot)), v.stack)
        if pre and eq > 0.60:
            math["reason"] = f"Ahead of most of his range ({eq:.0%}): raise for value."
            return ("raise", bet, math)
        if eq > 0.60:
            math["reason"] = f"Ahead of most of his range ({eq:.0%}): bet ~2/3 pot for value."
            return ("bet", bet, math)
        if not pre and eq < 0.30 and self.rng.random() < 0.15:
            math["reason"] = f"Only {eq:.0%} at showdown, so a small share of bluffs: bet."
            return ("bet", bet, math)
        math["reason"] = f"{eq:.0%} is a medium hand: check and keep the pot small."
        return ("check", v.my_bet, math)


class VillainBot:
    """Plays by rough equity vs a random hand, with one opponent's numbers (opponents.py)."""

    def __init__(self, rng: random.Random, opp: str = "table"):
        self.rng, self.o = rng, BY_ID[opp]

    def decide(self, v: View):
        o = self.o
        if v.street == "preflop":
            pct = preflop_percentile(v.hole)
            if v.my_bet == SB and v.opp_bet == BB:
                if pct <= o["open"]:
                    return ("raise", min(2.5, v.my_bet + v.stack), None)
                return ("call", BB, None) if pct <= o["enter"] else ("fold", 0, None)
            if v.to_call == 0:
                if v.can_raise and pct <= o["attack"]:
                    return ("raise", min(r1(v.opp_bet * 3), v.my_bet + v.stack), None)
                return ("check", v.my_bet, None)
            if v.can_raise and pct <= o["reraise"]:
                return ("raise", min(r1(v.opp_bet * 3), v.my_bet + v.stack), None)
            if pct <= o["plays_big"] or (v.to_call <= 1.5 and pct <= o["plays"]):
                return ("call", v.opp_bet, None)
            return ("fold", 0, None)

        eq = mc_vs_hand_random(v.hole, self.rng, v.board, n=250) + self.rng.uniform(-0.06, 0.06)
        if v.to_call > 0:
            req = v.to_call / (v.pot + v.to_call)
            if v.can_raise and eq > o["raise"] and v.stack > v.to_call:
                return ("raise", min(r1(v.opp_bet * 3), v.my_bet + v.stack), None)
            return ("call", v.opp_bet, None) if eq + o["lay"] >= req else ("fold", 0, None)
        bet = min(r1(max(BB, 0.66 * v.pot)), v.stack)
        if eq > o["bet"] or self.rng.random() < o["bluff"]:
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
    return ["check", "raise" if v.street == "preflop" else "bet"] if v.stack > 0 else ["check"]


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


def play_hand(hand_id: int, seed: int, choices: list | None = None, stack: float = STACK,
              opp: str = "table", seat: str = "button") -> dict:
    """Play one hand. With `choices` (the hero's actions so far, in order) the hero bot still works out the math at
    every hero decision, so the same seed deals the same hand, but the action taken is the hero's, priced
    by `pricing.price_actions`. When the choices run out the function returns dict(pending=True, view=...) with what
    the hero can see and no villain cards.
    `stack` is both stacks in big blinds; `opp` is the opponent's id; `seat` is "button" (small blind, first to
    act preflop and last after) or "big" (big blind, the other way round)."""
    big = seat == "big"
    live, n_hero = choices is not None, 0
    STACK = stack
    rng = random.Random(seed)
    deck = Deck(rng)
    hero_hole, vil_hole = deck.deal(2), deck.deal(2)
    runout = deck.deal(5)
    hero, villain = HeroBot(rng), VillainBot(rng, opp)
    hist: list = []  # villain's actions, for pricing
    stacks = {"hero": STACK - (BB if big else SB), "villain": STACK - (SB if big else BB)}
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
            bets = {"hero": BB if big else SB, "villain": SB if big else BB}
            order = ["villain", "hero"] if big else ["hero", "villain"]
            n_bets = 1
        else:
            bets = {"hero": 0.0, "villain": 0.0}
            order = ["hero", "villain"] if big else ["villain", "hero"]
            n_bets = 0
        if min(stacks.values()) <= 0:
            continue  # someone is all-in: just run the board out

        acted: set = set()
        turn = 0
        while True:
            me = order[turn % 2]
            other = order[(turn + 1) % 2]
            pot_now = pot_prev + bets["hero"] + bets["villain"]
            view = View(street, hero_hole if me == "hero" else vil_hole, list(board),
                        pot_now, bets[other] - bets[me], bets[me], bets[other], stacks[me],
                        n_bets < MAX_BETS_PER_STREET and stacks[other] > 0,
                        Range(vrange.top_pct, vrange.needs_piece) if me == "hero" else None, n_bets,
                        big and me == "hero" and street != "preflop")
            bot = hero if me == "hero" else villain
            action, to, math = bot.decide(view)
            advice, mine = action, {}
            if me == "hero" and live:
                legal = legal_actions(view)
                if n_hero >= len(choices):
                    return dict(pending=True, id=hand_id, seed=seed, stack=STACK, opp=opp, seat=seat, hero=dict(hole=hero_hole),
                                board=list(board), events=events,
                                decisions=[{k: x for k, x in d.items() if k != "true_equity"} for d in decisions],
                                view=dict(street=street, pot=pot_now, to_call=view.to_call, stack=view.stack,
                                          options=[dict(action=a, to=size_for(a, view)) for a in legal]))
                action = choices[n_hero]
                n_hero += 1
                if action not in legal:
                    raise ValueError(f"{action} is not allowed here: {', '.join(legal)}")
                p = price_actions(view, [(a, size_for(a, view)) for a in legal], opp, hist)
                evs, advice = p["evs"], p["best"]  # the graded numbers replace the bot's quick estimate
                math.update(equity=p["equity"], ev_call=None if street == "preflop" and view.opp_bet == BB and BY_ID[opp]["attack"]
                            else evs.get("call"),  # no simple formula if he can raise after a call
                            reason=reason(p),
                            range_label=range_text(opp, hist))
                mine = dict(chosen=action, ev_loss=ev_loss(evs, action, pot_now + view.to_call),
                            evs={a: round2(x) for a, x in evs.items()})
                to = size_for(action, view)
            if me == "villain":
                hist.append((len(board), view.to_call, view.pot, view.can_raise and view.stack > view.to_call, action))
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
                        vrange.top_pct = BY_ID[opp]["open"] if view.to_call == SB else 0.067
                    else:
                        vrange.needs_piece = True
            else:
                acted.add(me)
                if me == "villain" and action == "call":
                    if street == "preflop":
                        vrange.top_pct = BY_ID[opp]["enter"] if view.to_call == SB else 0.55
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
        **(dict(live=True, opp=opp) if live else {}), **(dict(seat=seat) if big else {}),
        id=hand_id, seed=seed, blinds=[SB, BB], stack=STACK,
        hero=dict(hole=hero_hole, position="BB" if big else "BTN/SB"),
        villain=dict(hole=vil_hole, position="BTN/SB" if big else "BB"),
        runout=runout, final_board=board, events=events, decisions=decisions,
        street_truth=truth,
        result=dict(winner=winner, showdown=showdown, folded=folded, pot=pot_prev,
                    hero_net=round(hero_net, 2),
                    hero_hand=describe(hero_hole + runout) if showdown else None,
                    villain_hand=describe(vil_hole + runout) if showdown else None),
    )
