"""L-2026-12-05-FIXHEDGE — FX team, league round 4 (2026-12-05), lab.
Month-end equity-hedge rebalancing flows and the dollar.

MECHANISM AND SOURCE: Melvin & Prins, "Equity hedging and exchange rates at
the London 4 p.m. fix", Journal of Financial Markets 22 (2015) 50-72
(https://doi.org/10.1016/j.finmar.2014.11.001). International equity
investors who hedge currency risk reset their hedges at the month-end
WM/Reuters 4 p.m. London fix. If US equities have outperformed foreign
equities during the month, foreign holders of US stocks are over-exposed to
the dollar and must sell MORE dollars forward, while US holders of foreign
stocks need to buy back fewer — net dollar selling into the fix; the reverse
when foreign markets outperform. As we read the source, the dollar indeed
tends to weaken (strengthen) around the month-end fix after US equities
out- (under-) perform. The source measures this INTRADAY around 16:00
London; our data is daily closes, so the published headline cannot be
replicated on its own terms (rule 1) — this is run as a LAB idea on the
daily, tradeable expression, and labelled so.

HYPOTHESIS (fixed before any run): on the last US trading day of each
month (the day of the fix, 11:00 ET), the dollar moves against the month's
equity winner: close-to-close from the second-last to the last trading day,
a basket of foreign currencies beats the dollar after a US-outperformance
month, and the dollar beats the basket after a foreign-outperformance
month. COUNTER-HYPOTHESIS: the flow is pre-positioned by dealers (fixing
reform after the 2013-15 scandal widened the fix window to 5 minutes and
spread execution), so nothing is left in daily closes; one day a month
cannot reach t >= 3 (theme 14). Related: CXO's month-end UUP test found
nothing (QENDUSD notes); FOMCDOL (round 3) showed calendar FX premia are
small and lumpy.

RULE (fixed before any run):
  * Trade day T-1 = the second-last US trading day of each month (SPY
    calendar); position held from close T-1 to close T (the last trading
    day, which contains the fix); T-bills on every other day.
  * Signal: month-to-date total return of SPY minus EFA (iShares MSCI EAFE)
    from the last close of the previous month to the close of T-2 (the day
    BEFORE the trade day).
  * rel > 0 (US outperformed) -> long the equal-weight basket FXE FXB FXY
    FXA FXC FXF (CurrencyShares: euro, pound, yen, Australian and Canadian
    dollar, franc); rel <= 0 -> long UUP (long-dollar index fund).
Benchmark T-bills. Costs 2bp per unit of turnover (fx; ~4bp per event in
and out). Period 2007-03-01 (UUP listed 2007-02-20) -> vault (2024-10-31).
Variants (4): two-day hold (from close T-2); euro only (FXE vs UUP);
trade only when |rel| > 1%; hold through the first trading day of the next
month (close T-1 -> close T+1). Family "fx-fix-hedge" (new) -> trials 5.

PASS CRITERION (written before any run): research_bt verdict PASS with
every world-class gate vs T-bills (99% confidence, held-out win, Sharpe >=
T-bills + 0.10, DSR >= 0.95 at 5 trials, t >= 3, 2x costs, >= 70% of the
4 variants beat T-bills). A PASS goes to a separate red team, then ONE
vault test (criterion written in this header first).
Learning criterion (printed control, not a gate): the event-day return of
(basket - UUP) is higher after US-outperformance months than after
foreign-outperformance months with a two-sample t >= 2 (the mechanism is
visible in daily data even if it cannot pay alone).

DATA-TIMING: the signal reads SPY/EFA closes dated <= T-2 (strictly before
the trade day T-1); CurrencyShares/UUP are US-listed ETFs closing at 16:00
ET with SPY (no =X data, so no start-of-day dating issue, themes 30/39).
Weights decided at close i earn close i -> close i+1.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import research_bt as rb

ID = "L-2026-12-05-FIXHEDGE"
FAMILY = "fx-fix-hedge"
START = "2007-03-01"
BASKET = ["FXE", "FXB", "FXY", "FXA", "FXC", "FXF"]
USD = "UUP"
EQ_US, EQ_FX = "SPY", "EFA"
SYMS = BASKET + [USD, EQ_US, EQ_FX]


def _last_idx_by_month(dates):
    """{YYYY-MM: [indices of US trading days]} on the SPY calendar (all dates here are US days)."""
    out = {}
    for i, d in enumerate(dates):
        out.setdefault(d[:7], []).append(i)
    return out


def rel_mtd(dates, px, i_sig):
    """SPY minus EFA total return from the previous month's last close to close i_sig."""
    m = dates[i_sig][:7]
    j = i_sig
    while j > 0 and dates[j - 1][:7] == m:
        j -= 1
    j0 = j - 1                       # last close of the previous month
    if j0 < 0:
        return None
    a1, b1, a2, b2 = px[EQ_US][j0], px[EQ_US][i_sig], px[EQ_FX][j0], px[EQ_FX][i_sig]
    if not all((a1, b1, a2, b2)):
        return None
    return (b1 / a1 - 1) - (b2 / a2 - 1)


