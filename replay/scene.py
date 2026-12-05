"""3Blue1Brown-style replay of one simulated hand.

Render:  manim -qm replay/scene.py HandReplay
Input:   runs/lesson.json (override with LESSON_JSON=path)

The replay walks the hand action by action. At each of hero's decisions it builds
the math on screen: equity against villain's modelled range as a bar, the pot-odds
threshold as a marker on that bar, the pot-odds and EV formulas, then the decision.
At the end it flips villain's cards and plots what the math estimated against what
hero's true equity was on each street.
"""
from __future__ import annotations

import json
import os
import textwrap
from pathlib import Path

from manim import (DOWN, LEFT, RIGHT, UL, UP, BLUE, BLUE_E, GREY_B, GREY_D, GREEN, RED,
                   TEAL, WHITE, YELLOW, Axes, Create, Dot, Ellipse, FadeIn, FadeOut,
                   Line, MathTex, Rectangle, RoundedRectangle, Scene, Text, Transform,
                   ValueTracker, VGroup, Write, always_redraw, DashedLine, LaggedStart,
                   GrowFromCenter, Indicate, ReplacementTransform)

SUIT = {"s": "♠", "h": "♥", "d": "♦", "c": "♣"}
SUIT_COLOR = {"s": "#222222", "c": "#222222", "h": "#D0312D", "d": "#D0312D"}
STREET_X = {"preflop": 0, "flop": 1, "turn": 2, "river": 3}
ACTOR = {"hero": "You", "villain": "Villain"}

TABLE_X = -3.6
PANEL_X = 3.55


def card(c: str, face_up: bool = True) -> VGroup:
    body = RoundedRectangle(corner_radius=0.08, width=0.62, height=0.88,
                            fill_color=WHITE if face_up else BLUE_E, fill_opacity=1,
                            stroke_color=GREY_B, stroke_width=1.5)
    if not face_up:
        inner = RoundedRectangle(corner_radius=0.05, width=0.48, height=0.74,
                                 stroke_color=BLUE, stroke_width=1.5).move_to(body)
        return VGroup(body, inner)
    rank = "10" if c[0] == "T" else c[0]
    label = VGroup(Text(rank, font_size=26, color=SUIT_COLOR[c[1]], weight="BOLD"),
                   Text(SUIT[c[1]], font_size=26, color=SUIT_COLOR[c[1]])
                   ).arrange(DOWN, buff=0.04).move_to(body)
    return VGroup(body, label)


def wrap(s: str, width: int = 34, **kw) -> VGroup:
    lines = [Text(l, **kw) for l in textwrap.wrap(s, width)]
    return VGroup(*lines).arrange(DOWN, aligned_edge=LEFT, buff=0.1)


def pct(x: float) -> str:
    return f"{x * 100:.0f}\\%"


