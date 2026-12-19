"""R-2026-12-19-GASRVP — Commodities team, league round of 2026-12-19
(December season, round 3). Promotes I-2026-11-10-GASRVP (same idea; update
that row's id/phase, no second row). Queued in KNOWLEDGE.md (December
queues, rebuilt 2026-12-05): "GASRVP (needs a sourced number)".

HYPOTHESIS: U.S. gasoline prices rise every spring (refinery maintenance,
the switch to more expensive summer-grade gasoline, the driving-season
build), so holding a front-month gasoline futures ETF (UGA) only in the
spring rise window earns that seasonal; out of the window the money sits in
T-bills.

SOURCE + PUBLISHED HEADLINE (the sourced number the queue asked for):
U.S. EIA, Today in Energy, 2013-04-22, "This year's gasoline price increase
not unusual" (https://www.eia.gov/todayinenergy/detail.php?id=10931), on
EIA's Weekly U.S. Regular Retail Gasoline price: "over the past 10 years,
prices increased by an average of 36% from their seasonal low to their
seasonal high"; the rise lasted on average nearly 19 weeks, "typically
starting in early January and ending in mid-May" (past 10 years), and 16
weeks, from early February to around Memorial Day (past 20 years).
Supporting: the 2026-11-10 row's Barchart seasonal study and EIA's
product-prices page (summer-grade switch).
CAVEATS (stated before any run): (1) the headline is RETAIL and measured
low-to-high, i.e. picked after the fact — it is not a trading return;
(2) UGA holds rolled front-month RBOB futures: the summer-grade premium is
already in the April+ contracts, so the curve may price the seasonal away
as roll cost (learnings row: "a seasonal visible in spot is not automatically
earnable in rolled futures"). This run tests exactly that.

RATIONALE (written before any run): the spring rise is physical and
recurrent (blend switch, maintenance, demand), so some of it should reach
the front contract between the blend roll and Memorial Day.
COUNTER-HYPOTHESIS: futures already price the season; the curve's
winter->summer spread is paid on UGA's mid-February roll into the April
contract, and shocks (2008, 2020, 2022) swamp a 16-event sample.

REPLICATION GATE (rule 1; runs before evaluate; no trial spent if it fails):
on EIA weekly U.S. regular retail gasoline (series EMM_EPMR_PTE_NUS_DPG,
EIA's history page), for each year Y in 2003..2012 (the article's "past 10
years"): low = lowest weekly price from Dec 1 (Y-1) to Mar 31 (Y); high =
highest weekly price from the low's week to Jun 30 (Y). The mean of
high/low - 1 must lie in [0.25, 0.47] (sign and rough size of the published
36%). Otherwise "harness/data suspect" -> stop.

RULE (fixed before any run; the source's 20-year window, made tradeable):
  * Hold 100% UGA (United States Gasoline Fund, listed 2008-02-28) from the
    close of the first trading day of February to the close of the last
    trading day before Memorial Day (last Monday of May); else T-bills.
    Weight at close i = UGA if dates[i] >= Feb 1 and dates[i+1] < Memorial
    Day of that year (the calendar only; no prices).
  * Benchmark UGA buy & hold (the row's). Costs 5bp per unit of turnover.
  * Period 2008-03-03 -> VAULT_FROM (development; first window 2009, 16
    windows 2009-2024; the harness seals the vault).
  * Variants (4, one edge moved at a time): start Jan 1 (the 10-year
    window); start the 2nd Friday of March (the row's rule, after UGA's
    winter->summer roll); end May 15 (the 10-year "mid-May"); end May 31.
  * Family "cmd-gasoline-seasonal" (new) -> trials 5.

PASS CRITERION (written before any run): research_bt verdict PASS with every
world-class gate vs UGA: >= 99% confidence, held-out win with positive
return, Sharpe >= UGA + 0.10, Deflated Sharpe >= 0.95 at 5 trials, active
t >= 3, beats UGA at 2x costs, >= 70% of the 4 neighbours beat UGA.
(Expected hard: 16 events.) A PASS goes to a separate red team, then ONE
vault test, criterion fixed now: the 2025 and 2026 windows' combined return
beats T-bills over the same days.
LEARNING CRITERION (printed, not a pass): over 2009-2024, UGA's window
return beats T-bills in >= 60% of years AND its mean window return is
>= 50% of the mean retail change over the same windows ("earnable share").
Below that, the lesson is that the curve pays the seasonal away.

DATA-TIMING: the rule reads only the exchange calendar (month/day of
dates[i] and dates[i+1]); no price or EIA value enters the rule. Weights
decided at close i earn close i -> close i+1 (harness). EIA retail data is
used only in the replication gate and the printed earnable-share control.
"""
import json
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import research_bt as rb

