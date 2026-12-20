"""
tests_paper.py  —  Logicon Capital  ·  paper-mode signal logger tests
=====================================================================
Run before every push:   python3 tests_paper.py
Exits non-zero on any failure. Offline by design: fixture chains only, no
Schwab API, no engine secrets — paper_engine/paper_store/paper_report must
stay importable without .env (spec §9).
"""

import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

import paper_engine as pe
import paper_store as st
import paper_report as pr

PASS = 0


def ok(msg):
    global PASS
    PASS += 1
    print(f"  ✓ {msg}")


def c_(m, delta=None, wide=False):
    """Contract with mid m. wide=True fails the leg_ok quote rail."""
    if wide:
        return {"bid": 0.02, "ask": 2 * m - 0.02, "delta": delta}
    return {"bid": round(m - 0.05, 2), "ask": round(m + 0.05, 2), "delta": delta}


def put_cmap():
    """SPX puts, spot 6000. Credits for 30-wide verticals:
    5990:3.30  5980:2.30  5975:1.90  5970:1.65  5965:1.40  5960:1.20 ..."""
    mids = {5995: 6.0, 5990: 5.0, 5985: 4.2, 5980: 3.5, 5975: 2.9, 5970: 2.45,
            5965: 2.05, 5960: 1.7, 5955: 1.45, 5950: 1.2, 5945: 1.0, 5940: 0.8,
            5935: 0.65, 5930: 0.5, 5925: 0.4, 5920: 0.32, 5915: 0.25,
            5910: 0.2, 5905: 0.15, 5900: 0.12, 5895: 0.10, 5890: 0.08,
            5885: 0.06, 5880: 0.05, 5875: 0.04, 5870: 0.03}
    m = {float(k): c_(v, delta=-0.1) for k, v in mids.items()}
    return m


def call_cmap():
    mids = {6005: 6.0, 6010: 5.0, 6015: 4.2, 6020: 3.5, 6025: 2.9, 6030: 2.45,
            6035: 2.05, 6040: 1.7, 6045: 1.45, 6050: 1.2, 6055: 1.0, 6060: 0.8,
            6065: 0.65, 6070: 0.5, 6075: 0.4, 6080: 0.32, 6085: 0.25,
            6090: 0.2, 6095: 0.15, 6100: 0.12}
    return {float(k): c_(v, delta=0.1) for k, v in mids.items()}


# ── EMA state (§6.2) ─────────────────────────────────────────────────────────
def test_ema_state():
    print("EMA state")
    up = [5900 + i for i in range(60)]
    s, ef, es = pe.metf_state(up, 20, 40)
    assert s == "UP" and ef > es, (s, ef, es)
    assert pe.metf_side(s) == "PUT"
    ok("rising closes -> UP -> PUT vertical")

    down = [6000 - i for i in range(60)]
    s, ef, es = pe.metf_state(down, 20, 40)
    assert s == "DOWN" and pe.metf_side(s) == "CALL"
    ok("falling closes -> DOWN -> CALL vertical")

    flat = [6000.0] * 60
    s, ef, es = pe.metf_state(flat, 20, 40)
    assert ef == es and s == "DOWN", (s, ef, es)
    ok("EMA equality -> DOWN (conservative)")

    s, ef, es = pe.metf_state([6000.0] * 30, 20, 40)   # < slow period
    assert s is None
    ok("too few bars -> no state (DATA skip)")


# ── strike walk (§6.2) ───────────────────────────────────────────────────────
def test_strike_walk():
    print("Strike walk")
    pick, skip = pe.walk_strikes(put_cmap(), "PUT", 6000.0, 30, 1.50, 1.25)
    assert skip is None and pick["short_strike"] == 5970.0 \
        and pick["long_strike"] == 5940.0, pick
    assert abs(pick["credit"] - 1.65) < 1e-9
    ok("puts: furthest OTM with credit >= target (5970/5940 @ 1.65)")

    pick, skip = pe.walk_strikes(call_cmap(), "CALL", 6000.0, 30, 1.50, 1.25)
    assert skip is None and pick["short_strike"] == 6030.0 \
        and pick["long_strike"] == 6060.0, pick
    ok("calls: furthest OTM with credit >= target (6030/6060)")

    # nothing reaches target 5.00 -> best available (nearest OTM), >= min_credit
    pick, skip = pe.walk_strikes(put_cmap(), "PUT", 6000.0, 30, 5.00, 1.25)
    assert skip is None and pick["short_strike"] == 5995.0, pick
    ok("no strike at target -> best available credit")

    # best available below min_credit -> SKIP/CREDIT
    thin = {5990.0: c_(1.5), 5960.0: c_(0.6)}     # credit 0.90 < 1.25
    pick, skip = pe.walk_strikes(thin, "PUT", 6000.0, 30, 1.50, 1.25)
    assert pick is None and skip == "CREDIT"
    ok("best credit < min_credit -> SKIP/CREDIT")

    # junk quote (0.02 x wide) further OTM must be excluded by the leg_ok rail
    junk = put_cmap()
    junk[5900.0] = c_(1.60, wide=True)            # fictional 1.6 mid
    pick, skip = pe.walk_strikes(junk, "PUT", 6000.0, 30, 1.50, 1.25)
    assert pick["short_strike"] == 5970.0, pick
    ok("wide junk quote excluded from the walk")


# ── band math + skew branching (§6.3) ────────────────────────────────────────
def test_band():
    print("Band math / skew branching")
    em, lower, upper, skew = pe.band_metrics(6003.0, 40.0, 0.85)
    assert abs(em - 34.0) < 1e-9 and upper == 6040.0 and lower == 5965.0, \
        (em, lower, upper)
    assert abs(skew - 37.0 / 38.0) < 1e-9
    ok("expected move + 5-pt outward rounding + skew")

    assert pe.band_structure(1.5, 0.80, 1.25) == "CALL_VERTICAL"
    assert pe.band_structure(0.6, 0.80, 1.25) == "PUT_VERTICAL"
    assert pe.band_structure(1.0, 0.80, 1.25) == "IRON_CONDOR"
    assert pe.band_structure(1.25, 0.80, 1.25) == "IRON_CONDOR"   # bounds inclusive
    assert pe.band_structure(0.80, 0.80, 1.25) == "IRON_CONDOR"
    ok("skew 1.5 -> CALL_VERTICAL, 0.6 -> PUT_VERTICAL, 1.0/bounds -> IRON_CONDOR")

    legs = pe._band_side_legs("IRON_CONDOR", 5965.0, 6040.0, 30)
    assert legs == [("PUT", 5965.0, 5935.0), ("CALL", 6040.0, 6070.0)]
    legs = pe._band_side_legs("CALL_VERTICAL", 5965.0, 6040.0, 30)
    assert legs == [("CALL", 6040.0, 6070.0)]
    ok("structure -> legs (condor both sides, vertical cushioned side only)")


# ── containment sizing (§6.3) ────────────────────────────────────────────────
def test_containment():
    print("Containment sizing")
    size, rc, warm = pe.containment_size([1] * 19, 20, 0.70, 0.55)
    assert size == 1.0 and warm is True
    ok("warmup: <20 days history -> size 1.0, flagged")
    size, rc, warm = pe.containment_size([1] * 15 + [0] * 5, 20, 0.70, 0.55)
    assert size == 1.0 and rc == 0.75 and warm is False
    ok("rc 0.75 -> full size")
    size, rc, warm = pe.containment_size([1] * 12 + [0] * 8, 20, 0.70, 0.55)
    assert size == 0.5 and rc == 0.60
    ok("rc 0.60 -> half size")
    size, rc, warm = pe.containment_size([1] * 8 + [0] * 12, 20, 0.70, 0.55)
    assert size is None and rc == 0.40
    ok("rc 0.40 -> SKIP_CONTAINMENT")


