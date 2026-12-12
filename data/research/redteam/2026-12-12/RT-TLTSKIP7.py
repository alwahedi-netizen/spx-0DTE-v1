"""Red team (Stocks team on Bonds, league round 5, 2026-12-12) of
R-2026-12-12-TLTSKIP7 (harness FAIL, near-miss: conf 98.4%, DSR 0.911, t 3.12).
Job: break it. No research_bt.evaluate call (no trial).

Checks (written before running):
 1. Dividends: TLT goes ex-dividend near the START of each month. Rebuild a
    total-return series from RAW closes + Yahoo dividend events and confirm
    the days 1-7 weakness is not an adjusted-close artefact.
 2. Exposure: compare the rule with TLT itself (Sharpe is scale-free) and with
    constant-exposure TLT at the rule's average exposure.
 3. Independent data and period: FRED DGS10 constant-maturity yields
    1962-01 .. 2002-07 (before TLT existed, never seen by the harness run):
    mean daily yield change on trading days 1-7 vs days >= 8, and vs days
    8..N-3 (ex month-end). Same sign as the ETF era = not an ETF-era fluke.
 4. Concentration: per-calendar-year active return vs IEF and vs TLT; share
    of the dev-window edge from the 10 best days; 2008-2011 share.
 5. Overlap with the spent month-end family: monthly correlation of the
    rule with the saved EOMTSY / TSYCAL series.
"""
import json
import math
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import research_bt as rb
import portfolio

sys.path.insert(0, str(ROOT / "data" / "research" / "ideas"))
import importlib.util
_s = importlib.util.spec_from_file_location("tlt7", ROOT / "data" / "research" / "ideas" / "R-2026-12-12-TLTSKIP7.py")
m = importlib.util.module_from_spec(_s)
_s.loader.exec_module(m)


def ms(v):
    mu = sum(v) / len(v)
    sd = math.sqrt(sum((x - mu) ** 2 for x in v) / (len(v) - 1))
    return mu, sd


def t2(a, b):
    (ma, sa), (mb, sb) = ms(a), ms(b)
    return (ma - mb) / math.sqrt(sa ** 2 / len(a) + sb ** 2 / len(b))


def raw_tlt():
    url = ("https://query2.finance.yahoo.com/v8/finance/chart/TLT?period1=1025000000"
           "&period2=1730419200&interval=1d&events=div,split")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    res = json.loads(urllib.request.urlopen(req, timeout=60).read())["chart"]["result"][0]
    ts = res["timestamp"]
    close = res["indicators"]["quote"][0]["close"]
    divs = {rb._bar_date(int(k)): v["amount"] for k, v in (res.get("events", {}).get("dividends") or {}).items()}
    d = [rb._bar_date(t) for t in ts]
    return d, close, divs