ID = "R-2026-12-19-GASRVP"
FAMILY = "cmd-gasoline-seasonal"
ASSET, BENCH = "UGA", "UGA"
START = "2008-03-03"
EIA = "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=EMM_EPMR_PTE_NUS_DPG&f=W"
UA = "curl/8.5.0"
MON = {m: k + 1 for k, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}


def eia_retail():
    """EIA weekly U.S. regular retail gasoline, {yyyy-mm-dd: $/gal}, cached per day."""
    f = rb.CACHE / "eia_EMM_EPMR_PTE_NUS_DPG.json"
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if f.exists():
        j = json.loads(f.read_text())
        if j.get("asof") == today:
            return j["v"]
    last = None
    for k in range(4):
        try:
            req = urllib.request.Request(EIA, headers={"User-Agent": UA})
            h = urllib.request.urlopen(req, timeout=60).read().decode("latin-1")
            break
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(15 * (k + 1))
    else:
        raise IOError(f"EIA: {last}")
    v = {}
    for row in re.findall(r"<tr>(.*?)</tr>", h, re.S):
        m = re.search(r"class='B6'>(?:&nbsp;)*(\d{4})-(\w{3})", row)
        if not m:
            continue
        y, mon = int(m.group(1)), MON[m.group(2)]
        for md, x in re.findall(r"class='B5'>([\d/]*)&nbsp;</td>\s*<td class='B3'>([\d.]*)", row):
            if md and x:
                mm, dd = map(int, md.split("/"))
                yy = y - 1 if (mon == 1 and mm == 12) else y
                v[f"{yy:04d}-{mm:02d}-{dd:02d}"] = float(x)
    if len(v) < 1000:
        raise IOError("EIA page parsed to too few rows")
    rb.CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"asof": today, "v": v}))
    return v


def memorial(y):
    d = date(y, 5, 31)
    while d.weekday() != 0:
        d -= timedelta(days=1)
    return d.isoformat()


def second_friday_march(y):
    d, n = date(y, 3, 1), 0
    while True:
        if d.weekday() == 4:
            n += 1
            if n == 2:
                return d.isoformat()
        d += timedelta(days=1)


def make(start="feb1", end="memorial"):
    def bounds(y):
        s = {"jan1": f"{y}-01-01", "feb1": f"{y}-02-01", "feb15": f"{y}-02-15",
             "mar2fri": second_friday_march(y)}[start]
        e = {"memorial": memorial(y), "may15": f"{y}-05-16", "may31": f"{y}-06-01"}[end]
        return s, e                          # hold while s <= dates[i] and dates[i+1] < e

    def weights(i, dates, px):
        if i + 1 >= len(dates):
            return {}
        s, e = bounds(int(dates[i][:4]))
        return {ASSET: 1.0} if (s <= dates[i] and dates[i + 1] < e and px[ASSET][i]) else {}
    weights.bounds = bounds
    return weights


weights = make()
VARIANTS = {"start_jan1": make(start="jan1"), "start_mar2fri": make(start="mar2fri"),
            "end_may15": make(end="may15"), "end_may31": make(end="may31")}


