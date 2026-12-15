# Working in this repository

Claude Code loads this file at the start of every session.

## Commands

```
pip install manim pytest               # the Manim replay also needs ffmpeg, LaTeX with dvisvgm, pango and cairo
python -m pytest -q tests              # Python engine, cards and equity
node --test web/engine.test.js         # JavaScript engine used by the web replayer
python run.py --hands 200 --seed 1     # simulate a session and pick the lesson hand
```

`README.md` says what the project is; `ROADMAP.md` says what comes next.

## Commits

Commit as `Miguel Soto <99239279+mpsoto@users.noreply.github.com>` for both author and committer. This is the
owner's GitHub no-reply address; his own email is blocked by GitHub's privacy setting. It is the same identity the
`mpsoto/portfolio-simulation` repository uses. Do not commit as `claude <noreply@anthropic.com>`.

This project was moved here from the `poker-sim` folder of `mpsoto/portfolio-simulation` on 15 Dec 2026, with its
two commits kept.
