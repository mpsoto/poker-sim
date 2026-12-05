"""Simulate a session, report results, and pick the hand to replay.

    python run.py --hands 200 --seed 1
    manim -qm replay/scene.py HandReplay      # renders runs/lesson.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from pokersim.engine import play_hand
from pokersim.lessons import rank_lessons, score_hand


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hands", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="runs")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(exist_ok=True)
    hands = [play_hand(i + 1, args.seed * 100_000 + i) for i in range(args.hands)]
    net = sum(h["result"]["hero_net"] for h in hands)
    (out / "run.json").write_text(json.dumps(hands, indent=1))

    lessons = rank_lessons(hands)
    best = next(h for h in hands if h["id"] == lessons[0]["id"])
    best["lesson"] = score_hand(best)[1]
    (out / "lesson.json").write_text(json.dumps(best, indent=1))

    print(f"{args.hands} hands, hero net {net:+.1f} bb ({net / args.hands * 100:+.1f} bb/100)")
    print("Top lessons:")
    for l in lessons:
        print(f"  hand {l['id']:>4}  score {l['score']:<5} {l['why']}")
    print(f"Wrote {out/'run.json'} and {out/'lesson.json'} (hand {best['id']})")


if __name__ == "__main__":
    main()
