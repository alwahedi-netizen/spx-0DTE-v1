"""R-2026-12-19-AUCTIONLS — Bonds team, league round 6 (2026-12-19).
Promotes I-2026-11-14-AUCTIONLS (same trade; update that row, no second row).
Queued in KNOWLEDGE.md (December queues, rebuilt 2026-12-05, amended 12-12):
"AUCTIONLS only if restricted to the 2009+ monthly-auction era AND
pre-registered as vault-only".

*** VAULT-ONLY BY RULE. This script contains NO evaluate() call. ***
Development data 2009-2024 is already spent on this hypothesis: TLTSKIP7
(R-2026-12-12) found the weak first third of the month there, and its red
team tied it to the 2nd-week auction cycle. Any development "pass" of the
auction long-short would be in-sample. The only honest test left is the
sealed vault (2024-11-01 onward). Whether and when to open it is the
LEAD's decision. The vault call is specified below (VAULT_SPEC) but is
deliberately not written as code.

FAMILY WARNING (read before deciding): the family key is
R-2026-11-14-AUCTION, the SAME key TLTSKIP7 used. The vault opens once per
family (research_bt VaultUsedError). If AUCTIONLS takes the vault,
TLTSKIP7 (shortlist 3, +0.085 book Sharpe) can never take one, and vice
versa. Step 2 below prints which of the two the development data says is
the mechanism, and the expected vault power of each, so the lead can choose.

SOURCE: Lou, Yan & Zhang, "Anticipated and Repeated Shocks in Liquid
Markets", RFS 26(8) 2013
(https://econpapers.repec.org/RePEc:oup:rfinst:v:26:y:2013:i:8:p:1891-1912 ;
working paper https://www.fmg.ac.uk/sites/default/files/publications/DP684.pdf).
Practitioner confirmation: Robeco, "Quant chart: US Treasuries up for
auction" (2025-03): 10-year futures fall ~6bp into the auction and recover,
1983-2024.
PUBLISHED HEADLINE (Table II, 1980-01..2008-06): 10-year yield +1.57bp over
the 5 days before an auction and -2.00bp over the 5 days after (2-year
+2.53/-2.32, 5-year +2.67/-2.73). At IEF's ~7.5 duration that is about
-12bp of price before and +15bp after: a long-short spread of ~27bp per
auction cycle.
REPLICATION (rule 1): already done. R-2026-11-14-AUCTION step 1 reproduced
the LYZ signs and >= half the size on FRED CMT yields 1980-2008 (its
evaluate call only runs after that gate, and its result exists). It is not
repeated here. What is new is an ERA gate on the 2009+ monthly cycle.

HYPOTHESIS (written before any run): dealers cheapen duration between the
announcement and the auction of each 10-year note (originals AND reopenings,
a monthly 2nd-week cycle since 2009, clustered with the 3- and 30-year) and
the price recovers over the following week. Short IEF from the announcement
close to the auction close and long IEF for 5 trading days after earns both
legs of the LYZ pattern; flat (T-bills) otherwise. Benchmark T-bills.
COUNTER-HYPOTHESIS: the long-only post-auction leg alone already failed on
ETFs (R-2026-11-14-AUCTION: Sharpe 0.11 vs IEF 0.32, conf 16.9%); if the
edge is all in the pre-auction leg, the long leg only adds noise and cost.

RULE (fixed now; the rule the vault would test):
  * Calendar: FiscalData auctions_query, security_type Note,
    original_security_term "10-Year", not TIPS, not FRN (originals and
    reopenings). Each cycle = (announcemt_date, auction_date), each mapped to
    the first trading bar on or after it.
  * Weight decided at close i (earns close i -> close i+1):
      IEF +1.0 if auction_bar <= i < auction_bar + 5 (post leg; wins ties),
      IEF -1.0 if announce_bar <= i < auction_bar (pre leg),
      nothing (T-bills) otherwise.
  * Costs 3bp per unit of turnover (bonds): 4 units per cycle = 12bp/cycle.
  * No variants (a vault test has no neighbours to try; K=5 is the paper's).
  * Retail caveat: the harness credits T-bills on short proceeds; a Schwab
    account earns none, so the vault criterion below subtracts that.

STEP 1 — ERA GATE (descriptive, development data 2009-01-01 ..
2024-10-31, NO evaluate call, NO trial). Per 10-year auction cycle: IEF
excess return over T-bills in the pre window (announce close -> auction
close) and the post window (auction close -> 5 bars later).
GATE (written before any run): the 2009+ mean pre-window excess < 0 AND
the mean post-window excess > 0 AND the mean long-short spread (post - pre)
>= +13bp per cycle (half the paper's ~27bp: "sign and rough size").
If the gate fails the script prints "no vault request" and stops: the
hypothesis does not hold in the era we would be testing.

STEP 2 — MECHANISM HORSE RACE (descriptive, same window, no trial). Daily
excess returns of IEF and of TLT regressed on four dummies at once: pre
window, post window, trading days 1-7 of the month (TLTSKIP7's rule) and
the last 3 trading days (EOMTSY). Pre-registered reading: the auction
calendar is "the mechanism" if, on TLT, the pre-window coefficient is
negative and its |t| exceeds the days 1-7 coefficient's |t|. Otherwise the
calendar rule (TLTSKIP7) is the better description and the family's single
vault shot is better spent on TLTSKIP7 (lead's call).

STEP 3 — VAULT POWER (descriptive). From step 1's per-cycle NET spread
(after 12bp costs and the retail short haircut), the expected vault t =
mean/sd x sqrt(number of 10-year auctions since 2024-11-01, from the
calendar only) and the power of the t >= 1.0 bar below. Same for TLTSKIP7
(daily active return vs IEF, 2009-2024). Prints how many more cycles
AUCTIONLS needs for 50% / 80% power. Recommendation pre-registered: ask for
the vault only when expected power >= 50%; otherwise defer (the vault keeps
growing; a FAIL closes the family for good).

VAULT CRITERION (pre-registered now; the call itself is the lead's
decision and is NOT written): VAULT_SPEC below. One evaluate(vault=True)
over bars from rb.VAULT_FROM only (start=VAULT_FROM; the rule needs no
price history), bench T-bills. PASS iff BOTH
  (a) idea_cagr - bench_cagr > retail haircut, where haircut =
      bench_cagr x (share of vault bars held short), and
  (b) active_t >= 1.0 (daily return minus T-bills).
The harness's own verdict/DSR/99% gates are NOT the criterion (two years
cannot reach them); they are reported for information. A vault PASS is
weak evidence (one-sided ~84%) and would reach the owner only as a forward
paper candidate, labelled so. A FAIL spends family R-2026-11-14-AUCTION's
vault (TLTSKIP7 included). Trials if run: 16 = trials.json family count 10
(AUCTION 5 + TLTSKIP7 5) + KKLSEAS 5 (counted by TLTSKIP7) + 1.

DATA-TIMING: the rule reads only (1) the FiscalData auction calendar for
cycles whose announcement date is on or before dates[i] (Treasury publishes
the announcement at 11:00 ET, before that day's close; the auction result
at 13:00 ET, before the auction day's close), and (2) the exchange
calendar. No price on or after the trade day feeds a decision; weights set
at close i earn close i -> close i+1 (harness). Steps 1-3 read only
development bars (< VAULT_FROM); step 3 counts vault auctions from the
calendar (dates only, no prices). FRED is not used (it returned 403 from
the desk sandbox on 2026-12-19; Yahoo returned 429 that day - rerun
where the research cache can fetch).
"""
import bisect
import json
import math
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import research_bt as rb

