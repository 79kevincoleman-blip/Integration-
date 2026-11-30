"""KCkim NEW BUY SIGNAL test (owner 2026-11-30: "Replace the buy signal" -> "Backtest 3 months first").
Rules fixed BEFORE the run (no re-tuning after it):
BUY when ALL true at a KCkim run, using only bars completed before the run:
  1. price (last completed 15-min close) <= $15
  2. price < 20-day average of daily closes (the 20 completed days before today)
  3. at least a one-day downtrend: yesterday's close < the close the day before
  4. 15-min pattern within the last trading day (last 26 bars): bar lows L1 > L2 > L3 (two lower lows), then L4 > L3
     (a higher low)
Runs (ET): 08:25 (buys at the 09:30 open, using yesterday's bars), 10:00, 11:25, 12:30, 14:00, 15:15 - buy at the
open of the next 15-min bar (09:30, 10:00, 11:30, 12:30, 14:00, 15:15).
Several signals at once: deepest % below the 20-day average first.
SIZE: up to 50% of the balance (cash + open positions at cost), never more than cash, whole shares.
STOP (fixed): <= $5 -> 50% below entry, $5.01-10 -> 25%, $10.01-15 -> 20%.
TARGET: entry + 50% x (20-day high - lowest low since that high, incl. today so far). Sell all.
TIME: 60 trading days. Stop checked before target inside a bar; gaps fill at the bar open. Costs 20 bps per side.
One position per symbol. Window = last 3 months; trades open at the end are valued at the last close.
Run at $5,000 (KCkim) and $150 (Webull). Compared with SPY over the same window.
"""
import json, os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(__file__))
from backtest import fetch_alpaca  # noqa: E402
import strategy_v42  # noqa: E402
from kim_backtest import UNIVERSE as KIM_UNI, fetch as fetch15  # noqa: E402

SLIP, MAX_PRICE, POS_CAP, MAX_HOLD = 0.0020, 15.0, 0.50, 60
SLOTS = {570: "08:25", 600: "10:00", 690: "11:25", 750: "12:30", 840: "14:00", 915: "15:15"}  # entry bar start (min)


def tier_stop(px):
    return px * (0.50 if px <= 5 else 0.75 if px <= 10 else 0.80)


def pattern(lows):
    for j in range(3, len(lows)):
        if lows[j - 3] > lows[j - 2] > lows[j - 1] and lows[j] > lows[j - 1]:
            return True
    return False


