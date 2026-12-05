"""L-2026-12-05-VTBOND — Bonds team, league round 4 (2026-12-05), lab.
Scripts the queued ledger row L-2026-11-07-VTBOND ("volatility-managed long
Treasuries", score 66, "script next run under the vault") on the tradeable
ETF instead of the mutual fund (theme 9: fund proxies are for history only,
never the verdict).

RATIONALE (written before any run): the shortlisted VTSPYL (potential 5)
shows that scaling the S&P 500 by the inverse of its recent volatility
improves the return per unit of risk, because equity volatility clusters
and high-volatility months do not pay proportionally more (Moreira & Muir,
"Volatility-Managed Portfolios", JF 72(4) 2017; replicated in our harness on
the French market factor in R-2026-11-21-DVOLMKT: 1/total-vol alpha 3.34%/yr
t 3.39). Bond volatility also clusters (1994, 2003, the 2013 taper, 2022).
If high-volatility bond months do not pay more, cutting exposure then and
levering calm months raises long-Treasury Sharpe.
COUNTER-HYPOTHESIS (stated up front): Treasuries are the flight-to-quality
asset — their high-volatility months (2008 Q4, March 2020) are often their
BEST months, the opposite of equities, so vol management may cut exactly
the hedge payoff. The cousin R-2026-11-11-VTCREDIT (vol-managed credit)
FAILED; Cederburg-O'Doherty-Wang-Yan (JFE 2020) find vol management rarely
survives out of sample outside the market factor.

RULE (fixed before any run; row's rule, ETF and financing made realistic):
  * Asset TLT (iShares 20+ Year Treasury, listed 2002-07-30).
  * At the last close of each month (dates[i]): sigma = annualised standard
    deviation of TLT's 21 daily returns ending at close dates[i-1]
    (sqrt(252)); w = min(2.0, 0.10 / sigma). Hold w x TLT for the next
    month, drifting with prices; the rest is cash at T-bills, or borrowed
    at T-bills + 0.50%/yr when w > 1 (fin_spread 0.005 — RATESLEV's
    financing; stricter than the row's "financed at T-bills").
  * Before 22 daily returns exist (first weeks): w = 1 (benchmark).
Benchmark TLT buy & hold. Costs 3bp per unit of turnover (bonds). Period
2002-08-01 -> vault (2024-10-31); includes 2008, 2013, 2020, 2022.
Variants (4, the row's): vol window 42 and 63 days; target 8% and 12%.
Family "L-2026-11-07-VTBOND" (new; 0 prior trials) -> trials 5.

PASS CRITERION (written before any run): research_bt verdict PASS with
every world-class gate vs TLT (99% confidence, held-out win, Sharpe >= TLT
+ 0.10, DSR >= 0.95 at 5 trials, active t >= 3, beats TLT at 2x costs,
>= 70% of the 4 variants beat TLT). A PASS goes to a separate red team,
then ONE vault test (criterion written in this header first).
Learning criterion (shortlist, not a pass): Sharpe >= TLT's AND worst drop
cut >= 30% (risk reducer), or positive active return in both halves.

DATA-TIMING: the weight set at the close of dates[i] reads only TLT closes
dated <= dates[i-1] (the 21 returns ending the day before the trade day);
weights decided at close i earn close i -> close i+1 and drift until the
next month-end. No bar on or after the trade day feeds the signal.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import research_bt as rb

ID = "L-2026-12-05-VTBOND"
FAMILY = "L-2026-11-07-VTBOND"
ASSET, BENCH = "TLT", "TLT"
START = "2002-08-01"
FIN = 0.005


def make(window=21, target=0.10, cap=2.0):
    st = {}

    def weights(i, dates, px):
        if i == 0:
            st.clear()
        p = px[ASSET]
        month_end = i + 1 < len(dates) and dates[i + 1][:7] != dates[i][:7]
        if "w" not in st or month_end:
            rets = []
            j = i - 1
            while j >= 1 and len(rets) < window:
                a, b = p[j - 1], p[j]
                if a and b:
                    rets.append(b / a - 1)
                j -= 1
            if len(rets) >= window and month_end:
                m = sum(rets) / len(rets)
                sd = math.sqrt(sum((r - m) ** 2 for r in rets) / (len(rets) - 1)) * math.sqrt(252)
                st["w"] = min(cap, target / sd) if sd > 0 else 1.0
            elif "w" not in st:
                st["w"] = 1.0
            st["base"] = p[i]
            st["w0"] = st["w"]
            return {ASSET: st["w"]}
        # drift: notional exposure moves with TLT relative to the whole book
        g = p[i] / st["base"] if st["base"] and p[i] else 1.0
        w0 = st["w0"]
        port = 1 + w0 * (g - 1)          # cash/borrowing return ignored inside the month (tiny)
        return {ASSET: w0 * g / port if port > 0 else 0.0}
    return weights


weights = make()
VARIANTS = {"win42": make(window=42), "win63": make(window=63),
            "tgt08": make(target=0.08), "tgt12": make(target=0.12)}


def exposure_stats():
    """Printed control (no evaluate call): average/min/max month-end weight."""
    d, p = rb.prices([ASSET], START)
    keep = sum(1 for x in d if x < rb.VAULT_FROM)
    d, p = d[:keep], {k: v[:keep] for k, v in p.items()}
    fn, ws = make(), []
    for i in range(len(d) - 1):
        w = fn(i, d, p)[ASSET]
        if i + 1 < len(d) and d[i + 1][:7] != d[i][:7]:
            ws.append(w)
    return {"month_ends": len(ws), "mean_w": round(sum(ws) / len(ws), 3),
            "min_w": round(min(ws), 3), "max_w": round(max(ws), 3),
            "share_levered": round(sum(w > 1 for w in ws) / len(ws), 3)}


if __name__ == "__main__":
    ctl = exposure_stats()
    out = rb.evaluate(
        ID, weights, [ASSET], BENCH, start=START, asset_class="bonds", trials=5, family=FAMILY,
        variants=VARIANTS, fin_spread=FIN,
        notes=("Vol-managed TLT: month-end w = min(2, 10%/21d realised vol to the previous close), drift "
               "in month, leverage at T-bills+0.50%; bench TLT; 3bp; variants window 42/63, target 8/12%; "
               "family L-2026-11-07-VTBOND trials 5; control " + json.dumps(ctl)))
    out["control_exposure"] = ctl
    print(json.dumps({k: out[k] for k in out if k != "equity"}, indent=1)[:5000])