ID = "R-2026-12-19-AUCTIONLS"
FAMILY = "R-2026-11-14-AUCTION"
TRIALS_IF_VAULT = 10 + 5 + 1
ASSET = "IEF"
K = 5
ERA_FROM = "2009-01-01"
COST = rb.COST_BPS["bonds"]
PAPER_SPREAD_BP = 27.0
GATE_SPREAD_BP = 13.0
T_BAR = 1.0
FISCAL = ("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/"
          "auctions_query?filter=security_type:eq:Note&fields=auction_date,announcemt_date,"
          "security_term,original_security_term,reopening,inflation_index_security,floating_rate"
          "&page[size]=10000&sort=auction_date")

VAULT_SPEC = {
    "status": "NOT WRITTEN AS CODE - the lead decides whether/when to open the vault",
    "call": ("rb.evaluate(ID, make(), [ASSET], None, start=rb.VAULT_FROM, asset_class='bonds', "
             "trials=TRIALS_IF_VAULT, family=FAMILY, vault=True, notes=...)"),
    "pass": "(a) idea_cagr - bench_cagr > bench_cagr * short_share(vault dates)  AND  (b) active_t >= 1.0",
    "judge": "judge(out, vault_dates) below",
    "family_effect": "spends the R-2026-11-14-AUCTION vault for TLTSKIP7 too",
}


