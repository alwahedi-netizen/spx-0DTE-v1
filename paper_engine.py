"""
paper_engine.py — METF + Band Condor paper-mode signal logger
=============================================================
Signal generation + journaling ONLY. No order routing, paper or live — the
human executes in thinkorswim paperMoney and back-fills actual fills with
`fill`. GEX sign is recorded as a tag, never used as an entry condition.

CLI (the spec's `engine paper ...`):
    python3 paper_engine.py run             # full-day loop, idempotent
    python3 paper_engine.py status          # open positions, risk used vs budget
    python3 paper_engine.py fill <position_id> --credit 1.45 --exit 0.00 --note "..."
    python3 paper_engine.py report --weeks 1

Rules implemented (paper_config.yaml holds the one fixed config):
- METF: at each slot, EMA(20/40) on 1-min SPX decides the side (fast>slow ->
  sell PUT vertical below, else CALL vertical above); strikes picked by
  credit (furthest OTM with credit >= target), stop at credit*(1+multiple),
  hold to expiry.
- Band condor: 10:30 expected move = ATM straddle mid * em_factor, rounded
  out to 5s; skew inside [lo,hi] -> iron condor at the band edges, outside
  -> single vertical on the cushioned side. Stop per side = total credit
  collected (single vertical: its credit x2). TP each short at 0.05.
- Every position is tracked ~1/min 09:35-16:00, stopped/TP'd from chain
  mids, and settled at intrinsic vs the 16:00 SPX print. 16:05 writes band
  containment for tomorrow's sizing.

All schedule times are America/New_York; timestamps are ET ISO-8601 with
offset. Pure logic lives in module-level functions with no network imports so
tests_paper.py runs offline; all Schwab I/O goes through paper_data.py.
"""

import argparse
import math
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import paper_store as st

ET = ZoneInfo("America/New_York")
BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "paper_config.yaml"

PREMARKET_TIME = "09:00"
TRACK_START = "09:35"
# Owner 2026-12-04 decision "2A": expiring positions settle on the official
# close, read at 16:05 (the same tick that fills band.csv spx_close), not a live
# quote taken at 16:00 that can still be 0.1-0.6 pt off the final print. Stop /
# take-profit tracking ends at the market close (MARKET_CLOSE).
MARKET_CLOSE = "16:00"
SETTLE_TIME = "16:05"
CONTAIN_TIME = "16:05"
TRACK_INTERVAL_S = 60        # spec allows dropping to 2-3 min if rate-limited
SLOT_GRACE_MIN = 5           # a slot missed by more than this logs SKIP/DATA
STRIKE_STEP = 5.0

# FOMC decision days — auto-added to skip_dates. FOMC-minutes and CPI dates
# go in paper_config.yaml's skip_dates by hand (no reliable free source).
# NYSE 13:00 early closes — mirror of stocks_engine.EARLY_CLOSE (tests check
# they match). Owner 2026-12-04 "yes half-day calendar": on these days no new
# entries at/after 12:30, and everything settles at the 13:00 close.
EARLY_CLOSE = {"2026-11-27", "2026-12-24", "2027-11-26"}
HALF_DAY_LAST_ENTRY = "12:30"
HALF_DAY_CLOSE, HALF_DAY_SETTLE, HALF_DAY_CONTAIN = "13:00", "13:05", "13:05"

FOMC_2026 = {"2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17",
             "2026-07-29", "2026-09-16", "2026-10-28", "2026-12-09"}

DEFAULTS = {
    "timezone": "America/New_York",
    "account_equity": 100000,
    "daily_risk_pct": 0.05,
    "skip_dates": [],
    "metf": {
        "enabled": False,         # RETIRED 2026-10-08 after its full gate:
                                  # 143 verticals / 27 sessions, -$1,293,
                                  # PF 0.92, max drawdown -$5,912 — never
                                  # proved an edge and carried the worst
                                  # drawdown in the lab. See RETIRED.md.
        "slots": ["10:00", "10:45", "11:30", "12:30", "13:30", "14:15"],
        "ema_fast": 20, "ema_slow": 40, "ema_bar": "1min",
        "width": 30, "target_credit": 1.50, "min_credit": 1.25,
        "stop_multiple": 1.0, "hold_to_expiry": True, "contracts": 1,
    },
    "band": {
        "enabled": True,          # keeps the 10:30 band snapshot + 16:05
        "trade_enabled": False,   # containment MEASUREMENT; trading retired
                                  # 2026-09-29 (17 condors, PF 0.42, 88%
                                  # probability of a real negative edge)
        "band_time": "10:30", "entry_time": "10:35",
        "em_factor": 0.85, "wing_width": 30,
        "skew_lo": 0.80, "skew_hi": 1.25,
        "stop_rule": "total_credit_per_side", "take_profit_short": 0.05,
        "containment_window": 20, "size_full_above": 0.70,
        "size_half_above": 0.55, "contracts": 1,
    },
    # MEIC — Multiple Entry Iron Condor (afternoon symmetric condors; the
    # spec's Phase-2 strategy). Stop per side = the condor's total credit.
    "meic": {
        "enabled": True,
        "slots": ["12:00", "12:30", "13:00", "13:30", "14:00", "14:30"],
        "side_credit": 1.50, "min_side_credit": 1.25, "wing_width": 30,
        "take_profit_short": 0.05, "contracts": 1,
    },
    # MNG — MEIC gated on the morning GEX tag: identical mechanics, but it
    # trades ONLY on negative-GEX days. Controlled test of the lab's
    # strongest regime finding (through 2026-09-29 MEIC made +2230 on
    # negative days and -1821 on positive ones). Unknown tag = no trade.
    "mng": {
        "enabled": True,
        "slots": ["12:00", "12:30", "13:00", "13:30", "14:00", "14:30"],
        "side_credit": 1.50, "min_side_credit": 1.25, "wing_width": 30,
        "take_profit_short": 0.05, "contracts": 1,
    },
    # PBW — put broken-wing butterfly: sell 2 puts near short_delta, buy one
    # width_up above and one width_down below, for a net credit. Zero upside
    # risk, jackpot on a pin at the shorts, small bounded left tail
    # (width_down - width_up - credit). No stops, no TP: rides to cash
    # settlement (per-side stop_levels are set unreachable; the credit row's
    # carries the structure's true max loss so the risk budget stays honest).
    # v2 geometry (2026-10-08): v1 (0.20-delta, +25/-30) could NEVER clear
    # min_credit on 0DTE — delta collapses so fast OTM that the 25-wide
    # upper spread always cost more than the 30-wide lower one earned
    # (every session logged SKIP/CREDIT at about -5). v2 moves the shorts
    # to ~0.30 delta with a tight 10-wide upper wing and a 40-wide lower
    # one, which prices as a genuine credit. v1 took ZERO trades, so the
    # experiment's record starts clean here.
    "pbw": {
        "enabled": False,         # RETIRED 2026-11-07 by owner: 16 sessions,
                                  # -$4,616, PF 0.69, max drawdown -$5,453 —
                                  # three single-day losses of $3.2-3.6k on
                                  # sell-offs through the 40-wide lower wing.
                                  # See RETIRED.md.
        "entry_time": "10:15",
        "short_delta": 0.30, "width_up": 10, "width_down": 40,
        "min_credit": 0.30, "contracts": 1,
    },
    # ORB — Opening Range Breakout, directional DEBIT vertical (long gamma:
    # profits on the trend days that hurt the premium sellers). Checked at
    # fixed slots; first breakout of the 09:30-10:00 range triggers, once/day.
    # Debit positions use a sign convention: credit_theo = -debit,
    # tracker/settlement values are negative, stop_level = -debit*(1-frac).
    "orb": {
        "enabled": True,
        "range_end": "10:00", "check_slots": ["10:30", "11:30", "13:00"],
        "width": 30, "stop_loss_frac": 0.50, "contracts": 1,
    },
    # ── 2026-10-15 additions, born from the lab's own journal ────────────
    # MEP — MEIC's PUT half alone. Evidence: 140 MEIC put sides +$3,490 /
    # PF 1.28 vs the 140 call sides -$1,147 / PF 0.93 — the call half has
    # been pure drag all period. Same slots, credits and TP as MEIC;
    # stop = stop_mult x own credit (2.0 reproduces MEIC's per-side stop,
    # which equals the condor's TOTAL credit) so the management is
    # identical and the A/B against MEIC is clean. HYPOTHESIS: the put
    # edge stands alone. Pre-registered caveat: this is short left-tail
    # risk measured in a grind-up tape — a down regime is exactly what
    # the test must survive before any live talk.
    "mep": {
        "enabled": False,         # RETIRED 2026-11-08 by owner: 57 put spreads
                                  # / 15 sessions, -$3,992.50 after simulated
                                  # fills (-$3,432.50 at mid), PF 0.48, max
                                  # drawdown -$4,504.50. See RETIRED.md.
        "slots": ["12:00", "12:30", "13:00", "13:30", "14:00", "14:30"],
        "sides": ["PUT"], "wing_width": 30,
        "side_credit": 1.50, "min_side_credit": 1.25, "stop_mult": 2.0,
        "take_profit_short": 0.05, "contracts": 1,
    },
    # MPM — Morning Put ladder. The outside-well idea (tastylive 0DTE
    # studies: early-session short premium beats later entries at the
    # same win rate) expressed in the lab's proven put-spread structure.
    # Same management as MEP, morning slots. HYPOTHESIS: the morning
    # window pays at least as well as the afternoon for put spreads.
    "mpm": {
        "enabled": True,
        "slots": ["10:00", "10:30", "11:00"],
        "sides": ["PUT"], "wing_width": 30,
        "side_credit": 1.50, "min_side_credit": 1.25, "stop_mult": 2.0,
        "take_profit_short": 0.05, "contracts": 1,
    },
    # ── MEIC 2.0 family (owner 2026-11-11: "go MEIC 2.0") ─────────────────
    # Five paper variations of MEIC, each changing ONE thing so its record
    # A/B's cleanly against MEIC on the same days. Codes use "II" (= 2.0)
    # because journal ids are parsed with [A-Z]+ (a digit would cut the
    # code short). PAPER ONLY except MIIS: live_meic.STRATS lists only MIIS
    # (owner 2026-12-02 "wire MIIS, i can arm when i want"), so the other
    # four can never be armed without a code change and the owner's go.
    # Each lane has its OWN risk budget (own_budget): it never draws on the
    # shared day budget, so paper MEIC — which live MEIC mirrors — is never
    # starved of a slot by an experiment (see open_stop_risk).
    #   MIIS — wider stop: 1.5x the condor's credit instead of 1.0x
    #   MIIE — earlier ladder: 11:00-13:30 instead of 12:00-14:30
    #   MIIF — farther shorts: $1.00 per side target (min $0.80) not $1.50
    #   MIIW — wider wings: 50 points instead of 30
    #   MIIL — same-side lockout: once a side of the day's ladder is
    #          stopped, no new spreads on that side for the rest of the day
    #          (journal: post-stop same-side entries -$9,107 over 166 sides)
    "miis": {
        "enabled": False,  # RETIRED 2026-12-30 by owner (46A); see RETIRED.md
        "own_budget": 5000,
        "slots": ["12:00", "12:30", "13:00", "13:30", "14:00", "14:30"],
        "side_credit": 1.50, "min_side_credit": 1.25, "wing_width": 30,
        "stop_mult": 1.5, "take_profit_short": 0.05, "contracts": 1,
    },
    "miie": {
        "enabled": False,  # RETIRED 2026-12-20 by owner (12A); see RETIRED.md
        "own_budget": 5000,
        "slots": ["11:00", "11:30", "12:00", "12:30", "13:00", "13:30"],
        "side_credit": 1.50, "min_side_credit": 1.25, "wing_width": 30,
        "take_profit_short": 0.05, "contracts": 1,
    },
    "miif": {
        "enabled": False,  # RETIRED 2026-12-20 by owner (12A); see RETIRED.md
        "own_budget": 5000,
        "slots": ["12:00", "12:30", "13:00", "13:30", "14:00", "14:30"],
        "side_credit": 1.00, "min_side_credit": 0.80, "wing_width": 30,
        "take_profit_short": 0.05, "contracts": 1,
    },
    "miiw": {
        "enabled": False,  # RETIRED 2026-12-20 by owner (12A); see RETIRED.md
        "own_budget": 5000,
        "slots": ["12:00", "12:30", "13:00", "13:30", "14:00", "14:30"],
        "side_credit": 1.50, "min_side_credit": 1.25, "wing_width": 50,
        "take_profit_short": 0.05, "contracts": 1,
    },
    "miil": {
        "enabled": False,  # RETIRED 2026-12-20 by owner (12A); see RETIRED.md
        "own_budget": 5000, "same_side_lockout": True,
        "slots": ["12:00", "12:30", "13:00", "13:30", "14:00", "14:30"],
        "side_credit": 1.50, "min_side_credit": 1.25, "wing_width": 30,
        "take_profit_short": 0.05, "contracts": 1,
    },
    # OCB — ORB, upside breakouts only. Evidence: ORB call breakouts
    # +$3,678 / PF 2.45 (11 trades) vs put breakouts -$1,686 / PF 0.63
    # (14). A first breakout DOWN consumes the day (SKIP/SIDE), so OCB's
    # record equals exactly the call subset of ORB — clean attribution.
    "ocb": {
        "enabled": True,
        "range_end": "10:00", "check_slots": ["10:30", "11:30", "13:00"],
        "sides": ["CALL"], "width": 30, "stop_loss_frac": 0.50,
        "contracts": 1,
    },
    # FLY — 13:00 ATM iron butterfly ("pin" trade): sells the straddle with
    # wings, managed as ONE structure: TP at tp_frac of credit, stop at
    # sl_frac loss (whole-fly value vs whole-fly credit).
    "fly": {
        "enabled": True, "entry_time": "13:00", "wing_width": 40,
        "tp_frac": 0.25, "sl_frac": 0.25, "contracts": 1,
    },
    # FLYR — reload fly, a FLY derivative: whenever the day's fly chain
    # (FLY, then earlier reloads) closes at TAKE-PROFIT with afternoon left,
    # re-center a fresh ATM fly at the current spot, same TP/SL. Fires only
    # after a TP (never after a stop — no chasing losses), at most
    # max_reloads per day, never past reload_until. FLY itself is untouched,
    # so the journal isolates exactly the reload's incremental edge.
    "flyr": {
        "enabled": False,  # RETIRED 2026-12-20 by owner (12A); see RETIRED.md
        "wing_width": 40,
        "tp_frac": 0.25, "sl_frac": 0.25, "contracts": 1,
        "max_reloads": 2, "reload_until": "14:45",
    },
    # LATE — final-hour tight condors: tests the "last hours are the most
    # profitable" finding. Same mechanics as MEIC, narrower and later.
    "late": {
        # retired 2026-09-29: 16 condors, PF 0.41, 87% probability of a
        # real negative edge — same whipsaw disease as BAND
        "enabled": False, "slots": ["15:00", "15:30"],
        "side_credit": 0.80, "min_side_credit": 0.60, "wing_width": 15,
        "take_profit_short": 0.05, "contracts": 1,
    },
    # Simulated execution: the engine fills its own orders into the *_actual
    # columns at theo price minus a slippage penalty (paperMoney has no API —
    # nothing can route orders to it). mode: off -> the human types fills in.
    "execution": {
        "mode": "simulated",
        "entry_slippage": 0.05,   # credit received = theo credit - this
        "exit_slippage": 0.05,    # stop/TP exit paid = theo exit + this
    },
}


