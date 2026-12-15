# poker-sim

A heads-up no-limit hold'em simulator that picks the most instructive hand from a
session and replays it as a 3Blue1Brown-style (Manim) animation of the math.

## New to poker? Start here

Two free MIT OpenCourseWare courses, both with full video lectures. Watch them in this order.

1. **[How to Win at Texas Hold'em Poker](https://ocw.mit.edu/courses/15-s50-how-to-win-at-texas-holdem-poker-january-iap-2016/)**
   (MIT 15.S50, January 2016, Will Ma). The poker and maths concepts needed to play hold'em well. Begin with
   [Lecture 1: Overview and Introduction](https://ocw.mit.edu/courses/15-s50-how-to-win-at-texas-holdem-poker-january-iap-2016/resources/lecture-1-overview-and-introduction/);
   its [study materials](https://ocw.mit.edu/courses/15-s50-how-to-win-at-texas-holdem-poker-january-iap-2016/pages/study-materials/)
   page lists books to read alongside.
2. **[Poker Theory and Analytics](https://ocw.mit.edu/courses/15-s50-poker-theory-and-analytics-january-iap-2015/)**
   (MIT 15.S50, January 2015, Kevin Desmond and guests). Poker theory and its use in investment management and trading.
   Begin with [Introduction to Poker Theory](https://ocw.mit.edu/courses/15-s50-poker-theory-and-analytics-january-iap-2015/resources/introduction-to-poker-theory),
   then Basic Strategy (position, pot odds, semi-bluffing). [Lecture notes](https://ocw.mit.edu/courses/15-s50-poker-theory-and-analytics-january-iap-2015/pages/lecture-notes)
   are posted with the videos.

This simulator replays the idea both courses build on: call when your equity is above the pot odds, `c / (P + c)`.

## Three ways to use it

**1. The Streamlit app** (`app.py`): a landing page with the summary and the "start here" links, the hand replayer,
and a session simulator whose most instructive hands load into the replayer.

```bash
pip install -r requirements.txt
streamlit run app.py
```

To deploy on [Streamlit Community Cloud](https://streamlit.io/cloud): sign in with GitHub, choose this repository,
branch `main`, main file `app.py`, Python 3.12. No keys, secrets or data files are needed.

Live app: _URL to be added_

**2. The phone app** (`web/`, `ios/`): the same replayer built to work offline, installable from Safari with
"Add to Home Screen", and wrapped with Capacitor for the App Store. See [docs/IOS.md](docs/IOS.md): the build,
signing and submission need a Mac and have not been done.

```bash
python3 web/build.py --dist     # dist/: offline, installable
python3 web/build.py            # web/index.html: one file, loads its math library from a CDN
```

**3. The Manim video** (`replay/scene.py`): a rendered replay of the lesson hand.

```bash
pip install manim                 # needs ffmpeg, LaTeX + dvisvgm, pango/cairo
python run.py --hands 200 --seed 1
manim -qm replay/scene.py HandReplay   # renders runs/lesson.json
```

## Tests

```bash
python -m pytest -q tests         # engine, session, web builds, Streamlit smoke test
node --test web/engine.test.js    # JavaScript engine
```

## How it works

- `pokersim/cards.py`: deck, 7-card evaluator, Chen-formula preflop ranking
- `pokersim/equity.py`: exact equity vs a known hand, Monte Carlo equity vs a
  modelled range (`Range`: top-X% preflop, "connected to board" after aggression)
- `pokersim/engine.py`: hero (button) vs villain (big blind). The hero bot plays strictly
  by pot odds and equity vs range and logs its math; the villain bot is a loose regular.
  Each street also records hero's *true* equity vs villain's real cards.
- `pokersim/session.py`: a session summarised for display, and each hand in the form the web replayer reads
- `pokersim/lessons.py`: scores hands for close calls (equity near the pot-odds
  threshold) and range-vs-reality gaps, and picks the one to replay
- `replay/scene.py`: table replay; at each decision it shows an equity bar, the
  pot-odds marker, needed = c/(P+c), EV(call) = e(P+c) − c, and the decision; it ends
  with a chart of estimated vs true equity by street

## Known simplifications

Heads-up only, fixed bet sizes (2/3 pot, 3x raises), a crude range model, and a
rule-based hero rather than a solver. These are the next things to improve.
