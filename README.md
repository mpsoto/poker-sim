# poker-sim

A heads-up no-limit hold'em simulator that picks the most instructive hand from a
session and replays it as a 3Blue1Brown-style (Manim) animation of the math.

## Run

```bash
pip install manim pytest          # needs ffmpeg, LaTeX + dvisvgm, pango/cairo
python run.py --hands 200 --seed 1
manim -qm replay/scene.py HandReplay   # renders runs/lesson.json
python -m pytest -q tests
```

## How it works

- `pokersim/cards.py`: deck, 7-card evaluator, Chen-formula preflop ranking
- `pokersim/equity.py`: exact equity vs a known hand, Monte Carlo equity vs a
  modelled range (`Range`: top-X% preflop, "connected to board" after aggression)
- `pokersim/engine.py`: hero (button) vs villain (big blind). The hero bot plays strictly
  by pot odds and equity vs range and logs its math; the villain bot is a loose regular.
  Each street also records hero's *true* equity vs villain's real cards.
- `pokersim/lessons.py`: scores hands for close calls (equity near the pot-odds
  threshold) and range-vs-reality gaps, and picks the one to replay
- `replay/scene.py`: table replay; at each decision it shows an equity bar, the
  pot-odds marker, needed = c/(P+c), EV(call) = e(P+c) − c, and the decision; it ends
  with a chart of estimated vs true equity by street

## Known simplifications

Heads-up only, fixed bet sizes (2/3 pot, 3x raises), a crude range model, and a
rule-based hero rather than a solver. These are the next things to improve.
