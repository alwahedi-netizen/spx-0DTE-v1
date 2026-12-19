"""R-2026-12-19-ABNCAPEX — Stocks team, league round 6 (2026-12-19).
Abnormal capital investment (Titman-Wei-Xie 2004), the source's own
low-minus-high CI quintile construction, on the point-in-time S&P 500.
Promotes I-2026-11-11-ABNCAPEX (same mechanism; update that row's id/phase,
no second row). Queued in KNOWLEDGE.md (December queues, rebuilt 2026-12-05):
"next ABNCAPEX (expected CMA; replicate first)".

SOURCE: Titman, S., K.C.J. Wei and F. Xie (2004), "Capital Investments and
Stock Returns", JFQA 39(4) 677-700
(https://econpapers.repec.org/RePEc:cup:jfinqa:v:39:y:2004:i:04:p:677-700_00 ;
NBER w9951). Published headline: "Firms that substantially increase capital
investments subsequently achieve negative benchmark-adjusted returns"
(abstract), stronger for firms with high cash flow and low debt, and absent
in the 1984-89 hostile-takeover years. Size of the effect: low-CI minus
high-CI benchmark-adjusted (size / book-to-market / momentum) return of
about 0.17%/month (0.168%/month = 2.02%/yr), Jul 1973 - Jun 1996, all
NYSE/AMEX/NASDAQ industrial firms (ex financials, utilities, REITs), 58,880
firm-years; high-cash-flow / low-debt firms 0.461%/month.
SOURCE CAVEAT (on record): the primary PDF (NBER / Cambridge) returned HTTP
403 on 2026-12-19; the 0.168% and 0.461% figures come from a secondary
summary (tryvantage.co "Paper Trail #31"). The lead should confirm them from
the paper's Table 2/3 BEFORE the first run; if the paper's figure differs,
change REPL's threshold to half of it and say so here, before running.

RATIONALE (fixed before any run): managers with discretion over-invest
(empire building, Jensen 1986); investors under-react to the agency signal in
a capex jump, so firms that raise capex/sales well above their own recent
history under-perform and those that cut it out-perform. Lab context,
disclosed: the investment family on honest data is a known factor (ASSETGROW
alpha t 0.62 with CMA loading 0.79; NETISS, ACCRUALS t 1.0-1.5; theme 20).
The only new thing here is the firm's OWN history as the benchmark; the
factor-alpha gate (FF5 + Mom, incl. CMA) answers whether that adds anything.
Expected: CMA loading > 0 and alpha t < 2 -> FAIL. Tested because it is the
queued item and the one investment signal not yet measured.

REPLICATION — WHY IT CANNOT BE ON THE SOURCE'S PERIOD (checked 2026-12-19
with data-availability calls only, no returns computed): Sharadar SEP prices
start 1997-12-31, S&P 500 snapshots start 1998-03-31, ARY fundamentals start
with fiscal 1993 for early EDGAR filers only. A 4-year ARY chain (FY t-1 ..
t-4) exists for only ~40-50% of eligible members in the June 1998, 1999 and
2000 cohorts (40-name samples: 11/30, 13/31, 15/31) but ~85-95% from June
2001 on (33/36, 33/34, 34/34 in 2001, 2002, 2015) — so the first book is
June 2001 (a coverage choice made before any return was computed). The
source's sample ENDS June 1996, so there is NO overlap: the gate below is a
pre-registered check on the nearest window we have (an out-of-sample read of
the source, not a true replication). A gate failure cannot separate "harness/data suspect" from
"the effect decayed / is absent in large caps"; it is logged as both.
Universe caveat: the source uses all listed firms; ours is the S&P 500.

RULE (fixed before any run):
  * Universe: PIT S&P 500 members on the signal day, priced on the signal
    day and the trade day, EXCLUDING Sharadar sectors "Financial Services",
    "Utilities" and "Real Estate" (the source drops financials, utilities and
    REITs).
  * CE = capex / revenue from an ARY row (Sharadar capex is a negative cash
    flow: CE uses -capex, floored at 0; revenue must be > 0).
    CI = CE(FY t-1) / mean(CE(t-2), CE(t-3), CE(t-4)) - 1 (source eq. 1),
    where FY t-1 is the latest ARY row public on or before the signal day
    (calendardate <= 18 months old) and t-2..t-4 are the three prior fiscal-
    year rows (each 9-15 months before the next, as-reported, all public
    earlier). The 3-year mean must be > 0.
  * Each June (last close): LONG the lowest 20% by CI, SHORT the highest 20%,
    equal weight inside each leg, +1.0 / -1.0 of capital (short proceeds
    earn T-bills, harness fix 2); positions drift until the next June.
    Before the first June book (2001-06): T-bills.
  * Variants (robustness gate, 4): cut 10%; cut 30%; 2-year history
    (mean of t-2, t-3); value-weighted legs (ARY row `marketcap`).
  * Benchmark T-bills (market-neutral book); 5bp/side; 2001-06 -> vault;
    strict bar + FF5+Mom factor-alpha gate (asset_class "stocks").
    Development window 2001-06 -> vault (2024-11).
    Family "abnormal-capex" (new): trials = 1 + 4 = 5. Honesty note: if
    counted with the investment family (asset-growth 5, net-issuance 5,
    accruals 5) it would be 20.

REPLICATION GATE (rule 1, pre-registered, runs BEFORE evaluate; no trial is
spent if it fails): on 2001-06-29 -> 2011-06-30 (10 June cohorts, the
nearest well-covered window to the source), the equal-weight L/S book's annualised mean
excess return must be >= +1.01%/yr (half of 0.168%/month x 12, the "rough
size") AND the value-weighted twin's must be > 0 (sign). Otherwise "harness/
data suspect OR decayed (no period overlap)", stop, 0 trials.

PASS CRITERION (written before any run): replication gate met AND harness
verdict PASS with every world-class gate vs T-bills (99% confidence,
held-out last 30% positive and beating T-bills, Sharpe >= T-bills + 0.10,
DSR >= 0.95 at 5 trials, active t >= 3, 2x costs, >= 70% of variants beat
T-bills, FF5+Mom alpha t >= 2). A PASS goes to red team (Options team on
Stocks, per the rotation, plus the lead) and then ONE vault test with its
own header. LEARNING CRITERION (shortlist): alpha t >= 2 with CMA in the
regression, or |corr| to the book <= 0.3 with a positive book Sharpe gain at
10% (portfolio desk, lead).

DATA-TIMING: the trade day is dates[i] (last close of June); the signal
reads dates[i-1]: ARY rows with public `date` <= dates[i-1], S&P 500
membership on dates[i-1], sector from the tickers table (static label —
disclosed). px[.][i] only sets the drift base. Weights decided at close i
earn close i -> close i+1 (harness). Nothing on or after the trade day is
read. A held name with no price carries its last price (return 0, e.g.
after delisting).

RUN: python3 data/research/ideas/R-2026-12-19-ABNCAPEX.py  (development
only; never vault=True from this file).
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
ag = acc.ag                                       # members(), fund(), _num(), _months_between()

ID = "R-2026-12-19-ABNCAPEX"
START = "2001-06-01"                              # first June book 2001-06 (ARY 4-year coverage)
MEMBERS_FROM = START
FAMILY = "abnormal-capex"
TRIALS = 1 + 4
EXCLUDE = {"Financial Services", "Utilities", "Real Estate"}
REPL = ("2001-06-29", "2011-06-30", 0.0101)       # window, EW threshold (half of 0.168%/mo x 12)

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


def all_tickers():
    rows = ag.hist()
    t = set(ag.members(MEMBERS_FROM))
    t |= {r["ticker"] for r in rows if r["date"][:10] >= MEMBERS_FROM}
    return sorted(t)


def fy_chain(t, sd, n, max_age_m=18):
    """[latest ARY row public <= sd, then n-1 prior fiscal-year rows], or None."""
    ds, rows = ag.fund(t)
    k = bisect.bisect_right(ds, sd) - 1
    if k < 0:
        return None
    r = rows[k]
    cd = (r.get("calendardate") or r["date"])[:10]
    if ag._months_between(cd, sd) > max_age_m:
        return None
    chain = [r]
    for j in range(k - 1, -1, -1):
        if len(chain) == n:
            break
        cdj = (rows[j].get("calendardate") or rows[j]["date"])[:10]
        gap = ag._months_between(cdj, cd)
        if gap < 9:
            continue                               # same fiscal year (earlier filing)
        if gap > 15:
            return None                            # a missing year breaks the chain
        chain.append(rows[j])
        cd = cdj
    return chain if len(chain) == n else None


def _ce(r):
    capex, rev = ag._num(r.get("capex")), ag._num(r.get("revenue"))
    if capex is None or not rev or rev <= 0:
        return None
    return max(-capex, 0.0) / rev


def abn_ci(t, sd, hist=3):
    """(CI, marketcap) per Titman-Wei-Xie eq. 1, or None."""
    chain = fy_chain(t, sd, 1 + hist)
    if not chain:
        return None
    ces = [_ce(r) for r in chain]
    if any(c is None for c in ces):
        return None
    base = sum(ces[1:]) / hist
    if base <= 0:
        return None
    mc = ag._num(chain[0].get("marketcap"))
    return ces[0] / base - 1.0, mc


def book(sd, i, px, q=0.20, hist=3, vw=False):
    xs = []
    for t in ag.members(sd):
        sec = acc.sector(t)
        if not sec or sec in EXCLUDE or t not in px or px[t][i - 1] is None or px[t][i] is None:
            continue
        x = abn_ci(t, sd, hist)
        if x is None or (vw and (not x[1] or x[1] <= 0)):
            continue
        xs.append((x[0], x[1] or 0.0, t))
    if len(xs) < 50:
        return None
    xs.sort()                                      # lowest CI first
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


def _spread(fn, dates, px, rf):
    rets, _ = rb.simulate(fn, dates, px, rf, rb.COST_BPS["stocks"])
    k0 = next(k for k, d in enumerate(dates[1:]) if d > REPL[0])
    ex = [r - f for r, f in zip(rets[k0:], rf[1 + k0:])]
    return sum(ex) / len(ex) * rb.PPY, rb.t_stat(ex), dates[1 + k0]


def replication(tickers):
    dates, px = rb.sharadar_prices(tickers, START)
    keep = sum(1 for d in dates if d <= REPL[1])
    dates, px = dates[:keep], {k: v[:keep] for k, v in px.items()}
    rb.PPY = rb.periods_per_year(dates)
    rf = rb.tbill(dates)
    ew, ew_t, d0 = _spread(make_weights(), dates, px, rf)
    vw, vw_t, _ = _spread(make_weights(vw=True), dates, px, rf)
    ok = ew >= REPL[2] and vw > 0
    return {"window": [d0, dates[-1]], "ew_spread_ann": round(ew, 4), "ew_t": round(ew_t, 2),
            "vw_spread_ann": round(vw, 4), "vw_t": round(vw_t, 2), "required_ew": REPL[2],
            "required_vw": "> 0", "replicated": ok,
            "note": "nearest well-covered window; the source ends 1996-06, our 4-year ARY coverage starts 2001 (no overlap)"}


if __name__ == "__main__":
    tick = all_tickers()
    rep = replication(tick)
    print("REPLICATION", json.dumps(rep))
    if not rep["replicated"]:
        out = {"idea": ID, "verdict": "NOT RUN",
               "reason": "replication gate failed: harness/data suspect OR decayed (no overlap with 1973-96)",
               "replication": rep, "trials": 0, "family": FAMILY}
        (rb.RESULTS / f"{ID}.json").write_text(json.dumps(out, indent=1))
        print(json.dumps(out))
        sys.exit(0)
    out = rb.evaluate(
        ID, weights, tick, None, start=START, asset_class="stocks", trials=TRIALS,
        family=FAMILY, variants=VARIANTS, source="sharadar",
        notes=("Titman-Wei-Xie abnormal capex: CI = CE(t-1)/mean(CE t-2..t-4) - 1, CE = capex/revenue, "
               "latest public ARY; PIT S&P 500 ex Financial Services/Utilities/Real Estate; June; long lowest "
               "20% CI / short highest 20%, equal weight, +1/-1, drifting; signal day = day before trade; "
               "bench T-bills; variants cut 10/30%, 2-year history, value-weighted; replication "
               f"{rep['window'][0]}..{rep['window'][1]} EW {rep['ew_spread_ann']} (t {rep['ew_t']}) vs >= 0.0101, "
               f"VW {rep['vw_spread_ann']} (t {rep['vw_t']}) vs > 0"))
    out["replication"] = rep
    (rb.RESULTS / f"{ID}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in out if k != "equity"}, indent=1)[:6000])