def main():
    out = {}
    # 1. dividends
    d, c, divs = raw_tlt()
    n, ln = m.day_of_month(d)
    tr, ex_day_n = [], []
    for i in range(1, len(d)):
        if c[i] and c[i - 1] and m.START <= d[i] < rb.VAULT_FROM:
            r = (c[i] + divs.get(d[i], 0.0)) / c[i - 1] - 1
            tr.append((n[i], ln[i], r))
            if d[i] in divs:
                ex_day_n.append(n[i])
    a = [r for k, L, r in tr if k <= 7]
    b = [r for k, L, r in tr if k > 7]
    pr_a = []
    for i in range(1, len(d)):
        if c[i] and c[i - 1] and m.START <= d[i] < rb.VAULT_FROM and n[i] <= 7:
            pr_a.append(c[i] / c[i - 1] - 1)
    out["1_dividends"] = {"ex_dates": len(ex_day_n),
                          "ex_date_trading_day_of_month_hist": {k: ex_day_n.count(k) for k in sorted(set(ex_day_n))},
                          "rawTR_mean_bp_days1_7": round(ms(a)[0] * 1e4, 3), "rawTR_mean_bp_days8plus": round(ms(b)[0] * 1e4, 3),
                          "rawTR_t": round(t2(b, a), 2), "price_only_mean_bp_days1_7": round(ms(pr_a)[0] * 1e4, 3)}
    # 2 + 4. exposure and concentration on the harness's own prices
    dd, px = rb.prices(["TLT", "IEF"], m.START)
    keep = sum(1 for x in dd if x < rb.VAULT_FROM)
    dd, px = dd[:keep], {k: v[:keep] for k, v in px.items()}
    rf = rb.tbill(dd)
    rets, _ = rb.simulate(m.weights, dd, px, rf, 3.0)
    tlt = rb.bench_returns("TLT", dd, px, rf)
    ief = rb.bench_returns("IEF", dd, px, rf)
    w = [1.0 if m.weights(i, dd, px) else 0.0 for i in range(len(dd) - 1)]
    avg_w = sum(w) / len(w)
    const = [avg_w * x + (1 - avg_w) * f for x, f in zip(tlt, rf[1:])]
    rf1 = rf[1:]
    out["2_exposure"] = {"avg_exposure": round(avg_w, 3),
                         "rule_sharpe": round(rb.sharpe(rets, rf1), 3), "tlt_sharpe": round(rb.sharpe(tlt, rf1), 3),
                         "ief_sharpe": round(rb.sharpe(ief, rf1), 3),
                         "rule_cagr": round(rb.cagr(rets), 4), "tlt_cagr": round(rb.cagr(tlt), 4),
                         "const_exposure_cagr": round(rb.cagr(const), 4),
                         "conf_vs_tlt": round(rb.sharpe_confidence(rets, tlt, rf1), 4),
                         "conf_vs_const": round(rb.sharpe_confidence(rets, const, rf1), 4),
                         "rule_maxdd": round(rb.max_dd(rets), 4), "tlt_maxdd": round(rb.max_dd(tlt), 4)}
    yrs = {}
    for x, r, bi, bt in zip(dd[1:], rets, ief, tlt):
        y = yrs.setdefault(x[:4], [1.0, 1.0, 1.0])
        y[0] *= 1 + r
        y[1] *= 1 + bi
        y[2] *= 1 + bt
    act = [r - bi for r, bi in zip(rets, ief)]
    top10 = sorted(act, reverse=True)[:10]
    sub = sum(a for x, a in zip(dd[1:], act) if "2008" <= x[:4] <= "2011")
    out["4_concentration"] = {
        "years_beating_ief": sum(1 for v in yrs.values() if v[0] > v[1]), "years": len(yrs),
        "years_beating_tlt": sum(1 for v in yrs.values() if v[0] > v[2]),
        "per_year_vs_ief": {k: round(v[0] - v[1], 4) for k, v in sorted(yrs.items())},
        "sum_active_vs_ief": round(sum(act), 4), "top10_days_share": round(sum(top10) / sum(act), 3),
        "2008_2011_share": round(sub / sum(act), 3)}
    # 3. FRED DGS10 1962-01 .. 2002-07 (independent data, pre-ETF)
    f = json.loads((rb.CACHE / "fred_DGS10.json").read_text())["v"]
    fd = sorted(k for k in f if f[k] is not None and k < "2002-08-01")
    fn, fln = m.day_of_month(fd)
    dy17, dy8, dy8x = [], [], []
    for i in range(1, len(fd)):
        dy = f[fd[i]] - f[fd[i - 1]]
        if fn[i] <= 7:
            dy17.append(dy)
        else:
            dy8.append(dy)
            if fn[i] <= fln[i] - 3:
                dy8x.append(dy)
    out["3_fred_dgs10_1962_2002"] = {"days": [len(dy17), len(dy8)],
                                     "mean_dy_bp_days1_7": round(ms(dy17)[0] * 100, 3),
                                     "mean_dy_bp_days8plus": round(ms(dy8)[0] * 100, 3),
                                     "mean_dy_bp_days8_to_Nminus3": round(ms(dy8x)[0] * 100, 3),
                                     "t_days1_7_minus_8plus": round(t2(dy17, dy8), 2),
                                     "t_days1_7_minus_8_to_Nminus3": round(t2(dy17, dy8x), 2),
                                     "same_sign_as_etf_era": bool(ms(dy17)[0] > ms(dy8)[0])}
    # 5. overlap with month-end series
    mon = portfolio.monthly(dd[1:], rets)
    ser = portfolio.load(["R-2026-11-07-EOMTSY", "L-2026-11-08-TSYCAL"])
    ov = {}
    for k, s in ser.items():
        mm = [x for x in mon if x in s]
        ov[k] = round(portfolio.correlation({"a": {x: mon[x] for x in mm}, "b": {x: s[x] for x in mm}})[("a", "b")], 2)
    out["5_corr_monthly"] = ov
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