# ── stops, settlement, risk budget (§6.2/6.4) ────────────────────────────────
def test_risk_and_stops():
    print("Risk budget / stop / settlement")
    # METF: loss at stop == credit * stop_multiple * 100 * contracts
    credit, stop = 1.50, 1.50 * 2
    assert pe.stop_risk(credit, stop, 1) == 150.0
    ok("METF stop risk = credit * stop_multiple * 100")
    assert pe.risk_ok(1300.0, 150.0, 1500.0)
    assert not pe.risk_ok(1400.0, 150.0, 1500.0)
    ok("cumulative stop risk capped at daily budget -> SKIP/RISK")

    assert pe.stop_triggered(3.00, 3.00) and not pe.stop_triggered(2.99, 3.00)
    ok("stop at spread value >= stop_level")

    # condor side stops at total credit: risk/side = (total - side credit) * 100
    assert pe.stop_risk(1.2, 2.5, 1) == 130.0
    ok("band side stop risk = (total credit - side credit) * 100")

    assert pe.settle_value("PUT", 5970, 5940, 5950.0) == 20.0
    assert pe.settle_value("PUT", 5970, 5940, 5930.0) == 30.0    # capped at width
    assert pe.settle_value("CALL", 6030, 6060, 6000.0) == 0.0
    ok("settlement at intrinsic vs close")
    assert abs(pe.vertical_pnl(1.65, 0.0, 1) - 165.0) < 1e-6
    assert abs(pe.vertical_pnl(1.65, 20.0, 1) + 1835.0) < 1e-6
    ok("pnl = (credit - exit) * 100 * contracts")


# ── simulated execution ──────────────────────────────────────────────────────
def test_sim_execution():
    print("Simulated execution")
    assert pe.sim_cfg({"execution": {"mode": "simulated"}}) is not None
    assert pe.sim_cfg({"execution": {"mode": "off"}}) is None
    assert pe.sim_cfg({}) is None
    ok("execution.mode gates the simulator")
    assert abs(pe.sim_entry_credit(1.65, 0.05) - 1.60) < 1e-9
    assert pe.sim_entry_credit(0.03, 0.05) == 0.0
    ok("entry fill = theo credit - slippage (floored at 0)")
    assert abs(pe.sim_exit_value(3.35, "STOPPED", 0.05) - 3.40) < 1e-9
    assert abs(pe.sim_exit_value(0.05, "TP", 0.05) - 0.10) < 1e-9
    assert pe.sim_exit_value(20.0, "EXPIRED", 0.05) == 20.0
    ok("stop/TP exits pay slippage; expiry settles at intrinsic")


# ── MEIC + ORB (parallel strategies) ─────────────────────────────────────────
def test_meic_orb():
    print("MEIC / ORB")
    cfg = pe.load_config(path="/nonexistent")
    assert cfg["meic"]["enabled"] and cfg["orb"]["enabled"]
    ok("both strategies enabled in defaults")

    assert pe.orb_signal(6010.0, 6005.0, 5990.0) == "CALL"
    assert pe.orb_signal(5980.0, 6005.0, 5990.0) == "PUT"
    assert pe.orb_signal(6000.0, 6005.0, 5990.0) is None
    assert pe.orb_signal(6005.0, 6005.0, 5990.0) is None    # touch is not a break
    ok("ORB: breakout above -> CALL, below -> PUT, inside -> no trigger")

    pick = pe.pick_debit_vertical(call_cmap(), "CALL", 6003.0, 30)
    assert pick["buy"] == 6005.0 and pick["sell"] == 6035.0
    assert abs(pick["debit"] - (6.0 - 2.05)) < 1e-9
    ok("ORB: nearest-the-money debit vertical in breakout direction")

    # debit sign convention: credit=-debit, stop=-debit*(1-frac); the credit
    # engine's stop/pnl/risk math must come out right unchanged
    debit = 3.95
    credit, stop = -debit, -debit * 0.5
    assert abs(pe.stop_risk(credit, stop, 1) - debit * 0.5 * 100) < 1e-6
    assert pe.stop_triggered(-1.90, stop) and not pe.stop_triggered(-2.10, stop)
    # winning to expiry: spread worth 30 -> stored -30
    assert abs(pe.vertical_pnl(credit, -30.0, 1) - (30.0 - debit) * 100) < 1e-6
    # settlement of a call debit stored short=far/long=near comes out negative
    assert pe.settle_value("CALL", 6035.0, 6005.0, 6050.0) == -30.0
    ok("debit sign convention: stop, risk and P/L all correct")

    assert abs(pe.sim_entry_credit(-3.95, 0.05) + 4.00) < 1e-9
    ok("simulated debit fill pays debit + slippage")


# ── FLY + LATE (premium-selling additions) ───────────────────────────────────
def test_fly_late():
    print("FLY / LATE")
    cfg = pe.load_config(path="/nonexistent")
    assert cfg["fly"]["enabled"] and not cfg["late"]["enabled"]
    ok("FLY enabled in defaults; LATE retired (RETIRED.md, 2026-09-29)")

    assert pe.fly_group_action(36.0, 36.0, 0.25, 0.25) is None
    assert pe.fly_group_action(26.9, 36.0, 0.25, 0.25) == "TP"      # <= 27.0
    assert pe.fly_group_action(45.1, 36.0, 0.25, 0.25) == "STOPPED" # >= 45.0
    ok("fly managed as one structure: TP at -25% value, stop at +25%")

    # per-side stop_level credit*(1+sl) makes open risk sum to total*sl*100
    r = pe.stop_risk(18.3, 18.3 * 1.25, 1) + pe.stop_risk(17.7, 17.7 * 1.25, 1)
    assert abs(r - 36.0 * 0.25 * 100) < 1e-6
    ok("fly risk accounting = sl_frac of total credit")


# ── FLYR (reload fly) ────────────────────────────────────────────────────────
def test_flyr():
    print("FLYR reload fly")
    cfg = pe.load_config(path="/nonexistent")
    assert not cfg["flyr"]["enabled"] and cfg["flyr"]["max_reloads"] == 2
    assert pe.flyr_due(cfg, "2026-12-21") is False
    ok("retired 2026-12-20: disabled in defaults (2 reloads max kept for history)")

    def pair(strat, ts, r1=None, r2=None):
        return [{"strategy": strat, "signal_ts": ts, "side": s,
                 "exit_ts": ts if r else "", "exit_reason": r or ""}
                for s, r in (("PUT", r1), ("CALL", r2))]

    # chain-state parsing: order, openness, group exit reason
    rows = pair("FLY", "2026-09-21T13:00:00-04:00", "TP", "TP") + \
        pair("FLYR", "2026-09-21T13:41:00-04:00")
    groups, n_flyr = pe.fly_chain_state(rows)
    assert [g["strategy"] for g in groups] == ["FLY", "FLYR"] and n_flyr == 1
    assert groups[0]["exit_reason"] == "TP" and not groups[0]["open"]
    assert groups[1]["open"] and groups[1]["exit_reason"] == ""
    ok("fly chain groups by (ts, strategy) in entry order")

    act = pe.flyr_reload_action
    tp = [{"strategy": "FLY", "open": False, "exit_reason": "TP"}]
    assert act(tp, 0, 2, "13:41", "14:45") is True
    ok("reload fires after a TP inside the window")
    assert act([], 0, 2, "13:41", "14:45") is False           # no fly today
    assert act(tp, 2, 2, "13:41", "14:45") is False           # budget spent
    assert act(tp, 0, 2, "14:46", "14:45") is False           # too late
    stopped = [{"strategy": "FLY", "open": False, "exit_reason": "STOPPED"}]
    assert act(stopped, 0, 2, "13:41", "14:45") is False      # never chase
    open_ = [{"strategy": "FLY", "open": True, "exit_reason": ""}]
    assert act(open_, 0, 2, "13:41", "14:45") is False        # still working
    mixed = [{"strategy": "FLY", "open": False, "exit_reason": "TP"},
             {"strategy": "FLYR", "open": False, "exit_reason": "EXPIRED"}]
    assert act(mixed, 1, 2, "14:00", "14:45") is False        # last not TP
    ok("no reload without a fresh TP: empty/spent/late/stopped/open/expired")

    # a TP'd reload chains once more while budget and clock allow
    chain2 = [{"strategy": "FLY", "open": False, "exit_reason": "TP"},
              {"strategy": "FLYR", "open": False, "exit_reason": "TP"}]
    assert act(chain2, 1, 2, "14:20", "14:45") is True
    assert act(chain2, 2, 2, "14:20", "14:45") is False
    ok("chain continues on TP up to max_reloads, then stops")