class HandReplay(Scene):
    def construct(self):
        path = Path(os.environ.get("LESSON_JSON", "runs/lesson.json"))
        h = json.loads(path.read_text())
        self.h = h
        decisions = {d["event"]: d for d in h["decisions"]}

        # ---------- title ----------
        title = Text(f"Hand #{h['id']}", font_size=34).to_corner(UL, buff=0.35)
        lesson = Text(h.get("lesson", ""), font_size=20, color=YELLOW)
        lesson.next_to(title, RIGHT, buff=0.4).align_to(title, DOWN)
        self.play(Write(title), FadeIn(lesson, shift=RIGHT * 0.2))

        # ---------- table ----------
        felt = Ellipse(width=6.4, height=5.0, stroke_color=TEAL, stroke_width=3,
                       fill_color="#0f2a2a", fill_opacity=1).move_to([TABLE_X, -0.45, 0])
        divider = Line([0.05, 3.0, 0], [0.05, -3.7, 0], stroke_color=GREY_D, stroke_width=1)
        self.hero_cards = VGroup(*[card(c) for c in h["hero"]["hole"]]).arrange(RIGHT, buff=0.1)
        self.hero_cards.move_to([TABLE_X, -2.35, 0])
        self.vil_cards = VGroup(*[card(c, False) for c in h["villain"]["hole"]]).arrange(RIGHT, buff=0.1)
        self.vil_cards.move_to([TABLE_X, 1.45, 0])
        hero_lbl = Text("You (button)", font_size=20, color=BLUE).next_to(self.hero_cards, DOWN, buff=0.12)
        vil_lbl = Text("Villain (big blind)", font_size=20, color=RED).next_to(self.vil_cards, UP, buff=0.12)

        self.pot_val = 1.5
        self.pot_text = Text("Pot 1.5 bb", font_size=24).move_to([TABLE_X, -0.98, 0])
        self.board = VGroup()
        self.self_action = {"hero": Text("", font_size=1), "villain": Text("", font_size=1)}

        self.play(FadeIn(felt), Create(divider))
        self.play(LaggedStart(*[FadeIn(c, shift=UP * 0.3) for c in self.hero_cards],
                              *[FadeIn(c, shift=DOWN * 0.3) for c in self.vil_cards], lag_ratio=0.15),
                  FadeIn(hero_lbl), FadeIn(vil_lbl), FadeIn(self.pot_text))
        self.hero_lbl, self.vil_lbl = hero_lbl, vil_lbl

        # ---------- replay ----------
        street = "preflop"
        for i, ev in enumerate(h["events"]):
            if ev["street"] != street:
                street = ev["street"]
                self.deal(street)
            if i in decisions:
                self.decision(decisions[i])
            self.show_action(ev)

        self.showdown()
        self.hindsight()

    # ---------- pieces ----------
    def deal(self, street: str):
        runout = self.h["runout"]
        new = {"flop": runout[:3], "turn": runout[3:4], "river": runout[4:5]}[street]
        tag = Text(street.capitalize(), font_size=22, color=YELLOW).move_to([TABLE_X - 2.35, -0.2, 0])
        cards = []
        for c in new:
            m = card(c).move_to([TABLE_X + (len(self.board) - 2) * 0.72, -0.2, 0])
            self.board.add(m)
            cards.append(m)
        self.play(FadeIn(tag), LaggedStart(*[FadeIn(c, shift=DOWN * 0.25) for c in cards],
                                           lag_ratio=0.2), run_time=0.9)
        self.play(FadeOut(tag), run_time=0.3)

    def show_action(self, ev: dict):
        who = ev["actor"]
        verbs = {"raise": "raises to", "bet": "bets", "call": "calls", "check": "checks",
                 "fold": "folds"}
        verb = verbs[ev["action"]]
        if who == "hero":
            verb = {"raises to": "raise to", "bets": "bet", "calls": "call", "checks": "check",
                    "folds": "fold"}[verb]
        amt = f" {ev['to']:g}" if ev["action"] in ("raise", "bet") else ""
        if ev["action"] == "call":
            amt = f" {ev['to']:g}"
        color = BLUE if who == "hero" else RED
        txt = Text(f"{ACTOR[who]} {verb}{amt}", font_size=22, color=color)
        txt.move_to([TABLE_X, -1.45 if who == "hero" else 0.72, 0])
        old = self.self_action[who]
        anims = [FadeOut(old), FadeIn(txt, shift=UP * 0.1)]
        # pot: everything in the middle after this action
        self.pot_val = ev["pot_after"]
        new_pot = Text(f"Pot {self.pot_val:g} bb", font_size=24).move_to(self.pot_text)
        anims.append(Transform(self.pot_text, new_pot))
        self.play(*anims, run_time=0.6)
        self.self_action[who] = txt
        self.wait(0.25)

    def decision(self, d: dict):
        header = Text(f"Your decision  ·  {d['street'].capitalize()}", font_size=28, color=BLUE)
        header.move_to([PANEL_X, 2.55, 0])
        rng = wrap(f"Villain's range: {d['range_label']}", 46, font_size=18, color=GREY_B)
        rng.next_to(header, DOWN, buff=0.18)

        # equity bar
        W = 5.6
        left = PANEL_X - W / 2
        frame = Rectangle(width=W, height=0.42, stroke_color=GREY_B, stroke_width=2)
        bar_y = min(1.15, rng.get_bottom()[1] - 0.72)
        frame.move_to([PANEL_X, bar_y, 0])
        tracker = ValueTracker(0.0)
        fill = always_redraw(lambda: Rectangle(
            width=max(1e-3, W * tracker.get_value()), height=0.42, stroke_width=0,
            fill_color=BLUE, fill_opacity=0.85).move_to(frame.get_left(), aligned_edge=LEFT))
        eq_lbl = always_redraw(lambda: Text(
            f"Equity vs range  {tracker.get_value() * 100:.0f}%", font_size=20
        ).next_to(frame, UP, buff=0.12).align_to(frame, LEFT))
        ticks = VGroup()

        self.play(FadeIn(header, shift=DOWN * 0.15), FadeIn(rng))
        self.add(fill)
        self.play(Create(frame), FadeIn(ticks), FadeIn(eq_lbl, run_time=0.3))
        self.play(tracker.animate.set_value(d["equity"]), run_time=1.3)

        group = VGroup(header, rng, frame, ticks)
        extra = []
        y = bar_y - 1.0
        if d.get("required") is not None:
            req = d["required"]
            x = left + W * req
            marker = DashedLine([x, bar_y + 0.27, 0], [x, bar_y - 0.37, 0], color=YELLOW, stroke_width=4)
            need_lbl = Text(f"needed {req * 100:.0f}%", font_size=17, color=YELLOW).next_to(marker, DOWN, buff=0.06)
            P, c = d["pot"], d["to_call"]
            f1 = MathTex(r"\text{needed} = \frac{c}{P + c} = \frac{" + f"{c:g}" + "}{" + f"{P:g} + {c:g}" +
                         "} = " + pct(req), font_size=32).move_to([PANEL_X, y - 0.25, 0])
            if f1.width > 6.2:
                f1.scale_to_fit_width(6.2)
            self.play(Create(marker), FadeIn(need_lbl))
            self.play(Write(f1))
            extra += [marker, need_lbl, f1]
            if "ev_call" in d:
                ev = d["ev_call"]
                sign = "+" if ev >= 0 else "-"
                f2 = MathTex(r"EV(\text{call}) = e\,(P+c) - c = " + f"{d['equity']:.2f}" + r"\cdot" +
                             f"{P + c:g} - {c:g} = {sign}{abs(ev):.1f}",
                             font_size=32, color=GREEN if ev >= 0 else RED)
                if f2.width > 6.2:
                    f2.scale_to_fit_width(6.2)
                f2.next_to(f1, DOWN, buff=0.3).set_x(PANEL_X)
                self.play(Write(f2))
                extra.append(f2)
            verdict_color = GREEN if d["equity"] >= req else RED
            self.play(Indicate(marker, color=verdict_color))
        else:
            note = wrap("No bet to face: compare equity with ~50%, the point where betting "
                        "starts to make money against his calling range.", 40, font_size=18,
                        color=GREY_B).move_to([PANEL_X, y, 0])
            half = DashedLine([left + W / 2, bar_y + 0.27, 0], [left + W / 2, bar_y - 0.37, 0], color=GREY_B)
            self.play(FadeIn(note), Create(half))
            extra += [note, half]

        action_word = {"raise": "Raise", "bet": "Bet", "call": "Call", "check": "Check",
                       "fold": "Fold"}[d["action"]]
        verdict = Text(action_word.upper(), font_size=34, color=YELLOW, weight="BOLD")
        verdict.move_to([PANEL_X, -2.15, 0])
        reason = wrap(d["reason"], 44, font_size=18).next_to(verdict, DOWN, buff=0.2)
        self.play(GrowFromCenter(verdict), FadeIn(reason, shift=UP * 0.1))
        self.wait(1.6)
        self.play(*[FadeOut(m) for m in [*group, *extra, verdict, reason, eq_lbl]], FadeOut(fill),
                  run_time=0.5)
        self.remove(fill, eq_lbl)

    def showdown(self):
        r = self.h["result"]
        if r["showdown"]:
            faces = VGroup(*[card(c) for c in self.h["villain"]["hole"]]).arrange(RIGHT, buff=0.1)
            faces.move_to(self.vil_cards)
            self.play(ReplacementTransform(self.vil_cards, faces), run_time=0.8)
            self.vil_cards = faces
            line = f"You: {r['hero_hand']}   ·   Villain: {r['villain_hand']}"
        else:
            line = f"{ACTOR[r['folded']]} folded"
        who = {"hero": "You win", "villain": "Villain wins", "split": "Split pot"}[r["winner"]]
        res = VGroup(Text(line, font_size=22),
                     Text(f"{who}  ·  net {r['hero_net']:+g} bb", font_size=26,
                          color=GREEN if r["hero_net"] > 0 else RED if r["hero_net"] < 0 else WHITE)
                     ).arrange(DOWN, buff=0.15).move_to([PANEL_X, 0.3, 0])
        self.play(FadeIn(res, shift=UP * 0.2))
        self.wait(2)
        self.result_group = res

    def hindsight(self):
        h = self.h
        self.play(*[FadeOut(m) for m in self.mobjects])
        streets = [t["street"] for t in h["street_truth"]]
        ax = Axes(x_range=[0, 3, 1], y_range=[0, 1, 0.25], x_length=8.5, y_length=3.7,
                  axis_config={"color": GREY_B, "include_ticks": True},
                  y_axis_config={"numbers_to_include": []}).shift(UP * 0.05 + LEFT * 0.6)
        xl = VGroup(*[Text(s.capitalize(), font_size=20, color=GREY_B).next_to(ax.c2p(i, 0), DOWN, buff=0.2)
                      for i, s in enumerate(["preflop", "flop", "turn", "river"])])
        yl = VGroup(*[Text(f"{int(v * 100)}%", font_size=18, color=GREY_B).next_to(ax.c2p(0, v), LEFT, buff=0.15)
                      for v in (0, 0.5, 1)])
        head = Text("What the math estimated vs what was true", font_size=30).to_edge(UP, buff=0.4)
        self.play(Write(head), Create(ax), FadeIn(xl), FadeIn(yl))

        pts = [ax.c2p(STREET_X[t["street"]], t["true_equity"]) for t in h["street_truth"]]
        true_line = VGroup(*[Line(a, b, color=BLUE, stroke_width=5) for a, b in zip(pts, pts[1:])])
        true_dots = VGroup(*[Dot(p, color=BLUE) for p in pts])
        est = {}
        for d in h["decisions"]:
            est.setdefault(d["street"], d["equity"])
        est_dots = VGroup(*[Dot(ax.c2p(STREET_X[s], e), color=YELLOW, radius=0.11) for s, e in est.items()])
        gaps = VGroup(*[DashedLine(ax.c2p(STREET_X[s], e),
                                   ax.c2p(STREET_X[s], next(t["true_equity"] for t in h["street_truth"]
                                                            if t["street"] == s)),
                                   color=GREY_B, stroke_width=2) for s, e in est.items()])
        legend = VGroup(
            VGroup(Dot(color=BLUE), Text("true equity vs his actual cards", font_size=18)).arrange(RIGHT),
            VGroup(Dot(color=YELLOW), Text("your estimate vs his range", font_size=18)).arrange(RIGHT),
        ).arrange(DOWN, aligned_edge=LEFT).to_corner(RIGHT + UP, buff=0.4).shift(DOWN * 0.7)

        self.play(FadeIn(legend))
        self.play(LaggedStart(*[Create(l) for l in true_line], lag_ratio=0.5), FadeIn(true_dots), run_time=1.6)
        self.play(LaggedStart(*[GrowFromCenter(d) for d in est_dots], lag_ratio=0.3))
        self.play(LaggedStart(*[Create(g) for g in gaps], lag_ratio=0.3))

        biggest = max(est, key=lambda s: abs(est[s] - next(t["true_equity"] for t in h["street_truth"]
                                                            if t["street"] == s)))
        tv = next(t["true_equity"] for t in h["street_truth"] if t["street"] == biggest)
        takeaway = wrap(
            f"Biggest gap on the {biggest}: the range said {est[biggest]:.0%}, his actual hand "
            f"left you with {tv:.0%}. Judge the decision by the range; the cards only decide "
            f"this one result.", 70, font_size=20, color=YELLOW).to_edge(DOWN, buff=0.3)
        self.play(FadeIn(takeaway, shift=UP * 0.15))
        self.wait(3)
