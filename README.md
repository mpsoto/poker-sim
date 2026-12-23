# poker-sim

A heads-up no-limit hold'em trainer. You play each hand yourself against a rule-based opponent and see the
math behind every decision; it also picks the most instructive hands from a simulated session and replays them,
in the browser or as a 3Blue1Brown-style (Manim) animation. Play money only.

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

**1. The Streamlit app** (`app.py`): a landing page with the summary and the "start here" links, the table
(play, replay, lessons), and a session simulator whose most instructive hands load into the replayer.

```bash
pip install -r requirements.txt
streamlit run app.py
```

To deploy on [Streamlit Community Cloud](https://streamlit.io/cloud): sign in with GitHub, choose this repository,
branch `main`, main file `app.py`, Python 3.12. No keys, secrets or data files are needed.

Live app: _URL to be added_

**2. The phone app** (`web/`, `ios/`): the same table built to work offline, installable from Safari with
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

## Playing a hand

The table has three modes.

- **Play.** A fresh hand is dealt. You swap seats every hand: the button one hand, the big blind the next. At each decision you choose (fold, check, call, bet
  or raise, at the engine's fixed sizes) and then see the math for that spot: equity against his range, the price
  the pot offers, what the math would have done, and the expected value your choice gave up. After the hand the
  chart compares each estimate with what was true. A hand in progress survives a reload.
- **Replay.** Step through hands a bot played strictly by the math, answer each decision first if you like, and
  deal new ones. Hands you played are added to the list until the page is reloaded.
- **Lessons.** Two drills of ten spots. Pot odds: the equity is given exactly, call or fold. Preflop ranges: raise, call
  or fold a starting hand against three kinds of opponent, with a chart of all 169 hands after each answer. Preflop
  spots are scheduled by spaced repetition: a miss is back in the next set, and right answers return after 1, 3, 7, 16
  and 35 days. Near-ties are never asked.

The play-money bankroll (rules in `pokersim/bankroll.py`, the same in `web/engine.js`):

| Rule | Value |
|---|---|
| Starting bankroll | 400 chips |
| Table stack | up to 100 big blinds, never more than the bankroll covers |
| Too short to sit down | under 10 big blinds |
| Refill | 8 right out of 10 in a lesson set tops a short bankroll up to one table stack, at most 3 times a day |
| Next level | the last 100 decisions gave up 0.1 big blinds or less each on average, and a set of this level's lesson was passed (pot odds at level 1, preflop ranges from level 2) |
| Stakes by level | 2, 4, 10, 20, 50, 100 chips a big blind |

Every action is priced: folding, checking, calling, betting and raising each get an expected value against this
opponent (`pokersim/pricing.py`, the same in `web/engine.js`). The loss is the gap between your choice and the best one; a
gap within 2% of the pot counts as nothing. Every hand he could hold is weighted by how likely he was to act as he has with
it, and a bet or raise counts his chances of folding, calling and raising back. No chips are assumed to go in on later
streets. In the big blind you act first, so checking is priced by what he may do next and your best answer to it. When he
folds his button before you have a decision, you collect the blind and the next hand is dealt. The level rule was set by simulation so that never folding or betting, folding to every bet, always raising and
random play do not pass, while the best-priced play does. The bot in Replay follows a simpler rule, so its choices are
sometimes not the best-priced ones.

Three opponents (`pokersim/opponents.py`). The advice is tuned to the one you face, so it differs between them:

| Opponent | Seen at | On the button: raises / just calls / folds | Plays against a raise | Re-raises | Raises when you just call | Bluffs a street |
|---|---|---|---|---|---|---|
| A loose regular | level 1, and 3 up | 24% / 55% / 21% | 67% | 7% | never | 10% |
| A tight player | level 2, and 3 up | 25% / 24% / 50% | 41% | 4% | 18% | 3% |
| A fighter | level 3 up | 77% / 0% / 23% | 77% | 25% | 64% | 35% |

Chips are one currency that is never sold and never paid out. Progress is kept in the browser's storage on the
device; there are no accounts.

## Tests

```bash
python -m pytest -q tests         # engine, live play, bankroll, session, web builds, Streamlit smoke test
node --test web/engine.test.js    # JavaScript engine: the same checks for live play and the bankroll
```

## How it works

- `pokersim/cards.py`: deck, 7-card evaluator, Chen-formula preflop ranking
- `pokersim/equity.py`: exact equity vs a known hand, Monte Carlo equity vs a
  modelled range (`Range`: top-X% preflop, "connected to board" after aggression)
- `pokersim/engine.py`: hero vs villain, with the hero on the button or in the big blind (the bot sessions and
  Replay use the button). The hero bot plays strictly
  by pot odds and equity vs range and logs its math; the villain bot is a loose regular.
  Each street also records hero's *true* equity vs villain's real cards.
  With a list of the hero's choices, `play_hand` plays those instead of the bot's, pauses when they run out, and
  prices each choice.
- `pokersim/opponents.py`: the three opponents and how each decides
- `pokersim/pricing.py`: the expected value of every legal action, which grades live play
- `pokersim/preflop.py`: the preflop charts (`python -m pokersim.preflop` rebuilds `web/preflop.json`) and the review
  schedule
- `pokersim/bankroll.py`: the play-money bankroll, levels, and the pot-odds drill
- `pokersim/session.py`: a session summarised for display, and each hand in the form the web replayer reads
- `pokersim/lessons.py`: scores hands for close calls (equity near the pot-odds
  threshold) and range-vs-reality gaps, and picks the one to replay
- `replay/scene.py`: table replay; at each decision it shows an equity bar, the
  pot-odds marker, needed = c/(P+c), EV(call) = e(P+c) − c, and the decision; it ends
  with a chart of estimated vs true equity by street

## Known simplifications

Heads-up only, fixed bet sizes (2/3 pot, 3x raises), a crude range model, and a
rule-based advisor and opponent rather than a solver. The opponents' numbers are made
up, not fitted to real hands, and levels 3 to 6 have no lesson of their own yet. The preflop charts assume no more chips go in later in the
hand, which flatters weak hands a little. These are the next things to improve.