# ── multi-strategy live mirror (order builders + mirror logic; offline) ─────
def test_live_meic():
    print("Live mirror (multi-strategy)")
    import live_meic as lm

    assert lm.strat_of("2026-09-29-MEIC-12:00-PUT") == "MEIC"
    assert lm.strat_of("2026-09-29-FLYR1-CALL") == "FLYR"
    assert lm.strat_of("2026-09-29-ORB-CALL") == "ORB"
    ok("strategy parsed from position ids (FLYR1 -> FLYR)")

    # SPX tick grid: 0.05 below $3.00, 0.10 at/above (off-tick = REJECTED)
    assert lm.spx_tick(1.72, up=False) == 1.70
    assert lm.spx_tick(1.72, up=True) == 1.75
    assert lm.spx_tick(4.48, up=True) == 4.50
    assert lm.spx_tick(2.98, up=True) == 3.00
    ok("limits snap to the SPX 0.05/0.10 tick grid")

    # signed limits: credit spreads concede down, debit spreads pay up
    assert lm.entry_limit(1.90) == 1.85
    assert lm.entry_limit(-8.28) == -8.40         # pay more, tick-legal
    assert lm.reprice_entry(-8.28) == -8.50
    assert lm.close_limit(3.40, 0, True) == 3.50  # pay up to exit a credit
    assert lm.close_limit(-4.10, 0, False) == -4.00  # receive less on debit
    assert lm.close_limit(-0.10, 2, False) == -0.05  # never flips sign
    ok("signed entry/close limits (ORB debit convention)")

    # 2026-09-30 lessons: market-based emergency limits + persistent
    # rejection counter (width-cap limits get REJECTED as away-from-market)
    assert lm.marketable_close_limit(25.40, True) == 29.30   # +15%, tick-legal
    assert lm.marketable_close_limit(1.00, True) == 1.20     # min $0.20 give
    assert lm.marketable_close_limit(-4.00, False) == -3.40  # receive less
    assert lm.marketable_close_limit(-0.10, False) == -0.05  # never flips
    assert lm.rej_count("rung2|rejx2") == 2
    assert lm.rej_count("close rejected x1: blah") == 1
    assert lm.rej_count("rung0") == 0 and lm.rej_count("") == 0
    ok("emergency closes price from live quotes; reject count survives")

    o = lm.vertical_order("PUT", 6600, 6570, "2026-09-29", 1, "OPEN", 1.85)
    assert o["orderType"] == "NET_CREDIT" and o["price"] == "1.85"
    assert [l["instruction"] for l in o["orderLegCollection"]] == \
        ["SELL_TO_OPEN", "BUY_TO_OPEN"]
    d = lm.vertical_order("CALL", 6650, 6620, "2026-09-29", 1, "OPEN", -8.40)
    assert d["orderType"] == "NET_DEBIT" and d["price"] == "8.40"
    dc = lm.vertical_order("CALL", 6650, 6620, "2026-09-29", 1, "CLOSE", -4.00)
    assert dc["orderType"] == "NET_CREDIT" and dc["price"] == "4.00"
    cc = lm.vertical_order("CALL", 6650, 6680, "2026-09-29", 1, "CLOSE", 3.40)
    assert cc["orderType"] == "NET_DEBIT" and \
        [l["instruction"] for l in cc["orderLegCollection"]] == \
        ["BUY_TO_CLOSE", "SELL_TO_CLOSE"]
    ok("credit orders NET_CREDIT/NET_DEBIT, debit orders mirrored (ORB)")

    filled = {"orderLegCollection": [
                 {"legId": 1, "instruction": "SELL_TO_OPEN"},
                 {"legId": 2, "instruction": "BUY_TO_OPEN"}],
              "orderActivityCollection": [{"executionLegs": [
                 {"legId": 1, "price": 2.10, "quantity": 1},
                 {"legId": 2, "price": 0.30, "quantity": 1}]}]}
    assert abs(lm.fill_price(filled) - 1.80) < 1e-9
    ok("net fill price = sells - buys")

    # fee model: pnl_live is net of ~$1.18/leg so it matches Schwab's cash
    assert lm.net_pnl(2.20, 0.00, 1, 2) == 217.64
    assert lm.net_pnl(1.60, 7.60, 1, 4) == -604.72
    assert lm.net_pnl(-8.40, -12.00, 1, 4) == 355.28   # debit spread winner
    ok("net_pnl deducts measured per-leg costs (debit sign too)")

    NOW = "2026-09-29T12:31:00-04:00"
    fresh = {"position_id": "2026-09-29-MEIC-12:30-PUT", "strategy": "MEIC",
             "side": "PUT", "short_strike": "6600", "long_strike": "6570",
             "credit_theo": "1.90", "stop_level": "3.40",
             "signal_ts": "2026-09-29T12:30:05-04:00", "exit_ts": "",
             "exit_reason": "", "exit_value_theo": ""}
    stale = dict(fresh, position_id="2026-09-29-MEIC-12:00-PUT",
                 signal_ts="2026-09-29T12:00:00-04:00")
    A = dict(armed_strats={"MEIC"}, paused=set(), halted=set())
    a = lm.plan_actions([fresh, stale], {}, NOW, **A)
    assert a == [("open", fresh)]
    ok("mirrors only FRESH signals of ARMED strategies")

    orb = dict(fresh, position_id="2026-09-29-ORB-CALL", strategy="ORB",
               signal_ts="2026-09-29T12:30:05-04:00")
    assert lm.plan_actions([orb], {}, NOW, **A) == []
    a = lm.plan_actions([orb], {}, NOW, armed_strats={"MEIC", "ORB"},
                        paused=set(), halted=set())
    assert a == [("open", orb)]
    ok("per-strategy arming: unarmed strategies never mirror")

    assert lm.plan_actions([fresh], {}, NOW, armed_strats={"MEIC"},
                           paused={"MEIC"}, halted=set()) == []
    assert lm.plan_actions([fresh], {}, NOW, armed_strats={"MEIC"},
                           paused=set(), halted={"MEIC"}) == []
    ok("paused / halted are per strategy")

    late_fly = dict(fresh, position_id="2026-09-29-FLY-PUT", strategy="FLY",
                    signal_ts="2026-09-29T13:20:30-04:00")
    assert lm.plan_actions([late_fly], {}, "2026-09-29T13:21:00-04:00",
                           armed_strats={"FLY"}, paused=set(),
                           halted=set()) == []          # after FLY entry_last
    cap_ledger = {f"2026-09-29-MEIC-{i:02d}:00-PUT": {"status": "OPEN"}
                  for i in range(lm.STRATS["MEIC"]["cap"])}
    assert lm.plan_actions([fresh], cap_ledger, NOW, **A) == []
    ok("per-strategy entry cutoffs and side caps")

    stopped = dict(fresh, exit_ts=NOW, exit_reason="STOPPED",
                   exit_value_theo="3.55")
    led = {fresh["position_id"]: {"status": "OPEN"}}
    a = lm.plan_actions([stopped], led, NOW, armed_strats={"MEIC"},
                        paused={"MEIC"}, halted={"MEIC"})
    assert a == [("close", fresh["position_id"], "STOPPED", 3.55)]
    ok("open live sides are managed even while paused/halted")

    # Schwab-sync audit: our ledger vs the account's real positions
    row = {"position_id": "2026-09-29-MEIC-12:00-PUT", "status": "OPEN",
           "side": "PUT", "qty": "1", "short_strike": "7695",
           "long_strike": "7665", "expiry": "2026-09-29"}
    sym = lm.osi_symbol("SPXW", "2026-09-29", "P", 7695)
    pos_ok = [{"instrument": {"symbol": sym}, "shortQuantity": 1,
               "currentDayProfitLoss": 123.4}]
    a = lm.schwab_audit([row], pos_ok, "2026-09-29")
    assert a["ok"] and abs(a["day_pl"] - 123.4) < 1e-9
    a = lm.schwab_audit([row], [], "2026-09-29")
    assert not a["ok"] and a["missing"] == [row["position_id"]]
    other_exp = [{"instrument": {"symbol": lm.osi_symbol("SPXW", "2026-10-17", "C", 7770)},
                  "shortQuantity": 1, "currentDayProfitLoss": 0}]
    assert lm.schwab_audit([], other_exp, "2026-09-29")["ok"]
    ok("audit: match / missing / other-expiry positions untouched")


