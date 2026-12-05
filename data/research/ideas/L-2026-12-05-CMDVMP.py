"""L-2026-12-05-CMDVMP — Commodities team, league round 4 (2026-12-05), lab.
Volatility-managed broad commodities: DBC scaled by the inverse of its own
recent volatility (Moreira-Muir) — the commodity analogue of the shortlisted
VTSPYL (potential 5). Related queued row I-2026-11-08-VOLMGDCMD (Kang &
Kwon 2021, J. Futures Markets: volatility-managed commodity futures); that
row's source works on 1990s-2010s individual futures we cannot rebuild
(no back-adjusted futures, RESEARCH.md §7), so its headline cannot be
replicated on its own universe (rule 1) and this is run as a LAB idea on
the one broad, tradeable commodity ETF. The mechanism itself is replicated
in our harness (R-2026-11-21-DVOLMKT: Moreira-Muir on the French market
factor, 1/total-vol alpha 3.34%/yr, t 3.39).

RATIONALE (written before any run): commodity volatility clusters around
supply shocks and demand collapses (2008 H2, 2014-15 oil, March-April 2020),
and the high-volatility stretches are mostly crashes in which the index
does not earn more per unit of risk (DBC lost ~55% in 2008 H2 and ~40% in
2014-15 at double its normal volatility). Scaling down in those stretches
and up in calm ones should raise return per unit of risk and cut the worst
drop (KNOWLEDGE themes 1/10: crash protection is the repeatable product).
COUNTER-HYPOTHESIS: inflation surges (2021-22) are high-volatility AND
high-return for commodities, so the rule shrinks exactly the rallies the
asset is held for; vol management failed on BTC (BTCVMP, BTCDVMP) and on
credit (VTCREDIT).

RULE (fixed before any run):
  * Asset DBC (Invesco DB Commodity Index Tracking, listed 2006-02-06).
  * At the last close of each month (dates[i]): sigma = annualised standard
    deviation of DBC's 21 daily returns ending at close dates[i-1];
    target = the median of all previous month-end sigmas (expanding, at
    least 12; until then w = 1) — no full-sample information;
    w = min(1.5, target / sigma). Hold w x DBC for the next month, drifting;
    rest cash at T-bills; borrowing above 1x at T-bills + 0.50%/yr.
Benchmark DBC buy & hold. Costs 5bp per unit of turnover (commodities).
Period 2006-03-01 -> vault (2024-10-31); includes 2008, 2014-15, 2020, 2022.
Variants (4): vol window 42 and 63 days; cap 1.0 (never levered) and 2.0.
Family "cmd-vol-managed" (new) -> trials 5.

PASS CRITERION (written before any run): research_bt verdict PASS with
every world-class gate vs DBC (99% confidence, held-out win, Sharpe >= DBC
+ 0.10, DSR >= 0.95 at 5 trials, active t >= 3, beats DBC at 2x costs,
>= 70% of the 4 variants beat DBC). A PASS goes to a separate red team, then
ONE vault test (criterion written in this header first).
Learning criterion (shortlist, not a pass): Sharpe above DBC's AND worst
drop cut >= 30% (risk reducer), then a portfolio.marginal check vs the
commodity block CMDBOOK.

DATA-TIMING: the weight set at the close of dates[i] reads only DBC closes
dated <= dates[i-1] and earlier month-end sigmas; weights decided at close
i earn close i -> close i+1 and drift until the next month-end.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import research_bt as rb

ID = "L-2026-12-05-CMDVMP"
FAMILY = "cmd-vol-managed"
ASSET, BENCH = "DBC", "DBC"
START = "2006-03-01"
FIN = 0.005


def make(window=21, cap=1.5, min_hist=12):
    st = {}

    def weights(i, dates, px):
        if i == 0:
            st.clear()
            st["hist"] = []
        p = px[ASSET]
        month_end = i + 1 < len(dates) and dates[i + 1][:7] != dates[i][:7]
        if "w" not in st or month_end:
            rets, j = [], i - 1
            while j >= 1 and len(rets) < window:
                a, b = p[j - 1], p[j]
                if a and b:
                    rets.append(b / a - 1)
                j -= 1
            w = st.get("w", 1.0)
            if month_end and len(rets) >= window:
                m = sum(rets) / len(rets)
                sd = math.sqrt(sum((r - m) ** 2 for r in rets) / (len(rets) - 1)) * math.sqrt(252)
                h = st["hist"]
                if len(h) >= min_hist and sd > 0:
                    s = sorted(h)
                    n = len(s)
                    med = s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])
                    w = min(cap, med / sd)
                else:
                    w = 1.0
                h.append(sd)                 # this month's sigma joins the history AFTER use
            st["w"], st["w0"], st["base"] = w, w, p[i]
            return {ASSET: w}
        g = p[i] / st["base"] if st["base"] and p[i] else 1.0
        w0 = st["w0"]
        port = 1 + w0 * (g - 1)
        return {ASSET: w0 * g / port if port > 0 else 0.0}
    return weights


weights = make()
VARIANTS = {"win42": make(window=42), "win63": make(window=63),
            "cap10": make(cap=1.0), "cap20": make(cap=2.0)}


def exposure_stats():
    d, p = rb.prices([ASSET], START)
    keep = sum(1 for x in d if x < rb.VAULT_FROM)
    d, p = d[:keep], {k: v[:keep] for k, v in p.items()}
    fn, ws = make(), []
    for i in range(len(d) - 1):
        w = fn(i, d, p)[ASSET]
        if d[i + 1][:7] != d[i][:7]:
            ws.append((d[i][:7], round(w, 2)))
    x = [w for _, w in ws]
    return {"month_ends": len(x), "mean_w": round(sum(x) / len(x), 3), "min_w": min(x), "max_w": max(x),
            "w_2008_09_to_12": [w for m, w in ws if "2008-09" <= m <= "2008-12"],
            "w_2022_01_to_06": [w for m, w in ws if "2022-01" <= m <= "2022-06"]}


if __name__ == "__main__":
    ctl = exposure_stats()
    out = rb.evaluate(
        ID, weights, [ASSET], BENCH, start=START, asset_class="commodities", trials=5, family=FAMILY,
        variants=VARIANTS, fin_spread=FIN,
        notes=("Vol-managed DBC: month-end w = min(1.5, expanding median month-end sigma / 21d sigma to the "
               "previous close), drift in month, leverage at T-bills+0.50%; bench DBC; 5bp; variants window "
               "42/63, cap 1.0/2.0; family cmd-vol-managed trials 5; control " + json.dumps(ctl)))
    out["control_exposure"] = ctl
    print(json.dumps({k: out[k] for k in out if k != "equity"}, indent=1)[:5000])