def _today():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def note_auctions():
    """Every Treasury NOTE auction (FiscalData), cached per day (same query
    and cache file as R-2026-11-14-AUCTION)."""
    f = rb.CACHE / "fiscal_note_auctions.json"
    if f.exists():
        j = json.loads(f.read_text())
        if j.get("asof") == _today():
            return j["v"]
    j = json.loads(urllib.request.urlopen(FISCAL, timeout=90).read().decode())
    rows = j["data"]
    if len(rows) < int(j["meta"]["total-count"]):
        raise RuntimeError("FiscalData page truncated")
    rb.CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"asof": _today(), "v": rows}))
    return rows


def ten_year_cycles():
    """[(announce_date, auction_date)] for nominal 10-year notes (originals + reopenings)."""
    out = set()
    for r in note_auctions():
        if r.get("original_security_term") != "10-Year":
            continue
        if r.get("inflation_index_security") == "Yes" or r.get("floating_rate") == "Yes":
            continue
        a, u = r.get("announcemt_date"), r.get("auction_date")
        if a and u and a not in ("null",) and a <= u:
            out.add((a, u))
    return sorted(out, key=lambda x: x[1])


def cycle_bars(dates):
    """[(announce_bar, auction_bar)] on this calendar (first bar on/after each date)."""
    out = []
    for a, u in ten_year_cycles():
        ab, ub = bisect.bisect_left(dates, a), bisect.bisect_left(dates, u)
        if ub < len(dates) and ab < ub:
            out.append((ab, ub))
    return out


def make(k=K, short=True):
    cache = {}

    def weights(i, dates, px):
        if cache.get("n") != len(dates):
            cache["cyc"] = cycle_bars(dates)
            cache["ann"] = [a for a, _ in cache["cyc"]]
            cache["n"] = len(dates)
        cyc = cache["cyc"]
        p = bisect.bisect_right(cache["ann"], i) - 1      # latest cycle announced by close i
        if p < 0 or not px[ASSET][i]:
            return {}
        for q in (p, p - 1):                              # post leg wins ties
            if q >= 0 and cyc[q][1] <= i < cyc[q][1] + k:
                return {ASSET: 1.0}
        a, u = cyc[p]
        if short and a <= i < u:
            return {ASSET: -1.0}
        return {}
    return weights


weights = make()


# ── descriptive helpers (development bars only) ─────────────────────────────

def _ms(v):
    n = len(v)
    m = sum(v) / n
    s = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1)) if n > 1 else 0.0
    return m, s


def _stat(v):
    m, s = _ms(v)
    return {"mean_bp": round(m * 1e4, 2), "t": round(m / (s / math.sqrt(len(v))), 2) if s else None,
            "n": len(v), "share_pos": round(sum(1 for x in v if x > 0) / len(v), 3)}


def _phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def dev_data():
    d, p = rb.prices(["IEF", "TLT"], "2008-06-01")
    keep = sum(1 for x in d if x < rb.VAULT_FROM)
    d, p = d[:keep], {k: v[:keep] for k, v in p.items()}
    return d, p, rb.tbill(d)


