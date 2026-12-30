# RETIRED STRATEGIES — permanent registry

Every strategy retired from the lab is recorded here with its full final
record and the reason. **Before proposing or adopting any new strategy,
check this file** — nothing on this list comes back without new evidence
that the original kill-reason no longer applies. The complete trade-by-
trade history of every retired strategy remains in `data/paper/*.csv`
(nothing is ever deleted) and in the git history of the journal snapshots.

---

## MIIS — MEIC with a looser stop (1.5x the condor's credit)
- **Live in lab:** 2026-11-12 → 2026-12-29 (retired by owner decision 46A, 30 Dec 2026).
  Dry-run rehearsal on the account ending 910 from 2026-12-03 (dry run only, no real orders).
- **Final record:** 31 sessions / 354 sides, **+$526.50**, PF 1.04, winning days 48%,
  max drawdown −$7,108 (paper). In the 15-session head-to-head against MEIC (from 7 Dec)
  it lost **−$5,183.50** against MEIC's **−$2,672.50** — **$2,511 worse**, ahead on only 6 of 15 days.
- **Why it died:** the looser stop let losing sides run further; on bad days it lost much more
  than MEIC and the extra survivors on good days did not pay for it. The rehearsal's own
  −$1,000 daily stop fired on 28 and 29 Dec, closing everything early.
- **Lesson recorded:** widening the stop on a condor ladder trades many small stop-outs for
  fewer, larger losses with no net gain. Don't re-propose a looser-stop MEIC without new evidence.

---

## PBW — put broken-wing butterfly (10:15, held to settlement)
- **Live in lab:** 2026-10-14 → 2026-11-06 (retired by owner instruction 2026-11-07)
- **Final record:** 16 sessions / 32 sides, **−$4,616**, PF 0.69,
  win rate 56%, max drawdown −$5,453 (paper, v2 geometry: ~0.30-delta
  shorts, 10-wide upper wing, 40-wide lower wing, min credit 0.30).
- **Why it died:** small frequent credits, rare large losses — three
  sell-off days (10-16, 11-02, 11-05) cost $3.2–3.6k each through the wide
  lower wing, wiping out every winning day. No stop by design, so the
  left tail was the whole risk and it arrived three times in four weeks.
- **Lesson recorded:** a wide unprotected lower wing on 0DTE puts is a
  short-crash bet; don't re-propose broken-wing put structures without a
  hard intraday stop or a much narrower lower wing.

## BAND — 10:30 expected-move iron condor
- **Live in lab:** 2026-08-31 → 2026-09-29 (retired by owner instruction)
- **Final record:** 17 condors / 33 sides, **−$2,040**, PF 0.42,
  win rate 18% (per structure), max drawdown −$2,700,
  88% statistical confidence the edge was genuinely negative.
- **Why it died:** the 0.85×straddle band was too tight for September's
  whipsaw sessions — both wings were repeatedly stopped on intraday
  round-trips that closed back inside the band. Containment itself
  measured fine (~70% of closes inside), i.e. the FORECAST was right and
  the trade structure still lost: the per-side "total credit" stop
  converted contained days into double-stop losses.
- **Kept alive:** the 10:30 band SNAPSHOT and the 16:05 containment
  measurement still run every day (`band.trade_enabled: false`) — the
  live bot's settlement accounting and the regime analysis depend on it.
- **Lesson recorded:** tight condors + tight stops in a chop regime lose
  even when the range forecast is correct. Don't re-propose narrow-EM
  condor variants without a chop filter and wider stops.

## LATE — final-hour tight condors (15:00 / 15:30)
- **Live in lab:** 2026-09-17 → 2026-09-29 (retired by owner instruction)
- **Final record:** 16 condors / 32 sides, **−$922**, PF 0.41,
  win rate 19% (per structure), max drawdown −$1,182,
  87% statistical confidence the edge was genuinely negative.
- **Why it died:** the "last hour is the most profitable" premise didn't
  survive contact — 15-wide condors gave the final-hour drift no room,
  so one side was stopped nearly every session while the winning side's
  credit was too small (≈$1/side) to pay for it.
- **Lesson recorded:** last-hour premium exists but cannot be harvested
  with tight symmetric condors; the fly family (whole-structure
  management, wider wings) is the working way to own that window. A
  future last-hour idea must NOT be a narrow condor.

## METF — EMA-trend credit verticals (6 slots, 10:00–14:15)
- **Live in lab:** 2026-08-31 → 2026-10-09 (retired by owner instruction
  2026-10-08; `paper_config.yaml` shadowed the retirement flag for one
  extra session — 2026-10-09, +$1,145, its best day — before the config
  was brought in line. The record below includes that day.)
- **Final record:** 154 verticals / 28 sessions, **−$726**, PF 0.96,
  win rate 60%, max drawdown **−$5,912** (worst in the lab),
  best day +$1,145 / worst day −$2,655.
