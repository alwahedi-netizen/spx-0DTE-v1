"""python3 tests_idle_pause.py — the lab pages that auto-refresh carry the
same inlined idle-pause v1 block (owner 2026-12-03 "yes pause refresh"; the
master copy is combo-trader-tv static/js/idle-pause.js)."""
import re
import sys

PAGES = ["static/stocks.html", "static/lab.html", "static/suggested.html", "static/paper.html"]
blocks = {}
for p in PAGES:
    s = open(p).read()
    m = re.search(r"<script>\n(/\* idle-pause v1.*?)\n</script>", s, re.S)
    assert m, f"{p}: idle-pause block missing"
    assert s.index(m.group(0)) < s.index("setInterval(", m.end()), f"{p}: block must come before the page's timers"
    blocks[p] = m.group(1)
assert len(set(blocks.values())) == 1, "idle-pause copies differ"
print("ok", len(PAGES), "pages")
sys.exit(0)
