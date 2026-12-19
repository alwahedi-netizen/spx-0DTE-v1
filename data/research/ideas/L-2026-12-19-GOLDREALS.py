"""L-2026-12-19-GOLDREALS — Commodities team, league round of 2026-12-19
(December season, round 3), lab. Promotes L-2026-11-09-GOLDREALS (same idea;
update that row's id/phase, no second row). Queued in KNOWLEDGE.md
(December queues, rebuilt 2026-12-05): "GOLDREALS (73, lab, FRED DFII10
with a 1-day lag)".

HYPOTHESIS: gold earns its return when real interest rates are FALLING
(the opportunity cost of holding a zero-yield asset drops), so holding GLD
only while the 10-year real yield is below its own 10-month average, and
T-bills otherwise, should keep most of gold's return with a smaller worst
drop and a higher Sharpe than buy-and-hold GLD.

SOURCE (the lab's ingredient, replicated first): Erb & Harvey, "The Golden
Dilemma", Financial Analysts Journal 69(4) 2013 (NBER w18706,
https://www.nber.org/papers/w18706 ; author copy
https://people.duke.edu/~charvey/Research/Published_Papers/P113_The_golden_dilemma.pdf).
PUBLISHED HEADLINE: since TIPS began trading in 1997 the correlation between
the 10-year TIPS real yield and the real price of gold is -0.82 (as
summarised by CXO Advisory, https://www.cxoadvisory.com/?p=21042; Harvey's
own media file, Forbes 2013-08-08, quotes -0.82 too; one secondary summary
quotes -0.74 — the paper's own exhibit could not be fetched from this
environment, NBER returned 403). Second ingredient: DD-2026-11-TREND (the
10-month average as the trend rule). The paper itself is a LEVELS
relation; the timing rule below is ours (lab), so the replication gate
checks the levels link and the evaluate run tests whether real-yield TRENDS
are earnable.
WHY THE RULE CHANGED FROM THE 2026-11-09 ROW: the row used TIP's price vs
its 10-month SMA. TIP's price also carries the CPI accrual, so it mixes real
yields and inflation; DFII10 isolates the real yield (the queue's 12-05
rebuild). Same 10-month lookback, same neighbours (8/9/11/12) as the row.

RATIONALE (written before any run): real yields trend (Fed cycles last
years), so a real-yield downtrend at month-end tends to persist into the
next month, and gold's sensitivity to real yields (the source's -0.82) turns
that persistence into a gold timing signal. It also sidesteps gold's worst
spell in development data (2013 taper: real yields +100bp, GLD -28%).
COUNTER-HYPOTHESIS / KNOWN FAILURE (stated before the run): from 2022 gold
decoupled from real yields (central-bank buying): real yields rose ~250bp
2022-23 while gold held, then rallied. That sits inside the harness's
held-out last 30% (about 2018-12 -> 2024-10), so the held-out gate is
likely to fail and a PASS is unlikely; the earlier GOLDTSY (nominal IEF
momentum) failed the same way (held-out 0.60 vs 0.80). The run is worth one
trial because it closes the queue item, it is the only real-rate test the
lab has, and the learning criterion (risk reducer) is reachable. A central-
bank-demand gate (the row's suggested fix) is NOT possible point-in-time
with our data (WGC quarterly, revised) — logged, not attempted.

RULE (fixed before any run):
  * Real yield y(d) = 10-year TIPS constant-maturity yield, FRED DFII10
    (fredgraph.csv); fallback, if FRED refuses: the same 10-year point of
    the U.S. Treasury daily real yield curve (home.treasury.gov CSV, by
    year), which is where the H.15/FRED value comes from. The source used
    is written into the result notes.
  * At the last close of each month dates[i]: y_now = the latest y dated
    <= dates[i-1] (1 trading-day lag). Earlier month-end readings = the last
    y of each previous calendar month (all long public). SMA_n = mean of
    y_now and the previous n-1 month-end readings (n = 10).
  * If y_now < SMA_n (real yields trending DOWN) hold 100% GLD next month,
    else T-bills. Weights set at month-end only; held to the next month-end.
  * Benchmark GLD buy & hold. Costs 5bp per unit of turnover (commodities).
  * Period 2004-12-01 (first month-end after GLD listed 2004-11-18; DFII10
    starts 2003-01, so the 10-month average exists) -> VAULT_FROM
    (development, the harness seals the vault).
  * Variants (4, the row's): n = 8, 9, 11, 12.
  * FAMILY + TRIALS (honest count): this is a stated variation of
    R-2026-11-07-GOLDTSY ("falling rates -> hold gold"), so it joins family
    "gold-treasury-momentum" (5 counted) and declares trials = 21 (GOLDTSY's
    16 declared + this run's 5); the harness takes the larger count.

REPLICATION GATE (rule 1; runs before evaluate; no trial spent if it fails):
on monthly data 2003-01 .. 2012-12 (the paper's era where our TIPS data
exists; DFII10 starts 2003), the correlation between the month-end 10-year
real yield and the real gold price (Yahoo GC=F month-end close / FRED
CPIAUCSL of the same month) must be <= -0.60 (sign and rough size of the
published -0.82). Otherwise "harness/data suspect" -> stop.

PASS CRITERION (written before any run): research_bt verdict PASS with every
world-class gate vs GLD: >= 99% confidence, held-out win with positive
return, Sharpe >= GLD + 0.10, Deflated Sharpe >= 0.95 at >= 21 trials,
active t >= 3, beats GLD at 2x costs, >= 70% of the 4 neighbours beat GLD.
A PASS goes to a separate red team, then ONE vault test, whose criterion is
fixed now: over the vault window the rule's Sharpe >= GLD's and its return
is positive.
LEARNING CRITERION (shortlist, not a pass): worst drop cut >= 30% vs GLD
while keeping >= 80% of GLD's Sharpe (risk reducer) -> potential >= 3 and a
portfolio.marginal check vs the book and CMDBOOK.
PRINTED CONTROLS (descriptive, reported whatever the verdict): share of
months in gold; mean GLD monthly return in "falling" vs "rising" months,
split 2004-12..2021-12 and 2022-01..2024-10 (the decoupling); how many
month-end signals a 2-day lag would change.

DATA-TIMING: the weight set at the close of dates[i] reads real yields dated
<= dates[i-1] (Treasury posts the daily real yield curve the same evening,
after the close; H.15/FRED repost it the next business day at ~16:15 ET, so a
value dated dates[i-1] is public before the close of dates[i]) and no price.
Weights decided at close i earn close i -> close i+1 (harness). CPI and GC=F
are used only in the replication gate, never in the rule.
"""
import json
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import research_bt as rb

