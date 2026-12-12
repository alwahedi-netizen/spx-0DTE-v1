"""Red team (Bonds team on Commodities, league round 5, 2026-12-12) of
R-2026-12-12-DIVRET (allocation track PROMISING: 80% of 10-year windows beat
DBC, median +1.9%/yr). Job: break it. No evaluate call (no trial).

Checks (written before running):
 1. Is the beat vs DBC the REBALANCING (the source's mechanism) or the
    COMPOSITION (20% gold/silver each, 20% energy vs DBC's ~55%)? Compare
    the rebalanced basket with its own never-rebalanced twin and with a
    quarterly / annual reset on the same 10-year windows.
 2. Composition control: DBC 60% + GLD 20% + SLV 20%, monthly reset (same
    precious-metal weight, DBC's own energy/ags/base mix) — does it do as
    well on the 10-year windows?
 3. Regression of monthly active return (basket - DBC) on (GLD - DBC):
    how much of the active return is the gold spread?
 4. Data: largest single-day moves per ETF (USO's 2020 reverse split, bad
    prints), and whether any one year carries the result.
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import research_bt as rb
import importlib.util
_s = importlib.util.spec_from_file_location("divret", ROOT / "data" / "research" / "ideas" / "R-2026-12-12-DIVRET.py")
m = importlib.util.module_from_spec(_s)
_s.loader.exec_module(m)

SYMS = m.BASKET + [m.BENCH]


def make_mix(wts, period="M"):
    st = {}

    def weights(i, dates, px):
        if i == 0:
            st.clear()
        nxt = dates[i + 1] if i + 1 < len(dates) else None
        reset = nxt is not None and (
            (period == "M" and nxt[:7] != dates[i][:7]) or
            (period == "Q" and nxt[:7] != dates[i][:7] and dates[i][5:7] in ("03", "06", "09", "12")) or
            (period == "A" and nxt[:4] != dates[i][:4]))
        if "w" not in st or reset:
            st["w"], st["base"] = dict(wts), {a: px[a][i] for a in wts}
            return dict(wts)
        v = {a: st["w"][a] * px[a][i] / st["base"][a] for a in wts}
        tot = sum(v.values())
        return {a: x / tot for a, x in v.items()}
    return weights


def run(fn, d, p, rf):
    r, _ = rb.simulate(fn, d, p, rf, m.COST)
    return r


def main():
    d, p = m._sealed_prices(SYMS, m.START)
    rf = rb.tbill(d)
    bret = rb.bench_returns(m.BENCH, d, p, rf)
    eq = {a: 0.2 for a in m.BASKET}
    cases = {"monthly (the rule)": m.weights,
             "quarterly reset": make_mix(eq, "Q"), "annual reset": make_mix(eq, "A"),
             "never reset": m.make(rebalance=False),
             "DBC60+GLD20+SLV20 monthly": make_mix({"DBC": 0.6, "GLD": 0.2, "SLV": 0.2}, "M")}
    out = {"cases": {}}
    for k, fn in cases.items():
        r = run(fn, d, p, rf)
        h = rb.horizon_check(r, bret, d, 10)
        out["cases"][k] = {"cagr": round(rb.cagr(r), 4), "sharpe": round(rb.sharpe(r, rf[1:]), 3),
                           "maxdd": round(rb.max_dd(r), 4), "h10_share": h.get("share_beating"),
                           "h10_median_excess": h.get("median_excess_cagr"), "h10_status": h["status"]}
    out["dbc"] = {"cagr": round(rb.cagr(bret), 4), "sharpe": round(rb.sharpe(bret, rf[1:]), 3)}
    # 3. regression of monthly active on GLD - DBC
    rule = run(m.weights, d, p, rf)
    gld = rb.bench_returns("GLD", d, p, rf)
    import portfolio
    mr, mb, mg = (portfolio.monthly(d[1:], x) for x in (rule, bret, gld))
    ms = sorted(set(mr) & set(mb) & set(mg))
    y = [mr[k] - mb[k] for k in ms]
    x = [mg[k] - mb[k] for k in ms]
    beta, ts = rb.ols(y, [x])
    yhat = [beta[0] + beta[1] * a for a in x]
    my = sum(y) / len(y)
    r2 = 1 - sum((a - b) ** 2 for a, b in zip(y, yhat)) / sum((a - my) ** 2 for a in y)
    out["3_active_on_gold_spread"] = {"months": len(ms), "alpha_ann": round(beta[0] * 12, 4), "alpha_t": round(ts[0], 2),
                                      "beta": round(beta[1], 3), "beta_t": round(ts[1], 2), "r2": round(r2, 3)}
    # 4. data: largest daily moves and per-year active
    big = {}
    for a in SYMS:
        mv = [(abs(p[a][i] / p[a][i - 1] - 1), d[i], round(p[a][i] / p[a][i - 1] - 1, 4))
              for i in range(1, len(d)) if p[a][i] and p[a][i - 1]]
        big[a] = [x[1:] for x in sorted(mv, reverse=True)[:3]]
    out["4_largest_moves"] = big
    yrs = {}
    for k, a, b in zip(d[1:], rule, bret):
        z = yrs.setdefault(k[:4], [1.0, 1.0])
        z[0] *= 1 + a
        z[1] *= 1 + b
    out["4_per_year_active"] = {k: round(v[0] - v[1], 4) for k, v in sorted(yrs.items())}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
