"""Smoke test for the Streamlit app: it starts with no network, no secrets and no data folder, shows the summary and
the start-here links, and plays a session. Skipped when streamlit is not installed."""
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402


def test_app_opens_on_the_landing_page():
    at = AppTest.from_file("../app.py", default_timeout=120).run()
    assert not at.exception, at.exception
    assert at.title[0].value == "Poker Sim"
    text = " ".join(m.value for m in at.markdown)
    assert "New to poker? Start here" in " ".join(s.value for s in at.subheader)
    assert "How to Win at Texas Hold'em Poker" in text and "Poker Theory and Analytics" in text
    assert text.index("How to Win at Texas Hold'em Poker") < text.index("Poker Theory and Analytics")
    assert [t.label for t in at.tabs] == ["Play and replay", "Simulate a session", "How it works"]
    assert not at.metric                                   # nothing is simulated until asked


def test_playing_a_session_fills_the_results():
    at = AppTest.from_file("../app.py", default_timeout=180).run()
    next(s for s in at.slider if s.label == "Hands").set_value(20)
    next(b for b in at.button if b.label == "Play the session").click().run()
    assert not at.exception, at.exception
    labels = {m.label for m in at.metric}
    assert {"Hands", "Hero result", "Win rate", "Went to showdown"} <= labels
    assert next(m for m in at.metric if m.label == "Hands").value == "20"
    assert len(at.dataframe) >= 2 and at.selectbox
    assert any("most instructive hands from your session of 20 hands" in c.value for c in at.caption)
