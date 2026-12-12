"""Red team (Options team on Stocks, league round 5, 2026-12-12) of
R-2026-12-12-OPLEV's replication gate (FAILED: L/S spread -0.83%/yr, t -0.22,
2000-06..2008-12, vs >= +3.06%). Job: is the failure a CODE/DATA error
rather than a real non-replication? No evaluate call (no trial); the
variant spreads below are diagnostics only and can never promote a variant
(choosing one after seeing them would be a new, vault-only hypothesis).

Checks (written before running):
 1. Book sizes each June (longs/shorts) and the share of ranked names with
    cor == 0 (service firms with no cost of revenue would sit in the short
    leg for a data reason, not an economic one).
 2. OL level sanity: median OL in each leg (the source's OL is ~1-1.5 for a
    typical firm; long leg should be >> short leg).
 3. Year-by-year L/S return in the window (is one year, e.g. 2000-02 tech,
    driving the sign?).
 4. Diagnostics: the within-sector book's spread on the same window.
"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import research_bt as rb
import importlib.util
_s = importlib.util.spec_from_file_location("oplev", ROOT / "data" / "research" / "ideas" / "R-2026-12-12-OPLEV.py")
m = importlib.util.module_from_spec(_s)
_s.loader.exec_module(m)


def spread(fn, dates, px, rf):
    rets, _ = rb.simulate(fn, dates, px, rf, rb.COST_BPS["stocks"])
    k0 = next(k for k, d in enumerate(dates[1:]) if d > m.REPL[0])
    ex = [r - f for r, f in zip(rets[k0:], rf[1 + k0:])]
    return rets, k0, sum(ex) / len(ex) * rb.PPY, rb.t_stat(ex)


def main():
    tick = m.ag.all_tickers(m.START)
    dates, px = rb.sharadar_prices(tick, m.START)
    keep = sum(1 for d in dates if d <= m.REPL[1])
    dates, px = dates[:keep], {k: v[:keep] for k, v in px.items()}
    rb.PPY = rb.periods_per_year(dates)
    rf = rb.tbill(dates)
    junes = []
    for i in range(1, len(dates) - 1):
        if dates[i][5:7] == "06" and dates[i + 1][:7] != dates[i][:7]:
            sd = dates[i - 1]
            ranked, zero_cor = [], 0
            for t in m.ag.members(sd):
                sec = m.acc.sector(t)
                if not sec or sec in m.EXCLUDE or t not in px or px[t][i - 1] is None or px[t][i] is None:
                    continue
                x = m.op_lev(t, sd)
                if x is None:
                    continue
                ds, rows = m.ag.fund(t)
                import bisect
                r = rows[bisect.bisect_right(ds, sd) - 1]
                zero_cor += (m.ag._num(r.get("cor")) or 0.0) <= 0
                ranked.append((x, t))
            ranked.sort()
            n = int(round(len(ranked) * 0.2))
            lo, hi = ranked[:n], ranked[-n:]
            junes.append({"june": dates[i][:7], "ranked": len(ranked), "legs": n,
                          "zero_cor_share": round(zero_cor / len(ranked), 3),
                          "zero_cor_in_short_leg": sum(1 for x, t in lo if (m.ag._num(m.ag.fund(t)[1][bisect.bisect_right(m.ag.fund(t)[0], sd) - 1].get("cor")) or 0) <= 0),
                          "median_OL_long": round(statistics.median(x for x, _ in hi), 2),
                          "median_OL_short": round(statistics.median(x for x, _ in lo), 2),
                          "median_OL_all": round(statistics.median(x for x, _ in ranked), 2)})
    rets, k0, ann, t = spread(m.make_weights(), dates, px, rf)
    yrs = {}
    for d, r, f in zip(dates[1 + k0:], rets[k0:], rf[1 + k0:]):
        yrs.setdefault(d[:4], []).append(r - f)
    per_year = {y: round(sum(v), 4) for y, v in yrs.items()}
    _, _, ann_ws, t_ws = spread(m.make_weights(within_sector=True), dates, px, rf)
    print(json.dumps({"rule_spread_ann": round(ann, 4), "rule_t": round(t, 2), "junes": junes,
                      "per_year_LS_excess_sum": per_year,
                      "diagnostic_within_sector_spread_ann": round(ann_ws, 4), "diagnostic_within_sector_t": round(t_ws, 2)},
                     indent=1))


if __name__ == "__main__":
    main()