def load_config(path=None) -> dict:
    cfg = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULTS.items()}
    p = Path(path) if path else CONFIG_FILE
    if p.exists():
        import yaml
        user = yaml.safe_load(p.read_text()) or {}
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


# ── time helpers ─────────────────────────────────────────────────────────────

def now_et() -> datetime:
    return datetime.now(ET)


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def at(hhmm: str, d: date) -> datetime:
    h, m = hhmm.split(":")
    return datetime(d.year, d.month, d.day, int(h), int(m), tzinfo=ET)


# ── chain helpers (Schwab callExpDateMap/putExpDateMap readers) ─────────────

def contract_map(chain: dict, expiry: str, side: str) -> dict:
    """strike -> contract dict (bid/ask/delta) for the expiry. side: call|put."""
    out = {}
    for exp_key, strikes in (chain.get(f"{side}ExpDateMap") or {}).items():
        if exp_key.startswith(expiry):
            for k, lst in strikes.items():
                if lst:
                    out[float(k)] = lst[0]
    return out


def mid(c: dict):
    b, a = c.get("bid"), c.get("ask")
    if b is not None and a is not None and (b + a) > 0:
        return (b + a) / 2
    return c.get("mark") or c.get("last")


def leg_ok(c: dict) -> bool:
    """Quote-quality rail: far-OTM strikes quote e.g. 0.15x0.60 — a fictional
    mid that would price credits nobody would ever fill."""
    b, a = c.get("bid"), c.get("ask")
    if b is None or a is None or a <= 0:
        return False
    m = (a + b) / 2
    return m > 0 and (a - b) <= max(0.30, 0.25 * m)


def spot_of(chain: dict) -> float:
    u = chain.get("underlying") or {}
    s = chain.get("underlyingPrice") or u.get("mark") or u.get("last") or u.get("close")
    if not s:
        raise ValueError("no underlying price in chain")
    return float(s)


# ── METF logic ───────────────────────────────────────────────────────────────

def ema_last(closes, n: int):
    """Classic EMA: SMA seed over the first n, then recursive. Needs len>=n."""
    if len(closes) < n:
        return None
    k = 2.0 / (n + 1)
    e = sum(closes[:n]) / n
    for c in closes[n:]:
        e = c * k + e * (1 - k)
    return e


def metf_state(closes, fast_n: int, slow_n: int):
    """('UP'|'DOWN', ema_fast, ema_slow). Equality -> DOWN (conservative)."""
    ef, es = ema_last(closes, fast_n), ema_last(closes, slow_n)
    if ef is None or es is None:
        return None, ef, es
    return ("UP" if ef > es else "DOWN"), ef, es


def metf_side(state: str) -> str:
    return "PUT" if state == "UP" else "CALL"


def walk_strikes(cmap: dict, side: str, spot: float, width: float,
                 target_credit: float, min_credit: float):
    """Pick a credit vertical by walking OTM from spot in 5-pt steps.

    Returns (pick, None) or (None, 'CREDIT'). pick: dict with short/long
    strike, credit, mids, delta. Rule: furthest OTM short whose credit >=
    target_credit; if none qualifies, the best (highest-credit) candidate,
    unless even that is < min_credit."""
    if side == "PUT":
        shorts = sorted([k for k in cmap if k < spot], reverse=True)  # nearest OTM first
    else:
        shorts = sorted([k for k in cmap if k > spot])
    cands = []
    for k in shorts:
        lk = k - width if side == "PUT" else k + width
        cs, cl = cmap.get(k), cmap.get(lk)
        if cs is None or cl is None or not leg_ok(cs):
            continue
        ms, ml = mid(cs), mid(cl)
        if ms is None or ml is None:
            continue
        credit = ms - ml
        if credit <= 0:
            continue
        cands.append({"short_strike": k, "long_strike": lk, "credit": credit,
                      "short_mid": ms, "long_mid": ml,
                      "short_delta": cs.get("delta")})
    if not cands:
        return None, "CREDIT"
    qual = [c for c in cands if c["credit"] >= target_credit]
    if qual:
        # furthest OTM: lowest strike for puts, highest for calls
        pick = min(qual, key=lambda c: c["short_strike"]) if side == "PUT" \
            else max(qual, key=lambda c: c["short_strike"])
        return pick, None
    best = max(cands, key=lambda c: c["credit"])
    if best["credit"] < min_credit:
        return None, "CREDIT"
    return best, None


# ── band logic ───────────────────────────────────────────────────────────────

def band_metrics(spot: float, straddle_mid: float, em_factor: float):
    """(em, lower, upper, skew) — band edges rounded outward to 5s."""
    em = straddle_mid * em_factor
    upper = math.ceil((spot + em) / STRIKE_STEP) * STRIKE_STEP
    lower = math.floor((spot - em) / STRIKE_STEP) * STRIKE_STEP
    skew = (upper - spot) / (spot - lower)
    return em, lower, upper, skew


def band_structure(skew: float, lo: float, hi: float) -> str:
    if skew > hi:
        return "CALL_VERTICAL"    # more headroom above = cushioned side
    if skew < lo:
        return "PUT_VERTICAL"
    return "IRON_CONDOR"


def containment_size(contained_history, window: int, full_above: float,
                     half_above: float):
    """(size_factor|None, rc, warmup). None size => SKIP_CONTAINMENT.
    Before `window` days of history, rc is treated as 1.0 but flagged."""
    vals = [v for v in contained_history if v in (0, 1)]
    if len(vals) < window:
        return 1.0, 1.0, True
    rc = sum(vals[-window:]) / window
    if rc >= full_above:
        return 1.0, rc, False
    if rc >= half_above:
        return 0.5, rc, False
    return None, rc, False


# ── ORB logic ────────────────────────────────────────────────────────────────

def orb_signal(spot: float, or_high: float, or_low: float):
    """'CALL' above the opening range, 'PUT' below it, None inside it."""
    if spot > or_high:
        return "CALL"
    if spot < or_low:
        return "PUT"
    return None


