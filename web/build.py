"""Build index.html: inline the engine and the lesson hands into the template."""
from pathlib import Path
d = Path(__file__).parent
s = (d / "template.html").read_text()
s = s.replace("__ENGINE__", (d / "engine.js").read_text()).replace("__DATA__", (d / "hands.json").read_text())
(d / "index.html").write_text(s)
print("wrote", d / "index.html", len(s), "bytes")
