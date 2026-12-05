"""L-2026-12-05-STKBOOKEW — Stocks team, league round 4 (2026-12-05), lab.
The near-miss STKBOOK judged against EQUAL-WEIGHT S&P 500 instead of SPY.

WHY (KNOWLEDGE theme 29, round 1): L-2026-11-14-STKBOOK (four point-in-time
stock sleeves in equal parts: R&D intensity, quality-value, low net
issuance, cash profitability) cleared every gate vs SPY except deflated
Sharpe (0.947 at 55 trials; 99.99% confidence, active t 3.93, FF5+Mom alpha
3.3%/yr t 3.33), but its red team found about a third of its edge over SPY
is the equal-weight tilt (it holds equal-weighted and value-weighted
smaller names, SPY is cap-weighted). The open question the knowledge base
queued: "judge stock books against an equal-weight/SPY blend". This is the
deeper test of our best stocks block before anyone builds on it.

HYPOTHESIS (fixed before any run): STKBOOK's mispricing sleeves earn
something BEYOND owning the S&P 500 equal-weighted, i.e. it beats RSP
(Invesco S&P 500 Equal Weight ETF, a real, tradeable fund, fees included).
Counter-hypothesis (our prior after theme 29): most of the active return
vs SPY is the size/equal-weight tilt; against RSP the active t falls well
below 3 and the residual is the FF factors.

RULE: identical to L-2026-11-14-STKBOOK (imported, not re-written: same
four sleeves, same signal-day-before-trade-day timing, same equal parts,
same drop-one variants). Only changes:
  * benchmark RSP instead of SPY (Yahoo adjusted closes aligned onto the
    Sharadar stock calendar, as evaluate(source="sharadar") does for SPY);
  * warm-up / fallback holding = RSP instead of SPY (a sleeve with no book
    yet holds the benchmark, so the warm-up adds no active return);
  * start 2003-06-02 (RSP listed 2003-04-30; first full month after), so
    the period is 2003-06 -> vault (2024-10-31). 2008 and 2020 included.
Costs 5bp/side, strict bar + FF5+Mom factor-alpha gate (asset_class
stocks). Family "stk-composite": honest trials = STKBOOK's 55 + this run's
1 + 4 variants = 60.

PASS CRITERION (written before any run): research_bt verdict PASS with
every world-class gate vs RSP (99% confidence, held-out win, full-period
Sharpe >= RSP + 0.10, DSR >= 0.95 at 60 trials, active t >= 3, 2x costs,
>= 70% of the 4 drop-one books beat RSP, factor alpha t >= 2). A PASS goes
to a separate red team, then ONE vault test (the lead runs it, criterion
written first; never vault=True here).
Learning criterion (not a pass): active t vs RSP >= 2 AND factor alpha
t >= 2 = "edge beyond equal weight" (STKBOOK keeps potential 4); active t
vs RSP < 1 = "the edge is the equal-weight tilt" (potential drops to 3,
and the portfolio desk should use RSP, not STKBOOK, as the stock sleeve).

DATA-TIMING: as STKBOOK — each sleeve's trade day is dates[i] (last close
of June, or of the month for QV); its signal reads ARY/ART fundamentals
public <= dates[i-1], DAILY evebit/marketcap and membership of dates[i-1];
prices of dates[i] only drift the held book; weights decided at close i
earn close i -> close i+1. Nothing reads a bar on or after the trade day
for a signal. Delisted names return 0 from their last price.
"""
import importlib.util
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import research_bt as rb

_here = Path(__file__).resolve()
_spec = importlib.util.spec_from_file_location("stkbook_core", _here.with_name("L-2026-11-14-STKBOOK.py"))
sb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sb)

ID = "L-2026-12-05-STKBOOKEW"
BENCH = "RSP"
START = "2003-06-02"
FAMILY = "stk-composite"
TRIALS = 55 + 1 + 4

# warm-up / fallback holding = the benchmark (module globals read at call time)
sb.BENCH = BENCH
sb.rr.BENCH = BENCH
weights = sb.make_book()
VARIANTS = {f"drop_{n}": sb.make_book(tuple(k for k in sb.SLEEVES if k != n)) for n in sb.SLEEVES}

if __name__ == "__main__":
    out = rb.evaluate(
        ID, weights, sb.universe(), BENCH, start=START, asset_class="stocks", trials=TRIALS,
        family=FAMILY, variants=VARIANTS, source="sharadar",
        notes=("STKBOOK (L-2026-11-14) unchanged, judged vs RSP (equal-weight S&P 500 ETF) instead of SPY; "
               "warm-up holds RSP; 2003-06 -> vault; drop-one variants; trials 60 family stk-composite "
               "(theme 29: a third of STKBOOK's edge over SPY was the equal-weight tilt)"))
    print(json.dumps({k: out[k] for k in out if k != "equity"}, indent=1)[:6000])