ID = "L-2026-12-19-GOLDREALS"
FAMILY = "gold-treasury-momentum"
TRIALS = 21
ASSET, BENCH = "GLD", "GLD"
START = "2004-12-01"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
TSY = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
       "daily-treasury-rates.csv/{y}/all?type=daily_treasury_real_yield_curve"
       "&field_tdr_date_value={y}&page&_format=csv")
UA = "curl/8.5.0"     # 2026-12-19: FRED refuses the default Python-urllib agent (403); a generic client name works
SOURCE_USED = {}


def _get(url, tries=4):
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            txt = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
            if "Access Denied" in txt[:500]:
                raise IOError("access denied")
            return txt
        except Exception as e:  # noqa: BLE001 — FRED rate-limits; back off and retry
            last = e
            time.sleep(15 * (k + 1))
    raise IOError(f"{url[:60]}...: {last}")


def _cached(name, loader):
    f = rb.CACHE / f"{name}.json"
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if f.exists():
        j = json.loads(f.read_text())
        if j.get("asof") == today:
            return j["v"]
    v = loader()
    rb.CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"asof": today, "v": v}))
    return v


def fred(sid):
    """FRED series as {date: float}, cached per day."""
    def load():
        v = {}
        for line in _get(FRED + sid).strip().splitlines()[1:]:
            d, x = line.split(",")[:2]
            if x not in ("", "."):
                v[d] = float(x)
        if not v:
            raise IOError(f"FRED {sid}: empty")
        return v
    return _cached(f"fred_{sid}", load)


def treasury_real10(first=2003, last=None):
    """10-year point of the Treasury daily real yield curve, {date: float}."""
    last = last or datetime.now(timezone.utc).year

    def load():
        v = {}
        for y in range(first, last + 1):
            rows = _get(TSY.format(y=y)).strip().splitlines()
            head = [h.strip('"') for h in rows[0].split(",")]
            c = head.index("10 YR")
            for line in rows[1:]:
                p = line.split(",")
                if len(p) > c and p[c] not in ("", "N/A"):
                    m, d, yy = p[0].split("/")
                    v[f"{yy}-{m}-{d}"] = float(p[c])
        return v
    return _cached("tsy_real10", load)


def real_yield():
    """DFII10 from FRED; the Treasury curve if FRED refuses (recorded)."""
    if "v" not in SOURCE_USED:
        try:
            SOURCE_USED["v"], SOURCE_USED["src"] = fred("DFII10"), "FRED DFII10"
        except Exception as e:  # noqa: BLE001
            SOURCE_USED["v"] = treasury_real10()
            SOURCE_USED["src"] = f"Treasury real yield curve 10Y (FRED failed: {str(e)[:60]})"
    return SOURCE_USED["v"]


def _month_last(series):
    """{yyyy-mm: last value of that calendar month}."""
    out = {}
    for d in sorted(series):
        out[d[:7]] = series[d]
    return out