# ── MNG + PBW (2026-09-29 additions) ─────────────────────────────────────────
def test_mng_pbw():
    print("MNG / PBW")
    cfg = pe.load_config(path="/nonexistent")
    assert cfg["mng"]["enabled"] and cfg["pbw"]["enabled"] is False
    assert cfg["late"]["enabled"] is False
    assert cfg["band"]["enabled"] and cfg["band"]["trade_enabled"] is False
    ok("BAND/LATE/PBW retired (band measurement stays); MNG enabled")
    import yaml as _y
    assert _y.safe_load(open(Path(__file__).resolve().parent / "paper_config.yaml"))["pbw"]["enabled"] is False
    import live_meic as lm
    assert "MNG" in lm.STRATS and lm.STRATS["MNG"] == lm.STRATS["MEIC"]
    ok("PBW retired in the live config too; MNG armable with MEIC's rails (owner 2026-11-07)")
    assert "MIIS" in lm.STRATS and lm.STRATS["MIIS"] == lm.STRATS["MEIC"]
    assert not {"MIIE", "MIIF", "MIIW", "MIIL"} & set(lm.STRATS)
    assert lm.strat_of("2026-12-01-MIIS-12:00-PUT") == "MIIS"
    ok("MIIS armable with MEIC's rails (owner 2026-12-02); the other MEIC 2.0 lanes stay paper-only")

    assert pe.mng_day_ok("negative") is True
    assert pe.mng_day_ok("positive") is False
    assert pe.mng_day_ok("unknown") is False and pe.mng_day_ok("") is False
    ok("MNG trades only on a clean negative-GEX tag")

    # regime over HTTP when gex_bridge is absent (Cloudflare container,
    # owner "fix GEX feed" 2026-11-09): platform.lab -> platform /api/gex
    import os as _os, paper_data as _pd
    class _R:
        def __init__(self, ok, j): self.ok, self._j = ok, j
        def json(self): return self._j
    calls = []
    def _get(url, params=None, timeout=None):
        calls.append((url, params)); return _R(True, {"regime": "Negative Gamma"})
    real_get, real_env = _pd.requests.get, _os.environ.get("LAB_GEX_URL")
    sys.modules.setdefault("gex_bridge", None)        # import fails like in the container
    try:
        _pd.requests.get = _get
        _os.environ.pop("LAB_GEX_URL", None)
        assert _pd.gex_sign() == "unknown" and not calls          # no URL: unchanged behaviour
        _os.environ["LAB_GEX_URL"] = "http://platform.lab/api/gex"
        assert _pd.gex_sign() == "negative" and calls[-1] == ("http://platform.lab/api/gex", {"symbol": "SPX"})
        _pd.requests.get = lambda *a, **k: _R(True, {"regime": "Positive Gamma"})
        assert _pd.gex_sign() == "positive"
        _pd.requests.get = lambda *a, **k: _R(False, {})
        assert _pd.gex_sign() == "unknown"                        # platform down: no MNG trade
        def _boom(*a, **k): raise _pd.requests.RequestException("down")
        _pd.requests.get = _boom
        assert _pd.gex_sign() == "unknown"
    finally:
        _pd.requests.get = real_get
        if real_env is None: _os.environ.pop("LAB_GEX_URL", None)
        else: _os.environ["LAB_GEX_URL"] = real_env
        if sys.modules.get("gex_bridge") is None: sys.modules.pop("gex_bridge", None)
    ok("regime read from the platform over HTTP; any failure stays 'unknown'")

    def c_(m, delta):
        return {"bid": round(m - 0.05, 2), "ask": round(m + 0.05, 2),
                "delta": delta}
    cmap = {}
    for k in range(7600, 7705, 5):
        otm = 7700 - k
        m = max(0.10, 8.0 - otm * 0.07)
        cmap[float(k)] = c_(m, -max(0.02, 0.50 - otm * 0.01))
    pick = pe.pbw_strikes(cmap, 7700.0, 0.20, 25, 30)
    assert pick is not None
    assert pick["u"] - pick["m"] == 25 and pick["m"] - pick["l"] == 30
    assert abs(abs(cmap[pick["m"]]["delta"]) - 0.20) <= 0.03
    exp = 2 * (cmap[pick["m"]]["bid"] + cmap[pick["m"]]["ask"]) / 2 \
        - (cmap[pick["u"]]["bid"] + cmap[pick["u"]]["ask"]) / 2 \
        - (cmap[pick["l"]]["bid"] + cmap[pick["l"]]["ask"]) / 2
    assert abs(pick["credit"] - exp) < 1e-9
    ok("PBW picks ~20-delta shorts with both wings present, prices the credit")

    assert pe.pbw_strikes({}, 7700.0, 0.20, 25, 30) is None
    ok("PBW returns None when no viable strikes (-> SKIP/DATA row)")

    # v2 geometry (2026-10-08): on a realistic 0DTE curve — delta collapses
    # geometrically OTM — the v1 structure (0.20-delta, +25/-30) prices
    # NEGATIVE (why v1 logged SKIP/CREDIT every single session and never
    # traded), while v2 (0.30-delta, +10/-40) prices a genuine credit.
    assert (cfg["pbw"]["short_delta"], cfg["pbw"]["width_up"],
            cfg["pbw"]["width_down"]) == (0.30, 10, 40)
    def c2(k):
        otm = max(0.0, 7700 - k)
        px = 27.0 * 0.45 * (0.98 ** otm)
        return {"bid": round(px - 0.05, 2), "ask": round(px + 0.05, 2),
                "delta": -max(0.015, round(0.50 * (0.98 ** otm), 3))}
    cmap2 = {float(k): c2(k) for k in range(7540, 7705, 5)}
    v1 = pe.pbw_strikes(cmap2, 7700.0, 0.20, 25, 30)
    v2 = pe.pbw_strikes(cmap2, 7700.0, cfg["pbw"]["short_delta"],
                        cfg["pbw"]["width_up"], cfg["pbw"]["width_down"])
    assert v1 is not None and v1["credit"] < cfg["pbw"]["min_credit"]
    assert v2 is not None and v2["credit"] >= cfg["pbw"]["min_credit"]
    ok("PBW v2 geometry prices a real credit where v1 priced a debit")

    # risk accounting: the credit row carries the STRUCTURE max loss
    credit = 0.55
    max_loss = 30 - 25 - credit          # width_down - width_up - credit
    r = pe.stop_risk(4.20, 4.20 + max_loss, 1)
    assert abs(r - max_loss * 100) < 1e-6
    assert pe.stop_risk(-3.0, -999.0, 1) == 0.0     # debit row: no stop risk
    ok("PBW risk budget = bounded structure loss; unreachable stops cost 0")


# ── settlement close fallback (2026-10-08) ───────────────────────────────────
def test_settle_fallback():
    print("settlement close fallback")
    days = [{"date": "2026-09-29", "prior_close": "7683.69"},
            {"date": "2026-09-30", "prior_close": "7670.84"}]
    assert pe._next_session_prior_close("2026-09-29", days) == 7670.84
    assert pe._next_session_prior_close("2026-09-30", days) is None
    # beyond a 3-day gap the next session's prior_close may belong to a
    # DIFFERENT day — refuse rather than book a wrong settlement
    far = [{"date": "2026-09-25", "prior_close": "7650.00"},
           {"date": "2026-09-30", "prior_close": "7670.84"}]
    assert pe._next_session_prior_close("2026-09-25", far) is None
    # Fri -> Mon (3 calendar days) is the normal weekend hop — accepted
    wk = [{"date": "2026-10-02", "prior_close": "7700.00"},
          {"date": "2026-10-05", "prior_close": "7712.34"}]
    assert pe._next_session_prior_close("2026-10-02", wk) == 7712.34
    assert pe._next_session_prior_close("2026-10-02", []) is None
    ok("missing 16:05 close falls back to next session's prior_close (<=3d)")

    # errata table self-check: pnl_theo = credit * 100 for an OTM expiry
    for pid, (_bad, pnl_t, pnl_a) in pe._ERRATA_20260929.items():
        assert pid.startswith("2026-09-29-MEIC") and float(pnl_t) > 0
        assert float(pnl_a) == float(pnl_t) - 5.0   # SIM fill slip 0.05/side
    ok("2026-09-29 errata rows are the expired-worthless truth")


# ── shipped config must agree with the registry (2026-10-10) ────────────────
def test_config_file():
    print("paper_config.yaml agrees with the registry")
    # load_config() with no path reads the REAL shipped yaml — this is the
    # merged config the hub actually trades. A stale override here silently
    # shadowed both the METF retirement and the PBW v2 re-spec for a day.
    cfg = pe.load_config()
    assert cfg["metf"]["enabled"] is False          # retired 2026-10-08
    assert cfg["late"]["enabled"] is False          # retired 2026-09-29
    assert cfg["band"]["trade_enabled"] is False    # retired 2026-09-29
    assert (cfg["pbw"]["short_delta"], cfg["pbw"]["width_up"],
            cfg["pbw"]["width_down"]) == (0.30, 10, 40)   # v2 geometry
    ok("shipped config carries the retirements and PBW v2 — no shadowing")


