"""L-2026-12-12-FIXREV — FX team, league round 5 (2026-12-12), lab.
The REVERSED month-end fix rule, pre-registered as queued in KNOWLEDGE.md
(December queues: "FIXREV — the reversed fix rule, pre-registered, family
fx-fix-hedge, vault-only"; learnings row L-2026-12-05-FIXHEDGE: "pre-register
the reversed rule as a new family member and judge it on post-2026 data or
the vault only").

WHERE IT CAME FROM (honesty first): L-2026-12-05-FIXHEDGE tested Melvin &
Prins (J. Financial Markets 22, 2015) on daily closes and found the OPPOSITE
sign: on the month's last US trading day the dollar STRENGTHENS after
US-outperformance months and weakens after foreign-outperformance months
(basket minus UUP -18.4bp vs +19.9bp per event, two-sample t -2.94; all six
currencies, three sub-periods; placebo days null — red team by Commodities).
That sign was found ON THE DEVELOPMENT DATA. A development run of the
reversed rule is therefore NOT evidence: it is the mirror image of a result
already seen, and it will look strong by construction.
MECHANISM (the post-hoc reading, stated as a hypothesis): hedge-rebalancing
dollar flows are executed BEFORE and AT the 16:00 London fix (11:00 ET);
dealers pre-position and the price overshoots into the fix, then reverts
by the US close (Krohn, Mueller & Whelan document dollar moves before fixes
that reverse after). Daily US closes capture the reversal leg.

RULE (fixed before any run; FIXHEDGE's rule with the position flipped):
  * Trade day T-1 = the second-last US trading day of each month; position
    held close T-1 -> close T (T = the month's last US trading day, which
    contains the fix); T-bills on every other day.
  * Signal: SPY minus EFA total return month-to-date, from the previous
    month's last close to the close of T-2 (the day BEFORE the trade day).
  * rel > 0 (US outperformed) -> long UUP (dollar to STRENGTHEN);
    rel <= 0 -> long the equal-weight basket FXE FXB FXY FXA FXC FXF.
  * Benchmark T-bills. Costs 2bp per unit of turnover (fx).
  * Period 2007-03-01 (UUP listed 2007-02-20) -> vault (2024-10-31).
  * Variants (FIXHEDGE's four, flipped): two-day hold (from close T-2);
    euro only (FXE vs UUP); trade only when |rel| > 1%; hold through the
    first trading day of the next month (close T-1 -> close T+1).
  * Family "fx-fix-hedge" (5 trials spent by FIXHEDGE) -> trials 10.

STEP 1 — DEVELOPMENT RUN (required by RESEARCH.md §2b before a vault test;
expected to pass by construction, NOT evidence): research_bt verdict PASS
with every world-class gate vs T-bills (99% confidence, held-out win, Sharpe
>= T-bills + 0.10, DSR >= 0.95 at 10 trials, active t >= 3, 2x costs, >= 70%
of the 4 variants beat T-bills). A FAIL here ends the family (no vault).
STEP 2 — RED TEAM (separate check, Commodities team per the rotation, plus
the lead): look for data/timing errors in the vault-era CurrencyShares/UUP
data and for event concentration; the in-sample origin is NOT a break (it
is exactly why the vault decides).
STEP 3 — ONE VAULT TEST (only if steps 1-2 pass; script
L-2026-12-12-FIXREV-VAULT.py, same rule, same variants). VAULT CRITERION,
written now, before any vault data is seen:
  (a) on the vault stretch (2024-11-01 -> latest close), the strategy's
      total return beats T-bills' total return at 2bp costs, AND
  (b) the mean signed event return (the held leg, close T-1 -> close T,
      gross) over the vault month-ends is > 0, AND
  (c) at least 13 of the ~25 vault events are winners (a majority — guards
      against one or two big days carrying it).
  Failing any one -> FAIL, family fx-fix-hedge closed.
LEARNING CRITERION (printed control, not a gate): the development event
study must show the reversed effect (US-outperformance events: UUP minus
basket > 0, and foreign-outperformance events: basket minus UUP > 0) — a
consistency check that this script is FIXHEDGE flipped, nothing else.

DATA-TIMING: the signal reads SPY/EFA closes dated <= T-2 (strictly before
the trade day T-1); UUP and CurrencyShares are US-listed ETFs closing at
16:00 ET with SPY (no =X data; themes 30/39 do not apply). Weights decided
at close i earn close i -> close i+1.
"""
import importlib.util
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import research_bt as rb