def run(start_cash, days, daily, intr, last_day):
    cash, pos, trades, curve = start_cash, {}, [], []
    for d in days:
        for slot in range(570, 960, 15):
            # 1) exits on this bar
            for sym in list(pos):
                p = pos[sym]
                bar = next((b for b in intr[sym].get(d, []) if b["m"] == slot), None)
                if not bar or (d, slot) <= p["t_in"]:
                    continue
                ex = why = None
                if bar["o"] <= p["stop"]:
                    ex, why = bar["o"], "stop-gap"
                elif bar["l"] <= p["stop"]:
                    ex, why = p["stop"], "stop"
                elif p["tgt"] and bar["o"] >= p["tgt"]:
                    ex, why = bar["o"], "target-gap"
                elif p["tgt"] and bar["h"] >= p["tgt"]:
                    ex, why = p["tgt"], "target"
                elif p["days"] >= MAX_HOLD and slot == 945:
                    ex, why = bar["c"], "time"
                if ex is not None:
                    ex *= 1 - SLIP
                    cash += p["sh"] * ex
                    trades.append(dict(p, out=d, ex=round(ex, 4), why=why, pnl=round(p["sh"] * (ex - p["px"]), 2), open=False))
                    del pos[sym]
            # 2) entries at run slots
            if slot in SLOTS and cash >= 1:
                equity = cash + sum(p["sh"] * p["px"] for p in pos.values())
                cands = []
                for sym in intr:
                    if sym in pos or sym not in daily:
                        continue
                    dl = [x for x in daily[sym] if x["d"] < d]
                    if len(dl) < 21:
                        continue
                    if not dl[-1]["c"] < dl[-2]["c"]:
                        continue
                    prev_days = sorted(k for k in intr[sym] if k < d)
                    bars = ([b for k in prev_days[-1:] for b in intr[sym][k]] +
                            [b for b in intr[sym].get(d, []) if b["m"] < slot])[-26:]
                    if len(bars) < 4:
                        continue
                    ref = bars[-1]["c"]
                    sma20 = sum(x["c"] for x in dl[-20:]) / 20
                    if ref > MAX_PRICE or not ref < sma20 or not pattern([b["l"] for b in bars]):
                        continue
                    entry_bar = next((b for b in intr[sym].get(d, []) if b["m"] == slot), None)
                    if not entry_bar:
                        continue
                    today_so_far = [b for b in intr[sym].get(d, []) if b["m"] < slot]
                    hl = [(x["h"], x["l"]) for x in dl[-20:]] + [(b["h"], b["l"]) for b in today_so_far]
                    ih = max(range(len(hl)), key=lambda i: hl[i][0])
                    rng = hl[ih][0] - min(l for _, l in hl[ih:])
                    cands.append((ref / sma20, sym, entry_bar, rng))
                for _, sym, eb, rng in sorted(cands):
                    px = eb["o"] * (1 + SLIP)
                    sh = int(min(equity * POS_CAP, cash) / px)
                    if sh < 1:
                        continue
                    cash -= sh * px
                    p = {"sym": sym, "in": d, "run": SLOTS[slot], "t_in": (d, slot - 1), "px": round(px, 4), "sh": sh,
                         "stop": round(tier_stop(px), 4), "tgt": round(px + 0.5 * rng, 4) if rng > 0 else None, "days": 0}
                    pos[sym] = p
                    # same bar: stop/target can hit after the open
                    bar = eb
                    ex = why = None
                    if bar["l"] <= p["stop"]:
                        ex, why = p["stop"], "stop"
                    elif p["tgt"] and bar["h"] >= p["tgt"]:
                        ex, why = p["tgt"], "target"
                    if ex is not None:
                        ex *= 1 - SLIP
                        cash += sh * ex
                        trades.append(dict(p, out=d, ex=round(ex, 4), why=why, pnl=round(sh * (ex - px), 2), open=False))
                        del pos[sym]
                    else:
                        p["t_in"] = (d, slot)
        for p in pos.values():
            p["days"] += 1
        mark = cash + sum(p["sh"] * next((x["c"] for x in reversed(daily[s]) if x["d"] <= d), p["px"]) for s, p in pos.items())
        curve.append((d, mark))
    for s, p in pos.items():
        c = next(x["c"] for x in reversed(daily[s]) if x["d"] <= last_day)
        trades.append(dict(p, out=last_day, ex=c, why="open", pnl=round(p["sh"] * (c - p["px"]), 2), open=True))
    peak, mdd = start_cash, 0.0
    for _, v in curve:
        peak, mdd = max(peak, v), max(mdd, (peak - v) / peak)
    end = curve[-1][1]
    rets = [t["ex"] / t["px"] - 1 for t in trades]
    closed = [t for t in trades if not t["open"]]
    return {"trades": len(trades), "closed": len(closed), "still_open": len(trades) - len(closed),
            "wins_closed": sum(t["pnl"] > 0 for t in closed), "end_usd": round(end, 2),
            "return_pct": round((end / start_cash - 1) * 100, 2), "max_dd_pct": round(mdd * 100, 1),
            "avg_trade_pct": round(sum(rets) / len(rets) * 100, 2) if rets else None,
            "by_exit": {k: sum(t["why"] == k for t in trades) for k in sorted({t["why"] for t in trades})},
            "biggest_win": max((t["pnl"] for t in trades), default=0), "biggest_loss": min((t["pnl"] for t in trades), default=0),
            "list": [{k: t[k] for k in ("sym", "in", "run", "out", "sh", "px", "stop", "tgt", "ex", "why", "pnl")} for t in trades]}


if __name__ == "__main__":
    end = date.today() - timedelta(days=1)
    t0 = (end - timedelta(days=91)).isoformat()
    syms = sorted(set(strategy_v42.NAMES) | set(KIM_UNI))
    daily = fetch_alpaca(syms, (end - timedelta(days=200)).isoformat(), f"{end.isoformat()}T23:00:00Z")
    daily = {s: sorted(v, key=lambda x: x["d"]) for s, v in daily.items() if v}
    spy = [x for x in daily["SPY"] if x["d"] >= t0]
    days = [x["d"] for x in spy]
    cheap = sorted(s for s, v in daily.items() if s != "SPY" and any(x["c"] <= MAX_PRICE for x in v if x["d"] >= t0))
    raw = fetch15(cheap, (date.fromisoformat(t0) - timedelta(days=7)).isoformat(), f"{end.isoformat()}T23:00:00Z")
    intr = {}
    for s, bars in raw.items():
        for b in bars:
            intr.setdefault(s, {}).setdefault(b["t"].date().isoformat(), []).append(
                {"m": b["t"].hour * 60 + b["t"].minute, "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"]})
    res = {"window": f"{days[0]} to {days[-1]}", "symbols_scanned": len(intr),
           "SPY_pct": round((spy[-1]["c"] / spy[0]["o"] - 1) * 100, 2)}
    for start in (5000.0, 150.0):
        res[f"start_{int(start)}"] = run(start, days, daily, intr, days[-1])
    os.makedirs("out", exist_ok=True)
    json.dump(res, open("out/kckim_15m.json", "w"), indent=1)
    lite = {k: ({kk: vv for kk, vv in v.items() if kk != "list"} if isinstance(v, dict) else v) for k, v in res.items()}
    print("SUMMARY_KC15 " + json.dumps(lite))
    print("TRADES_150 " + json.dumps(res["start_150"]["list"]))
    print("TRADES_5000 " + json.dumps(res["start_5000"]["list"][:40]))