def pick_debit_vertical(cmap: dict, side: str, spot: float, width: float):
    """Nearest-the-money debit vertical in the breakout direction. Returns
    dict(buy, sell, debit, buy_mid, sell_mid) or None. Stored with the sign
    convention: bought leg in long_strike, sold leg in short_strike,
    credit_theo = -debit — the credit engine's stop/settle math then works
    unchanged (tracker value and settlement come out negative)."""
    ks = sorted(cmap)
    if side == "CALL":
        cands = [k for k in ks if k >= spot]
        buy = cands[0] if cands else None
        sell = buy + width if buy is not None else None
    else:
        cands = [k for k in ks if k <= spot]
        buy = cands[-1] if cands else None
        sell = buy - width if buy is not None else None
    if buy is None or sell not in cmap:
        return None
    mb, ms_ = mid(cmap[buy]), mid(cmap[sell])
    if mb is None or ms_ is None:
        return None
    debit = mb - ms_
    if debit <= 0 or not leg_ok(cmap[buy]):
        return None
    return {"buy": buy, "sell": sell, "debit": debit, "buy_mid": mb, "sell_mid": ms_}


# ── FLY logic (whole-structure management) ───────────────────────────────────

def fly_group_action(total_value: float, total_credit: float,
                     tp_frac: float, sl_frac: float):
    """'TP' | 'STOPPED' | None for an iron fly managed as one structure."""
    if total_value >= total_credit * (1 + sl_frac):
        return "STOPPED"
    if total_value <= total_credit * (1 - tp_frac):
        return "TP"
    return None


def fly_chain_state(rows) -> tuple:
    """(groups, n_flyr) from one day's position rows. groups = the day's fly
    chain (FLY + FLYR structures) in entry order, each
    {'strategy', 'open', 'exit_reason'} — exit_reason 'TP' only when BOTH
    sides took profit."""
    g = {}
    for p in rows:
        if p.get("strategy") in ("FLY", "FLYR"):
            g.setdefault(((p.get("signal_ts") or ""), p["strategy"]), []).append(p)
    groups = []
    for (_ts, strat), sides in sorted(g.items()):
        open_ = any(not (p.get("exit_ts") or "").strip() for p in sides)
        reasons = {(p.get("exit_reason") or "").strip() for p in sides}
        groups.append({"strategy": strat, "open": open_,
                       "exit_reason": "" if open_ else
                       ("TP" if reasons == {"TP"} else ",".join(sorted(reasons)))})
    return groups, sum(1 for x in groups if x["strategy"] == "FLYR")


def flyr_reload_action(groups, n_attempts: int, max_reloads: int,
                       now_hm: str, reload_until: str) -> bool:
    """True when a reload fly should be entered NOW: the last structure in
    the day's fly chain closed at take-profit, the reload budget isn't
    exhausted, and there is still afternoon left. A stopped or expired chain
    never reloads."""
    if not groups or n_attempts >= max_reloads or now_hm > reload_until:
        return False
    last = groups[-1]
    return (not last["open"]) and last["exit_reason"] == "TP"


# ── risk / stops / settlement ────────────────────────────────────────────────

def stop_risk(credit: float, stop_level: float, contracts: int) -> float:
    """Dollar loss if this side is stopped exactly at stop_level."""
    return max(0.0, (stop_level - credit)) * 100 * contracts


# Paper lanes with their own risk budget (MEIC 2.0 family). Their open
# risk is invisible to the shared day budget and is checked only against
# the lane's own_budget.
ISOLATED_STRATS = ("MIIS", "MIIE", "MIIF", "MIIW", "MIIL")
CONDOR_LADDERS = ("MEP", "MPM") + ISOLATED_STRATS


def open_stop_risk(positions=None, strategy: str = None) -> float:
    """Stop-loss dollars at risk on open positions. strategy=None sums the
    SHARED book (everything except ISOLATED_STRATS); strategy="X" sums only
    X's own positions (for lanes with an own_budget)."""
    ps = st.open_positions() if positions is None else positions
    if strategy is None:
        ps = [p for p in ps if p.get("strategy") not in ISOLATED_STRATS]
    else:
        ps = [p for p in ps if p.get("strategy") == strategy]
    total = 0.0
    for p in ps:
        try:
            total += stop_risk(float(p["credit_theo"]), float(p["stop_level"]),
                               int(float(p.get("contracts") or 1)))
        except (ValueError, KeyError):
            continue
    return total


def risk_ok(open_risk: float, new_risk: float, budget: float) -> bool:
    return open_risk + new_risk <= budget


def stop_triggered(spread_value: float, stop_level: float) -> bool:
    return spread_value >= stop_level


def intrinsic(side: str, strike: float, spx: float) -> float:
    return max(0.0, spx - strike) if side == "CALL" else max(0.0, strike - spx)


def settle_value(side: str, short_strike: float, long_strike: float,
                 spx_close: float) -> float:
    return intrinsic(side, short_strike, spx_close) - intrinsic(side, long_strike, spx_close)


def vertical_pnl(credit: float, exit_value: float, contracts: int) -> float:
    return (credit - exit_value) * 100 * contracts


# ── simulated execution (auto-fills the *_actual columns) ────────────────────

def sim_cfg(cfg: dict):
    e = cfg.get("execution") or {}
    return e if e.get("mode") == "simulated" else None


def sim_entry_credit(credit_theo: float, entry_slip: float) -> float:
    """A real fill collects a bit less than mid (credit), or pays a bit more
    (debit — negative credit convention)."""
    if credit_theo <= 0:
        return credit_theo - entry_slip
    return max(0.0, credit_theo - entry_slip)


def sim_exit_value(exit_theo: float, reason: str, exit_slip: float) -> float:
    """Buying back (stop/TP) pays a bit over mid; cash settlement at expiry
    has no spread to cross."""
    return exit_theo if reason == "EXPIRED" else exit_theo + exit_slip


# ── idempotency helpers ──────────────────────────────────────────────────────

def pending_metf_slots(cfg: dict, d: str) -> list:
    done = {r.get("slot") for r in st.signals_for(d, "METF")}
    return [s for s in cfg["metf"]["slots"] if s not in done]


def band_signal_pending(cfg: dict, d: str) -> bool:
    return not st.signals_for(d, "BAND")


def pending_condor_slots(cfg: dict, d: str, strat: str) -> list:
    done = {r.get("slot") for r in st.signals_for(d, strat)}
    return [x for x in cfg[strat.lower()]["slots"] if x not in done]


def pending_meic_slots(cfg: dict, d: str) -> list:
    return pending_condor_slots(cfg, d, "MEIC")


def fly_pending(d: str) -> bool:
    return not st.signals_for(d, "FLY")


def pbw_pending(d: str) -> bool:
    return not st.signals_for(d, "PBW")


def is_half_day(ds: str) -> bool:
    return ds in EARLY_CLOSE


def close_times(ds: str) -> tuple:
    """(settle, containment) times — 16:05/16:05, or 13:05/13:05 on half days."""
    return (HALF_DAY_SETTLE, HALF_DAY_CONTAIN) if is_half_day(ds) else (SETTLE_TIME, CONTAIN_TIME)


def market_close(ds: str) -> str:
    """When stop / take-profit tracking ends: 16:00, or 13:00 on half days."""
    return HALF_DAY_CLOSE if is_half_day(ds) else MARKET_CLOSE


def half_day_late_slots(cfg: dict, ds: str) -> list:
    """(strategy, slot) entries at/after 12:30 on a half day that have no
    signal row yet — the engine logs them SKIP/CALENDAR before the day starts."""
    if not is_half_day(ds):
        return []
    out = []

    def add(strat, slots):
        done = {r.get("slot") for r in st.signals_for(ds, strat)}
        out.extend((strat, x) for x in slots if x >= HALF_DAY_LAST_ENTRY and x not in done)

    if cfg.get("metf", {}).get("enabled"):
        add("METF", cfg["metf"].get("slots", []))
    for strat in ("MEIC", "MNG", "LATE") + CONDOR_LADDERS:
        c = cfg.get(strat.lower(), {})
        if c.get("enabled"):
            add(strat, c.get("slots", []))
    for strat in ("ORB", "OCB"):
        c = cfg.get(strat.lower(), {})
        if c.get("enabled"):
            add(strat, c.get("check_slots", []))
    for strat in ("PBW", "FLY"):
        c = cfg.get(strat.lower(), {})
        if c.get("enabled") and c.get("entry_time"):
            add(strat, [c["entry_time"]])
    b = cfg.get("band", {})
    if b.get("enabled") and b.get("trade_enabled", True) and b.get("entry_time"):
        add("BAND", [b["entry_time"]])
    return out


def reload_until(fl: dict, ds: str) -> str:
    """FLYR's last reload time, capped at 12:30 on half days."""
    u = fl.get("reload_until", "14:45")
    return min(u, HALF_DAY_LAST_ENTRY) if is_half_day(ds) else u


def mng_regime_retry(day_row: dict, ds: str, read=None) -> str:
    """Owner 2026-12-04 "yes MNG retry": when the 09:00 regime read came back
    unknown, ask again (once per MNG slot). The first known answer becomes the
    day's tag (saved to day.csv with a note); the trading rule is unchanged."""
    if (day_row.get("gex_sign") or "unknown") != "unknown":
        return day_row["gex_sign"]
    if read is None:
        import paper_data as pd_
        read = pd_.gex_sign
    try:
        sign = read()
    except Exception:
        sign = "unknown"
    if sign in ("positive", "negative"):
        day_row["gex_sign"] = sign
        note = f"gex re-read {now_et().strftime('%H:%M')} ET: {sign}"
        day_row["notes"] = "; ".join(x for x in (day_row.get("notes"), note) if x)
        try:
            st.update_day(ds, {"gex_sign": sign, "notes": day_row["notes"]})
        except Exception as e:
            print(f"day row update failed: {e}", flush=True)
        print(f"MNG regime: {note}", flush=True)
    return day_row.get("gex_sign") or "unknown"


def mng_day_ok(gex_sign: str) -> bool:
    """MNG trades ONLY when the morning GEX tag is negative — unknown is a
    no-trade day (a clean test needs a clean gate)."""
    return (gex_sign or "").strip() == "negative"


def pbw_strikes(cmap: dict, spot: float, short_delta: float,
                width_up: float, width_down: float):
    """Put broken-wing butterfly strikes: shorts at the OTM put whose |delta|
    is nearest short_delta (leg_ok only), upper long width_up above, lower
    long width_down below — all three strikes must exist and pass leg_ok.
    Walks the short down a strike (up to 3 times) when a wing is missing.
    Returns {'m','u','l','credit','m_delta'} or None."""
    cands = []
    for k, c in cmap.items():
        d_ = c.get("delta")
        if d_ is None or k >= spot or not leg_ok(c):
            continue
        cands.append((abs(abs(float(d_)) - short_delta), k))
    for _, m_k in sorted(cands)[:4]:
        u_k, l_k = m_k + width_up, m_k - width_down
        cu, cl_ = cmap.get(u_k), cmap.get(l_k)
        cm = cmap[m_k]
        if not cu or not cl_ or not leg_ok(cu) or not leg_ok(cl_):
            continue
        if mid(cm) is None or mid(cu) is None or mid(cl_) is None:
            continue
        credit = 2 * mid(cm) - mid(cu) - mid(cl_)
        return {"m": m_k, "u": u_k, "l": l_k, "credit": credit,
                "m_delta": cm.get("delta")}
    return None


