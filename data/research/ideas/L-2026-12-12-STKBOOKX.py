"""L-2026-12-12-STKBOOKX — Stocks team, league round 5 (2026-12-12), lab.
DESCRIPTIVE robustness read of the near-miss L-2026-11-14-STKBOOK without
the 2000-03 dot-com unwind. Queued in KNOWLEDGE.md (December queues):
"STKBOOK ex-2000-03 robustness (descriptive, 0 trials)". NOT a test: no
research_bt.evaluate call, no trial, no verdict — it only decides the
shortlist rating of an existing series.

WHY: round 4's red team (Options on STKBOOKEW) showed most of STKBOOK's
headline active t (3.93 vs SPY) comes from 2000-02..2003-06 (+16%/yr active,
t 3.47); on 2003-07..2024-10 it is +2.5%/yr, t 2.81 vs SPY (monthly). What
was never measured: does the book keep FACTOR ALPHA (FF5 + momentum) once
the dot-com years are removed? STKBOOK's shortlist case (potential 4) rests
on "alpha ~3%/yr t 3.4 net of the equal-weight tilt" from the full window.

INPUT: the saved monthly series data/research/series/L-2026-11-14-STKBOOK.json
(produced 2026-11-14, unchanged since); SPY monthly total return and T-bill
monthly return from research_bt; Ken French daily FF5 + momentum compounded
to calendar months. Window 2003-07 .. 2024-10 (vault excluded).

PRE-REGISTERED READING (written before any run): STKBOOK keeps potential 4
only if, on 2003-07..2024-10 monthly, (1) the FF5+Mom alpha t >= 2.0 AND
(2) the active return vs SPY is positive in BOTH halves of that window.
Otherwise its potential drops to 3 (still shortlisted; the reason is logged).
Reported, not judged: the same regression with an equal-weight-minus-SPY
factor is NOT possible here without RSP history before 2003-04, so the
window starts after RSP exists and adds (RSP - SPY) as a 7th factor in a
second, reported regression.

DATA-TIMING: descriptive on realised monthly returns; no signal is formed
here (STKBOOK's own sleeves read signals the day before each trade).
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import research_bt as rb
import portfolio

ID = "L-2026-12-12-STKBOOKX"
SRC = "L-2026-11-14-STKBOOK"
LO, HI = "2003-07", "2024-10"
NAMES = ("Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom")


def _monthly_px(dates, px):
    last = {}
    for d, x in zip(dates, px):
        if x:
            last[d[:7]] = x
    ms = sorted(last)
    return {ms[k]: last[ms[k]] / last[ms[k - 1]] - 1 for k in range(1, len(ms))}


def _monthly_daily(dates, rets):
    return portfolio.monthly(dates, rets)


def _t(x):
    m = sum(x) / len(x)
    s = math.sqrt(sum((a - m) ** 2 for a in x) / (len(x) - 1))
    return m / (s / math.sqrt(len(x)))


def main():
    book = portfolio.load([SRC])[SRC]
    d, p = rb.prices(["SPY", "RSP"], "1999-12-01")
    spy, rsp = _monthly_px(d, p["SPY"]), _monthly_px(d, p["RSP"])
    rf_d = rb.tbill(d)
    rf = _monthly_daily(d[1:], rf_d[1:])
    ff = rb.ff_factors()
    fdays = sorted(ff)
    fm = {}
    for k in NAMES:
        fm[k] = _monthly_daily(fdays, [ff[x].get(k, 0.0) for x in fdays])
    ms = [m for m in sorted(book) if LO <= m <= HI and m in spy and m in rf and all(m in fm[k] for k in NAMES)]
    act = [book[m] - spy[m] for m in ms]
    half = len(ms) // 2
    a1, a2 = act[:half], act[half:]
    y = [book[m] - rf[m] for m in ms]
    beta, ts = rb.ols(y, [[fm[k][m] for m in ms] for k in NAMES])
    ms7 = [m for m in ms if m in rsp]
    y7 = [book[m] - rf[m] for m in ms7]
    beta7, ts7 = rb.ols(y7, [[fm[k][m] for m in ms7] for k in NAMES] + [[rsp[m] - spy[m] for m in ms7]])
    blocks = {}
    for lo in ("2003-07", "2008-07", "2013-07", "2018-07"):
        hi = f"{int(lo[:4]) + 5}-06"
        b = [a for m, a in zip(ms, act) if lo <= m <= hi]
        if len(b) > 12:
            blocks[f"{lo}..{min(hi, HI)}"] = {"active_ann": round(sum(b) / len(b) * 12, 4), "t": round(_t(b), 2)}
    keep4 = ts[0] >= 2.0 and sum(a1) > 0 and sum(a2) > 0
    out = {"idea": ID, "descriptive": True, "trials": 0, "source_series": SRC,
           "window": [ms[0], ms[-1], len(ms)],
           "active_vs_spy_ann": round(sum(act) / len(act) * 12, 4), "active_t": round(_t(act), 2),
           "half1": {"months": [ms[0], ms[half - 1]], "active_ann": round(sum(a1) / len(a1) * 12, 4), "t": round(_t(a1), 2)},
           "half2": {"months": [ms[half], ms[-1]], "active_ann": round(sum(a2) / len(a2) * 12, 4), "t": round(_t(a2), 2)},
           "ff5mom_alpha_ann": round(beta[0] * 12, 4), "ff5mom_alpha_t": round(ts[0], 2),
           "ff5mom_loadings": {k: round(b, 2) for k, b in zip(NAMES, beta[1:])},
           "with_rsp_minus_spy": {"months": len(ms7), "alpha_ann": round(beta7[0] * 12, 4), "alpha_t": round(ts7[0], 2),
                                  "ew_loading": round(beta7[-1], 2), "ew_t": round(ts7[-1], 2)},
           "blocks_5y": blocks,
           "reading": "potential stays 4" if keep4 else "potential drops to 3",
           "verdict": "DESCRIPTIVE"}
    (rb.RESULTS / f"{ID}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
