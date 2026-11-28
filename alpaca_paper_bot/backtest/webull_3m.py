"""Owner 2026-11-28: "Test it before it is written in. Test on historical data of 3 months."
Version B rules exactly as webull_rules_backtest.py (W_stop_only): Kim-daily signal, price <= $15, buy next open,
up to 50% of balance per position, never more than cash, whole shares, fixed tier stop (50/25/20%), 60-day max hold.
Window: trades ENTERED in the last 3 months (~63 trading days). Trades still open at the end are valued at the last
close (marked 'open'). Indicators use ~14 months of earlier bars as warm-up. Run at $150 (real Webull) and $5,000.
"""
import json, os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(__file__))
from backtest import fetch_alpaca  # noqa: E402
import strategy_v42, kim_daily as kd  # noqa: E402
from kim_backtest import UNIVERSE as KIM_UNI  # noqa: E402
import webull_rules_backtest as W  # noqa: E402

end = date.today() - timedelta(days=1)
t0 = (end - timedelta(days=91)).isoformat()
syms = sorted(set(strategy_v42.NAMES) | set(KIM_UNI))
data = fetch_alpaca(syms, (end - timedelta(days=520)).isoformat(), f"{end.isoformat()}T23:00:00Z")
data = {s: sorted(v, key=lambda x: x["d"]) for s, v in data.items() if len(v) > 120}
last = max(x["d"] for x in data["SPY"])
cand = []
for s, b in data.items():
    k = kd.ind(b)
    for t in W.trades(s, b, k, kd.events(b, k), "stop"):
        if t["in"] >= t0:
            t["open"] = t["out"] == last and t["why"] == "time"
            cand.append(t)
spy = [x for x in data["SPY"] if x["d"] >= t0]
res = {"window": f"{t0} to {last}", "symbols": len(data), "signals_under_15": len(cand),
       "SPY_pct": round((spy[-1]["c"] / spy[0]["o"] - 1) * 100, 2)}
for start in (150.0, 5000.0):
    W.START = start
    taken, curve = W.simulate(cand)
    eq, peak, mdd = start, start, 0.0
    for d, v in curve:
        peak, mdd = max(peak, v), max(mdd, (peak - v) / peak)
    end_usd = curve[-1][1] if curve else start
    res[f"start_{int(start)}"] = {
        "trades": len(taken), "closed": sum(not t["open"] for t in taken), "still_open": sum(t["open"] for t in taken),
        "wins": sum(t["pnl"] > 0 for t in taken), "end_usd": round(end_usd, 2),
        "return_pct": round((end_usd / start - 1) * 100, 2), "max_dd_pct_at_exits": round(mdd * 100, 1),
        "skipped_no_cash": len(cand) - len(taken),
        "list": [{k: t[k] for k in ("sym", "in", "out", "sh", "px", "ex", "why", "pnl", "open")} for t in taken]}
os.makedirs("out", exist_ok=True)
json.dump(res, open("out/webull_3m.json", "w"), indent=1)
print("SUMMARY_WEBULL3M " + json.dumps(res))