def flyr_due(cfg: dict, d: str) -> bool:
    """True when a reload fly should be entered this cycle. Attempts are
    counted from FLYR signal rows (entries AND skips), so a risk/credit skip
    consumes the reload instead of re-firing every tracking tick — the same
    slot-consumed convention the other strategies use."""
    fl = cfg.get("flyr", {})
    if not fl.get("enabled"):
        return False
    attempts = len(st.signals_for(d, "FLYR"))
    rows = [p for p in st.read("positions")
            if (p.get("signal_ts") or "")[:10] == d]
    groups, _ = fly_chain_state(rows)
    return flyr_reload_action(groups, attempts, int(fl.get("max_reloads", 2)),
                              now_et().strftime("%H:%M"),
                              reload_until(fl, d))


def orb_traded(d: str, strat: str = "ORB") -> bool:
    """The day is consumed by a trade, or (OCB) by a first breakout in a
    direction the strategy doesn't take (SKIP/SIDE)."""
    return any(r.get("action") == "BUY_VERTICAL"
               or r.get("skip_reason") == "SIDE"
               for r in st.signals_for(d, strat))


def pending_orb_slots(cfg: dict, d: str, strat: str = "ORB") -> list:
    if orb_traded(d, strat):
        return []
    done = {r.get("slot") for r in st.signals_for(d, strat)}
    return [x for x in cfg[strat.lower()]["check_slots"] if x not in done]


def band_row_for(d: str):
    rows = st.rows_for_date("band", d)
    return rows[0] if rows else None


def _next_session_prior_close(d: str, day_rows: list):
    """Pure helper: the earliest day.csv row AFTER d whose prior_close is
    set — that prior_close IS d's settlement close, recorded the following
    morning. Refused beyond a 3-calendar-day gap (Fri->Mon is 3): if the
    next recorded session is further out, its prior_close may belong to a
    different day and silence beats a wrong settlement print."""
    from datetime import date as _date
    cands = sorted(r["date"] for r in day_rows
                   if (r.get("date") or "") > d
                   and (r.get("prior_close") or "").strip())
    if not cands:
        return None
    nd = cands[0]
    try:
        if (_date.fromisoformat(nd) - _date.fromisoformat(d)).days > 3:
            return None
    except ValueError:
        return None
    row = next(r for r in day_rows if r.get("date") == nd
               and (r.get("prior_close") or "").strip())
    return float(row["prior_close"])


def spx_close_for(d: str):
    """Settlement close for day d: the band row's 16:05 measurement when it
    landed, else the next session's prior_close. A missed 16:05 tick must
    never leave cash-settled positions unbookable forever — 2026-09-29 did
    exactly that (deploy churn skipped the close; six live sides sat OPEN
    and the paper tracker 'stopped' three expired calls at next-morning
    gap marks)."""
    brow = band_row_for(d)
    if brow and (brow.get("spx_close") or "").strip():
        return float(brow["spx_close"])
    return _next_session_prior_close(d, st.read("day"))


# One-time errata (found 2026-10-08): the 2026-09-29 16:05 settlement never
# ran (band/late retirement deploy churn), so next morning's tracker booked
# the three expired MEIC calls as STOPPED at Sep-30 gap-up marks and the
# band row never got its close. Truth: SPX settled 7670.84 on 09-29 (the
# 09-30 day row's prior_close) — every 09-29 side expired worthless.
_ERRATA_20260929 = {
    # position_id: (corrupt pnl_theo it still shows, true pnl_theo, true pnl_actual)
    "2026-09-29-MEIC-12:00-CALL": ("-960.00", "155.00", "150.00"),
    "2026-09-29-MEIC-12:30-CALL": ("-1115.00", "170.00", "165.00"),
    "2026-09-29-MEIC-13:00-CALL": ("-1445.00", "180.00", "175.00"),
}


def heal_journal() -> int:
    """Apply recorded errata to the journal. Idempotent — each fix only
    fires while the corrupted value is still in place. Returns fixes made."""
    fixed = 0
    rows = {r["position_id"]: r for r in st.read("positions")}
    for pid, (bad, pnl_t, pnl_a) in _ERRATA_20260929.items():
        r = rows.get(pid)
        if not r or (r.get("pnl_theo") or "").strip() != bad:
            continue
        st.update_position(pid, {
            "exit_ts": "2026-09-29T16:05:00-04:00",
            "exit_value_theo": "0.00", "exit_reason": "EXPIRED",
            "pnl_theo": pnl_t}, allow=st.EXIT_COLS)
        st.update_position(pid, {
            "exit_value_actual": "0.00", "pnl_actual": pnl_a,
            "fill_notes": "SIM fill | errata 2026-10-08: expired OTM, "
                          "not stopped"}, allow=st.ACTUAL_COLS)
        fixed += 1
    brow = band_row_for("2026-09-29")
    if brow and not (brow.get("spx_close") or "").strip():
        close = _next_session_prior_close("2026-09-29", st.read("day"))
        if close is not None:
            st.update_band("2026-09-29", {
                "spx_close": _fmt(close),
                "contained": int(float(brow["lower"]) <= close
                                 <= float(brow["upper"]))})
            fixed += 1
    return fixed


def _fmt(x, nd=2):
    if x is None:
        return ""
    return f"{float(x):.{nd}f}"


def _signal_row(cfg, day_row, **kw) -> dict:
    row = {"ts": kw.pop("ts", iso(now_et())), "date": day_row["date"],
           "gex_sign": day_row.get("gex_sign", ""), "vix": day_row.get("vix", "")}
    row.update(kw)
    return row


# ══════════════════════════════════════════════════════════════════════════════
# Run-time event handlers (network via paper_data only; never raise on data
# problems past this point — a data problem is a SKIP/DATA row, not a crash)
# ══════════════════════════════════════════════════════════════════════════════

def do_premarket(cfg: dict, d: date) -> dict:
    """§6.1 — one `day` row. Returns the row (also appended to day.csv)."""
    import paper_data as pd_
    ds = d.isoformat()
    skips = set(cfg.get("skip_dates") or []) | FOMC_2026
    if ds in skips:
        row = {"date": ds, "status": "SKIPPED_CALENDAR", "notes": "calendar skip"}
        st.append("day", row)
        return row

    notes = []
    vix = vix_chg = prior_close = atr20 = None
    try:
        vix, vix_chg = pd_.vix_snapshot()
    except pd_.PaperDataError as e:
        notes.append(f"vix: {e}")
    try:
        prior_close, atr20 = pd_.spx_daily_stats()
    except pd_.PaperDataError as e:
        notes.append(f"spx daily: {e}")
    sign = pd_.gex_sign()
    budget = float(cfg["account_equity"]) * float(cfg["daily_risk_pct"])
    row = {"date": ds, "status": "OK", "vix": _fmt(vix), "vix_chg_5d": _fmt(vix_chg),
           "prior_close": _fmt(prior_close), "atr20": _fmt(atr20),
           "gex_sign": sign, "risk_budget": _fmt(budget),
           "notes": "; ".join(notes)}
    st.append("day", row)
    return row


def _skip_row(cfg, day_row, strategy, slot, reason, note=""):
    # note goes to the run log only — signals.csv columns are fixed by the spec
    st.append("signals", _signal_row(cfg, day_row, slot=slot, strategy=strategy,
                                     action="SKIP", skip_reason=reason))
    print(f"[{slot}] {strategy} SKIP/{reason} {note}", flush=True)


def do_metf_slot(cfg: dict, day_row: dict, slot: str, chain: dict, expiry: str,
                 closes: list):
    """§6.2 — one deterministic signal row per slot; opens a position on trade."""
    m = cfg["metf"]
    state, ef, es = metf_state(closes, m["ema_fast"], m["ema_slow"])
    if state is None:
        _skip_row(cfg, day_row, "METF", slot, "DATA", "not enough bars for EMA")
        return
    side = metf_side(state)
    spot = spot_of(chain)
    cmap = contract_map(chain, expiry, side.lower())
    pick, skip = walk_strikes(cmap, side, spot, m["width"],
                              m["target_credit"], m["min_credit"])
    base = dict(slot=slot, strategy="METF", side=side, state=state,
                structure=f"{side}_VERTICAL", ema_fast=_fmt(ef),
                ema_slow=_fmt(es), spot=_fmt(spot), width=m["width"])
    if skip:
        st.append("signals", _signal_row(cfg, day_row, action="SKIP",
                                         skip_reason=skip, **base))
        print(f"[{slot}] METF SKIP/{skip} (state {state})", flush=True)
        return

    credit = pick["credit"]
    stop_level = credit * (1 + m["stop_multiple"])
    new_risk = stop_risk(credit, stop_level, m["contracts"])
    budget = float(day_row.get("risk_budget") or 0)
    if not risk_ok(open_stop_risk(), new_risk, budget):
        st.append("signals", _signal_row(cfg, day_row, action="SKIP",
                                         skip_reason="RISK", **base))
        print(f"[{slot}] METF SKIP/RISK", flush=True)
        return

    ts = iso(now_et())
    st.append("signals", _signal_row(
        cfg, day_row, ts=ts, action="SELL_VERTICAL",
        short_strike=pick["short_strike"], long_strike=pick["long_strike"],
        credit_theo=_fmt(credit), short_delta=_fmt(pick["short_delta"], 3),
        short_mid=_fmt(pick["short_mid"]), long_mid=_fmt(pick["long_mid"]),
        stop_level=_fmt(stop_level), **base))
    pid = f"{day_row['date']}-METF-{slot}-{side}"
    st.append("positions", {
        "position_id": pid,
        "signal_ts": ts, "strategy": "METF", "side": side,
        "contracts": m["contracts"],
        "short_strike": pick["short_strike"], "long_strike": pick["long_strike"],
        "credit_theo": _fmt(credit), "stop_level": _fmt(stop_level)})
    e = sim_cfg(cfg)
    if e:
        st.update_position(pid, {
            "credit_actual": _fmt(sim_entry_credit(credit, e["entry_slippage"])),
            "fill_notes": "SIM fill"}, allow=st.ACTUAL_COLS)
    print(f"[{slot}] METF SELL {side} {pick['short_strike']}/{pick['long_strike']}"
          f" credit {credit:.2f} stop {stop_level:.2f}", flush=True)


def do_band_snapshot(cfg: dict, d: str, chain: dict, expiry: str):
    """§6.3 @ band_time — write the band row."""
    import paper_data as pd_
    b = cfg["band"]
    spot = spot_of(chain)
    k_atm = round(spot / STRIKE_STEP) * STRIKE_STEP
    calls = contract_map(chain, expiry, "call")
    puts = contract_map(chain, expiry, "put")
    mc, mp = calls.get(k_atm), puts.get(k_atm)
    if mc is None or mp is None or mid(mc) is None or mid(mp) is None:
        raise pd_.PaperDataError(f"no ATM straddle quotes at {k_atm}")
    straddle = mid(mc) + mid(mp)
    em, lower, upper, skew = band_metrics(spot, straddle, b["em_factor"])
    st.append("band", {"date": d, "spot_1030": _fmt(spot),
                       "straddle_mid": _fmt(straddle), "em": _fmt(em),
                       "lower": _fmt(lower, 0), "upper": _fmt(upper, 0),
                       "skew": _fmt(skew, 3)})
    print(f"[{cfg['band']['band_time']}] band {lower:.0f}-{upper:.0f} "
          f"em {em:.1f} skew {skew:.3f}", flush=True)


