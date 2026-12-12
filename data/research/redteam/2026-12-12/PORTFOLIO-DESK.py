"""Portfolio desk, league round 5 (2026-12-12). Not a test (no trial).
Book = every saved series in data/research/series/ that covers 2008-01 ..
2024-10 and holds no vault month (same rule as round 4), EXCLUDING this
round's candidates; inverse-vol weights (portfolio.py). For each candidate:
portfolio.marginal(book, name, series) at 10%.
Candidates: this round's survivors and near-misses plus every other result
worth a book check. DIVRET is an allocation run (no saved series): its
monthly returns are rebuilt here from its own rule, sealed before the vault.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import research_bt as rb
import portfolio
import importlib.util

ROUND = ("R-2026-12-12-TLTSKIP7", "L-2026-12-12-FIXREV", "R-2026-12-12-OPLEV", "R-2026-12-12-DIVRET")


def load_book():
    out = {}
    for f in sorted(portfolio.SERIES.glob("*.json")):
        j = json.loads(f.read_text())
        ms = sorted(j["monthly"])
        if j["idea"] in ROUND or "VAULT" in j["idea"]:
            continue
        if ms[0] <= "2008-01" and ms[-1] >= "2024-10" and not any(m >= "2024-11" for m in ms):
            out[j["idea"]] = {m: v for m, v in j["monthly"].items() if "2008-01" <= m <= "2024-10"}
    return out


def divret_series():
    s = importlib.util.spec_from_file_location("divret", ROOT / "data" / "research" / "ideas" / "R-2026-12-12-DIVRET.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    d, p = m._sealed_prices(m.BASKET + [m.BENCH], m.START)
    rf = rb.tbill(d)
    r, _ = rb.simulate(m.weights, d, p, rf, m.COST)
    return portfolio.monthly(d[1:], r)


def main():
    book = load_book()
    w = portfolio.inverse_vol_weights(book)
    stats = portfolio.stats(portfolio.combine(book, w))
    cands = {k: v for k, v in portfolio.load([x for x in ROUND if x != "R-2026-12-12-DIVRET"]).items()}
    cands["R-2026-12-12-DIVRET"] = divret_series()
    out = {"book_series": len(book), "book": stats, "marginal_at_10pct": {}}
    for k, s in cands.items():
        mg = portfolio.marginal(book, k, {m: v for m, v in s.items() if m <= "2024-10"})
        out["marginal_at_10pct"][k] = {"corr_to_book": mg["corr_to_book"], "sharpe_gain": mg["sharpe_gain"],
                                       "with": mg["with_candidate"], "months": mg["book"]["months"]}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