_here = Path(__file__).resolve()
_spec = importlib.util.spec_from_file_location("fixhedge", _here.with_name("L-2026-12-05-FIXHEDGE.py"))
fh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fh)

ID = "L-2026-12-12-FIXREV"
FAMILY = "fx-fix-hedge"
START = fh.START
BASKET, USD = fh.BASKET, fh.USD
SYMS = fh.SYMS


def make(hold_from=1, hold_to=0, basket=tuple(BASKET), thr=0.0):
    """FIXHEDGE's calendar and signal; the held leg is flipped."""
    def weights(i, dates, px):
        if i < 3 or i + 1 >= len(dates):
            return {}
        for k in range(0, hold_from + hold_to):
            t = i + hold_from - k
            if t < 1 or t + 1 >= len(dates) or dates[t + 1][:7] == dates[t][:7]:
                continue
            i_trade = t - hold_from
            i_sig = i_trade - 1
            if i_sig < 1 or i_trade > i:
                continue
            r = fh.rel_mtd(dates, px, i_sig)
            if r is None or abs(r) <= thr:
                return {}
            if r > 0:
                return {USD: 1.0} if px[USD][i] else {}
            live = [s for s in basket if px[s][i]]
            return {s: 1.0 / len(live) for s in live} if live else {}
        return {}
    return weights


weights = make()
VARIANTS = {"hold2d": make(hold_from=2), "eur_only": make(basket=("FXE",)),
            "thr1pct": make(thr=0.01), "thru_tplus1": make(hold_to=1)}


def events(d, p, lo=None, hi=None):
    """Signed held-leg return per month-end event (close T-1 -> close T)."""
    out = []
    for t in range(3, len(d) - 1):
        if d[t + 1][:7] == d[t][:7]:
            continue
        if (lo and d[t] < lo) or (hi and d[t] >= hi):
            continue
        r = fh.rel_mtd(d, p, t - 2)
        if r is None:
            continue
        legs = [p[s][t] / p[s][t - 1] - 1 for s in BASKET if p[s][t] and p[s][t - 1]]
        if not legs or not (p[USD][t] and p[USD][t - 1]):
            continue
        basket_minus_usd = sum(legs) / len(legs) - (p[USD][t] / p[USD][t - 1] - 1)
        out.append((d[t], r > 0, -basket_minus_usd if r > 0 else basket_minus_usd))
    return out


def control():
    d, p = rb.prices(SYMS, START)
    keep = sum(1 for x in d if x < rb.VAULT_FROM)
    d, p = d[:keep], {k: v[:keep] for k, v in p.items()}
    ev = events(d, p)
    us = [x for _, u, x in ev if u]
    fo = [x for _, u, x in ev if not u]
    m = lambda v: sum(v) / len(v)
    return {"events": len(ev), "us_outperf_mean_bp": round(m(us) * 1e4, 2),
            "fx_outperf_mean_bp": round(m(fo) * 1e4, 2), "all_mean_bp": round(m([x for *_, x in ev]) * 1e4, 2),
            "winners": sum(1 for *_, x in ev if x > 0),
            "consistent_with_fixhedge_flipped": bool(m(us) > 0 and m(fo) > 0)}


if __name__ == "__main__":
    ctl = control()
    print(json.dumps({"control": ctl}, indent=1))
    out = rb.evaluate(
        ID, weights, SYMS, None, start=START, asset_class="fx", trials=10, family=FAMILY,
        variants=VARIANTS,
        notes=("REVERSED month-end fix rule (sign found in FIXHEDGE's development data; this run is not "
               "evidence): close T-1 -> close T on the month's last US day; SPY-EFA month-to-date (to T-2) "
               "> 0 -> UUP, else FX basket FXE/FXB/FXY/FXA/FXC/FXF; T-bills otherwise; 2bp; variants hold2d, "
               "eur_only, thr1pct, thru_tplus1; family fx-fix-hedge trials 10; control " + json.dumps(ctl)))
    out["control_event_study"] = ctl
    print(json.dumps({k: out[k] for k in out if k != "equity"}, indent=1)[:5000])
