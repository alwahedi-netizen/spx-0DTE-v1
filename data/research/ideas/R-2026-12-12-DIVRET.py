"""R-2026-12-12-DIVRET — Commodities team, league round 5 (2026-12-12).
Promotes I-2026-11-08-DIVRET (same rule; update that row's id/phase, no
second row). Queued in KNOWLEDGE.md (December queues): "DIVRET (Erb-Harvey
rebalancing return; replicate first)".

SOURCE: Erb & Harvey, "The Strategic and Tactical Value of Commodity
Futures", Financial Analysts Journal 62(2) 2006 (NBER w11222,
https://www.nber.org/papers/w11222). Claim: individual commodity futures
have had average excess returns near zero, yet an equally weighted,
regularly REBALANCED portfolio of them earned a positive return — the
"diversification return": rebalancing low-correlation, high-volatility
assets adds roughly half of (average variance - portfolio variance) a year
to the geometric return (see also Willenbrock, FAJ 2011). The source's
own numbers are on 1982-2004 futures excess returns, which we cannot
rebuild (no back-adjusted futures; RESEARCH.md §7 gap c), so the published
size cannot be checked; rule 1 is applied to the MECHANISM, below.

RATIONALE (fixed before any run): DBC (the benchmark) is ~55% energy and
rebalanced annually by its index; an equal-weight, monthly-rebalanced basket
of five low-correlation commodity exposures (gold, silver, crude, agriculture,
industrial metals) should (a) earn a positive rebalancing return over its own
buy-and-hold version and (b) diversify away DBC's energy concentration.
COUNTER-HYPOTHESIS: the diversification return is a few %/yr at most and
can be swamped by which commodities are in the basket (USO's contango losses,
DBA's flat decade); the allocation track asks only whether it beats DBC over
long holding periods.

RULE (fixed before any run; the row's rule, UNG left OUT — the row marked it
optional, and it is decided here before any data is seen: UNG's contango
decay makes it a roll-cost study, not a diversification one; shown as a
control only):
  * Basket GLD, SLV, USO, DBA, DBB, equal weight (1/5 each), reset at the
    last close of every month; weights drift with prices inside the month.
  * Benchmark DBC buy & hold. Costs 5bp per unit of turnover (commodities).
  * Period 2007-01-08 (first full week after DBA/DBB listed 2007-01-05) ->
    the vault start (2024-10-31). evaluate_allocation has no vault switch, so
    this script truncates the price feed at research_bt.VAULT_FROM (the vault
    stays sealed; RESEARCH.md §2b rule 3).
  * Allocation track (RESEARCH.md §4b): rolling 10-year windows (60% share,
    median and latest window beat DBC); 20-year windows cannot exist yet ->
    PROMISING is the best possible verdict. One trial (family "cmd-divret",
    new).

REPLICATION GATE (rule 1 on the mechanism; runs before evaluate; no trial
spent if it fails): over the same months, the basket's realised
diversification return = annualised geometric return of the rebalanced
basket minus the average of the five assets' annualised geometric returns
must be POSITIVE and within +-50% of the variance formula
0.5 * (average asset variance - basket variance) (annualised from monthly
returns). If not -> "harness/data suspect", stop.

PASS CRITERION (written before any run): allocation-track verdict PASS
(impossible here) or PROMISING (10-year windows: >= 60% beat DBC, median and
latest window beat DBC). A PROMISING allocation goes to red team and the
portfolio desk; it is not a vault candidate (allocations are not signals).
LEARNING CRITERION (printed controls): rebalanced basket beats its own
never-rebalanced (buy-and-hold) twin on geometric return.

DATA-TIMING: rebalancing reads only the calendar (last close of the month)
and that close's prices to size the trade; weights decided at close i earn
close i -> close i+1 (harness). No signal.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import research_bt as rb

ID = "R-2026-12-12-DIVRET"
BASKET = ["GLD", "SLV", "USO", "DBA", "DBB"]
BENCH = "DBC"
START = "2007-01-08"
COST = rb.COST_BPS["commodities"]

_raw_prices = rb.prices


def _sealed_prices(symbols, start="1990-01-01", fetch=None):
    """research_bt.prices cut before the vault (allocation runs have no vault switch)."""
    d, p = _raw_prices(symbols, start, fetch)
    keep = sum(1 for x in d if x < rb.VAULT_FROM)
    return d[:keep], {k: v[:keep] for k, v in p.items()}


def make(assets=tuple(BASKET), rebalance=True):
    st = {}

    def weights(i, dates, px):
        if i == 0:
            st.clear()
        live = [a for a in assets if px[a][i]]
        month_end = i + 1 < len(dates) and dates[i + 1][:7] != dates[i][:7]
        if "w" not in st or (rebalance and month_end) or set(st["w"]) != set(live):
            st["w"] = {a: 1.0 / len(live) for a in live} if live else {}
            st["base"] = {a: px[a][i] for a in live}
            return dict(st["w"])
        v = {a: st["w"][a] * px[a][i] / st["base"][a] for a in st["w"]}
        tot = sum(v.values())
        return {a: x / tot for a, x in v.items()} if tot > 0 else {}
    return weights


weights = make()


def _monthly(dates, series):
    out, last = {}, {}
    for d, x in zip(dates, series):
        if x:
            last[d[:7]] = x
    ms = sorted(last)
    return {ms[k]: last[ms[k]] / last[ms[k - 1]] - 1 for k in range(1, len(ms))}


def _geo(rs):
    eq = 1.0
    for r in rs:
        eq *= 1 + r
    return eq ** (12 / len(rs)) - 1


def _var(rs):
    m = sum(rs) / len(rs)
    return sum((r - m) ** 2 for r in rs) / (len(rs) - 1) * 12


def replication_and_controls():
    d, p = _sealed_prices(BASKET + ["UNG", BENCH], START)
    mon = {a: _monthly(d, p[a]) for a in BASKET + ["UNG", BENCH]}
    ms = sorted(set.intersection(*[set(mon[a]) for a in BASKET]))
    basket = [sum(mon[a][m] for a in BASKET) / len(BASKET) for m in ms]   # monthly rebalanced
    geo_b = _geo(basket)
    geo_avg = sum(_geo([mon[a][m] for m in ms]) for a in BASKET) / len(BASKET)
    realised = geo_b - geo_avg
    formula = 0.5 * (sum(_var([mon[a][m] for m in ms]) for a in BASKET) / len(BASKET) - _var(basket))
    rep = {"months": [ms[0], ms[-1], len(ms)], "basket_geo": round(geo_b, 4),
           "avg_asset_geo": round(geo_avg, 4), "realised_div_return": round(realised, 4),
           "formula_div_return": round(formula, 4),
           "replicated": bool(realised > 0 and abs(realised - formula) <= 0.5 * abs(formula))}
    # controls: buy-and-hold twin, UNG-inclusive basket, per-asset geometric returns
    eq = {a: 1.0 for a in BASKET}
    for m in ms:
        for a in BASKET:
            eq[a] *= 1 + mon[a][m]
    bh_geo = (sum(eq.values()) / len(BASKET)) ** (12 / len(ms)) - 1
    ms6 = [m for m in ms if m in mon["UNG"]]
    b6 = [sum(mon[a][m] for a in BASKET + ["UNG"]) / 6 for m in ms6]
    ctl = {"never_rebalanced_geo": round(bh_geo, 4), "rebalanced_minus_bh": round(geo_b - bh_geo, 4),
           "learning_criterion_met": bool(geo_b > bh_geo),
           "with_UNG_geo": round(_geo(b6), 4),
           "DBC_geo": round(_geo([mon[BENCH][m] for m in ms if m in mon[BENCH]]), 4),
           "asset_geo": {a: round(_geo([mon[a][m] for m in ms]), 4) for a in BASKET + ["UNG"] if all(m in mon[a] for m in ms)}}
    return rep, ctl


if __name__ == "__main__":
    rb.prices = _sealed_prices
    rep, ctl = replication_and_controls()
    print("REPLICATION", json.dumps(rep))
    print("CONTROLS", json.dumps(ctl))
    if not rep["replicated"]:
        print(json.dumps({"idea": ID, "verdict": "NOT RUN", "reason": "harness/data suspect: replication gate failed"}))
        sys.exit(0)
    out = rb.evaluate_allocation(
        ID, weights, BASKET, BENCH, start=START, cost_bps=COST, trials=1,
        notes=("Erb-Harvey diversification return: GLD/SLV/USO/DBA/DBB equal weight, monthly reset, drift "
               "in month; bench DBC; 5bp; allocation track; sealed before the vault; family cmd-divret trials 1; "
               "replication " + json.dumps(rep) + "; controls " + json.dumps(ctl)))
    out["replication"], out["controls"], out["family"] = rep, ctl, "cmd-divret"
    (rb.RESULTS / f"{ID}.json").write_text(json.dumps(out, indent=1))
    fam = rb._jload("trials.json", {})          # allocation runs are not counted by the harness
    fam["cmd-divret"] = fam.get("cmd-divret", 0) + 1
    rb._jsave("trials.json", fam)
    print(json.dumps({k: out[k] for k in out if k not in ("equity", "calendar_years")}, indent=1)[:5000])