# ── MEP / MPM / OCB (2026-10-15 additions, born from the journal) ───────────
def test_new_systems():
    print("MEP / MPM / OCB")
    cfg = pe.load_config()
    for k in ("mpm", "ocb"):                 # kept on paper (owner 2026-11-08)
        assert cfg[k]["enabled"], k
    assert cfg["mep"]["enabled"] is False    # RETIRED 2026-11-08 (owner)
    assert pe.load_config(path="/nonexistent")["mep"]["enabled"] is False
    assert cfg["mep"]["sides"] == ["PUT"] and cfg["mpm"]["sides"] == ["PUT"]
    assert cfg["mep"]["slots"] == cfg["meic"]["slots"]       # clean A/B
    assert cfg["mpm"]["slots"] == ["10:00", "10:30", "11:00"]
    assert cfg["mep"]["stop_mult"] == 2.0 == cfg["mpm"]["stop_mult"]
    assert cfg["ocb"]["sides"] == ["CALL"]
    assert cfg["ocb"]["check_slots"] == cfg["orb"]["check_slots"]
    # MEIC itself is untouched: no sides filter, stop_mult defaults to 1.0
    assert "sides" not in cfg["meic"] and "stop_mult" not in cfg["meic"]
    ok("MEP mirrors MEIC's put half; MPM is the morning ladder; OCB = ORB calls")

    # single-side stop matches the condor's management: 2 x own credit
    # reproduces the per-side stop MEIC sets at the condor's TOTAL credit
    assert abs(1.55 * 2.0 - (1.55 + 1.55)) < 1e-9
    r = pe.stop_risk(1.55, 1.55 * 2.0, 1)
    assert abs(r - 155.0) < 1e-6
    ok("stop_mult 2.0 reproduces MEIC's effective per-side stop distance")

    # OCB day-consumption semantics: a SIDE skip ends the day like a trade
    assert pe.orb_traded("2099-01-01", "OCB") is False
    assert pe.pending_orb_slots(cfg, "2099-01-01", "OCB") == cfg["ocb"]["check_slots"]
    assert pe.pending_condor_slots(cfg, "2099-01-01", "MEP") == cfg["mep"]["slots"]
    ok("pending helpers resolve the new strategies; empty day = full schedule")


# ── MEIC 2.0 family (owner 2026-11-11: "go MEIC 2.0") ────────────────────────
def test_meic2():
    print("MEIC 2.0 family")
    cfg = pe.load_config()
    fam = ("MIIS", "MIIE", "MIIF", "MIIW", "MIIL")
    assert pe.ISOLATED_STRATS == fam
    for s in fam:
        m = cfg[s.lower()]
        assert m["own_budget"] == 5000 and m["contracts"] == 1, s
    # owner 12A, 2026-12-20: MIIS stays; the other four are retired
    assert cfg["miis"]["enabled"]
    assert not any(cfg[s]["enabled"] for s in ("miie", "miif", "miiw", "miil"))
    meic = cfg["meic"]
    # each lane changes exactly ONE thing vs MEIC
    assert cfg["miis"]["stop_mult"] == 1.5 and cfg["miis"]["slots"] == meic["slots"]
    assert cfg["miie"]["slots"] == ["11:00", "11:30", "12:00", "12:30", "13:00", "13:30"]
    assert (cfg["miif"]["side_credit"], cfg["miif"]["min_side_credit"]) == (1.00, 0.80)
    assert cfg["miiw"]["wing_width"] == 50 and cfg["miiw"]["side_credit"] == meic["side_credit"]
    assert cfg["miil"]["same_side_lockout"] is True and "same_side_lockout" not in meic
    import live_meic as lm
    assert set(fam) & set(lm.STRATS) == {"MIIS"}  # only MIIS armable (owner 2026-12-02)
    import re
    for s in fam:                                 # live's id parser reads the code whole
        assert re.match(r"\d{4}-\d{2}-\d{2}-([A-Z]+)", f"2026-11-12-{s}-12:00-PUT").group(1) == s
    ok("five lanes, one change each vs MEIC, paper only, ids parse")

    # isolated risk: the shared book never sees MEIC 2.0 positions
    ps = [{"strategy": "MEIC", "credit_theo": "1.50", "stop_level": "3.00", "contracts": "1"},
          {"strategy": "MIIS", "credit_theo": "1.50", "stop_level": "4.50", "contracts": "1"},
          {"strategy": "MIIL", "credit_theo": "1.50", "stop_level": "3.00", "contracts": "1"}]
    assert pe.open_stop_risk(ps) == 150.0
    assert pe.open_stop_risk(ps, strategy="MIIS") == 300.0
    assert pe.open_stop_risk(ps, strategy="MIIL") == 150.0
    ok("shared budget excludes MEIC 2.0; each lane sums only its own risk")

    # end to end with stubbed market data: lockout + own budget
    st.DATA_DIR = Path(tempfile.mkdtemp(prefix="paper_m2_"))
    d = "2026-11-12"
    day_row = {"date": d, "risk_budget": "1"}      # shared budget exhausted
    saved = (pe.spot_of, pe.contract_map, pe.walk_strikes, pe.now_et)
    try:
        pe.spot_of = lambda chain: 6000.0
        pe.contract_map = lambda chain, expiry, side: {}
        pe.walk_strikes = lambda cmap, side, spot, w, tgt, mn: (
            {"short_strike": 6050.0 if side == "CALL" else 5950.0,
             "long_strike": 6080.0 if side == "CALL" else 5920.0,
             "credit": 1.50, "short_delta": 0.1, "short_mid": 2.0, "long_mid": 0.5}, None)
        pe.now_et = lambda: datetime(2026, 11, 12, 12, 0, tzinfo=pe.ET)
        pe.do_meic_slot(cfg, day_row, "12:00", {}, d, strat="MEIC")
        pe.do_meic_slot(cfg, day_row, "12:00", {}, d, strat="MIIL")
        sig = {r["strategy"]: r for r in st.read("signals")}
        assert sig["MEIC"]["skip_reason"] == "RISK"           # shared rail intact
        assert sig["MIIL"]["action"] == "SELL_CONDOR"         # own budget
        # stop the PUT side, then the next slot sells the CALL spread only
        st.update_position(f"{d}-MIIL-12:00-PUT", {"exit_ts": f"{d}T12:20:00",
                           "exit_reason": "STOPPED", "exit_value_theo": "3.00",
                           "pnl_theo": "-150"}, allow=st.EXIT_COLS)
        assert pe.stopped_sides_today(d, "MIIL") == {"PUT"}
        pe.do_meic_slot(cfg, day_row, "12:30", {}, d, strat="MIIL")
        r = [x for x in st.read("signals") if x["slot"] == "12:30"][0]
        assert r["action"] == "SELL_VERTICAL" and r["side"] == "CALL"
        assert abs(float(r["stop_level"]) - 3.00) < 1e-9     # condor management kept
        pos = [p for p in st.read("positions") if p["position_id"].startswith(f"{d}-MIIL-12:30")]
        assert [p["side"] for p in pos] == ["CALL"]
        st.update_position(f"{d}-MIIL-12:00-CALL", {"exit_ts": f"{d}T12:40:00",
                           "exit_reason": "STOPPED", "exit_value_theo": "3.00",
                           "pnl_theo": "-150"}, allow=st.EXIT_COLS)
        pe.do_meic_slot(cfg, day_row, "13:00", {}, d, strat="MIIL")
        r = [x for x in st.read("signals") if x["slot"] == "13:00"][0]
        assert r["action"] == "SKIP" and r["skip_reason"] == "LOCKOUT"
        # MIIS stop at 1.5x the condor credit
        pe.do_meic_slot(cfg, day_row, "12:00", {}, d, strat="MIIS")
        r = [x for x in st.read("signals") if x["strategy"] == "MIIS"][0]
        assert abs(float(r["stop_level"]) - 4.50) < 1e-9
        # own budget does bind: a tiny budget skips on RISK
        tiny = dict(cfg); tiny["miiw"] = dict(cfg["miiw"], own_budget=100)
        pe.do_meic_slot(tiny, day_row, "12:00", {}, d, strat="MIIW")
        r = [x for x in st.read("signals") if x["strategy"] == "MIIW"][0]
        assert r["skip_reason"] == "RISK"
    finally:
        pe.spot_of, pe.contract_map, pe.walk_strikes, pe.now_et = saved
    ok("lockout drops a stopped side, then the day; own budget isolates and binds")


