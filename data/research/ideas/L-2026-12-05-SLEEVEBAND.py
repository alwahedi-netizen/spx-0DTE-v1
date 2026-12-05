"""L-2026-12-05-SLEEVEBAND — Crypto team, league round 4 (2026-12-05), lab.
Scripts the queued ledger row L-2026-11-11-SLEEVEBAND (score 67, "next
sleeve script"): threshold ("opportunistic") rebalancing of the 10% BTC
sleeve instead of the calendar.

WHY THIS ONE: themes 22/26 — every TIMING rule on the BTC sleeve failed to
beat the static sleeve (SLEEVETREND, SLEEVE10H, SLEEVEVOL, SLEEVEANNUAL,
SLEEVEBEST8); the open question is now only how to RUN the static sleeve.
R-2026-11-14-BITWISEREBAL replicated Bitwise's table (2014-2020: yearly
rebalancing 8.6%/yr Sharpe 0.71 > quarterly 0.54 > monthly 0.45) — slower
rebalancing let BTC's trends compound. A band is the standard practitioner
answer (Daryanani, "Opportunistic Rebalancing", Journal of Financial
Planning 2008): trade only when the sleeve drifts far, so it compounds
through an up-leg and buys only after a deep fall.
HYPOTHESIS (fixed before any run): a 5-15% band on the BTC weight beats the
monthly-rebalanced static sleeve (our paper lane BTC10) on Sharpe, with far
fewer trades. COUNTER-HYPOTHESIS: round-trip blow-offs (2017-18, 2021-22)
hit the 15% cap late, so the band gives back more than a monthly reset;
few band breaches = few independent observations (DSR/t unreachable).

RULE (fixed before any run):
  * Book = our paper lane BTC10: 54% VT / 36% BND / 10% BTC-USD (the row
    said 90% VBINX; BTC10 is the benchmark the league uses since theme 22,
    so the comparison isolates the rebalancing rule — stated deviation).
  * Every bar the holdings drift with prices (7-day calendar; VT/BND flat
    on weekends and US holidays).
  * On each US trading day (VT date) at the close: if the BTC weight as of
    the PREVIOUS bar's close is < 5% or > 15%, reset the whole book to
    54/36/10 at this close; otherwise trade nothing (VT/BND drift too).
  * The first bar invests at 54/36/10.
Benchmark: BTC10 static, rebalanced to 54/36/10 on the first US trading day
of every month (synthetic BENCH-BTC10M, built exactly as in
I-2026-11-28-SLEEVEBEST8 — imported, not re-written). Costs 25bp per unit
of turnover on every leg. Period 2014-09-17 -> vault (2024-10-31).
Variants (4): band 7.5-12.5%; band 3-20%; 5-15% checked only on the first
US trading day of each week; 5-15% checked only on the first US trading day
of each month. Family "btc-sleeve-band" (new) -> trials 5. No factor gate
(FF blind to BTC, red team 11-10).

PASS CRITERION (written before any run): research_bt verdict PASS with
every world-class gate vs BENCH-BTC10M (99% confidence, held-out win,
Sharpe >= bench + 0.10, DSR >= 0.95 at 5 trials, t >= 3, 2x costs, >= 70% of
the 4 variants beat the bench). A PASS goes to a separate red team, then
ONE vault test (criterion written in this header first).
Learning criterion (not a pass): Sharpe >= BTC10's with fewer than half its
turnover = "run the paper lane on a band" (an operations note for the
owner, not a research PASS).

DATA-TIMING: the band test at the close of bar i reads the BTC weight
drifted to the close of bar i-1 (prices dated <= i-1); the trade happens at
close i; weights decided at close i earn close i -> close i+1. The calendar
(US trading day or not, first day of week/month) is known in advance.
"""
import importlib.util
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import research_bt as rb

_here = Path(__file__).resolve()
_spec = importlib.util.spec_from_file_location("best8_core", _here.with_name("I-2026-11-28-SLEEVEBEST8.py"))
b8 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(b8)

ID = "L-2026-12-05-SLEEVEBAND"
FAMILY = "btc-sleeve-band"
EQ, BD, BTC = b8.EQ, b8.BD, b8.BTC
SYMS = b8.SYMS
TARGET = {EQ: 0.54, BD: 0.36, BTC: 0.10}
START, COST, BENCH = b8.START, b8.COST, b8.BENCH


def make(lo=0.05, hi=0.15, check="daily"):
    st = {}

    def weights(i, dates, px):
        d = dates[i]
        if i == 0:
            st.clear()
            st["w"], st["prev_btc"], st["wk"], st["m"] = dict(TARGET), TARGET[BTC], None, d[:7]
            st["trades"] = 0
            return dict(st["w"])
        st["prev_btc"] = st["w"].get(BTC, 0.0)          # BTC weight at close i-1
        st["w"] = b8.drift(st["w"], i, px)
        if d in b8.us_days():
            from datetime import date
            wk = date.fromisoformat(d).isocalendar()[:2]
            first_wk = wk != st["wk"]
            first_m = d[:7] != st["m"]
            st["wk"], st["m"] = wk, d[:7]
            due = (check == "daily" or (check == "weekly" and first_wk)
                   or (check == "monthly" and first_m))
            if due and not (lo <= st["prev_btc"] <= hi):
                st["w"] = dict(TARGET)
                st["trades"] += 1
        return dict(st["w"])
    weights.state = st
    return weights


weights = make()
VARIANTS = {"band75_125": make(0.075, 0.125), "band3_20": make(0.03, 0.20),
            "weekly": make(check="weekly"), "monthly": make(check="monthly")}


def control():
    """Printed (no evaluate call): number of band resets in development."""
    d, p = rb.prices(SYMS, START)
    keep = sum(1 for x in d if x < rb.VAULT_FROM)
    d, p = d[:keep], {k: v[:keep] for k, v in p.items()}
    out = {}
    for name, fn in [("base", make())] + [(k, v) for k, v in
                                          {"band75_125": make(0.075, 0.125), "band3_20": make(0.03, 0.20),
                                           "weekly": make(check="weekly"), "monthly": make(check="monthly")}.items()]:
        rets, turn = rb.simulate(fn, d, p, [0.0] * len(d), COST)
        out[name] = {"resets": fn.state["trades"], "turnover_total": round(turn, 2)}
    _, tb = rb.simulate(b8.make(()), d, p, [0.0] * len(d), COST)
    out["bench_btc10_turnover_total"] = round(tb, 2)
    return out


if __name__ == "__main__":
    ctl = control()
    print(json.dumps({"control": ctl}, indent=1))
    out = rb.evaluate(
        ID, weights, SYMS, bench=BENCH, start=START, asset_class="crypto", cost_bps=COST, trials=5,
        family=FAMILY, variants=VARIANTS, fetch=b8.fetch,
        notes=("BTC10 (54/36/10 VT/BND/BTC) rebalanced only when the BTC weight (previous close) leaves "
               "5-15%, checked each US day; bench BTC10 static monthly (BENCH-BTC10M); 25bp; variants "
               "7.5-12.5%, 3-20%, weekly check, monthly check; family btc-sleeve-band trials 5; control "
               + json.dumps(ctl)))
    out["control"] = ctl
    print(json.dumps({k: out[k] for k in out if k != "equity"}, indent=1)[:5000])
