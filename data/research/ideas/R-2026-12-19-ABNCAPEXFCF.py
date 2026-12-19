"""R-2026-12-19-ABNCAPEXFCF — Stocks team, league round 6 (2026-12-19).
The source's own mechanism test for R-2026-12-19-ABNCAPEX: abnormal capital
investment among firms with the MOST investment discretion (high cash flow,
low debt — Jensen's free-cash-flow channel). Same family as ABNCAPEX
("abnormal-capex"); a variant row of I-2026-11-11-ABNCAPEX (new id, notes
say it varies ABNCAPEX by the source's discretion split).

CONDITIONAL (pre-registered): this script runs ONLY if
data/research/results/R-2026-12-19-ABNCAPEX.json exists and shows the
ABNCAPEX replication gate passed (replication.replicated true, verdict not
"NOT RUN"). It runs whatever ABNCAPEX's harness verdict was — the discretion
split is the source's central claim, not a rescue picked after seeing
ABNCAPEX's result — and the family trial count (5 + 5 = 10) carries the
cost. If ABNCAPEX did not replicate, this file exits with 0 trials.

SOURCE: Titman, S., K.C.J. Wei and F. Xie (2004), "Capital Investments and
Stock Returns", JFQA 39(4) 677-700 (NBER w9951). Published headline: the
negative CI/return relation "is shown to be stronger for firms that have
greater investment discretion, i.e., firms with higher cash flows and lower
debt ratios" (abstract). Size: high-cash-flow / low-debt firms' CI spread
about 0.461%/month (5.53%/yr) vs 0.168%/month for all firms, 1973-07..
1996-06. SOURCE CAVEAT: both figures are from a secondary summary (the
primary PDF returned HTTP 403 on 2026-12-19); the paper's exact cash-flow
and debt-ratio definitions were not verified — ours are proxies (below).
The lead should confirm the 0.461% figure before the first run and, if it
differs, change REPL's threshold to half of it here, before running.

RATIONALE (fixed before any run): over-investment needs the means (free
cash) and the freedom (no creditor discipline). If ABNCAPEX's spread is an
agency effect, it should be several times larger where both hold, and it
should NOT simply be the CMA factor (CMA does not condition on cash/debt).
If the spread is no larger here, the agency story fails in our data.

RULE (fixed before any run): identical to R-2026-12-19-ABNCAPEX (PIT S&P 500
ex Financial Services / Utilities / Real Estate; CI = CE(t-1)/mean(CE
t-2..t-4) - 1, CE = capex/revenue, latest public ARY; June; long lowest 20%
CI / short highest 20%, equal weight, +1/-1, drifting; first book 2001-06;
T-bills before), EXCEPT the sort runs only inside the discretion subsample:
  * among names with a computable CI, cash flow CF = ncfo / assets and
    leverage LEV = debt / assets from the same latest ARY row (proxies for
    the source's measures); keep names with CF ABOVE the cross-sectional
    median AND LEV BELOW the cross-sectional median (medians over the
    CI-eligible names on the signal day); >= 50 names required, else no new
    book that June (the old book keeps drifting; T-bills before the first).
  * Variants (4, same as ABNCAPEX): cut 10%; cut 30%; 2-year history;
    value-weighted legs.
  * Benchmark T-bills; 5bp/side; 2001-06 -> vault; strict bar + FF5+Mom.
    Family "abnormal-capex": trials = 5 (ABNCAPEX) + 1 + 4 = 10 (the harness
    also enforces this from trials.json).

REPLICATION GATE (pre-registered, before evaluate; no trial if it fails):
2001-06-29 -> 2011-06-30, equal-weight subsample L/S annualised mean excess
return >= +2.77%/yr (half of 0.461%/month x 12) AND the value-weighted twin
> 0. Otherwise "not replicated (nearest window, no overlap with 1973-96)",
stop, 0 trials.

PASS CRITERION (written before any run): replication gate met AND harness
verdict PASS with every world-class gate vs T-bills (99% confidence,
held-out last 30% positive and beating T-bills, Sharpe >= T-bills + 0.10,
DSR >= 0.95 at 10 trials, active t >= 3, 2x costs, >= 70% of variants beat
T-bills, FF5+Mom alpha t >= 2). A PASS goes to red team (Options team on
Stocks plus the lead), then ONE vault test for the family. LEARNING
CRITERION: the subsample's FF5+Mom alpha exceeds ABNCAPEX's by >= 2%/yr with
t >= 2 (the agency channel adds something CMA does not).

DATA-TIMING: as ABNCAPEX — the trade day is dates[i] (last close of June);
the signal reads dates[i-1]: ARY rows (capex, revenue, ncfo, debt, assets,
marketcap) with public `date` <= dates[i-1], S&P 500 membership on
dates[i-1]; the medians use only those rows. Nothing on or after the trade
day is read. Weights decided at close i earn close i -> close i+1.

RUN: python3 data/research/ideas/R-2026-12-19-ABNCAPEXFCF.py  (development
only; never vault=True from this file).
"""
import importlib.util
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import research_bt as rb

_here = Path(__file__).resolve()
_spec = importlib.util.spec_from_file_location("abncapex", _here.with_name("R-2026-12-19-ABNCAPEX.py"))
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)                    # also installs the 429 back-off
ag, acc = base.ag, base.acc

