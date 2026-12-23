"""Poker Sim on Streamlit. Run with:  streamlit run app.py

Landing: what the project is, then where to learn poker, then the table (play a hand yourself, replay one, or take
a lesson) and a session simulator.
Display only: the numbers come from pokersim/ and the replayer page from web/build.py.
"""
import pandas as pd
import streamlit as st

from pokersim.bankroll import LEVELS, RULES
from pokersim.session import START_HERE, decision_rows, lesson_hands, simulate
from web.build import build_html

st.set_page_config(page_title="Poker Sim", page_icon=":material/playing_cards:", layout="wide")
st.title("Poker Sim")
st.markdown("**Play a hold'em hand, or replay one, and work out every decision from pot odds and equity.**")
st.caption("Play money only. A teaching tool: nothing here involves real stakes, deposits or prizes.")

st.markdown(
    "A heads-up no-limit hold'em simulator. You play the button against a loose opponent and make each decision "
    "yourself; after each one the app shows the math for that spot: your equity against his likely hands, the price "
    "the pot is offering, and what your choice cost in expected value. A play-money bankroll follows your results "
    "and refills when you pass a pot-odds lesson. It can also replay hands a simple bot played strictly by the "
    "math, and at the end of every hand it shows what the math estimated against what was actually true.")
c = st.columns(3)
c[0].markdown("**1. The rule**  \nCall when your equity is above the pot odds, $\\dfrac{c}{P + c}$.")
c[1].markdown("**2. The catch**  \nYour equity is against a *range* of hands he might hold, so it is an estimate.")
c[2].markdown("**3. The lesson**  \nSeeing where the estimate and the truth part ways is how the range gets better.")


@st.cache_data(show_spinner="Playing the session", max_entries=4)
def session(n_hands: int, seed: int) -> dict:
    return simulate(n_hands, seed)


def show_page(html: str, height: int) -> None:
    if hasattr(st, "iframe"):
        st.iframe(html, height=height)
    else:                                   # older Streamlit
        import streamlit.components.v1 as components
        components.html(html, height=height, scrolling=True)


st.subheader("New to poker? Start here")
st.markdown("Two free MIT OpenCourseWare courses with full video lectures. Watch them in this order, then come "
            "back and play a hand: the simulator grades you by the rule both courses build on.")
cols = st.columns(len(START_HERE))
for col, course in zip(cols, START_HERE):
    box = col.container(border=True)
    box.markdown(f"**{course['title']}**  \n{course['course']}")
    box.write(course["what"])
    box.link_button("Open the course", course["url"])
    box.markdown(f"First lecture: [{course['first_label']}]({course['first']})")

t_replay, t_session, t_how = st.tabs(["Play and replay", "Simulate a session", "How it works"])

with t_session:
    st.markdown("Play a fresh session with the Python engine. The most instructive hands it finds are loaded into "
                "the first tab, under Replay.")
    c = st.columns(3)
    n_hands = c[0].slider("Hands", 20, 200, 40, 20, help="About 0.15 seconds a hand.")
    seed = int(c[1].number_input("Seed", min_value=1, max_value=9999, value=1, step=1))
    if c[2].button("Play the session"):
        st.session_state["played"] = (int(n_hands), seed)
    played = st.session_state.get("played")
    if played is None:
        st.info("Press the button to simulate. Until then the first tab opens on a live hand for you to play.")
    else:
        s = session(*played)
        m = st.columns(4)
        m[0].metric("Hands", f"{len(s['hands'])}")
        m[1].metric("Hero result", f"{s['net']:+.1f} bb")
        m[2].metric("Win rate", f"{s['bb_per_100']:+.1f} bb per 100")
        m[3].metric("Went to showdown", f"{s['showdown_pct']:.0%}")
        left, right = st.columns(2)
        left.markdown("**Hero's running result (big blinds)**")
        left.line_chart(pd.DataFrame({"Running result, bb": s["running"]}, index=range(1, len(s["running"]) + 1)))
        right.markdown("**Hands that teach the most**")
        right.dataframe(pd.DataFrame(s["lessons"]).rename(columns={"id": "Hand", "score": "Score", "why": "Why"}),
                        hide_index=True)
        ids = [h["id"] for h in s["hands"] if h["decisions"]]
        default = ids.index(s["lessons"][0]["id"]) if s["lessons"] and s["lessons"][0]["id"] in ids else 0
        pick = st.selectbox("Look at one hand's decisions", ids, index=default, format_func=lambda i: f"Hand {i}")
        hand = next(h for h in s["hands"] if h["id"] == pick)
        r = hand["result"]
        st.caption(f"You: {' '.join(hand['hero']['hole'])} | Villain: {' '.join(hand['villain']['hole'])} | "
                   f"Board: {' '.join(hand['runout'])} | Pot {r['pot']:.1f} bb | Hero {r['hero_net']:+.1f} bb")
        rows = pd.DataFrame(decision_rows(hand))
        pct = {c_: "{:.0%}" for c_ in ("equity_vs_range", "equity_needed", "true_equity", "edge")}
        st.dataframe(rows.rename(columns=lambda c_: c_.replace("_", " ").capitalize()).style.format(
            {k.replace("_", " ").capitalize(): v for k, v in pct.items()} | {"Ev of calling": "{:+.1f}"}, na_rep=""),
            hide_index=True)
        chart = rows[["equity_vs_range", "equity_needed", "true_equity"]].mul(100)
        chart.columns = ["Equity vs his range (%)", "Equity needed (%)", "True equity vs his cards (%)"]
        chart.index = [f"{i + 1}. {x}" for i, x in enumerate(rows["street"])]
        st.line_chart(chart)

