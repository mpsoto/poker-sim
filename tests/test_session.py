"""The session summary, the replayer's hand format, and the web builds (online page, offline app)."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from pokersim.session import START_HERE, decision_rows, lesson_hands, simulate, to_web
from web.build import build_dist, build_html

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def session():
    return simulate(30, seed=3)


def test_session_summary_adds_up(session):
    hands = session["hands"]
    assert len(hands) == 30 and [h["id"] for h in hands] == list(range(1, 31))
    assert session["net"] == pytest.approx(sum(h["result"]["hero_net"] for h in hands), abs=0.01)
    assert session["running"][-1] == session["net"] and len(session["running"]) == 30
    assert session["bb_per_100"] == pytest.approx(session["net"] / 30 * 100, abs=0.05)
    assert 0 <= session["showdown_pct"] <= 1 and 0 <= session["won_pct"] <= 1
    assert 1 <= len(session["lessons"]) <= 5
    assert [l["score"] for l in session["lessons"]] == sorted((l["score"] for l in session["lessons"]), reverse=True)
    assert simulate(30, seed=3)["net"] == session["net"]                    # same seed, same session
    assert simulate(30, seed=4)["running"] != session["running"]
    with pytest.raises(ValueError):
        simulate(0)


def test_decision_rows_carry_the_math(session):
    hand = next(h for h in session["hands"] if any(d.get("required") is not None for d in h["decisions"]))
    rows = decision_rows(hand)
    assert len(rows) == len(hand["decisions"])
    for row, d in zip(rows, hand["decisions"]):
        assert row["street"] == d["street"] and row["action"] == d["action"]
        assert 0 <= row["equity_vs_range"] <= 1 and 0 <= row["true_equity"] <= 1
        if row["equity_needed"] is not None:
            assert row["equity_needed"] == pytest.approx(d["to_call"] / (d["pot"] + d["to_call"]))   # c / (P + c)
            assert row["edge"] == pytest.approx(row["equity_vs_range"] - row["equity_needed"])
        else:
            assert row["edge"] is None


def test_hands_convert_to_the_shape_the_replayer_reads(session):
    shipped = json.loads((ROOT / "web" / "hands.json").read_text())[0]
    web = lesson_hands(session)
    assert len(web) == len(session["lessons"]) and [w["id"] for w in web] == [l["id"] for l in session["lessons"]]
    for w in web:
        assert set(w) == set(shipped)                                       # same keys as the hands shipped with the page
        assert set(w["events"][0]) == set(shipped["events"][0]) and set(w["truth"][0]) == set(shipped["truth"][0])
        assert set(w["decisions"][0]) == set(shipped["decisions"][0])
        assert w["lesson"] and len(w["hero"]) == 2 and len(w["villain"]) == 2 and len(w["runout"]) == 5
        assert all(0 <= d["ev"] < len(w["events"]) for d in w["decisions"])
        assert all(w["events"][d["ev"]]["a"] == "hero" for d in w["decisions"])
        json.dumps(w)
    quiet = next(h for h in session["hands"] if not [d for d in h["decisions"] if d["street"] != "preflop"])
    assert to_web(quiet)["lesson"]                                          # a hand with no lesson still gets a caption


def test_online_page_and_offline_build(tmp_path, session):
    page = build_html()
    assert all(k not in page for k in ("__ENGINE__", "__DATA__", "__HEAD_ASSETS__", "__KATEX_SCRIPT__", "__TAIL__", "__MODE__"))
    assert 'mode = "play"' in page                                          # opens on a live hand
    assert "cdnjs.cloudflare.com/ajax/libs/KaTeX" in page and "PokerEngine" in page
    mine = build_html(lesson_hands(session))
    assert f'"id": {session["lessons"][0]["id"]}' in mine and mine != page
    assert 'mode = "replay"' in mine                                        # given hands, it opens on them
    assert "<\\/script>" in build_html([{"lesson": "</script>"}]) and "</script>\"" not in build_html([{"lesson": "</script>"}])
    with pytest.raises(ValueError):
        build_html([])

    out = build_dist(tmp_path / "dist")
    index = (out / "index.html").read_text()
    assert not re.findall(r"https?://", index)                              # nothing is fetched from the network
    assert 'mode = "play"' in index and "Play money only" in index
    assert 'href="manifest.webmanifest"' in index and 'src="vendor/katex/katex.min.js"' in index
    assert "viewport-fit=cover" in index and "safe-area-inset-top" in index and "apple-touch-icon" in index
    for ref in re.findall(r'(?:href|src)="([^"#]+)"', index):
        assert (out / ref).is_file(), ref
    css = (out / "vendor" / "katex" / "katex.min.css").read_text()
    fonts = set(re.findall(r"url\(([^)]+)\)", css))
    assert fonts and all(f.endswith(".woff2") and (out / "vendor" / "katex" / f).is_file() for f in fonts)
    manifest = json.loads((out / "manifest.webmanifest").read_text())
    assert manifest["display"] == "standalone" and manifest["start_url"] == "./"
    for icon in manifest["icons"]:
        png = (out / icon["src"]).read_bytes()
        size = int(icon["sizes"].split("x")[0])
        assert png[:8] == b"\x89PNG\r\n\x1a\n" and int.from_bytes(png[16:20], "big") == size == int.from_bytes(png[20:24], "big")
    big = (out / "icons" / "icon-1024.png").read_bytes()                    # the App Store icon: 1024 px, no transparency
    assert int.from_bytes(big[16:20], "big") == 1024 and big[25] in (2, 3)  # colour type RGB or palette, no alpha channel
    sw = (out / "sw.js").read_text()
    cached = json.loads(re.search(r"const FILES = (\[.*?\]);", sw, re.S).group(1))
    on_disk = {str(f.relative_to(out)).replace("\\", "/") for f in out.rglob("*") if f.is_file()} - {"sw.js"}
    assert set(cached) == on_disk | {"./"} and "__VERSION__" not in sw
    name = re.search(r'"(poker-sim-[0-9a-f]{10})"', sw).group(1)
    assert name in (build_dist(tmp_path / "again") / "sw.js").read_text()   # same files, same cache name
    config = json.loads((ROOT / "capacitor.config.json").read_text())
    assert config["webDir"] == "dist" and re.fullmatch(r"[a-z][a-z0-9]*(\.[a-z][a-z0-9]*)+", config["appId"])


def test_start_here_links_and_no_real_money():
    assert len(START_HERE) == 2 and all(c["url"].startswith("https://ocw.mit.edu/courses/15-s50-") for c in START_HERE)
    assert "2016" in START_HERE[0]["course"] and "2015" in START_HERE[1]["course"]       # the beginner course comes first
    app = (ROOT / "app.py").read_text()
    assert "Play money only" in app and "START_HERE" in app
    for path in ("app.py", "web/template.html", "web/engine.js"):                        # no purchase or payment path
        text = (ROOT / path).read_text().lower()
        assert not re.search(r"in-app purchase|storekit|stripe|paypal|checkout|buy chips|deposit \$", text), path


def test_script_entry_points():
    out = subprocess.run([sys.executable, "web/build.py"], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0 and (ROOT / "web" / "index.html").is_file(), out.stderr
