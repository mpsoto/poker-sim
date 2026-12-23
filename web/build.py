"""Build the web replayer from template.html, engine.js, hands.json and preflop.json.

    python3 web/build.py            # web/index.html: one file, math library and font from CDNs (needs a network)
    python3 web/build.py --dist     # dist/: an offline, installable web app (what Capacitor wraps for iOS)

`build_html()` returns the one-file page as a string; the Streamlit app embeds it.
The offline build loads nothing from the network: KaTeX is vendored under web/vendor/ and the text falls back to a
system serif font.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

WEB = Path(__file__).parent
ROOT = WEB.parent
KATEX_CDN = "https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9"
ONLINE_HEAD = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
               '<link href="https://fonts.googleapis.com/css2?family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&display=swap" rel="stylesheet">\n'
               f'<link rel="stylesheet" href="{KATEX_CDN}/katex.min.css">')
OFFLINE_HEAD = ('<link rel="manifest" href="manifest.webmanifest">\n'
                '<link rel="icon" href="icons/icon-192.png">\n'
                '<link rel="apple-touch-icon" href="icons/icon-180.png">\n'
                '<meta name="apple-mobile-web-app-capable" content="yes">\n'
                '<meta name="mobile-web-app-capable" content="yes">\n'
                '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">\n'
                '<meta name="apple-mobile-web-app-title" content="Poker Sim">\n'
                '<link rel="stylesheet" href="vendor/katex/katex.min.css">')
# The service worker is for the browser-installed app. Inside a native shell (Capacitor) files are already local.
OFFLINE_TAIL = ('<script>if ("serviceWorker" in navigator && location.protocol.startsWith("http") && !window.Capacitor) '
                '{ navigator.serviceWorker.register("sw.js").catch(() => {}); }</script>')


def _fill(head: str, katex_script: str, tail: str, hands=None, mode: str = "play") -> str:
    if mode not in ("play", "replay"):
        raise ValueError("mode must be play or replay")
    s = (WEB / "template.html").read_text()
    # "</" is escaped so no text in a hand can close the script tag it is inlined into
    data = (WEB / "hands.json").read_text() if hands is None else json.dumps(list(hands)).replace("</", "<\\/")
    parts = {"__HEAD_ASSETS__": head, "__KATEX_SCRIPT__": katex_script, "__TAIL__": tail,
             "__ENGINE__": (WEB / "engine.js").read_text(), "__DATA__": data,
             "__PREFLOP__": (WEB / "preflop.json").read_text().strip(), "__MODE__": mode}
    for key, value in parts.items():
        if s.count(key) != 1:
            raise ValueError(f"template.html must contain {key} exactly once")
        s = s.replace(key, value)
    return s


def build_html(hands=None) -> str:
    """The replayer as one self-contained page. Needs a network for the math library and the web font.
    hands: lesson hands to load instead of web/hands.json (the shape `pokersim.session.to_web` returns).
    The page opens on Play (the user plays a live hand); given hands, it opens on Replay to show them."""
    if hands is not None and not len(hands):
        raise ValueError("the replayer needs at least one hand")
    return _fill(ONLINE_HEAD, f'<script src="{KATEX_CDN}/katex.min.js"></script>', "", hands,
                 "play" if hands is None else "replay")


def build_dist(out: Path = ROOT / "dist") -> Path:
    """The offline, installable build: index.html, manifest, service worker, icons and the vendored math library."""
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / "index.html").write_text(_fill(OFFLINE_HEAD, '<script src="vendor/katex/katex.min.js"></script>', OFFLINE_TAIL))
    shutil.copy(WEB / "manifest.webmanifest", out / "manifest.webmanifest")
    shutil.copytree(WEB / "icons", out / "icons", ignore=shutil.ignore_patterns("*.svg"))
    shutil.copytree(WEB / "vendor", out / "vendor")
    files = sorted(str(f.relative_to(out)).replace("\\", "/") for f in out.rglob("*") if f.is_file())
    sw = (WEB / "sw.js").read_text()
    if sw.count("__FILES__") != 1:
        raise ValueError("sw.js must contain __FILES__ exactly once")
    digest = hashlib.sha256()
    for f in files:                      # the cache name changes whenever any file changes, and only then
        digest.update(f.encode() + b"\0" + (out / f).read_bytes())
    version = digest.hexdigest()[:10]
    (out / "sw.js").write_text(sw.replace("__FILES__", json.dumps(["./", *files])).replace("__VERSION__", version))
    return out


if __name__ == "__main__":
    if "--dist" in sys.argv:
        d = build_dist()
        print("wrote", d, sum(f.stat().st_size for f in d.rglob("*") if f.is_file()), "bytes in",
              sum(1 for f in d.rglob("*") if f.is_file()), "files")
    else:
        page = build_html()
        (WEB / "index.html").write_text(page)
        print("wrote", WEB / "index.html", len(page), "bytes")