# ── Strike-overlap fix (owner 2026-11-13: "fix overlap rejections") ─────────
def test_overlap_fix():
    print("Live strike-overlap fix")
    import live_meic as lm
    held = [{"side": "PUT", "status": "OPEN", "short_strike": "7600", "long_strike": "7570"},
            {"side": "CALL", "status": "OPEN", "short_strike": "7660", "long_strike": "7690"},
            {"side": "PUT", "status": "CLOSED", "short_strike": "7620", "long_strike": "7590"}]
    # the 2026-11-11 13:30 case: new put 7630/7600, 7600 already short -> 7595
    assert lm.overlap_fix("PUT", 7630, 7600, held) == (7595.0, 5.0, None)
    # calls shift UP; a closed row never blocks; no collision = unchanged
    assert lm.overlap_fix("CALL", 7630, 7660, held) == (7665.0, 5.0, None)
    assert lm.overlap_fix("PUT", 7650, 7620, held) == (7620.0, 0.0, None)
    assert lm.overlap_fix("PUT", 7640, 7610, held) == (7610.0, 0.0, None)
    # the reverse case (selling a strike we hold long) cannot be fixed
    assert lm.overlap_fix("PUT", 7570, 7540, held)[2] == "short-on-held-long"
    crowd = held + [{"side": "PUT", "status": "OPEN", "short_strike": "7595", "long_strike": "7565"},
                    {"side": "PUT", "status": "OPEN", "short_strike": "7590", "long_strike": "7560"}]
    assert lm.overlap_fix("PUT", 7630, 7600, crowd)[2] == "no-free-strike"
    assert lm.OVERLAP_SHIFT == {"MNG", "MEIC", "MIIS"}  # owner 2026-11-17 "enable overlap fix MEIC"
    ok("collisions move the long 5 pts further out; closed rows ignored; unfixable flagged")

    class Br:
        def __init__(self): self.orders = []
        def place(self, o): self.orders.append(o); return "dry-1"
    lm_log, lm.log = lm.log, (lambda m: None)
    try:
        p = {"position_id": "2026-11-11-MNG-13:30-PUT", "strategy": "MNG", "side": "PUT",
             "short_strike": "7630.0", "long_strike": "7600.0", "credit_theo": "1.75",
             "signal_ts": "2026-11-11T13:30:05-05:00"}
        b, ledger = Br(), {}
        lm._open_side(b, ledger, p, "2026-11-11", held_rows=held)
        legs = b.orders[0]["orderLegCollection"]
        assert legs[1]["instrument"]["symbol"].endswith("P07595000"), legs[1]
        r = ledger[p["position_id"]]
        assert r["long_strike"] == "7595.0" and r["shift"] == "5" and r["status"] == "OPENING"
        # real-money MEIC now shifts the same way
        b2, l2 = Br(), {}
        lm._open_side(b2, l2, dict(p, position_id="2026-11-11-MEIC-13:30-PUT", strategy="MEIC"),
                      "2026-11-11", held_rows=held)
        assert b2.orders[0]["orderLegCollection"][1]["instrument"]["symbol"].endswith("P07595000")
        assert l2["2026-11-11-MEIC-13:30-PUT"]["shift"] == "5"
        # a strategy outside the set (FLY) still sends the original strikes
        b5, l5 = Br(), {}
        lm._open_side(b5, l5, dict(p, position_id="2026-11-11-FLY-13:30-PUT", strategy="FLY"),
                      "2026-11-11", held_rows=held)
        assert b5.orders[0]["orderLegCollection"][1]["instrument"]["symbol"].endswith("P07600000")
        assert l5["2026-11-11-FLY-13:30-PUT"]["shift"] == ""
        # an enabled strategy skips the unfixable case without sending
        b3, l3 = Br(), {}
        lm._open_side(b3, l3, dict(p, short_strike="7570.0", long_strike="7540.0"),
                      "2026-11-11", held_rows=held)
        assert not b3.orders and l3[p["position_id"]]["status"] == "SKIPPED"
        # legacy call (no held rows) is unchanged
        b4, l4 = Br(), {}
        lm._open_side(b4, l4, p, "2026-11-11")
        assert b4.orders[0]["orderLegCollection"][1]["instrument"]["symbol"].endswith("P07600000")
    finally:
        lm.log = lm_log
    assert "shift" in lm.LEDGER_COLS
    ok("MNG and MEIC send the shifted long and record it; other strategies unchanged")


def test_stop_exits():
    print("Live stop exits (safe replace + fast stops)")
    import live_meic as lm
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    T0 = datetime(2026, 11, 16, 13, 27, 22, tzinfo=ZoneInfo("America/New_York"))
    clock = {"t": T0}

    class Br:
        def __init__(self, status="WORKING", value=None):
            self.orders, self.cancels, self.st, self.value = [], [], status, value
        def place(self, o): self.orders.append(o); return f"oid{len(self.orders)}"
        def cancel(self, oid): self.cancels.append(oid)
        def status(self, oid):
            return {"status": self.st, "orderActivityCollection": [], "statusDescription": "x"}
        def quotes(self, syms):
            if self.value is None: return {}
            return {syms[0]: {"quote": {"bidPrice": self.value + 1.0, "askPrice": self.value + 1.0}},
                    syms[1]: {"quote": {"bidPrice": 1.0, "askPrice": 1.0}}}

    def row(pid, reason="STOPPED"):
        return {"position_id": pid, "side": "PUT", "short_strike": "7410.0", "long_strike": "7380.0",
                "expiry": "2026-11-16", "qty": "1", "status": "OPEN", "credit_fill": "1.60",
                "note": "", "shift": "", "exit_reason": reason}
    saved = lm._now, lm.log
    lm._now, lm.log = (lambda: clock["t"]), (lambda m: None)
    try:
        # a strategy outside the fast set (FLY): theo ladder, 240 s per rung
        b, r = Br(value=8.0), row("2026-11-16-FLY-12:30-PUT")
        lm._close_side(b, r, "STOPPED", 3.70)
        assert r["close_limit"] == "3.80" and r["status"] == "CLOSING"
        clock["t"] = T0 + timedelta(seconds=60); lm._poll_closing(b, r)
        assert not b.cancels and len(b.orders) == 1
        # after 240 s: cancel only -- NO replacement in the same pass
        clock["t"] = T0 + timedelta(seconds=250); lm._poll_closing(b, r)
        assert b.cancels == ["oid1"] and len(b.orders) == 1 and "|cxl@" in r["note"]
        # still working at Schwab: never send a second close beside it
        clock["t"] = T0 + timedelta(seconds=280); lm._poll_closing(b, r)
        assert len(b.orders) == 1 and len(b.cancels) == 1
        # unconfirmed for > 60 s: the cancel is re-sent, still no new order
        clock["t"] = T0 + timedelta(seconds=320); lm._poll_closing(b, r)
        assert len(b.orders) == 1 and len(b.cancels) == 2
        # cancel confirmed: the next rung goes out (theo 3.70 + 0.30)
        b.st = "CANCELED"; clock["t"] = T0 + timedelta(seconds=330); lm._poll_closing(b, r)
        assert len(b.orders) == 2 and r["close_limit"] == "4.00" and "cxl" not in r["note"]
        assert r["note"].startswith("rung1") and r["status"] == "CLOSING"
        ok("step-up waits for Schwab to confirm the cancel (the 'oversold' rejections)")

        # a fill that lands while the cancel is pending is booked, not replaced
        b, r = Br(), row("2026-11-16-FLY-13:00-PUT")
        clock["t"] = T0; lm._close_side(b, r, "STOPPED", 4.20)
        clock["t"] = T0 + timedelta(seconds=250); lm._poll_closing(b, r)
        b.st = "FILLED"; clock["t"] = T0 + timedelta(seconds=260); lm._poll_closing(b, r)
        assert r["status"] == "CLOSED" and len(b.orders) == 1
        ok("a fill during the pending cancel is booked once")

        # a genuine rejection after the cancel still uses the capped retry path
        b, r = Br(), row("2026-11-16-FLY-13:30-PUT")
        clock["t"] = T0; lm._close_side(b, r, "STOPPED", 4.20)
        clock["t"] = T0 + timedelta(seconds=250); lm._poll_closing(b, r)
        b.st = "REJECTED"; clock["t"] = T0 + timedelta(seconds=260); lm._poll_closing(b, r)
        assert r["status"] == "OPEN" and lm.rej_count(r["note"]) == 1
        ok("real rejections keep the 3-strike rule")

        # MNG (fast set): first stop order priced from the market, never below theo
        assert lm.STOP_FAST == {"MNG", "MEIC", "MIIS"}    # owner 2026-11-17 "enable fast stops MEIC"
        bm, rm = Br(value=8.0), row("2026-11-16-MEIC-12:30-PUT")
        clock["t"] = T0; lm._close_side(bm, rm, "STOPPED", 3.70)
        assert rm["close_limit"] == "9.20"         # Monday's case: market-priced at once
        b, r = Br(value=8.0), row("2026-11-16-MNG-12:30-PUT")
        clock["t"] = T0; lm._close_side(b, r, "STOPPED", 3.70)
        assert r["close_limit"] == "9.20", r["close_limit"]      # 8.00 + 15%
        b2, r2 = Br(value=2.0), row("2026-11-16-MNG-13:00-PUT")
        lm._close_side(b2, r2, "STOPPED", 3.70)
        assert r2["close_limit"] == "3.80"         # market below theo: theo wins
        b3, r3 = Br(value=None), row("2026-11-16-MNG-13:30-PUT")
        lm._close_side(b3, r3, "STOPPED", 3.70)
        assert r3["close_limit"] == "3.80"         # no quotes: theo ladder
        b4, r4 = Br(value=8.0), row("2026-11-16-MNG-14:00-PUT", "TP")
        lm._close_side(b4, r4, "TP", 0.10)
        assert r4["close_limit"] == "0.20"         # take-profits stay patient
        ok("fast stops price from live quotes; TP and quote-less closes unchanged")

        # ...and re-price every 30 s from fresh quotes, up to 8 times
        clock["t"] = T0 + timedelta(seconds=31); lm._poll_closing(b, r)
        assert b.cancels == ["oid1"]
        b.st, b.value = "CANCELED", 9.0
        clock["t"] = T0 + timedelta(seconds=35); lm._poll_closing(b, r)
        assert len(b.orders) == 2 and r["close_limit"] == "10.40", r["close_limit"]
        b.st = "WORKING"
        r["note"] = "rung8|rejx0"; clock["t"] = T0 + timedelta(seconds=200); lm._poll_closing(b, r)
        assert len(b.cancels) == 1                 # top rung: left working, no loop
        b4.st = "WORKING"; clock["t"] = T0 + timedelta(seconds=100); lm._poll_closing(b4, r4)
        assert not b4.cancels                      # a TP keeps the 240 s rung
        ok("fast stops step up every 30 s from fresh quotes; capped; TPs keep 240 s")
    finally:
        lm._now, lm.log = saved