with t_replay:
    played = st.session_state.get("played")
    if played is None:
        st.caption("Tap the opening screen to deal in. Play: you make each decision in a fresh hand. Replay: five "
                   "hands picked in advance, and \"Deal a new hand\" for one the bot plays. Lessons: pot odds "
                   "and preflop ranges; passing a set refills the play-money bankroll.")
        page = build_html()
    else:
        st.caption(f"The most instructive hands from your session of {played[0]} hands (seed {played[1]}). "
                   "Press Play above the table to play a hand yourself.")
        hands = lesson_hands(session(*played))
        page = build_html(hands) if hands else build_html()
    show_page(page, 1500)
    st.caption("The table loads its math typesetting and font from public CDNs, so it needs a network here. "
               "The phone build of the same page works offline. Embedded here, your level and bankroll may reset "
               "when the page reloads; the phone build keeps them on the device.")

with t_how:
    st.markdown("""
- **Cards and hands** (`pokersim/cards.py`): deck, a 7-card evaluator, and a preflop ranking by the Chen formula.
- **Equity** (`pokersim/equity.py`): exact equity against a known hand, and Monte Carlo equity against a modelled
  range: the top X% of starting hands before the flop, "connected to the board" after he shows aggression.
- **The hand** (`pokersim/engine.py`): the hero (button) plays strictly by pot odds and equity against that range
  and logs its math. The villain (big blind) is a loose regular; when you play, a
  tight player and a fighter join from levels 2 and 3 (`pokersim/opponents.py`). Every street also records the hero's *true* equity
  against the villain's real cards.
- **Lessons** (`pokersim/lessons.py`): hands are scored for close calls (equity near the price) and for gaps
  between the estimate and the truth; the top ones are replayed.
- **The table** (`web/`): the same engine ported to JavaScript, so it can deal new hands in the browser and,
  built for offline use, on a phone. When you play, the engine stops at each of your decisions; every legal
  action is priced against his range (`pokersim/pricing.py`), and your choice is graded by the expected value it gives
  up against the best one.
"""
                + f"""- **Play money** (`pokersim/bankroll.py`): you start with {RULES['startChips']} chips and sit down with up to
  {RULES['tableStack']} big blinds. Chips are never sold and never paid out. Under {RULES['minStack']} big blinds you
  cannot sit down; {RULES['drillPass']} right out of {RULES['drillSize']} in a lesson refills the bankroll to
  one table stack, at most {RULES['refillsPerDay']} times a day. The next level opens when your last {RULES['window']}
  decisions gave up {RULES['advanceLoss']} big blinds or less each on average and you have passed a set of your
  current level's lesson.
- **Levels and stakes**: {'; '.join(f"{l['n']}. {l['name']} ({l['bb']} chips a big blind)" for l in LEVELS)}.
  Level 1 has a pot-odds lesson and level 2 a preflop range lesson with spaced repetition; lessons for levels 3 to 6
  are still to come.
"""
                + """
**Known simplifications.** Heads-up only, fixed bet sizes (2/3 pot, 3x raises), a crude range model, and a
rule-based hero rather than a solver. `ROADMAP.md` lists what comes next.
""")