def _band_side_legs(structure, lower, upper, wing):
    """[(side, short, long)] for the chosen structure."""
    put_leg = ("PUT", lower, lower - wing)
    call_leg = ("CALL", upper, upper + wing)
    if structure == "IRON_CONDOR":
        return [put_leg, call_leg]
    return [call_leg] if structure == "CALL_VERTICAL" else [put_leg]


def do_band_entry(cfg: dict, day_row: dict, brow: dict, chain: dict, expiry: str):
    """§6.3 @ entry_time — containment sizing, structure, credits, positions."""
    b = cfg["band"]
    d = day_row["date"]
    slot = b["entry_time"]
    lower, upper, skew = float(brow["lower"]), float(brow["upper"]), float(brow["skew"])

    hist = [int(r["contained"]) for r in st.read("band")
            if r["date"] < d and (r.get("contained") or "").strip() in ("0", "1")]
    size, rc, warmup = containment_size(hist, b["containment_window"],
                                        b["size_full_above"], b["size_half_above"])
    # §6.3: before `containment_window` days of history, rc is treated as 1.0
    # but flagged — signals.csv has no warmup column, so the flag is the
    # literal string "warmup" in containment_rc.
    base = dict(slot=slot, strategy="BAND", band_lower=_fmt(lower, 0),
                band_upper=_fmt(upper, 0), skew=_fmt(skew, 3),
                containment_rc="warmup" if warmup else _fmt(rc, 2),
                width=b["wing_width"])
    if size is None:
        st.append("signals", _signal_row(cfg, day_row, action="SKIP",
                                         skip_reason="CONTAINMENT", **base))
        print(f"[{slot}] BAND SKIP/CONTAINMENT rc={rc:.2f}", flush=True)
        return

    structure = band_structure(skew, b["skew_lo"], b["skew_hi"])
    legs = _band_side_legs(structure, lower, upper, b["wing_width"])
    sides = []
    for side, ks, kl in legs:
        cmap = contract_map(chain, expiry, side.lower())
        cs, cl = cmap.get(ks), cmap.get(kl)
        if cs is None or cl is None or mid(cs) is None or mid(cl) is None:
            _skip_row(cfg, day_row, "BAND", slot, "DATA",
                      f"missing strikes {ks}/{kl} {side}")
            return
        credit = mid(cs) - mid(cl)
        if credit <= 0:
            _skip_row(cfg, day_row, "BAND", slot, "CREDIT",
                      f"no credit at {ks}/{kl} {side}")
            return
        sides.append({"side": side, "short": ks, "long": kl, "credit": credit,
                      "short_mid": mid(cs), "long_mid": mid(cl),
                      "short_delta": cs.get("delta")})

    total_credit = sum(s["credit"] for s in sides)
    # Stop per side = total credit both sides; single vertical: credit x2,
    # keeping the same breakeven logic (§6.3).
    stop_level = total_credit if structure == "IRON_CONDOR" else total_credit * 2
    new_risk = sum(stop_risk(s["credit"], stop_level, b["contracts"]) for s in sides)
    budget = float(day_row.get("risk_budget") or 0)
    if not risk_ok(open_stop_risk(), new_risk, budget):
        st.append("signals", _signal_row(cfg, day_row, action="SKIP",
                                         skip_reason="RISK", structure=structure, **base))
        print(f"[{slot}] BAND SKIP/RISK", flush=True)
        return

    ts = iso(now_et())
    p0 = sides[0]
    p1 = sides[1] if len(sides) > 1 else None
    st.append("signals", _signal_row(
        cfg, day_row, ts=ts,
        action="SELL_CONDOR" if structure == "IRON_CONDOR" else "SELL_VERTICAL",
        side="BOTH" if p1 else p0["side"], structure=structure,
        spot=_fmt(spot_of(chain)),
        short_strike=p0["short"], long_strike=p0["long"],
        short_strike_2=p1["short"] if p1 else "",
        long_strike_2=p1["long"] if p1 else "",
        credit_theo=_fmt(total_credit), short_delta=_fmt(p0["short_delta"], 3),
        short_mid=_fmt(p0["short_mid"]), long_mid=_fmt(p0["long_mid"]),
        stop_level=_fmt(stop_level),
        size_factor=_fmt(size, 1), **base))
    e = sim_cfg(cfg)
    for s in sides:
        pid = f"{d}-BAND-{s['side']}"
        st.append("positions", {
            "position_id": pid,
            "signal_ts": ts, "strategy": "BAND", "side": s["side"],
            "contracts": b["contracts"],
            "short_strike": s["short"], "long_strike": s["long"],
            "credit_theo": _fmt(s["credit"]), "stop_level": _fmt(stop_level)})
        if e:
            st.update_position(pid, {
                "credit_actual": _fmt(sim_entry_credit(s["credit"], e["entry_slippage"])),
                "fill_notes": "SIM fill"}, allow=st.ACTUAL_COLS)
    print(f"[{slot}] BAND {structure} credit {total_credit:.2f} "
          f"stop/side {stop_level:.2f} size {size}", flush=True)


def stopped_sides_today(d: str, strat: str) -> set:
    """Sides (PUT/CALL) of strat's positions opened on d that were STOPPED."""
    pre = f"{d}-{strat}-"
    return {(p.get("side") or "").upper() for p in st.read("positions")
            if (p.get("position_id") or "").startswith(pre)
            and (p.get("exit_reason") or "") == "STOPPED"}


def do_meic_slot(cfg: dict, day_row: dict, slot: str, chain: dict, expiry: str,
                 strat: str = "MEIC"):
    """Symmetric iron condor by per-side credit target; stop per side = the
    condor's total credit ("breakeven" management). Used by MEIC, MNG and
    LATE. A strategy whose config lists `sides` trades only those (MEP/MPM
    sell the PUT spread alone); `stop_mult` then scales its own credit to
    the stop so single-side management matches the condor's (2.0 x one
    side's credit == the condor's total-credit stop)."""
    m = cfg[strat.lower()]
    d = day_row["date"]
    spot = spot_of(chain)
    wanted = tuple(s.upper() for s in m.get("sides", ("PUT", "CALL")))
    locked = stopped_sides_today(d, strat) if m.get("same_side_lockout") else set()
    full = len(wanted)
    wanted = tuple(s for s in wanted if s not in locked)
    if not wanted:
        st.append("signals", _signal_row(cfg, day_row, action="SKIP",
                                         skip_reason="LOCKOUT", side="BOTH",
                                         slot=slot, strategy=strat,
                                         structure="IRON_CONDOR",
                                         spot=_fmt(spot), width=m["wing_width"]))
        print(f"[{slot}] {strat} SKIP/LOCKOUT (both sides stopped today)", flush=True)
        return
    structure = "IRON_CONDOR" if len(wanted) == 2 else f"{wanted[0]}_SPREAD"
    base = dict(slot=slot, strategy=strat, structure=structure,
                spot=_fmt(spot), width=m["wing_width"])
    sides = []
    for side in wanted:
        cmap = contract_map(chain, expiry, side.lower())
        pick, skip = walk_strikes(cmap, side, spot, m["wing_width"],
                                  m["side_credit"], m["min_side_credit"])
        if skip:
            st.append("signals", _signal_row(cfg, day_row, action="SKIP",
                                             skip_reason=skip, side=side, **base))
            print(f"[{slot}] {strat} SKIP/{skip} ({side})", flush=True)
            return
        sides.append(dict(side=side, **pick))

    total = sum(x["credit"] for x in sides)
    stop_level = total * float(m.get("stop_mult", 1.0))
    if len(sides) < full:
        # a lockout left one side of a condor: keep the condor's management
        # (stop = 2x this side's credit ~= the condor's total credit)
        stop_level *= 2.0
    new_risk = sum(stop_risk(x["credit"], stop_level, m["contracts"]) for x in sides)
    if m.get("own_budget") is not None:
        open_risk, budget = open_stop_risk(strategy=strat), float(m["own_budget"])
    else:
        open_risk = open_stop_risk()
        budget = float(day_row.get("risk_budget") or 0)
    if not risk_ok(open_risk, new_risk, budget):
        st.append("signals", _signal_row(cfg, day_row, action="SKIP",
                                         skip_reason="RISK", side="BOTH", **base))
        print(f"[{slot}] {strat} SKIP/RISK", flush=True)
        return

    ts = iso(now_et())
    p0 = sides[0]
    p1 = sides[1] if len(sides) > 1 else None
    st.append("signals", _signal_row(
        cfg, day_row, ts=ts,
        action="SELL_CONDOR" if p1 else "SELL_VERTICAL",
        side="BOTH" if p1 else p0["side"],
        short_strike=p0["short_strike"], long_strike=p0["long_strike"],
        short_strike_2=p1["short_strike"] if p1 else "",
        long_strike_2=p1["long_strike"] if p1 else "",
        credit_theo=_fmt(total), short_delta=_fmt(p0["short_delta"], 3),
        short_mid=_fmt(p0["short_mid"]), long_mid=_fmt(p0["long_mid"]),
        stop_level=_fmt(stop_level), **base))
    e = sim_cfg(cfg)
    for x in sides:
        pid = f"{d}-{strat}-{slot}-{x['side']}"
        st.append("positions", {
            "position_id": pid, "signal_ts": ts, "strategy": strat,
            "side": x["side"], "contracts": m["contracts"],
            "short_strike": x["short_strike"], "long_strike": x["long_strike"],
            "credit_theo": _fmt(x["credit"]), "stop_level": _fmt(stop_level)})
        if e:
            st.update_position(pid, {
                "credit_actual": _fmt(sim_entry_credit(x["credit"], e["entry_slippage"])),
                "fill_notes": "SIM fill"}, allow=st.ACTUAL_COLS)
    print(f"[{slot}] {strat} {structure} credit {total:.2f} stop/side {stop_level:.2f}",
          flush=True)


