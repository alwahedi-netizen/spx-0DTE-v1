"""R-2026-12-12-TLTSKIP7 — Bonds team, league round 5 (2026-12-12).
Promotes I-2026-11-09-TLTSKIP7 (same rule; update that row's id/phase, no
second row). Queued in KNOWLEDGE.md (December queues, 2026-12-05): "cousin of
EOMTSY — run only as a calendar-sleeve add".

SOURCE: Quantified Strategies, "Long-term Treasuries calendar effects"
(https://quantifiedstrategies.substack.com/p/long-term-treasuries-calendar-effects,
2024-08-17) and CXO Advisory, "Predictable Monthly Pattern for TLT?"
(https://www.cxoadvisory.com/?p=45276, 2024-03-04). Headline as logged on
2026-11-09: TLT's average path within the month is U-shaped — weak over
the first third, strong after — so holding TLT except over the first 7
trading days beats holding it all month. Both sources are practitioner
backtests with the exact numbers paywalled; we do NOT have their figures,
so the replication gate below checks the SIGN only (rule 1 allows "sign and
rough size"; size is unknowable here and is stated as such).

RATIONALE (written before any run): two documented mechanisms load on the
first third of the month — (1) the Treasury auction cycle: 3/10/30-year
auctions sit in the 2nd week and dealers cheapen duration into them
(Lou-Yan-Zhang RFS 2013); (2) the month-end index-extension bid (EOMTSY,
TSYCAL) is in the LAST days. A rule that skips days 1-7 holds the whole
remainder, so it is the auction cycle + month-end in one simple calendar.
COUNTER-HYPOTHESIS (stated up front): our own AUCTION test (R-2026-11-14,
FAIL: 1.9%/yr vs IEF 3.5%, conf 16.9%) found the post-auction rebound too
small on ETFs; the month-end piece is family L-TSYCAL (vault spent, FAILED).
If both are weak, TLTSKIP7 is TLT at ~2/3 exposure and should lose to IEF
on Sharpe. Overlap with EOMTSY is disclosed: a printed control removes the
last 3 trading days to show what is left that is NOT the month-end effect.

RULE (fixed before any run; the row's rule):
  * Weight decided at close i (held close i -> close i+1): TLT 1.0 if bar
    i+1 is trading day >= 8 of its calendar month (SPY/TLT calendar), else
    nothing (T-bills).
  * Benchmark IEF buy & hold (as registered on 2026-11-09; TLT shown in the
    controls for context). Costs 3bp per unit of turnover (bonds).
  * Period 2002-08-01 (TLT listed 2002-07-30) -> vault (2024-10-31).
  * Variants (4, the row's): skip the first 5, 6, 8, 9 trading days.
  * Trials: the row asked to count this inside the AUCTION family (5 trials)
    and the seasonal family KKLSEAS (5 trials) -> trials = 5 + 5 + 1 + 4 = 15;
    family key R-2026-11-14-AUCTION (the harness keeps one key).

REPLICATION GATE (rule 1, runs before evaluate, no trial spent if it fails):
on TLT 2002-08-01 -> 2024-02-29 (the sources' era; both published in 2024),
the mean daily TLT return on trading days 1-7 of the month must be BELOW the
mean daily return on days >= 8 (sign of the published U-shape). If not, the
script prints "harness/data suspect" and stops.

PASS CRITERION (written before any run): research_bt verdict PASS with every
world-class gate vs IEF (99% confidence, held-out win, Sharpe >= IEF + 0.10,
DSR >= 0.95 at 15 trials, active t >= 3, beats IEF at 2x costs, >= 70% of
the 4 variants beat IEF). A PASS goes to a separate red team, then ONE vault
test (criterion to be written in its own header first).
LEARNING CRITERION (shortlist, not a pass): the lead's portfolio.marginal at
10% raises the book Sharpe (it is queued as a calendar-sleeve add), OR the
non-month-end control (days 8..N-3) earns more per day than days 1-7 with
t >= 2.

DATA-TIMING: the rule reads only the exchange calendar (which trading day
of the month bar i+1 is — known in advance from the published holiday
calendar); no price on or after the trade day feeds the decision. Weights
decided at close i earn close i -> close i+1 (harness).
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import research_bt as rb

ID = "R-2026-12-12-TLTSKIP7"
FAMILY = "R-2026-11-14-AUCTION"
TRIALS = 5 + 5 + 1 + 4
ASSET, BENCH = "TLT", "IEF"
START = "2002-08-01"
REPL_END = "2024-02-29"


def day_of_month(dates):
    """Trading-day number within its calendar month (1-based) and month length, per bar."""
    n, ln, run = [], {}, 0
    for i, d in enumerate(dates):
        run = run + 1 if i and dates[i - 1][:7] == d[:7] else 1
        n.append(run)
        ln[d[:7]] = run
    return n, [ln[d[:7]] for d in dates]


def make(skip=7):
    cache = {}

    def weights(i, dates, px):
        if "n" not in cache or cache.get("len") != len(dates):
            cache["n"], _ = day_of_month(dates)
            cache["len"] = len(dates)
        if i + 1 >= len(dates):
            return {}
        return {ASSET: 1.0} if cache["n"][i + 1] > skip and px[ASSET][i] else {}
    return weights


weights = make(7)
VARIANTS = {f"skip{k}": make(k) for k in (5, 6, 8, 9)}


def _ms(v):
    m = sum(v) / len(v)
    s = math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))
    return m, s


def _t2(a, b):
    ma, sa = _ms(a)
    mb, sb = _ms(b)
    return (ma - mb) / math.sqrt(sa ** 2 / len(a) + sb ** 2 / len(b))


def replication_and_controls():
    d, p = rb.prices([ASSET, BENCH], START)
    keep = sum(1 for x in d if x < rb.VAULT_FROM)
    d, p = d[:keep], {k: v[:keep] for k, v in p.items()}
    n, ln = day_of_month(d)
    r = [None] + [p[ASSET][i] / p[ASSET][i - 1] - 1 if p[ASSET][i] and p[ASSET][i - 1] else None
                  for i in range(1, len(d))]
    first, rest, rest_ex_eom, eom = [], [], [], []
    first_r, rest_r = [], []
    for i in range(1, len(d)):
        if r[i] is None:
            continue
        if n[i] <= 7:
            first.append(r[i])
            if d[i] <= REPL_END:
                first_r.append(r[i])
        else:
            rest.append(r[i])
            if d[i] <= REPL_END:
                rest_r.append(r[i])
            (eom if n[i] > ln[i] - 3 else rest_ex_eom).append(r[i])
    rep = {"window": [d[1], REPL_END], "mean_bp_days1_7": round(_ms(first_r)[0] * 1e4, 3),
           "mean_bp_days8plus": round(_ms(rest_r)[0] * 1e4, 3),
           "t_diff": round(_t2(rest_r, first_r), 2),
           "replicated": _ms(first_r)[0] < _ms(rest_r)[0]}
    ctl = {"dev_mean_bp_days1_7": round(_ms(first)[0] * 1e4, 3),
           "dev_mean_bp_days8_to_Nminus3": round(_ms(rest_ex_eom)[0] * 1e4, 3),
           "dev_mean_bp_last3": round(_ms(eom)[0] * 1e4, 3),
           "t_nonEOM_minus_days1_7": round(_t2(rest_ex_eom, first), 2),
           "n_days": [len(first), len(rest_ex_eom), len(eom)]}
    return rep, ctl


if __name__ == "__main__":
    rep, ctl = replication_and_controls()
    print("REPLICATION", json.dumps(rep))
    print("CONTROLS", json.dumps(ctl))
    if not rep["replicated"]:
        print(json.dumps({"idea": ID, "verdict": "NOT RUN", "reason": "harness/data suspect: replication gate failed"}))
        sys.exit(0)
    out = rb.evaluate(
        ID, weights, [ASSET], BENCH, start=START, asset_class="bonds", trials=TRIALS, family=FAMILY,
        variants=VARIANTS,
        notes=("TLT except the first 7 trading days of each month (T-bills then); bench IEF; 3bp; variants skip "
               "5/6/8/9; trials 15 (AUCTION 5 + KKLSEAS 5 + 5); replication " + json.dumps(rep)
               + "; controls " + json.dumps(ctl)))
    out["replication"], out["controls"] = rep, ctl
    print(json.dumps({k: out[k] for k in out if k != "equity"}, indent=1)[:5000])