def make(hold_from=1, hold_to=0, basket=tuple(BASKET), thr=0.0):
    """Position open from close T-hold_from to close T+hold_to, T = the month's
    last US trading day (hold_from 1 = from close T-1; hold_to 0 = exit at
    close T). Signal read at close T-hold_from-1 (before the trade day)."""
    def weights(i, dates, px):
        if i < 3 or i + 1 >= len(dates):
            return {}
        # the weight set at close i is held i -> i+1; it is live when
        # T - hold_from <= i < T + hold_to for a month-end T (calendar only)
        for k in range(0, hold_from + hold_to):
            t = i + hold_from - k
            if t < 1 or t + 1 >= len(dates) or dates[t + 1][:7] == dates[t][:7]:
                continue
            i_trade = t - hold_from              # first close of the position
            i_sig = i_trade - 1                  # signal read strictly before the trade day
            if i_sig < 1 or i_trade > i:
                continue
            r = rel_mtd(dates, px, i_sig)
            if r is None or abs(r) <= thr:
                return {}
            if r > 0:
                live = [s for s in basket if px[s][i]]
                return {s: 1.0 / len(live) for s in live} if live else {}
            return {USD: 1.0} if px[USD][i] else {}
        return {}
    return weights


weights = make()
VARIANTS = {"hold2d": make(hold_from=2), "eur_only": make(basket=("FXE",)),
            "thr1pct": make(thr=0.01), "thru_tplus1": make(hold_to=1)}


def control():
    """Event study (no evaluate call): event-day (T-1 -> T) return of basket minus UUP, by signal state."""
    d, p = rb.prices(SYMS, START)
    keep = sum(1 for x in d if x < rb.VAULT_FROM)
    d, p = d[:keep], {k: v[:keep] for k, v in p.items()}
    us, fo = [], []
    for t in range(3, len(d) - 1):
        if d[t + 1][:7] == d[t][:7]:
            continue
        r = rel_mtd(d, p, t - 2)
        if r is None:
            continue
        legs = [p[s][t] / p[s][t - 1] - 1 for s in BASKET if p[s][t] and p[s][t - 1]]
        if not legs or not (p[USD][t] and p[USD][t - 1]):
            continue
        x = sum(legs) / len(legs) - (p[USD][t] / p[USD][t - 1] - 1)
        (us if r > 0 else fo).append(x)

    def ms(v):
        m = sum(v) / len(v)
        s = math.sqrt(sum((a - m) ** 2 for a in v) / (len(v) - 1))
        return m, s
    mu, su = ms(us)
    mf, sf = ms(fo)
    t2 = (mu - mf) / math.sqrt(su ** 2 / len(us) + sf ** 2 / len(fo))
    return {"events_us_outperf": len(us), "mean_bp_us_outperf": round(mu * 1e4, 2),
            "events_fx_outperf": len(fo), "mean_bp_fx_outperf": round(mf * 1e4, 2),
            "diff_bp": round((mu - mf) * 1e4, 2), "t_two_sample": round(t2, 2),
            "learning_criterion_met": bool(t2 >= 2)}


if __name__ == "__main__":
    ctl = control()
    print(json.dumps({"control": ctl}, indent=1))
    out = rb.evaluate(
        ID, weights, SYMS, None, start=START, asset_class="fx", trials=5, family=FAMILY,
        variants=VARIANTS,
        notes=("Month-end fix hedge flow (Melvin-Prins 2015 mechanism, daily lab expression): close T-1 -> "
               "close T on the month's last US day; SPY-EFA month-to-date (to T-2) > 0 -> FX basket "
               "FXE/FXB/FXY/FXA/FXC/FXF, else UUP; T-bills otherwise; 2bp; variants hold2d, eur_only, "
               "thr1pct, thru_tplus1; family fx-fix-hedge trials 5; control " + json.dumps(ctl)))
    out["control_event_study"] = ctl
    print(json.dumps({k: out[k] for k in out if k != "equity"}, indent=1)[:5000])