def era_study(d, p, rf):
    """Step 1: per-cycle excess returns, 2009+ development window."""
    cyc = [(a, u) for a, u in cycle_bars(d) if d[u] >= ERA_FROM and u + K < len(d)]
    res = {}
    for sym in ("IEF", "TLT"):
        x = p[sym]
        pre, post, spread, net, net_retail = [], [], [], [], []
        for a, u in cyc:
            if not (x[a] and x[u] and x[u + K]):
                continue
            rf_pre, rf_post = sum(rf[a + 1:u + 1]), sum(rf[u + 1:u + K + 1])
            pr = x[u] / x[a] - 1 - rf_pre
            po = x[u + K] / x[u] - 1 - rf_post
            pre.append(pr)
            post.append(po)
            spread.append(po - pr)
            net.append(po - pr - 4 * COST / 1e4)
            net_retail.append(po - pr - 4 * COST / 1e4 - rf_pre)
        res[sym] = {"pre_excess": _stat(pre), "post_excess": _stat(post), "spread": _stat(spread),
                    "net_spread": _stat(net), "net_spread_retail": _stat(net_retail),
                    "_net_retail": net_retail}
    i = res["IEF"]
    res["window"] = [ERA_FROM, d[-1]]
    res["short_bars_per_cycle"] = round(sum(u - a for a, u in cyc) / max(len(cyc), 1), 2)
    res["gate_passed"] = bool(i["pre_excess"]["mean_bp"] < 0 and i["post_excess"]["mean_bp"] > 0
                              and i["spread"]["mean_bp"] >= GATE_SPREAD_BP)
    res["gate"] = f"IEF pre < 0, post > 0, spread >= {GATE_SPREAD_BP}bp (paper ~{PAPER_SPREAD_BP}bp)"
    return res


def _day_of_month(d):
    n, ln, run = [], {}, 0
    for i, x in enumerate(d):
        run = run + 1 if i and d[i - 1][:7] == x[:7] else 1
        n.append(run)
        ln[x[:7]] = run
    return n, [ln[x[:7]] for x in d]


def horse_race(d, p, rf):
    """Step 2: daily excess return on [pre, post, days 1-7, last 3] dummies, 2009+."""
    cyc = cycle_bars(d)
    pre_on, post_on = [0] * len(d), [0] * len(d)
    for a, u in cyc:
        for j in range(a, u):                 # interval close j -> close j+1
            if j + 1 < len(d):
                pre_on[j + 1] = 1
        for j in range(u, min(u + K, len(d) - 1)):
            post_on[j + 1] = 1
    n, ln = _day_of_month(d)
    lo = bisect.bisect_left(d, ERA_FROM)
    idx = [i for i in range(max(lo, 1), len(d))]
    d17 = [1 if n[i] <= 7 else 0 for i in idx]
    l3 = [1 if n[i] > ln[i] - 3 else 0 for i in idx]
    pr = [pre_on[i] for i in idx]
    po = [post_on[i] for i in idx]
    out = {"n_days": len(idx), "corr_pre_days1_7": round(rb._corr(pr, d17), 3)}
    for sym in ("IEF", "TLT"):
        x = p[sym]
        rows = [(i, k) for k, i in enumerate(idx) if x[i] and x[i - 1]]
        y = [x[i] / x[i - 1] - 1 - rf[i] for i, _ in rows]
        xs = [[col[k] for _, k in rows] for col in (pr, po, d17, l3)]
        b, t = rb.ols(y, xs)
        out[sym] = {name: {"bp_per_day": round(b[j + 1] * 1e4, 2), "t": round(t[j + 1], 2)}
                    for j, name in enumerate(("pre", "post", "days1_7", "last3"))}
    tl = out["TLT"]
    out["auction_is_mechanism"] = bool(tl["pre"]["bp_per_day"] < 0
                                       and abs(tl["pre"]["t"]) > abs(tl["days1_7"]["t"]))
    return out


def _vault_weekdays():
    d0 = date.fromisoformat(rb.VAULT_FROM)
    d1 = datetime.now(timezone.utc).date()
    return sum(1 for k in range((d1 - d0).days) if (d0 + timedelta(k)).weekday() < 5)


