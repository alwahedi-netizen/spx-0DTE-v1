"""R-2026-12-12-OPLEV — Stocks team, league round 5 (2026-12-12).
Operating leverage (Novy-Marx 2011), the source's own long/short quintile
construction, on the point-in-time S&P 500. Promotes I-2026-11-11-OPLEV
(same mechanism; update that row's id/phase, no second row). Queued in
KNOWLEDGE.md (December queues): "OPLEV / ABNCAPEX as lab sleeves on PIT data".

SOURCE: Novy-Marx, R. (2011), "Operating Leverage", Review of Finance 15(1)
103-134 (https://econpapers.repec.org/RePEc:oup:revfin:v:15:y:2011:i:1:p:103-134 ;
text https://tevgeniou.github.io/EquityRiskFactors/bibliography/OperatingLeverageFactor.pdf).
Headline as logged on 2026-11-11: operating leverage = (COGS + XSGA) / total
assets; levered-minus-unlevered quintiles earn +44bp/month value-weighted
(t 2.69) and +51bp/month equal-weighted (t 3.35), 1963-2008, NYSE
breakpoints, portfolios re-formed each June from the prior fiscal year.
RATIONALE (fixed before any run): fixed operating costs act like leverage —
a firm with high costs relative to its asset base has profits that swing
more with demand, so it carries more systematic risk and should earn a
premium (the real-options/production-cost channel). Lab context, disclosed:
our only honest-data stock signals with factor alpha are R&D-intensity ones
(RND aT 2.7); OL includes R&D (Compustat XSGA does) and SG&A, so it overlaps
the organization-capital channel whose replication FAILED (ORGCAP, round 2).
Expected: OL loads on RMW/profitability (Novy-Marx's own gross-profitability
work uses revenue - COGS over assets) -> factor-alpha gate likely binds.

RULE (fixed before any run):
  * Universe: PIT S&P 500 members on the signal day, priced that day,
    EXCLUDING Sharadar sector "Financial Services" (the source drops
    financials; utilities are kept, as in the source).
  * OL = (cor + sgna + rnd) / assets from the latest ARY row public on or
    before the signal day (calendardate <= 18 months old); Sharadar sgna
    excludes R&D (verified for ORGCAP), so + rnd mirrors Compustat XSGA.
    Missing cor/sgna/rnd count as 0; assets must be > 0; OL must be > 0.
  * Each June (last close): LONG the top 20% by OL, SHORT the bottom 20%,
    equal weight inside each leg, +1.0 / -1.0 of capital (short proceeds
    earn T-bills, harness fix 2); positions drift until the next June.
    Before the first June book: T-bills.
  * Variants (robustness gate, 4): ranks within Sharadar sector (>= 10
    names; the paper's intra-industry result); cut 10%; cut 30%; OL without
    R&D (cor + sgna only).
  * Benchmark T-bills (market-neutral book); 5bp/side; 2000-01 -> vault;
    strict bar + FF5+Mom factor-alpha gate (asset_class "stocks").
    Family "operating-leverage" (new): trials = 1 + 4 = 5. Honesty note: if
    counted with organization-capital (5) it would be 10.

REPLICATION GATE (rule 1, pre-registered, runs BEFORE evaluate; no trial is
spent if it fails): over the source's last years that our data covers,
2000-06-30 -> 2008-12-31, the same equal-weight L/S book's annualised mean
excess return must be POSITIVE and >= +3.06%/yr (half of the source's EW
+51bp/month x 12 = "rough size"). Otherwise "harness/data suspect", stop.
Caveat on record: the source's universe is all NYSE/AMEX/NASDAQ firms with
NYSE breakpoints; ours is the S&P 500 (large caps, usually smaller spreads).

PASS CRITERION (written before any run): replication gate met AND harness
verdict PASS with every world-class gate vs T-bills (99% confidence,
held-out last 30% positive and beating T-bills, Sharpe >= T-bills + 0.10,
DSR >= 0.95 at 5 trials, active t >= 3, 2x costs, >= 70% of variants beat
T-bills, FF5+Mom alpha t >= 2). A PASS goes to red team (Options team, per
the rotation, plus the lead) and then ONE vault test with its own header.
LEARNING CRITERION (shortlist): alpha t >= 2, or |corr| to the book <= 0.3
with a positive book Sharpe gain at 10% (portfolio desk, lead).

DATA-TIMING: the trade day is dates[i] (last close of June); the signal
reads dates[i-1]: ARY rows with public `date` <= dates[i-1], S&P 500
membership on dates[i-1]. px[.][i] only sets the drift base. Weights decided
at close i earn close i -> close i+1 (harness). A held name with no price
carries its last price (return 0, e.g. after delisting).
"""
import bisect
import importlib.util
import json
import sys
import time
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import research_bt as rb

_here = Path(__file__).resolve()
_spec = importlib.util.spec_from_file_location("accruals_core", _here.with_name("R-2026-11-09-ACCRUALS.py"))
acc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(acc)
ag = acc.ag                                       # members(), all_tickers(), fund(), _num()

ID = "R-2026-12-12-OPLEV"
START = "2000-01-01"
FAMILY = "operating-leverage"
TRIALS = 1 + 4
EXCLUDE = {"Financial Services"}
REPL = ("2000-06-30", "2008-12-31", 0.0306)