def replication(lo=2003, hi=2012):
    g = eia_retail()
    ds = sorted(g)
    per = {}
    for y in range(lo, hi + 1):
        win = [d for d in ds if f"{y - 1}-12-01" <= d <= f"{y}-03-31"]
        dlow = min(win, key=lambda d: g[d])
        after = [d for d in ds if dlow <= d <= f"{y}-06-30"]
        dhigh = max(after, key=lambda d: g[d])
        per[y] = {"low": [dlow, g[dlow]], "high": [dhigh, g[dhigh]], "rise": round(g[dhigh] / g[dlow] - 1, 4)}
    mean = sum(p["rise"] for p in per.values()) / len(per)
    return {"years": [lo, hi], "mean_low_to_high": round(mean, 4), "published": 0.36,
            "gate": "[0.25, 0.47]", "replicated": bool(0.25 <= mean <= 0.47), "by_year": per}


def earnable_share():
    """UGA vs retail vs T-bills over each development window (2009-2024)."""
    d, p = rb.prices([ASSET], START)
    keep = sum(1 for x in d if x < rb.VAULT_FROM)
    d, p = d[:keep], {k: v[:keep] for k, v in p.items()}
    rf = rb.tbill(d)
    g = eia_retail()
    gd = sorted(g)
    bounds = weights.bounds
    rows = {}
    for y in range(2009, 2025):
        s, e = bounds(y)
        idx = [i for i in range(len(d) - 1) if s <= d[i] and d[i + 1] < e]
        if not idx:
            continue
        i0, i1 = idx[0], idx[-1] + 1
        uga = p[ASSET][i1] / p[ASSET][i0] - 1
        tb = 1.0
        for i in idx:
            tb *= 1 + rf[i + 1]
        r0 = [x for x in gd if x <= d[i0]][-1]
        r1 = [x for x in gd if x <= d[i1]][-1]
        rows[y] = {"window": [d[i0], d[i1]], "uga": round(uga, 4), "tbill": round(tb - 1, 4),
                   "retail": round(g[r1] / g[r0] - 1, 4)}
    n = len(rows)
    beat = sum(1 for r in rows.values() if r["uga"] > r["tbill"]) / n
    mu = sum(r["uga"] for r in rows.values()) / n
    mr = sum(r["retail"] for r in rows.values()) / n
    share = mu / mr if mr else None
    return {"years": n, "share_beating_tbills": round(beat, 3), "mean_uga_window": round(mu, 4),
            "mean_retail_window": round(mr, 4), "earnable_share": None if share is None else round(share, 3),
            "learning_criterion_met": bool(beat >= 0.60 and share is not None and share >= 0.50),
            "by_year": rows}


if __name__ == "__main__":
    rep = replication()
    print("REPLICATION", json.dumps({k: rep[k] for k in rep if k != "by_year"}))
    if not rep["replicated"]:
        print(json.dumps({"idea": ID, "verdict": "NOT RUN", "reason": "harness/data suspect: replication gate failed"}))
        sys.exit(0)
    out = rb.evaluate(
        ID, weights, [ASSET], BENCH, start=START, asset_class="commodities", trials=5, family=FAMILY,
        variants=VARIANTS,
        notes=("UGA from the close of the first trading day of February to the last close before Memorial Day, "
               "else T-bills; bench UGA; 5bp; variants start Jan1/Mar 2nd Fri, end May15/May31; family "
               "cmd-gasoline-seasonal trials 5; EIA 2013-04-22 headline 36% low-to-high (retail); replication "
               + json.dumps({k: rep[k] for k in rep if k != "by_year"})))
    ctl = earnable_share()
    out["replication"], out["controls_earnable_share"] = rep, ctl
    (rb.RESULTS / f"{ID}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in out if k != "equity"}, indent=1)[:6000])