def vault_power(era, d, p, rf):
    """Step 3: expected vault t and power of the t >= 1.0 bar (calendar counts only)."""
    today = _today()
    n_v = sum(1 for _, u in ten_year_cycles() if rb.VAULT_FROM <= u <= today)
    m, s = _ms(era["IEF"]["_net_retail"])
    ratio = m / s if s else 0.0
    e_t = ratio * math.sqrt(n_v)
    need = (lambda z: math.ceil(((T_BAR + z) / ratio) ** 2) if ratio > 0 else None)
    # TLTSKIP7 (calendar rule) daily active vs IEF on the same development window
    n, _ = _day_of_month(d)
    lo = max(bisect.bisect_left(d, ERA_FROM), 1)
    act, prev_in = [], None
    for i in range(lo, len(d)):
        if not (p["TLT"][i] and p["TLT"][i - 1] and p["IEF"][i] and p["IEF"][i - 1]):
            continue
        on = n[i] > 7
        r = (p["TLT"][i] / p["TLT"][i - 1] - 1) if on else rf[i]
        if prev_in is not None and on != prev_in:
            r -= COST / 1e4
        prev_in = on
        act.append(r - (p["IEF"][i] / p["IEF"][i - 1] - 1))
    m2, s2 = _ms(act)
    days_v = int(_vault_weekdays() * 0.964)            # ~9 market holidays a year
    e_t2 = (m2 / s2) * math.sqrt(days_v) if s2 else 0.0
    return {"AUCTIONLS": {"vault_cycles_so_far": n_v, "net_retail_per_cycle_bp": round(m * 1e4, 2),
                          "expected_vault_t": round(e_t, 2), "power_t_ge_1": round(_phi(e_t - T_BAR), 2),
                          "cycles_for_50pct_power": need(0.0), "cycles_for_80pct_power": need(0.8416)},
            "TLTSKIP7": {"vault_days_approx": days_v, "dev_active_bp_per_day": round(m2 * 1e4, 3),
                         "expected_vault_t": round(e_t2, 2), "power_t_ge_1": round(_phi(e_t2 - T_BAR), 2)},
            "recommend_vault_now": bool(_phi(e_t - T_BAR) >= 0.5)}


def short_share(vault_dates):
    """Share of vault bars held short (calendar only)."""
    fn = make()
    held = [fn(i, vault_dates, {ASSET: [1.0] * len(vault_dates)}) for i in range(len(vault_dates) - 1)]
    return sum(1 for w in held if w.get(ASSET, 0) < 0) / max(len(held), 1)


def judge(out, vault_dates):
    """Apply the pre-registered vault criterion to an evaluate(vault=True) output."""
    haircut = out["bench_cagr"] * short_share(vault_dates)
    a = out["idea_cagr"] - out["bench_cagr"] > haircut
    b = out["active_t"] >= T_BAR
    return {"excess_cagr": round(out["idea_cagr"] - out["bench_cagr"], 4), "retail_haircut": round(haircut, 4),
            "a_excess_beats_haircut": a, "b_active_t_ge_1": b, "vault_verdict": "PASS" if a and b else "FAIL"}


if __name__ == "__main__":
    d, p, rf = dev_data()
    era = era_study(d, p, rf)
    print("STEP1_ERA_GATE", json.dumps({k: ({kk: vv for kk, vv in v.items() if not kk.startswith("_")}
                                             if isinstance(v, dict) else v) for k, v in era.items()}, indent=1))
    if not era["gate_passed"]:
        print(json.dumps({"idea": ID, "verdict": "NOT RUN", "reason": "era gate failed: the LYZ pattern does "
                          "not hold on IEF in the 2009+ monthly cycle - no vault request"}))
        sys.exit(0)
    hr = horse_race(d, p, rf)
    print("STEP2_HORSE_RACE", json.dumps(hr, indent=1))
    pw = vault_power(era, d, p, rf)
    print("STEP3_VAULT_POWER", json.dumps(pw, indent=1))
    print(json.dumps({"idea": ID, "status": "PRE-REGISTERED, VAULT-ONLY (no development evaluate; 0 trials)",
                      "family": FAMILY, "vault_spec": VAULT_SPEC,
                      "auction_is_mechanism": hr["auction_is_mechanism"],
                      "recommend_vault_now": pw["recommend_vault_now"]}, indent=1))
