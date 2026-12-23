# poker-sim roadmap

Its own repository since 15 Dec 2026 (it began as a folder on a branch of `mpsoto/portfolio-simulation`).

## Done
- Python engine, lesson picker, Manim video replay (`run.py`, `replay/scene.py`)
- Web replayer (`web/`): JS engine port (`engine.js`, `node --test web/engine.test.js`), quiz-first decisions,
  KaTeX math, floating equity / pot-odds badges and chip deltas on the table, hindsight chart, "Deal a new hand",
  opening quote screen. Build with `python3 web/build.py`.

- Streamlit app (`app.py`): landing page with the summary and the MIT "start here" links, the replayer embedded,
  a session simulator (`pokersim/session.py`) whose top lessons load into the replayer.
- Offline, installable web build (`python3 web/build.py --dist`): vendored KaTeX, manifest, service worker, icons,
  safe-area layout. Capacitor config and a generated `ios/` Xcode project. Not built or run on iOS: `docs/IOS.md`.

- Hero plays live (`web/template.html`, `playHand(id, seed, {choices, stack})` in `web/engine.js`, mirrored by
  `play_hand(..., choices, stack)` in `pokersim/engine.py`): Play, Replay and Lessons modes on the one screen;
  each choice graded by expected value given up; a play-money bankroll with six stake levels, a pot-odds drill
  that refills it (capped per day), and level-up on a rolling window of graded decisions
  (`pokersim/bankroll.py`). State is in localStorage on the device.

## 1. Numbers floating on the card interface
Goal: the math lives on the table, not in a side panel, so the phone layout is one screen.
- Badges anchored to objects: equity next to hero cards, "needed %" next to the pot, bet size on the chips
  pushed in, villain range width as a shaded arc behind his cards. (First version shipped.)
- Each number animates from the object it describes (pot odds grows out of the bet, equity bar fills from hero cards),
  then collapses into a small chip that stays visible for the street.
- Tap a badge to expand the formula in a bottom sheet (KaTeX), instead of a permanent panel.
- Move rendering from SVG strings to a scene graph (PixiJS or a small canvas layer) once animations stack up.

## 2. Making the villain realistic: where the data comes from
- Public hand histories, checking each licence first: the IRC Poker Database (University of Alberta),
  the Pluribus hands released with Brown and Sandholm's 2019 Science paper, and the PHH dataset project.
- Fit player archetypes from those hands: VPIP, PFR, 3-bet %, c-bet %, fold to c-bet, aggression factor, by position
  and stack depth. Each villain profile is a vector of those stats; the bot samples actions to match them.
- Stronger baseline: a solver-approximated villain (CFR on abstracted games via OpenSpiel) to play "GTO-ish",
  then deviate toward an archetype's leaks.
- Our own data: log every user decision (anonymous, on device by default) so lessons target the user's leaks.
- Validate: a villain is "realistic" when its stats over 10k simulated hands match the archetype within tolerance.

## 3. Beginner to expert
Levels gate both content and opponents:
1. Hand rankings and pot odds (equity given exactly, choose call/fold)
2. Preflop ranges by position (Anki-style spaced repetition of chart spots)
3. Equity vs ranges, outs and the rule of 2 and 4
4. Bet sizing and board texture
5. Range construction, balance, bluff frequencies (vs solver-ish villain)
6. Exploitation: identify the archetype from stats, adjust
- Each level: short lesson, 20-50 drill spots scored by EV loss, then a mini session vs a matching villain.
- Advance when EV loss per decision is under a threshold over a rolling window; spaced repetition brings back
  missed spots. The hindsight chart becomes the review screen after each session.
- Shipped: the six levels with stakes, the rolling-window rule (100 decisions, 0.1 bb, plus a passed lesson
  set), every action priced, the level 1 drill (equity given exactly, call or fold), and the level 2 preflop range drill
  with charts, three opponent types and spaced repetition. The same three
  opponents sit at the table (one at level 1, one at level 2, any of them from level 3) and grading follows the one you
  face. Not yet: lessons for levels 3 to 6, opponents fitted to real hands, preflop lessons from the big blind.

## 4. Chips that replenish through lessons
- Play-money only: one non-redeemable currency, never sold, never cashed out. This keeps it a training game
  (Oklahoma banned dual-currency sweepstakes play from Nov 1, 2026), so no purchase or prize path should ever exist.
- Bankroll per level, with stakes tied to level. Busting does not end progress: completing that level's lessons or a
  drill set with a passing score refills to a floor amount, scaled to the level.
- Daily cap on refills from repeated easy lessons, so the bankroll still reflects decision quality.
- State must persist across devices, so it needs a backend (accounts + a small DB); localStorage only for a demo.
- Shipped: one bankroll, table stack capped by it, bust under 10 big blinds, refill to one table stack for 8 of 10
  in the drill, 3 refills a day, localStorage. Not yet: a separate bankroll per level, a refill floor that differs
  from one table stack, a cap that tells easy lessons from hard ones, the backend. The day for the cap is the
  device's clock, so changing the clock gets round it; that only matters once there is a backend.

## 5. Smooth, real card-game feel on a phone
- PWA first (installable, offline, full screen), then wrap with Capacitor for app stores if wanted. (Both set up;
  the iOS build itself is still to do on a Mac.)
- Portrait table layout, thumb-zone action buttons (fold / call / raise with a bet slider), haptics on deal and bet.
- Animations on transform and opacity only, 60 fps; a sprite sheet or one SVG symbol set for cards; preload fonts.
- Run equity Monte Carlo in a Web Worker so the UI never blocks; later compile the evaluator to WASM.
- Sound off by default; respect reduced motion.

## 6. Opening quotes
- Shipped: a random quote on the opening screen, tap to deal in.
- Rule: every quote needs a source and stays short. Paraphrased recollections are labelled as such
  (the von Neumann lines come from Bronowski's recollection, not von Neumann's own writing).
- Next: move quotes to `web/quotes.json`, show one between levels tied to the lesson topic.

## Next slice
The two gaps live play exposed: the hero is always on the button, and
bet sizes are fixed, so a bet slider and alternating positions (section 5) come next for the table itself.
The first build on a Mac (`docs/IOS.md`) can happen at any time and does not depend on either.