_raw_fetch = rb._sh_fetch


def _patient_fetch(table, params):
    """Sharadar call with back-off on HTTP 429."""
    for k in range(20):
        try:
            return _raw_fetch(table, params)
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            time.sleep(min(15 * (k + 1), 120))
    return _raw_fetch(table, params)


rb._sh_fetch = _patient_fetch


def op_lev(t, sd, rnd=True, max_age_m=18):
    """(cor + sgna [+ rnd]) / assets from the latest ARY row public <= sd, or None."""
    ds, rows = ag.fund(t)
    k = bisect.bisect_right(ds, sd) - 1
    if k < 0:
        return None
    r = rows[k]
    cd = (r.get("calendardate") or r["date"])[:10]
    if ag._months_between(cd, sd) > max_age_m:
        return None
    assets = ag._num(r.get("assets"))
    if not assets or assets <= 0:
        return None
    cost = sum(max(ag._num(r.get(f)) or 0.0, 0.0) for f in (("cor", "sgna", "rnd") if rnd else ("cor", "sgna")))
    return cost / assets if cost > 0 else None


def book(sd, i, px, q=0.20, within_sector=False, rnd=True):
    groups = {}
    for t in ag.members(sd):
        sec = acc.sector(t)
        if not sec or sec in EXCLUDE or t not in px or px[t][i - 1] is None or px[t][i] is None:
            continue
        x = op_lev(t, sd, rnd=rnd)
        if x is not None:
            groups.setdefault(sec if within_sector else "all", []).append((x, t))
    longs, shorts = [], []
    for xs in groups.values():
        if len(xs) < 10:
            continue
        xs.sort()
        n = max(1, int(round(len(xs) * q)))
        shorts += [t for _, t in xs[:n]]
        longs += [t for _, t in xs[-n:]]
    if len(longs) < 10 or len(shorts) < 10:
        return None
    w = {t: 1.0 / len(longs) for t in longs}
    for t in shorts:
        w[t] = w.get(t, 0.0) - 1.0 / len(shorts)
    return w


def make_weights(q=0.20, within_sector=False, rnd=True):
    st = {}

    def weights(i, dates, px):
        if i == 0:
            st.clear()
        if (i > 0 and i + 1 < len(dates) and dates[i + 1][:7] != dates[i][:7]
                and dates[i][5:7] == "06"):
            w = book(dates[i - 1], i, px, q, within_sector, rnd)
            if w:
                st["w"], st["base"] = w, {t: px[t][i] for t in w}
                st["last"] = dict(st["base"])
                return dict(w)
        if "w" not in st:
            return {}
        pos = {}
        for t, w0 in st["w"].items():
            p = px[t][i]
            if p is not None:
                st["last"][t] = p
            pos[t] = w0 * st["last"][t] / st["base"][t]
        nav = 1.0 + sum(pos[t] - st["w"][t] for t in pos)
        return {t: v / nav for t, v in pos.items()} if nav > 0 else {}
    return weights


weights = make_weights()
VARIANTS = {"within_sector": make_weights(within_sector=True), "q10": make_weights(q=0.10),
            "q30": make_weights(q=0.30), "no_rnd": make_weights(rnd=False)}


def replication(tickers):
    dates, px = rb.sharadar_prices(tickers, START)
    keep = sum(1 for d in dates if d <= REPL[1])
    dates, px = dates[:keep], {k: v[:keep] for k, v in px.items()}
    rb.PPY = rb.periods_per_year(dates)
    rf = rb.tbill(dates)
    rets, _ = rb.simulate(make_weights(), dates, px, rf, rb.COST_BPS["stocks"])
    k0 = next(k for k, d in enumerate(dates[1:]) if d > REPL[0])
    ex = [r - f for r, f in zip(rets[k0:], rf[1 + k0:])]
    ann = sum(ex) / len(ex) * rb.PPY
    return {"window": [dates[1 + k0], dates[-1]], "spread_ann": round(ann, 4),
            "t": round(rb.t_stat(ex), 2), "required": REPL[2], "replicated": ann >= REPL[2]}


if __name__ == "__main__":
    tick = ag.all_tickers(START)
    rep = replication(tick)
    print("REPLICATION", json.dumps(rep))
    if not rep["replicated"]:
        out = {"idea": ID, "verdict": "NOT RUN", "reason": "harness/data suspect: replication gate failed",
               "replication": rep, "trials": 0, "family": FAMILY}
        (rb.RESULTS / f"{ID}.json").write_text(json.dumps(out, indent=1))
        print(json.dumps(out))
        sys.exit(0)
    out = rb.evaluate(
        ID, weights, tick, None, start=START, asset_class="stocks", trials=TRIALS,
        family=FAMILY, variants=VARIANTS, source="sharadar",
        notes=("Novy-Marx operating leverage: OL = (cor + sgna + rnd) / assets, latest public ARY; PIT S&P 500 "
               "ex Financial Services; June; long top 20% / short bottom 20%, equal weight, +1/-1, drifting; "
               "signal day = day before trade; bench T-bills; variants within-sector, cut 10/30%, no R&D; "
               f"replication 2000-06..2008-12 spread {rep['spread_ann']} (t {rep['t']}) vs >= 0.0306"))
    out["replication"] = rep
    (rb.RESULTS / f"{ID}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in out if k != "equity"}, indent=1)[:6000])