ID = "R-2026-12-19-ABNCAPEXFCF"
PARENT = "R-2026-12-19-ABNCAPEX"
START = base.START
FAMILY = base.FAMILY
TRIALS = 10
REPL = (base.REPL[0], base.REPL[1], 0.0277)       # half of 0.461%/month x 12


def _median(xs):
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def book(sd, i, px, q=0.20, hist=3, vw=False):
    rows = []
    for t in ag.members(sd):
        sec = acc.sector(t)
        if not sec or sec in base.EXCLUDE or t not in px or px[t][i - 1] is None or px[t][i] is None:
            continue
        chain = base.fy_chain(t, sd, 1 + hist)
        x = base.abn_ci(t, sd, hist)
        if not chain or x is None:
            continue
        r = chain[0]
        assets = ag._num(r.get("assets"))
        cfo, debt = ag._num(r.get("ncfo")), ag._num(r.get("debt"))
        if not assets or assets <= 0 or cfo is None or debt is None:
            continue
        if vw and (not x[1] or x[1] <= 0):
            continue
        rows.append((x[0], x[1] or 0.0, t, cfo / assets, debt / assets))
    if len(rows) < 100:
        return None
    cf_med, lev_med = _median([r[3] for r in rows]), _median([r[4] for r in rows])
    xs = sorted((ci, mc, t) for ci, mc, t, cf, lev in rows if cf > cf_med and lev < lev_med)
    if len(xs) < 50:
        return None
    n = max(1, int(round(len(xs) * q)))
    longs, shorts = xs[:n], xs[-n:]

    def leg(side, sign):
        if vw:
            tot = sum(mc for _, mc, _ in side)
            return {t: sign * mc / tot for _, mc, t in side}
        return {t: sign / len(side) for _, _, t in side}
    w = leg(longs, 1.0)
    for t, v in leg(shorts, -1.0).items():
        w[t] = w.get(t, 0.0) + v
    return w


def make_weights(q=0.20, hist=3, vw=False):
    st = {}

    def weights(i, dates, px):
        if i == 0:
            st.clear()
        if (i > 0 and i + 1 < len(dates) and dates[i + 1][:7] != dates[i][:7]
                and dates[i][5:7] == "06"):
            w = book(dates[i - 1], i, px, q, hist, vw)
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
VARIANTS = {"q10": make_weights(q=0.10), "q30": make_weights(q=0.30),
            "hist2": make_weights(hist=2), "vw": make_weights(vw=True)}


def replication(tickers):
    dates, px = rb.sharadar_prices(tickers, START)
    keep = sum(1 for d in dates if d <= REPL[1])
    dates, px = dates[:keep], {k: v[:keep] for k, v in px.items()}
    rb.PPY = rb.periods_per_year(dates)
    rf = rb.tbill(dates)
    base.REPL = REPL                               # _spread reads the window start from base.REPL
    ew, ew_t, d0 = base._spread(make_weights(), dates, px, rf)
    vw, vw_t, _ = base._spread(make_weights(vw=True), dates, px, rf)
    ok = ew >= REPL[2] and vw > 0
    return {"window": [d0, dates[-1]], "ew_spread_ann": round(ew, 4), "ew_t": round(ew_t, 2),
            "vw_spread_ann": round(vw, 4), "vw_t": round(vw_t, 2), "required_ew": REPL[2],
            "required_vw": "> 0", "replicated": ok,
            "note": "nearest well-covered window; the source ends 1996-06 (no overlap)"}


def _parent_ok():
    f = rb.RESULTS / f"{PARENT}.json"
    if not f.exists():
        return False, "parent result missing (run R-2026-12-19-ABNCAPEX first)"
    p = json.loads(f.read_text())
    rep = p.get("replication") or {}
    if p.get("verdict") == "NOT RUN" or not rep.get("replicated"):
        return False, "parent did not replicate"
    return True, p.get("verdict")


if __name__ == "__main__":
    ok, why = _parent_ok()
    if not ok:
        print(json.dumps({"idea": ID, "verdict": "NOT RUN", "reason": f"pre-registered condition: {why}",
                          "trials": 0, "family": FAMILY}))
        sys.exit(0)
    tick = base.all_tickers()
    rep = replication(tick)
    print("REPLICATION", json.dumps(rep))
    if not rep["replicated"]:
        out = {"idea": ID, "verdict": "NOT RUN",
               "reason": "replication gate failed (nearest window, no overlap with 1973-96)",
               "replication": rep, "trials": 0, "family": FAMILY, "parent_verdict": why}
        (rb.RESULTS / f"{ID}.json").write_text(json.dumps(out, indent=1))
        print(json.dumps(out))
        sys.exit(0)
    out = rb.evaluate(
        ID, weights, tick, None, start=START, asset_class="stocks", trials=TRIALS,
        family=FAMILY, variants=VARIANTS, source="sharadar",
        notes=("Titman-Wei-Xie abnormal capex inside the discretion subsample (ncfo/assets above median AND "
               "debt/assets below median, latest public ARY); otherwise as R-2026-12-19-ABNCAPEX; bench "
               "T-bills; variants cut 10/30%, 2-year history, value-weighted; replication "
               f"{rep['window'][0]}..{rep['window'][1]} EW {rep['ew_spread_ann']} (t {rep['ew_t']}) vs >= 0.0277, "
               f"VW {rep['vw_spread_ann']} (t {rep['vw_t']}) vs > 0; parent verdict {why}"))
    out["replication"] = rep
    out["parent_verdict"] = why
    (rb.RESULTS / f"{ID}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in out if k != "equity"}, indent=1)[:6000])