- **Why it died:** the 20/40-EMA trend filter never earned its keep —
  59% of verticals won but the losers ran ~1.5× the winners, so 27
  sessions of grinding produced a PF stuck below 1.00 the whole time.
  The drawdown profile was the real killer: −$5,912 peak-to-trough with
  no recovery to highs, on a strategy whose thesis (intraday EMA state
  predicts direction) showed no statistical separation (only ~61%
  confidence the edge is negative — it isn't provably bad, it just never
  proved anything while risking the most).
- **Lesson recorded:** a signal that is "right" 59% of the time is worth
  nothing when stops are asymmetric against it. Directional 0DTE entries
  need either a hard edge in WHEN (ORB's answer, which also failed) or
  structure-level management like the fly family. Don't re-propose
  intraday moving-average filters without a demonstrated loser-size cap.

## MEP — MEIC's put half alone (afternoon ladder, 12:00–14:30)
- **Live in lab:** 2026-10-15 → 2026-11-06 (retired by owner instruction
  2026-11-08: "retire MEP · keep MPM, OCB")
- **Final record:** 57 put spreads / 15 sessions, **−$3,992.50** after
  simulated fills (−$3,432.50 at mid), PF 0.48, win rate 40%, max drawdown
  −$4,504.50, best day +$493 / worst day −$1,196 (2026-11-02).
- **Why it died:** the 2026-10-15 hypothesis was "MEIC's put sides carry
  the edge; the call sides are drag". It was measured in a grind-up tape,
  and the pre-registered caveat came true: the late-October / early-
  November sell-offs (10-22, 10-29, 10-30, 11-02) stopped the put ladder
  repeatedly, with no call side to offset. MEIC's own put sides lost
  −$3,584 over the same window. The edge was the full condor's balance,
  not one half of it.
- **Kept alive:** MPM (the same put structure, morning slots) and OCB
  (ORB upside breakouts) stay on paper until each has ~100 trades.
- **Lesson recorded:** splitting a profitable two-sided structure by the
  side that "made the money" in one regime selects for that regime. Don't
  re-propose one-sided MEIC variants without a regime gate tested in a
  down tape.

## MIIW, MIIF, MIIE, MIIL — four MEIC 2.0 variants (afternoon condor ladders)
- **Live in lab:** 2026-11-12 → 2026-12-18 (retired by owner, decision 12A,
  2026-12-20). Each lane changed exactly one thing versus MEIC, on its own
  USD 5,000 budget, 1 contract.
- **Final records (paper, 25 sessions each):**
  - MIIW (50-point wings): 292 trades, **+$2,343**, PF 1.09, 61% of trades
    won, 44% of days up, max drawdown −$2,604.
  - MIIL (same-side lockout after a stop): 169 trades, **+$2,250**, PF 1.16,
    62% of trades won, 52% of days up, max drawdown −$1,226.
  - MIIE (earlier slots, 11:00–13:30): 296 trades, **−$377**, PF 0.99,
    58% of trades won, max drawdown −$2,916.
  - MIIF (lower credit, 1.00 target / 0.80 minimum): 292 trades, **−$1,066**,
    PF 0.94, 60% of trades won, max drawdown −$2,213.
- **Why they died:** none reached a profit factor of 1.2 over five weeks;
  the two positive lanes made less than MIIS (+$5,720) in the same window
  with the same mechanics. Running near-copies in parallel was named in
  the 2026-12-20 research review as one reason nothing got decided.
- **Survivor:** MIIS (looser 1.5x stop) continues to the end of its
  Schwab dry-run test (about 2026-12-29/30).
- **Lesson recorded:** one-knob variants of a strategy that is itself
  near break-even cost attention without producing a decision. Test a
  variant only with a written reason it should change the result, and on
  history first.

## FLYR — reload fly (re-centred ATM butterfly after a take-profit)
- **Live in lab:** 2026-09-22 → 2026-12-18 (retired by owner, decision 12A,
  2026-12-20). Also traded with real money and as a dry run (FLYR1).
- **Final record (paper):** 21 sessions / 44 flies, **−$1,397.50**, PF 0.85,
  75% of flies won, 48% of days up, max drawdown −$2,912. Real money:
  **−$829.16**. Dry run (FLYR1): +$240.56.
- **Why it died:** three of four reloads won, but the losers were larger
  than the winners (PF 0.85), and it lost money both on paper and with
  real money. FLY itself (+$803, 53 sessions) continues.
- **Lesson recorded:** "add again after a win" is not an edge by itself;
  a reload rule needs its own reason (for example, a measured late-day pin
  effect) and a history test before paper.

---

*Registry created 2026-09-29. Successors added the same day: MNG (MEIC
mechanics gated to negative-GEX days) and PBW (10:15 put broken-wing
butterfly held to settlement; re-specced to v2 geometry 2026-10-08 after
v1 priced zero trades — live from 2026-10-12 once the config shadow was
cleared). METF retired 2026-10-08 (effective 2026-10-10). ORB's 6-week
gate review ran 2026-10-10: +$126 / PF 1.02 over 22 sessions — misses the
pre-registered retire condition on a technicality (one +$967 lottery day),
verdict with the owner.*