def do_orb_slot(cfg: dict, day_row: dict, slot: str, chain: dict, expiry: str,
                or_high: float, or_low: float, strat: str = "ORB"):
    """ORB: first close beyond the 09:30-10:00 range (checked at fixed slots)
    buys a debit vertical in the breakout direction; stop at
    stop_loss_frac of the debit; hold to expiry. Once per day. A strategy
    whose config lists `sides` (OCB: CALL only) trades only breakouts in
    those directions — the first breakout the other way CONSUMES the day
    (SKIP/SIDE), so its record is exactly that subset of ORB's."""
    o = cfg[strat.lower()]
    d = day_row["date"]
    spot = spot_of(chain)
    direction = orb_signal(spot, or_high, or_low)
    base = dict(slot=slot, strategy=strat, spot=_fmt(spot), width=o["width"],
                band_lower=_fmt(or_low), band_upper=_fmt(or_high))
    if direction is None:
        st.append("signals", _signal_row(cfg, day_row, action="SKIP",
                                         skip_reason="TRIGGER", **base))
        print(f"[{slot}] {strat} SKIP/TRIGGER (inside range)", flush=True)
        return
    allowed = tuple(s.upper() for s in o.get("sides", ("PUT", "CALL")))
    if direction not in allowed:
        st.append("signals", _signal_row(cfg, day_row, action="SKIP",
                                         skip_reason="SIDE", side=direction,
                                         **base))
        print(f"[{slot}] {strat} SKIP/SIDE ({direction} breakout — day done)",
              flush=True)
        return
    cmap = contract_map(chain, expiry, direction.lower())
    pick = pick_debit_vertical(cmap, direction, spot, o["width"])
    if pick is None:
        _skip_row(cfg, day_row, strat, slot, "DATA", "no debit vertical quotes")
        return
    debit = pick["debit"]
    credit = -debit                                   # sign convention
    stop_level = -debit * (1 - o["stop_loss_frac"])
    new_risk = stop_risk(credit, stop_level, o["contracts"])
    budget = float(day_row.get("risk_budget") or 0)
    if not risk_ok(open_stop_risk(), new_risk, budget):
        st.append("signals", _signal_row(cfg, day_row, action="SKIP",
                                         skip_reason="RISK", side=direction, **base))
        print(f"[{slot}] {strat} SKIP/RISK", flush=True)
        return

    ts = iso(now_et())
    st.append("signals", _signal_row(
        cfg, day_row, ts=ts, action="BUY_VERTICAL", side=direction,
        structure=f"{direction}_DEBIT", state="UP" if direction == "CALL" else "DOWN",
        short_strike=pick["sell"], long_strike=pick["buy"],
        credit_theo=_fmt(credit), short_mid=_fmt(pick["sell_mid"]),
        long_mid=_fmt(pick["buy_mid"]), stop_level=_fmt(stop_level), **base))
    pid = f"{d}-{strat}-{direction}"
    st.append("positions", {
        "position_id": pid, "signal_ts": ts, "strategy": strat,
        "side": direction, "contracts": o["contracts"],
        "short_strike": pick["sell"], "long_strike": pick["buy"],
        "credit_theo": _fmt(credit), "stop_level": _fmt(stop_level)})
    e = sim_cfg(cfg)
    if e:
        st.update_position(pid, {
            "credit_actual": _fmt(sim_entry_credit(credit, e["entry_slippage"])),
            "fill_notes": "SIM fill"}, allow=st.ACTUAL_COLS)
    print(f"[{slot}] {strat} BUY {direction} {pick['buy']}/{pick['sell']} "
          f"debit {debit:.2f} stop {abs(stop_level):.2f}", flush=True)


def do_fly_entry(cfg: dict, day_row: dict, chain: dict, expiry: str,
                 strat: str = "FLY"):
    """FLY: ATM iron butterfly, whole-structure TP/SL (see fly_group_action).
    strat='FLYR': same structure entered as a reload at the current time —
    position ids carry the reload index (FLYR1, FLYR2, ...)."""
    fcfg = cfg[strat.lower()]
    d = day_row["date"]
    if strat == "FLY":
        slot = fcfg["entry_time"]
        pid_stem = f"{d}-FLY"
    else:
        slot = now_et().strftime("%H:%M")
        pid_stem = f"{d}-FLYR{len(st.signals_for(d, 'FLYR')) + 1}"
    spot = spot_of(chain)
    k_atm = round(spot / STRIKE_STEP) * STRIKE_STEP
    wing = fcfg["wing_width"]
    base = dict(slot=slot, strategy=strat, structure="IRON_FLY",
                spot=_fmt(spot), width=wing)
    sides = []
    for side, ks, kl in (("PUT", k_atm, k_atm - wing), ("CALL", k_atm, k_atm + wing)):
        cmap = contract_map(chain, expiry, side.lower())
        cs, cl = cmap.get(ks), cmap.get(kl)
        if cs is None or cl is None or mid(cs) is None or mid(cl) is None:
            _skip_row(cfg, day_row, strat, slot, "DATA", f"missing {ks}/{kl} {side}")
            return
        credit = mid(cs) - mid(cl)
        if credit <= 0:
            _skip_row(cfg, day_row, strat, slot, "CREDIT", f"{side} side")
            return
        sides.append({"side": side, "short": ks, "long": kl, "credit": credit,
                      "short_mid": mid(cs), "long_mid": mid(cl),
                      "short_delta": cs.get("delta")})
    total = sum(x["credit"] for x in sides)
    # Per-side stop_level = side_credit*(1+sl_frac): tracking manages the fly
    # as a group, but this keeps open_stop_risk summing to total*sl_frac*100.
    new_risk = sum(stop_risk(x["credit"], x["credit"] * (1 + fcfg["sl_frac"]),
                             fcfg["contracts"]) for x in sides)
    budget = float(day_row.get("risk_budget") or 0)
    if not risk_ok(open_stop_risk(), new_risk, budget):
        st.append("signals", _signal_row(cfg, day_row, action="SKIP",
                                         skip_reason="RISK", side="BOTH", **base))
        print(f"[{slot}] {strat} SKIP/RISK", flush=True)
        return
    ts = iso(now_et())
    p0, p1 = sides
    st.append("signals", _signal_row(
        cfg, day_row, ts=ts, action="SELL_CONDOR", side="BOTH",
        short_strike=p0["short"], long_strike=p0["long"],
        short_strike_2=p1["short"], long_strike_2=p1["long"],
        credit_theo=_fmt(total), short_delta=_fmt(p0["short_delta"], 3),
        short_mid=_fmt(p0["short_mid"]), long_mid=_fmt(p0["long_mid"]),
        stop_level=_fmt(total * (1 + fcfg["sl_frac"])), **base))
    e = sim_cfg(cfg)
    for x in sides:
        pid = f"{pid_stem}-{x['side']}"
        st.append("positions", {
            "position_id": pid, "signal_ts": ts, "strategy": strat,
            "side": x["side"], "contracts": fcfg["contracts"],
            "short_strike": x["short"], "long_strike": x["long"],
            "credit_theo": _fmt(x["credit"]),
            "stop_level": _fmt(x["credit"] * (1 + fcfg["sl_frac"]))})
        if e:
            st.update_position(pid, {
                "credit_actual": _fmt(sim_entry_credit(x["credit"], e["entry_slippage"])),
                "fill_notes": "SIM fill"}, allow=st.ACTUAL_COLS)
    print(f"[{slot}] {strat} IRON_FLY @ {k_atm:.0f} credit {total:.2f} "
          f"TP {total*(1-fcfg['tp_frac']):.2f} SL {total*(1+fcfg['sl_frac']):.2f}",
          flush=True)


def _close_position(cfg: dict, p: dict, exit_value: float, reason: str):
    contracts = int(float(p.get("contracts") or 1))
    pnl = vertical_pnl(float(p["credit_theo"]), exit_value, contracts)
    st.update_position(p["position_id"],
                       {"exit_ts": iso(now_et()), "exit_value_theo": _fmt(exit_value),
                        "exit_reason": reason, "pnl_theo": _fmt(pnl)},
                       allow=st.EXIT_COLS)
    # Simulated execution closes its own fill — but never overwrites a value a
    # human already typed in.
    e = sim_cfg(cfg)
    ca = (p.get("credit_actual") or "").strip()
    if e and ca and not (p.get("exit_value_actual") or "").strip():
        ev = sim_exit_value(exit_value, reason, e["exit_slippage"])
        st.update_position(p["position_id"], {
            "exit_value_actual": _fmt(ev),
            "pnl_actual": _fmt(vertical_pnl(float(ca), ev, contracts))},
            allow=st.ACTUAL_COLS)
    print(f"  {p['position_id']} {reason} @ {exit_value:.2f} pnl {pnl:+.0f}", flush=True)


def do_pbw_entry(cfg: dict, day_row: dict, chain: dict, expiry: str):
    """PBW: put broken-wing butterfly held to settlement. Journaled as two
    PUT verticals sharing a signal_ts: shorts/lower-long (credit, the wide
    side) and shorts/upper-long (debit convention). No stops, no TP — the
    debit row's stop is unreachable and the credit row's stop_level encodes
    the STRUCTURE's true max loss so the risk budget stays honest; tracking
    skips PBW rows entirely."""
    w = cfg["pbw"]
    d = day_row["date"]
    slot = w["entry_time"]
    spot = spot_of(chain)
    base = dict(slot=slot, strategy="PBW", structure="PUT_BWB",
                spot=_fmt(spot), width=w["width_down"])
    cmap = contract_map(chain, expiry, "put")
    pick = pbw_strikes(cmap, spot, w["short_delta"], w["width_up"],
                       w["width_down"])
    if pick is None:
        _skip_row(cfg, day_row, "PBW", slot, "DATA", "no viable BWB strikes")
        return
    if pick["credit"] < w["min_credit"]:
        st.append("signals", _signal_row(cfg, day_row, action="SKIP",
                                         skip_reason="CREDIT", side="PUT",
                                         **base))
        print(f"[{slot}] PBW SKIP/CREDIT ({pick['credit']:.2f})", flush=True)
        return
    m_k, u_k, l_k = pick["m"], pick["u"], pick["l"]
    cr_wide = mid(cmap[m_k]) - mid(cmap[l_k])      # short m / long l (credit)
    cr_up = mid(cmap[m_k]) - mid(cmap[u_k])        # short m / long u (debit<0)
    # structure max loss (below l): (width_down - width_up - credit) per unit
    max_loss = max(0.05, w["width_down"] - w["width_up"] - pick["credit"])
    new_risk = stop_risk(cr_wide, cr_wide + max_loss, w["contracts"])
    budget = float(day_row.get("risk_budget") or 0)
    if not risk_ok(open_stop_risk(), new_risk, budget):
        st.append("signals", _signal_row(cfg, day_row, action="SKIP",
                                         skip_reason="RISK", side="PUT", **base))
        print(f"[{slot}] PBW SKIP/RISK", flush=True)
        return
    ts = iso(now_et())
    st.append("signals", _signal_row(
        cfg, day_row, ts=ts, action="SELL_BWB", side="PUT",
        short_strike=m_k, long_strike=l_k, short_strike_2=m_k,
        long_strike_2=u_k, credit_theo=_fmt(pick["credit"]),
        short_delta=_fmt(pick["m_delta"], 3), short_mid=_fmt(mid(cmap[m_k])),
        long_mid=_fmt(mid(cmap[l_k])), stop_level="", **base))
    for suffix, lk, cr, stop in (("WIDE", l_k, cr_wide, cr_wide + max_loss),
                                 ("UP", u_k, cr_up, -999.0)):
        pid = f"{d}-PBW-{suffix}"
        st.append("positions", {
            "position_id": pid, "signal_ts": ts, "strategy": "PBW",
            "side": "PUT", "contracts": w["contracts"],
            "short_strike": m_k, "long_strike": lk,
            "credit_theo": _fmt(cr), "stop_level": _fmt(stop)})
        e = sim_cfg(cfg)
        if e:
            st.update_position(pid, {
                "credit_actual": _fmt(sim_entry_credit(cr, e["entry_slippage"])),
                "fill_notes": "SIM fill"}, allow=st.ACTUAL_COLS)
    print(f"[{slot}] PBW BWB {l_k:.0f}/{m_k:.0f}x2/{u_k:.0f} "
          f"credit {pick['credit']:.2f} maxloss {max_loss:.2f}", flush=True)