# ── shared .env fallback for token refresh ───────────────────────────────────
def test_fee_fix():
    print("Live ledger fee correction (2026-11-15)")
    import live_meic as lm, tempfile, csv
    from pathlib import Path
    old = (lm.LIVE_DIR, lm.LEDGER)
    d = Path(tempfile.mkdtemp()); lm.LIVE_DIR, lm.LEDGER = d, d / "live_trades.csv"
    try:
        base = {c: "" for c in lm.LEDGER_COLS}
        rows = {
            "2026-09-24-MEIC-12:00-CALL": {**base, "position_id": "2026-09-24-MEIC-12:00-CALL", "qty": "1",
                                           "status": "CLOSED", "credit_fill": "1.60", "close_fill": "7.60", "pnl_live": "-600.0"},
            "2026-09-23-MEIC-12:00-CALL": {**base, "position_id": "2026-09-23-MEIC-12:00-CALL", "qty": "1",
                                           "status": "EXPIRED", "credit_fill": "2.20", "close_fill": "0.00", "pnl_live": "220.0"},
            "2026-09-23-MEIC-12:30-PUT": {**base, "position_id": "2026-09-23-MEIC-12:30-PUT", "qty": "1",   # already net: untouched
                                          "status": "EXPIRED", "credit_fill": "1.70", "close_fill": "0.00", "pnl_live": "167.64"},
            "2026-10-01-MEIC-12:00-PUT": {**base, "position_id": "2026-10-01-MEIC-12:00-PUT", "qty": "1",   # not on the list
                                          "status": "EXPIRED", "credit_fill": "1.00", "close_fill": "0", "pnl_live": "100.0"}}
        lm._write_ledger(rows)
        r = lm.fix_fee_rows()
        L = lm.read_ledger()
        assert sorted(r["changed"]) == ["2026-09-23-MEIC-12:00-CALL", "2026-09-24-MEIC-12:00-CALL"]
        ok("only gross rows on the list change")
        assert L["2026-09-24-MEIC-12:00-CALL"]["pnl_live"] == "-604.72"
        ok("closed spread: 4 legs x $1.18")
        assert L["2026-09-23-MEIC-12:00-CALL"]["pnl_live"] == "217.64"
        ok("expired spread: 2 legs x $1.18")
        assert L["2026-09-23-MEIC-12:30-PUT"]["pnl_live"] == "167.64" and L["2026-10-01-MEIC-12:00-PUT"]["pnl_live"] == "100.0"
        ok("rows already net, or not listed, are left alone")
        assert lm.FEE_FIX_NOTE in L["2026-09-24-MEIC-12:00-CALL"]["note"] and r["fees"] == 7.08
        ok("tagged; fees total right")
        assert lm.fix_fee_rows()["changed"] == []
        ok("a rerun changes nothing")
    finally:
        lm.LIVE_DIR, lm.LEDGER = old


def test_env_fallback():
    print("Shared .env fallback")
    import tempfile
    import schwab_auth as sa
    d = Path(tempfile.mkdtemp(prefix="envtest_"))
    (d / ".env").write_text('# comment\nSCHWAB_APP_KEY="k123"\nSCHWAB_APP_SECRET=s456\nOTHER=x\n')
    vals = sa._parse_env_file(d / ".env")
    assert vals["SCHWAB_APP_KEY"] == "k123" and vals["SCHWAB_APP_SECRET"] == "s456"
    assert sa._parse_env_file(d / "missing.env") == {}
    ok("app key falls back to the .env beside the shared tokens.json")


