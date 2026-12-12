"""Red team (Commodities team on FX, league round 5, 2026-12-12) of
L-2026-12-12-FIXREV (development FAIL: conf 97.3%, active t 1.92, DSR 0.65;
the family's vault is therefore NOT opened). Development data only — this
script never reads a bar on or after research_bt.VAULT_FROM.

Checks (written before running):
 1. Why is the reversed rule's t (+1.92) so far from the mirror of FIXHEDGE's
    (-3.89)? Split each event into the held leg's gross return and costs;
    compare with half the basket-minus-UUP spread.
 2. Concentration: share of the development P&L from the 5 best events;
    mean by sub-period (2007-12, 2013-18, 2019-24).
 3. Costs: break-even cost per side.
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import research_bt as rb
import importlib.util
_s = importlib.util.spec_from_file_location("fixrev", ROOT / "data" / "research" / "ideas" / "L-2026-12-12-FIXREV.py")
m = importlib.util.module_from_spec(_s)
_s.loader.exec_module(m)


def main():
    d, p = rb.prices(m.SYMS, m.START)
    keep = sum(1 for x in d if x < rb.VAULT_FROM)
    d, p = d[:keep], {k: v[:keep] for k, v in p.items()}
    legs = []
    for t in range(3, len(d) - 1):
        if d[t + 1][:7] == d[t][:7]:
            continue
        r = m.fh.rel_mtd(d, p, t - 2)
        if r is None:
            continue
        b = [p[s][t] / p[s][t - 1] - 1 for s in m.BASKET if p[s][t] and p[s][t - 1]]
        u = p[m.USD][t] / p[m.USD][t - 1] - 1
        bk = sum(b) / len(b)
        held = u if r > 0 else bk
        legs.append((d[t], held, (bk - u) if r <= 0 else (u - bk)))
    held = [x for _, x, _ in legs]
    spread = [y for *_, y in legs]
    n = len(held)
    mu = sum(held) / n
    sd = math.sqrt(sum((x - mu) ** 2 for x in held) / (n - 1))
    cost = 2 * 2e-4                                 # in and out, 2bp each side
    best5 = sorted(held, reverse=True)[:5]
    sub = {}
    for lo, hi in (("2007", "2012"), ("2013", "2018"), ("2019", "2024")):
        v = [x for k, x, _ in legs if lo <= k[:4] <= hi]
        sub[f"{lo}-{hi}"] = {"events": len(v), "mean_bp": round(sum(v) / len(v) * 1e4, 2)}
    out = {"events": n, "held_leg_mean_bp": round(mu * 1e4, 2), "held_leg_t": round(mu / (sd / math.sqrt(n)), 2),
           "spread_mean_bp": round(sum(spread) / n * 1e4, 2), "held_over_spread": round(mu / (sum(spread) / n), 2),
           "net_of_cost_mean_bp": round((mu - cost) * 1e4, 2),
           "net_t": round((mu - cost) / (sd / math.sqrt(n)), 2),
           "breakeven_cost_bp_per_side": round(mu / 2 * 1e4, 2),
           "best5_share_of_gross": round(sum(best5) / sum(held), 3),
           "subperiods": sub}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