def do_tracking(cfg: dict, chain: dict, expiry: str):
    """§6.4 — reprice each open side from chain mids; stop / TP.
    FLY is managed as a whole structure; everything else per side."""
    tps = {"BAND": cfg["band"]["take_profit_short"],
           "MEIC": cfg.get("meic", {}).get("take_profit_short", 0.05),
           "MNG": cfg.get("mng", {}).get("take_profit_short", 0.05),
           "MEP": cfg.get("mep", {}).get("take_profit_short", 0.05),
           "MPM": cfg.get("mpm", {}).get("take_profit_short", 0.05),
           "LATE": cfg.get("late", {}).get("take_profit_short", 0.05)}
    tps.update({s: cfg.get(s.lower(), {}).get("take_profit_short", 0.05)
                for s in ISOLATED_STRATS})
    priced = []                              # (position, value, short_mid)
    for p in st.open_positions():
        cmap = contract_map(chain, expiry, p["side"].lower())
        cs, cl = cmap.get(float(p["short_strike"])), cmap.get(float(p["long_strike"]))
        if cs is None or cl is None:
            continue
        ms, ml = mid(cs), mid(cl)
        if ms is None or ml is None:
            continue
        priced.append((p, ms - ml, ms))

    # FLY / FLYR: act on the combined structure only when both sides priced
    groups = {}
    for p, v, _ in priced:
        if p["strategy"] in ("FLY", "FLYR"):
            groups.setdefault((p["strategy"], p.get("signal_ts")), []).append((p, v))
    for (strat, _ts), sides in groups.items():
        if len(sides) != 2:
            continue
        fcfg = cfg.get(strat.lower(), {})
        total_value = sum(v for _, v in sides)
        total_credit = sum(float(p["credit_theo"]) for p, _ in sides)
        act = fly_group_action(total_value, total_credit,
                               fcfg.get("tp_frac", 0.25), fcfg.get("sl_frac", 0.25))
        if act:
            for p, v in sides:
                _close_position(cfg, p, v, act)

    for p, value, ms in priced:
        if p["strategy"] in ("FLY", "FLYR", "PBW"):
            continue          # flies are group-managed; PBW rides to settle
        if stop_triggered(value, float(p["stop_level"])):
            _close_position(cfg, p, value, "STOPPED")
        elif p["strategy"] in tps and ms <= tps[p["strategy"]]:
            _close_position(cfg, p, value, "TP")
        # METF hold_to_expiry: no take-profit; stop only.


def do_settle(cfg: dict, spx_close: float):
    """§6.4 @ 16:00 — settle remaining legs at intrinsic vs the close."""
    for p in st.open_positions():
        v = settle_value(p["side"], float(p["short_strike"]),
                         float(p["long_strike"]), spx_close)
        _close_position(cfg, p, v, "EXPIRED")


def do_containment(d: str, spx_close: float) -> bool:
    """§6.5 @ 16:05 — contained = lower <= close <= upper, feeds tomorrow."""
    brow = band_row_for(d)
    if not brow or (brow.get("contained") or "").strip() != "":
        return False
    contained = int(float(brow["lower"]) <= spx_close <= float(brow["upper"]))
    st.update_band(d, {"spx_close": _fmt(spx_close), "contained": contained})
    print(f"[16:05] contained={contained} close {spx_close:.2f} "
          f"band {brow['lower']}-{brow['upper']}", flush=True)
    return True


# ══════════════════════════════════════════════════════════════════════════════
# The full-day loop (idempotent: re-running mid-day resumes, never duplicates)
# ══════════════════════════════════════════════════════════════════════════════