# ── store: idempotent slots, immutable theo columns (§9) ─────────────────────
def test_store():
    print("Store idempotency / immutability")
    st.DATA_DIR = Path(tempfile.mkdtemp(prefix="paper_test_"))
    cfg = pe.load_config(path="/nonexistent")           # pure defaults
    d = date.today().isoformat()

    assert pe.pending_metf_slots(cfg, d) == cfg["metf"]["slots"]
    st.append("signals", {"ts": f"{d}T10:00:05-04:00", "date": d,
                          "slot": "10:00", "strategy": "METF", "action": "SKIP",
                          "skip_reason": "CREDIT"})
    assert pe.pending_metf_slots(cfg, d) == cfg["metf"]["slots"][1:]
    st.append("signals", {"ts": f"{d}T10:00:06-04:00", "date": d,
                          "slot": "10:00", "strategy": "METF", "action": "SKIP",
                          "skip_reason": "CREDIT"})
    assert pe.pending_metf_slots(cfg, d) == cfg["metf"]["slots"][1:]
    ok("a logged slot never re-runs (restart-safe)")

    assert pe.pending_meic_slots(cfg, d) == cfg["meic"]["slots"]
    st.append("signals", {"ts": f"{d}T12:00:03-04:00", "date": d, "slot": "12:00",
                          "strategy": "MEIC", "action": "SELL_CONDOR"})
    assert pe.pending_meic_slots(cfg, d) == cfg["meic"]["slots"][1:]
    assert pe.pending_orb_slots(cfg, d) == cfg["orb"]["check_slots"]
    st.append("signals", {"ts": f"{d}T10:30:03-04:00", "date": d, "slot": "10:30",
                          "strategy": "ORB", "action": "SKIP", "skip_reason": "TRIGGER"})
    assert pe.pending_orb_slots(cfg, d) == cfg["orb"]["check_slots"][1:]
    st.append("signals", {"ts": f"{d}T11:30:03-04:00", "date": d, "slot": "11:30",
                          "strategy": "ORB", "action": "BUY_VERTICAL"})
    assert pe.pending_orb_slots(cfg, d) == []    # traded once -> done for the day
    assert pe.pending_condor_slots(cfg, d, "LATE") == cfg["late"]["slots"]
    assert pe.fly_pending(d)
    st.append("signals", {"ts": f"{d}T13:00:03-04:00", "date": d, "slot": "13:00",
                          "strategy": "FLY", "action": "SELL_CONDOR"})
    assert not pe.fly_pending(d)
    ok("MEIC/LATE slots idempotent; ORB and FLY at most once per day")

    assert pe.band_signal_pending(cfg, d)
    st.append("signals", {"ts": f"{d}T10:35:02-04:00", "date": d, "slot": "10:35",
                          "strategy": "BAND", "action": "SELL_CONDOR"})
    assert not pe.band_signal_pending(cfg, d)
    ok("band entry emitted once per day")

    assert st.rows_for_date("day", d) == []
    st.append("day", {"date": d, "status": "OK", "risk_budget": "1500.00"})
    assert len(st.rows_for_date("day", d)) == 1
    ok("day row lookup keyed by date")

    pid = f"{d}-METF-10:45-PUT"
    st.append("positions", {"position_id": pid, "signal_ts": f"{d}T10:45:03-04:00",
                            "strategy": "METF", "side": "PUT", "contracts": 1,
                            "short_strike": 5970.0, "long_strike": 5940.0,
                            "credit_theo": "1.65", "stop_level": "3.30"})
    assert len(st.open_positions()) == 1
    assert abs(pe.open_stop_risk() - 165.0) < 1e-9
    ok("open positions feed the cumulative risk check")

    try:
        st.update_position(pid, {"credit_theo": "9.99"}, allow=st.ACTUAL_COLS)
        raise AssertionError("theo column was writable via fill path")
    except ValueError:
        ok("fill can never touch theo columns")

    st.update_position(pid, {"credit_actual": "1.45", "fill_notes": "filled 10:46"},
                       allow=st.ACTUAL_COLS)
    row = st.read("positions")[0]
    assert row["credit_actual"] == "1.45" and row["credit_theo"] == "1.65"
    ok("fill updates only *_actual columns")

    st.update_position(pid, {"exit_ts": f"{d}T16:00:00-04:00",
                             "exit_value_theo": "0.00", "exit_reason": "EXPIRED",
                             "pnl_theo": "165.00"}, allow=st.EXIT_COLS)
    assert st.open_positions() == []
    ok("closed position leaves the open set")

    st.append("band", {"date": d, "spot_1030": "6003.00", "straddle_mid": "40.00",
                       "em": "34.00", "lower": "5965", "upper": "6040",
                       "skew": "0.974"})
    assert pe.band_row_for(d)["contained"] == ""
    st.update_band(d, {"spx_close": "6001.50", "contained": 1})
    assert pe.band_row_for(d)["contained"] == "1"
    try:
        st.update_band(d, {"skew": "2.0"})
        raise AssertionError("band theo column was writable")
    except ValueError:
        ok("band settlement fills contained; other columns append-only")

    # daily/weekly P&L rollup (dashboard card + report line)
    st.append("positions", {"position_id": f"{d}-BAND-CALL", "signal_ts": f"{d}T10:35:02-04:00",
                            "strategy": "BAND", "side": "CALL", "contracts": 1,
                            "short_strike": 6040.0, "long_strike": 6070.0,
                            "credit_theo": "1.40", "stop_level": "2.80",
                            "exit_ts": f"{d}T14:00:00-04:00", "exit_value_theo": "2.85",
                            "exit_reason": "STOPPED", "pnl_theo": "-145.00",
                            "pnl_actual": "-155.00"})
    ps = pr.pnl_summary(today=d, week_start=d)
    # METF closed row has pnl_theo 165 (no pnl_actual), BAND has pnl_actual -155
    assert ps["today"]["METF"] == 165.0 and ps["today"]["BAND"] == -155.0
    assert ps["today"]["TOTAL"] == 10.0 and ps["week"]["TOTAL"] == 10.0
    assert ps["days"][0]["date"] == d and ps["days"][0]["TOTAL"] == 10.0
    ok("daily/weekly P&L per strategy (actual first, theo fallback)")

    # report runs on the CSVs alone (no API) — §9
    pr.run_report(weeks=1)
    ok("report runs offline on the journal CSVs")


def test_half_day_and_mng_retry():
    """Owner 2026-12-04: "yes half-day calendar", "yes MNG retry"."""
    import stocks_engine as se
    st.DATA_DIR = Path(tempfile.mkdtemp(prefix="paper_hd_"))
    assert pe.EARLY_CLOSE == set(se.EARLY_CLOSE)
    ok("half-day list matches the stocks engine's")
    cfg = pe.load_config()
    hd, normal = "2026-12-24", "2026-12-23"
    assert pe.close_times(hd) == ("13:05", "13:05") and pe.close_times(normal) == ("16:05", "16:05")
    assert pe.market_close(hd) == "13:00" and pe.market_close(normal) == "16:00"
    ok("settlement on the official close: tracking stops at 16:00 (13:00 half day), settle + band at 16:05 (13:05)")
    late = pe.half_day_late_slots(cfg, hd)
    assert late and all(slot >= "12:30" for _, slot in late)
    assert not pe.half_day_late_slots(cfg, normal)
    if cfg.get("meic", {}).get("enabled"):
        meic = [x for s, x in late if s == "MEIC"]
        assert meic == [x for x in cfg["meic"]["slots"] if x >= "12:30"] and "12:00" not in meic
    ok(f"half day: {len(late)} entries at/after 12:30 are skipped, earlier ones kept")
    row = {"date": hd, "gex_sign": "negative"}
    for strat, slot in late:
        pe._skip_row(cfg, row, strat, slot, "CALENDAR")
    assert not pe.half_day_late_slots(cfg, hd)
    ok("half-day skips are logged once (idempotent on restart)")
    assert pe.reload_until({"reload_until": "14:45"}, hd) == "12:30"
    assert pe.reload_until({"reload_until": "14:45"}, normal) == "14:45"
    ok("FLYR reloads stop at 12:30 on half days")

    d = "2026-12-22"
    st.append("day", {"date": d, "status": "OK", "gex_sign": "unknown", "notes": "gex: platform down"})
    day = dict(st.rows_for_date("day", d)[0])
    assert pe.mng_regime_retry(day, d, read=lambda: "unknown") == "unknown"
    assert st.rows_for_date("day", d)[0]["gex_sign"] == "unknown"
    assert pe.mng_regime_retry(day, d, read=lambda: "negative") == "negative"
    saved = st.rows_for_date("day", d)[0]
    assert saved["gex_sign"] == "negative" and "gex re-read" in saved["notes"] and "platform down" in saved["notes"]
    assert pe.mng_day_ok(day["gex_sign"])
    ok("MNG: unknown morning regime is re-read; the first known answer is saved")
    calls = []
    assert pe.mng_regime_retry(day, d, read=lambda: calls.append(1) or "positive") == "negative" and not calls
    ok("MNG: once known, the day's regime is never re-read")
    try:
        st.update_day(d, {"vix": "99"})
        raise AssertionError("vix must stay append-only")
    except ValueError:
        pass
    ok("day rows: only gex_sign and notes can change")

    import live_meic as lm
    assert lm.day_times("2026-12-24") == {"half": True, "late_close": "12:57", "settled": "13:07"}
    assert lm.day_times("2026-12-23")["late_close"] == "15:57"
    assert lm.entry_last(lm.STRATS["MIIS"], "2026-12-24") == "12:29"
    assert lm.entry_last(lm.STRATS["MIIS"], "2026-12-23") == "15:00"
    side = {"position_id": "2026-12-24-MIIS-12:30-PUT", "strategy": "MIIS", "signal_ts": "2026-12-24T12:30:05-05:00",
            "exit_ts": ""}
    kw = dict(armed_strats={"MIIS"}, paused=set(), halted=set())
    assert lm.plan_actions([side], {}, "2026-12-24T12:30:40-05:00", **kw) == []
    early = dict(side, position_id="2026-12-24-MIIS-12:00-PUT", signal_ts="2026-12-24T12:00:05-05:00")
    assert lm.plan_actions([early], {}, "2026-12-24T12:00:40-05:00", **kw)[0][0] == "open"
    ok("live loop on half days: no entry from 12:30, last close 12:57, settlement 13:07")


if __name__ == "__main__":
    for t in (test_ema_state, test_strike_walk, test_band, test_containment,
              test_risk_and_stops, test_sim_execution, test_meic_orb, test_fly_late,
              test_flyr, test_live_meic, test_mng_pbw, test_settle_fallback, test_config_file,
              test_new_systems, test_meic2, test_overlap_fix, test_stop_exits, test_fee_fix,
              test_env_fallback, test_store, test_half_day_and_mng_retry):
        t()
    print(f"\nALL {PASS} CHECKS PASSED")
    sys.exit(0)