def make(n=10, lag=1):
    st = {}

    def weights(i, dates, px):
        if i == 0:
            st.clear()
            ry = real_yield()
            st["days"] = sorted(ry)
            st["ry"] = ry
            st["mlast"] = _month_last(ry)
            st["months"] = sorted(st["mlast"])
        month_end = i + 1 < len(dates) and dates[i + 1][:7] != dates[i][:7]
        if month_end and i - lag >= 0:
            cut = dates[i - lag]
            days = st["days"]
            lo, hi = 0, len(days)                 # latest real-yield date <= cut
            while lo < hi:
                mid = (lo + hi) // 2
                if days[mid] <= cut:
                    lo = mid + 1
                else:
                    hi = mid
            if lo == 0:
                st["w"] = {}
                return st["w"]
            y_now = st["ry"][days[lo - 1]]
            prev = [st["mlast"][m] for m in st["months"] if m < dates[i][:7]][-(n - 1):]
            if len(prev) < n - 1:
                st["w"] = {}
            else:
                sma = (y_now + sum(prev)) / n
                st["w"] = {ASSET: 1.0} if (y_now < sma and px[ASSET][i]) else {}
            st.setdefault("log", []).append((dates[i], round(y_now, 3), bool(st["w"])))
        return st.get("w", {})
    weights.state = st
    return weights


weights = make()
VARIANTS = {"sma8": make(8), "sma9": make(9), "sma11": make(11), "sma12": make(12)}


def _monthly_last_px(dates, col):
    out = {}
    for d, x in zip(dates, col):
        if x:
            out[d[:7]] = x
    return out


def _corr(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    return cov / (va * vb) ** 0.5


def replication(lo="2003-01", hi="2012-12"):
    ry = _month_last(real_yield())
    cpi = {d[:7]: x for d, x in fred("CPIAUCSL").items()}
    d, p = rb.prices(["GC=F"], "2000-01-01")
    gold = _monthly_last_px(d, p["GC=F"])
    ms = [m for m in sorted(ry) if lo <= m <= hi and m in cpi and m in gold]
    r = _corr([ry[m] for m in ms], [gold[m] / cpi[m] for m in ms])
    return {"months": [ms[0], ms[-1], len(ms)], "corr_real_yield_vs_real_gold": round(r, 3),
            "published": -0.82, "gate": "<= -0.60", "replicated": bool(r <= -0.60),
            "real_yield_source": SOURCE_USED.get("src")}


def controls():
    d, p = rb.prices([ASSET], START)
    keep = sum(1 for x in d if x < rb.VAULT_FROM)
    d, p = d[:keep], {k: v[:keep] for k, v in p.items()}
    out = {}
    for lag in (1, 2):
        fn = make(lag=lag)
        for i in range(len(d) - 1):
            fn(i, d, p)
        out[lag] = fn.state.get("log", [])
    log1 = out[1]
    flips = sum(1 for a, b in zip(out[1], out[2]) if a[2] != b[2])
    gm = _monthly_last_px(d, p[ASSET])
    ms = sorted(gm)
    nxt = {ms[k - 1]: gm[ms[k]] / gm[ms[k - 1]] - 1 for k in range(1, len(ms))}
    res = {"month_ends": len(log1), "share_in_gold": round(sum(x[2] for x in log1) / len(log1), 3),
           "lag2_signal_changes": flips}
    for name, a, b in (("2004-12..2021-12", "2004-12", "2021-12"), ("2022-01..2024-10", "2022-01", "2024-10")):
        fall = [nxt[x[0][:7]] for x in log1 if a <= x[0][:7] <= b and x[2] and x[0][:7] in nxt]
        rise = [nxt[x[0][:7]] for x in log1 if a <= x[0][:7] <= b and not x[2] and x[0][:7] in nxt]
        res[name] = {"falling_n": len(fall), "falling_mean_gld": round(sum(fall) / len(fall), 4) if fall else None,
                     "rising_n": len(rise), "rising_mean_gld": round(sum(rise) / len(rise), 4) if rise else None}
    return res


if __name__ == "__main__":
    rep = replication()
    print("REPLICATION", json.dumps(rep))
    if not rep["replicated"]:
        print(json.dumps({"idea": ID, "verdict": "NOT RUN", "reason": "harness/data suspect: replication gate failed"}))
        sys.exit(0)
    out = rb.evaluate(
        ID, weights, [ASSET], BENCH, start=START, asset_class="commodities", trials=TRIALS, family=FAMILY,
        variants=VARIANTS,
        notes=("GLD next month only if the 10y real yield (1-day lag) is below its 10-month average, else "
               "T-bills; bench GLD; 5bp; variants SMA 8/9/11/12; family gold-treasury-momentum (varies GOLDTSY), "
               "trials 21; real yields: " + str(SOURCE_USED.get("src")) + "; replication " + json.dumps(rep)))
    ctl = controls()
    out["replication"], out["controls"] = rep, ctl
    lc = (out["idea_maxdd"] >= 0.7 * out["bench_maxdd"] and out["idea_sharpe"] >= 0.8 * out["bench_sharpe"])
    out["learning_criterion_risk_reducer"] = bool(lc)
    (rb.RESULTS / f"{ID}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in out if k != "equity"}, indent=1)[:6000])