def cmd_run(cfg: dict):
    import paper_data as pd_
    d = now_et().date()
    ds = d.isoformat()
    if d.weekday() >= 5:
        print(f"{ds} is a weekend — nothing to do.")
        return

    try:
        healed = heal_journal()
        if healed:
            print(f"journal errata applied: {healed} fixes", flush=True)
    except Exception as e:           # errata must never block the day loop
        print(f"journal heal failed: {e}", flush=True)

    day_rows = st.rows_for_date("day", ds)
    if not day_rows:
        pm = at(PREMARKET_TIME, d)
        if now_et() < pm:      # §6.1 runs once at 09:00 — don't sample earlier
            wait = (pm - now_et()).total_seconds()
            print(f"waiting {wait:.0f}s for {PREMARKET_TIME} ET pre-market step",
                  flush=True)
            time.sleep(wait)
    day_row = day_rows[0] if day_rows else do_premarket(cfg, d)
    if day_row["status"] == "SKIPPED_CALENDAR":
        print(f"{ds}: SKIPPED_CALENDAR — no signals today.")
        return
    print(f"paper run {ds} | budget ${float(day_row.get('risk_budget') or 0):.0f} "
          f"| gex {day_row.get('gex_sign')}", flush=True)
    for strat, slot in half_day_late_slots(cfg, ds):
        _skip_row(cfg, day_row, strat, slot, "CALENDAR",
                  f"half day: last entry before {HALF_DAY_LAST_ENTRY}, close 13:00")

    settle_done_flag = {"done": False}

    while True:
        now = now_et()
        if now.date() != d:
            break
        grace = timedelta(minutes=SLOT_GRACE_MIN)
        chain_cache = {}

        def get_chain():
            if "c" not in chain_cache:
                chain_cache["c"] = pd_.chain_0dte()
            return chain_cache["c"]

        # ── METF slots ──
        if cfg["metf"]["enabled"]:
            for slot in pending_metf_slots(cfg, ds):
                t = at(slot, d)
                if now < t:
                    continue
                if now - t > grace:
                    _skip_row(cfg, day_row, "METF", slot, "DATA",
                              "slot missed (engine offline)")
                    continue
                try:
                    chain, expiry = get_chain()
                    closes = pd_.minute_closes(count=60, until=t)
                    do_metf_slot(cfg, day_row, slot, chain, expiry, closes)
                except pd_.PaperDataError as e:
                    _skip_row(cfg, day_row, "METF", slot, "DATA", str(e))

        # ── MEIC slots ──
        if cfg.get("meic", {}).get("enabled"):
            for slot in pending_meic_slots(cfg, ds):
                t = at(slot, d)
                if now < t:
                    continue
                if now - t > grace:
                    _skip_row(cfg, day_row, "MEIC", slot, "DATA",
                              "slot missed (engine offline)")
                    continue
                try:
                    chain, expiry = get_chain()
                    do_meic_slot(cfg, day_row, slot, chain, expiry)
                except pd_.PaperDataError as e:
                    _skip_row(cfg, day_row, "MEIC", slot, "DATA", str(e))

        # ── ORB check slots ──
        if cfg.get("orb", {}).get("enabled"):
            for slot in pending_orb_slots(cfg, ds):
                t = at(slot, d)
                if now < t:
                    continue
                if now - t > grace:
                    _skip_row(cfg, day_row, "ORB", slot, "DATA",
                              "slot missed (engine offline)")
                    continue
                try:
                    chain, expiry = get_chain()
                    orh, orl = pd_.opening_range()
                    do_orb_slot(cfg, day_row, slot, chain, expiry, orh, orl)
                except pd_.PaperDataError as e:
                    _skip_row(cfg, day_row, "ORB", slot, "DATA", str(e))

        # ── OCB check slots (ORB, upside breakouts only) ──
        if cfg.get("ocb", {}).get("enabled"):
            for slot in pending_orb_slots(cfg, ds, "OCB"):
                t = at(slot, d)
                if now < t:
                    continue
                if now - t > grace:
                    _skip_row(cfg, day_row, "OCB", slot, "DATA",
                              "slot missed (engine offline)")
                    continue
                try:
                    chain, expiry = get_chain()
                    orh, orl = pd_.opening_range()
                    do_orb_slot(cfg, day_row, slot, chain, expiry, orh, orl,
                                strat="OCB")
                except pd_.PaperDataError as e:
                    _skip_row(cfg, day_row, "OCB", slot, "DATA", str(e))

        # ── MNG condors (MEIC mechanics, negative-GEX days only) ──
        if cfg.get("mng", {}).get("enabled"):
            for slot in pending_condor_slots(cfg, ds, "MNG"):
                t = at(slot, d)
                if now < t:
                    continue
                if not mng_day_ok(day_row.get("gex_sign")):
                    mng_regime_retry(day_row, ds)
                if not mng_day_ok(day_row.get("gex_sign")):
                    _skip_row(cfg, day_row, "MNG", slot, "REGIME",
                              f"gex={day_row.get('gex_sign') or 'unknown'}")
                    continue
                if now - t > grace:
                    _skip_row(cfg, day_row, "MNG", slot, "DATA",
                              "slot missed (engine offline)")
                    continue
                try:
                    chain, expiry = get_chain()
                    do_meic_slot(cfg, day_row, slot, chain, expiry, strat="MNG")
                except pd_.PaperDataError as e:
                    _skip_row(cfg, day_row, "MNG", slot, "DATA", str(e))

        # ── MEP / MPM put-spread ladders (2026-10-15: put-side edge test)
        #    and the MEIC 2.0 family condor ladders (2026-11-11) ──
        for pstrat in CONDOR_LADDERS:
            if not cfg.get(pstrat.lower(), {}).get("enabled"):
                continue
            for slot in pending_condor_slots(cfg, ds, pstrat):
                t = at(slot, d)
                if now < t:
                    continue
                if now - t > grace:
                    _skip_row(cfg, day_row, pstrat, slot, "DATA",
                              "slot missed (engine offline)")
                    continue
                try:
                    chain, expiry = get_chain()
                    do_meic_slot(cfg, day_row, slot, chain, expiry, strat=pstrat)
                except pd_.PaperDataError as e:
                    _skip_row(cfg, day_row, pstrat, slot, "DATA", str(e))

        # ── PBW morning broken-wing butterfly ──
        if cfg.get("pbw", {}).get("enabled") and pbw_pending(ds):
            t = at(cfg["pbw"]["entry_time"], d)
            if now >= t:
                if now - t > grace:
                    _skip_row(cfg, day_row, "PBW", cfg["pbw"]["entry_time"],
                              "DATA", "entry missed (engine offline)")
                else:
                    try:
                        chain, expiry = get_chain()
                        do_pbw_entry(cfg, day_row, chain, expiry)
                    except pd_.PaperDataError as e:
                        _skip_row(cfg, day_row, "PBW", cfg["pbw"]["entry_time"],
                                  "DATA", str(e))

        # ── LATE final-hour condors ──
        if cfg.get("late", {}).get("enabled"):
            for slot in pending_condor_slots(cfg, ds, "LATE"):
                t = at(slot, d)
                if now < t:
                    continue
                if now - t > grace:
                    _skip_row(cfg, day_row, "LATE", slot, "DATA",
                              "slot missed (engine offline)")
                    continue
                try:
                    chain, expiry = get_chain()
                    do_meic_slot(cfg, day_row, slot, chain, expiry, strat="LATE")
                except pd_.PaperDataError as e:
                    _skip_row(cfg, day_row, "LATE", slot, "DATA", str(e))

        # ── FLY entry ──
        if cfg.get("fly", {}).get("enabled") and fly_pending(ds):
            t = at(cfg["fly"]["entry_time"], d)
            if now >= t:
                if now - t > grace:
                    _skip_row(cfg, day_row, "FLY", cfg["fly"]["entry_time"],
                              "DATA", "entry missed (engine offline)")
                else:
                    try:
                        chain, expiry = get_chain()
                        do_fly_entry(cfg, day_row, chain, expiry)
                    except pd_.PaperDataError as e:
                        _skip_row(cfg, day_row, "FLY", cfg["fly"]["entry_time"],
                                  "DATA", str(e))

        # ── FLYR reload: fresh ATM fly right after the chain takes profit ──
        # Event-driven (no slot): checked every cycle; flyr_due is False
        # until the last FLY/FLYR structure closes at TP, and a data error
        # here just retries next tick — the TP condition doesn't expire.
        if flyr_due(cfg, ds):
            try:
                chain, expiry = get_chain()
                do_fly_entry(cfg, day_row, chain, expiry, strat="FLYR")
            except pd_.PaperDataError as e:
                print(f"FLYR reload delayed (data): {e}", flush=True)

        # ── band snapshot + entry ──
        if cfg["band"]["enabled"]:
            bt, et_ = at(cfg["band"]["band_time"], d), at(cfg["band"]["entry_time"], d)
            if band_row_for(ds) is None and bt <= now <= bt + grace:
                try:
                    chain, expiry = get_chain()
                    do_band_snapshot(cfg, ds, chain, expiry)
                except pd_.PaperDataError as e:
                    print(f"band snapshot failed: {e}", flush=True)
            if (cfg["band"].get("trade_enabled", True)
                    and band_signal_pending(cfg, ds) and now >= et_):
                brow = band_row_for(ds)
                if brow is None and now - et_ > grace:
                    _skip_row(cfg, day_row, "BAND", cfg["band"]["entry_time"],
                              "DATA", "no 10:30 band (engine offline?)")
                elif brow is not None and now - et_ > grace:
                    _skip_row(cfg, day_row, "BAND", cfg["band"]["entry_time"],
                              "DATA", "entry window missed (engine offline)")
                elif brow is not None:
                    try:
                        chain, expiry = get_chain()
                        do_band_entry(cfg, day_row, brow, chain, expiry)
                    except pd_.PaperDataError as e:
                        _skip_row(cfg, day_row, "BAND", cfg["band"]["entry_time"],
                                  "DATA", str(e))

        # ── tracking / settle / containment ──
        settle_hm, contain_hm = close_times(ds)
        settle_t, contain_t = at(settle_hm, d), at(contain_hm, d)
        close_t = at(market_close(ds), d)
        if st.open_positions():
            if now >= settle_t:
                try:
                    px = settle_done_flag.get("px") or pd_.spx_last()
                    settle_done_flag["px"] = px          # one close for settlement AND band.csv
                    do_settle(cfg, px)
                    settle_done_flag["done"] = True
                except pd_.PaperDataError as e:
                    print(f"settle failed (retrying next cycle): {e}", flush=True)
            elif now >= close_t:
                pass                                     # market closed: wait for the final print
            elif now >= at(TRACK_START, d):
                try:
                    chain, expiry = get_chain()
                    do_tracking(cfg, chain, expiry)
                except pd_.PaperDataError as e:
                    print(f"tracking cycle skipped: {e}", flush=True)

        if now >= contain_t:
            brow = band_row_for(ds)
            needs_contain = brow is not None and (brow.get("contained") or "") == ""
            if needs_contain:
                try:
                    px = settle_done_flag.get("px") or pd_.spx_last()
                    settle_done_flag["px"] = px
                    do_containment(ds, px)
                    needs_contain = False
                except pd_.PaperDataError as e:
                    print(f"containment failed (retrying next cycle): {e}", flush=True)
            if not st.open_positions() and not needs_contain:
                break

        # ── sleep until the next scheduled thing (tracking tick at most) ──
        pending = [at(s, d) for s in pending_metf_slots(cfg, ds)
                   if cfg["metf"]["enabled"]]
        if cfg.get("meic", {}).get("enabled"):
            pending += [at(s, d) for s in pending_meic_slots(cfg, ds)]
        if cfg.get("orb", {}).get("enabled"):
            pending += [at(s, d) for s in pending_orb_slots(cfg, ds)]
        if cfg.get("late", {}).get("enabled"):
            pending += [at(s, d) for s in pending_condor_slots(cfg, ds, "LATE")]
        if cfg.get("mng", {}).get("enabled"):
            pending += [at(s, d) for s in pending_condor_slots(cfg, ds, "MNG")]
        for pstrat in CONDOR_LADDERS:
            if cfg.get(pstrat.lower(), {}).get("enabled"):
                pending += [at(s, d)
                            for s in pending_condor_slots(cfg, ds, pstrat)]
        if cfg.get("ocb", {}).get("enabled"):
            pending += [at(s, d) for s in pending_orb_slots(cfg, ds, "OCB")]
        if cfg.get("pbw", {}).get("enabled") and pbw_pending(ds):
            pending.append(at(cfg["pbw"]["entry_time"], d))
        if cfg.get("fly", {}).get("enabled") and fly_pending(ds):
            pending.append(at(cfg["fly"]["entry_time"], d))
        if flyr_due(cfg, ds):   # reload waiting on data — retry soon
            pending.append(now + timedelta(seconds=TRACK_INTERVAL_S))
        if cfg["band"]["enabled"]:
            if band_row_for(ds) is None:
                pending.append(at(cfg["band"]["band_time"], d))
            if cfg["band"].get("trade_enabled", True) and band_signal_pending(cfg, ds):
                pending.append(at(cfg["band"]["entry_time"], d))
        if st.open_positions():
            pending.append(settle_t if now >= settle_t - timedelta(minutes=1)
                           else now + timedelta(seconds=TRACK_INTERVAL_S))
        pending.append(contain_t)
        nxt = min((t for t in pending if t > now), default=now + timedelta(seconds=TRACK_INTERVAL_S))
        time.sleep(max(2.0, min((nxt - now).total_seconds(), 600)))

    print("paper run: day complete.", flush=True)


# ── status / fill ────────────────────────────────────────────────────────────

def cmd_status(cfg: dict):
    ds = now_et().date().isoformat()
    day_rows = st.rows_for_date("day", ds)
    budget = float(day_rows[0]["risk_budget"]) if day_rows and day_rows[0].get("risk_budget") else \
        float(cfg["account_equity"]) * float(cfg["daily_risk_pct"])
    opens = st.open_positions()
    used = open_stop_risk(opens)
    print(f"date {ds} | risk used ${used:.0f} / budget ${budget:.0f} "
          f"| open positions: {len(opens)}")
    if not opens:
        return
    values = {}
    try:
        import paper_data as pd_
        chain, expiry = pd_.chain_0dte()
        for p in opens:
            cmap = contract_map(chain, expiry, p["side"].lower())
            cs, cl = cmap.get(float(p["short_strike"])), cmap.get(float(p["long_strike"]))
            if cs and cl and mid(cs) is not None and mid(cl) is not None:
                values[p["position_id"]] = mid(cs) - mid(cl)
    except Exception as e:
        print(f"  (live repricing unavailable: {e})")
    for p in opens:
        v = values.get(p["position_id"])
        live = f"now {v:.2f} | to stop {float(p['stop_level']) - v:+.2f}" if v is not None else "now n/a"
        print(f"  {p['position_id']:<28} {p['side']:<4} "
              f"{p['short_strike']}/{p['long_strike']} "
              f"credit {p['credit_theo']} stop {p['stop_level']} | {live}")


def apply_fill(position_id: str, credit=None, exit_value=None, note=None) -> dict:
    """Record actual paperMoney fills on a position. Only *_actual columns are
    touched (theo stays immutable). Raises KeyError on unknown position_id.
    Returns the updates written. Used by both the CLI and the dashboard."""
    rows = [r for r in st.read("positions") if r["position_id"] == position_id]
    if not rows:
        raise KeyError(position_id)
    row = rows[0]
    updates = {}
    if credit is not None:
        updates["credit_actual"] = _fmt(credit)
    if exit_value is not None:
        updates["exit_value_actual"] = _fmt(exit_value)
    if note is not None:
        updates["fill_notes"] = note
    ca = updates.get("credit_actual", row.get("credit_actual") or "")
    ea = updates.get("exit_value_actual", row.get("exit_value_actual") or "")
    if ca and ea:
        updates["pnl_actual"] = _fmt(vertical_pnl(
            float(ca), float(ea), int(float(row.get("contracts") or 1))))
    st.update_position(position_id, updates, allow=st.ACTUAL_COLS)
    return updates


def cmd_fill(position_id: str, credit=None, exit_value=None, note=None):
    try:
        updates = apply_fill(position_id, credit, exit_value, note)
    except KeyError:
        print(f"no such position_id: {position_id}", file=sys.stderr)
        sys.exit(1)
    print(f"{position_id}: " + ", ".join(f"{k}={v}" for k, v in updates.items()))


# ── main ─────────────────────────────────────────────────────────────────────

def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="paper_engine",
        description="METF + Band Condor paper-mode signal logger (no order routing)")
    ap.add_argument("--config", default=None, help="path to paper_config.yaml")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run", help="full-day loop (idempotent)")
    sub.add_parser("status", help="open positions, stop distance, risk vs budget")
    f = sub.add_parser("fill", help="record actual paperMoney fills")
    f.add_argument("position_id")
    f.add_argument("--credit", type=float, default=None)
    f.add_argument("--exit", dest="exit_value", type=float, default=None)
    f.add_argument("--note", default=None)
    r = sub.add_parser("report", help="stats from the CSVs alone")
    r.add_argument("--weeks", type=int, default=1)
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    if args.cmd == "run":
        cmd_run(cfg)
    elif args.cmd == "status":
        cmd_status(cfg)
    elif args.cmd == "fill":
        cmd_fill(args.position_id, args.credit, args.exit_value, args.note)
    elif args.cmd == "report":
        import paper_report
        paper_report.run_report(weeks=args.weeks)


if __name__ == "__main__":
    main()
