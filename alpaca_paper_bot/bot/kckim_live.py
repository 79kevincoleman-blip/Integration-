"""KCkim - separate Alpaca PAPER bot. Rules = owner's 00-MASTER-RULES.md, version updated 2026-11-30 (Google Drive),
owner 2026-11-30: "Use the newer version of 00master rule for kckim runs". $1,000 start. KCkim makes the final call
on the PAPER account (owner: "I am not needed"); the confirm rule applies to Webull real money only.
Switched without a backtest (owner's choice). The Nov-25 structure backtest of a close cousin: +0.18R, not significant.

ENTRY SCREEN (yesterday's COMPLETED daily bar; all must pass):
 1 LOW vs OWN HISTORY: close <= 1.20 x the stock's own 252-day low.
 2 SLOWING: 20-day close slope now > the previous 20-day slope.
 3+4 STAGE 2: 2 higher lows AND 2 higher highs (swing pivots, 3 bars each side, last 90 bars). First day only.
 5 OWN HISTORY: earlier (60-500 bars back) it was within 20% of its 1-year low and then rose >= 20% within 60 bars.
 6 REPUTATION (data part): 20-day average volume >= 1,000,000 shares. Under $5: no new 52-week low in 5 days.
   Market cap / news / filings / analysts: Claude adds notes to the trade push (information only).
 NEVER a new 20-day high. Price <= $60.
STOP (per stock, ATR14): entry - 2 x ATR; if the latest higher low - 0.5 x ATR is above that, use it, but never
 closer than 1 x ATR. If the stop is more than 15% below entry: SKIP (never tighten to force it).
TARGET: >= 2 x stop distance. Nearest resistance (swing high above entry, last 252 bars) below the 2:1 level = SKIP.
 Otherwise target = that resistance (or the 2:1 level if there is no swing high above).
SIZE: shares = (5% of balance) / (entry - stop + 1 full spread); each buy <= 25% of balance; never more than cash.
 Max 12 positions; max 2 new buys per day.
SLIPPAGE: LIMIT orders only, buy limit = the ask (never above). Spread <= 1.5% of price (<= 3% under $5).
 No buys in the first 15 minutes after the open or the last 10 before the close (buys only 09:45-15:50 ET).
 Stop is a STOP-LIMIT: trigger = stop, limit = 1.5% below. Stop + target = one GTC OCO order.
EXIT: stop, target, or 3 consecutive lower daily highs (limit sell at yesterday's close - 3%, day order).
BOOK: own $1,000 inside the shared paper account (kc- orders filled after 2026-11-30 20:00 UTC).
Tags: kc-SYM-YYYYMMDD-s<stop cents>-t<target cents> (buys), kcstop- (OCO), kcexit- (sells).
Skips symbols anyone else holds (Alpaca: one position per symbol).
"""
import json, os, sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
from live_v41 import api, PAPER, DATA  # noqa: E402
import backtest_v4 as v4  # noqa: E402
import strategy_v42  # noqa: E402
from kim_backtest import UNIVERSE as KIM_UNI  # noqa: E402
import structure_backtest as SB  # noqa: E402
from kc_universe import KC_UNI  # noqa: E402

START, TAG = 1000.0, "kc"
RISK, POS_CAP, MAX_POS, MAX_NEW, MAX_PRICE, RR = 0.05, 0.25, 12, 2, 60.0, 2.0
MAX_STOP_PCT, MIN_VOL, SPREAD_MAX, PENNY_SPREAD, STOP_LIMIT_GAP, EXIT_LIMIT = 0.15, 1_000_000, 0.015, 0.03, 0.015, 0.03
LIVE_FROM = "2026-11-30T20:00:00Z"
ET = ZoneInfo("America/New_York")


def flat(orders):
    for o in orders or []:
        yield o
        for leg in o.get("legs") or []:
            yield leg


def atr14(b):
    return SB.atr(b, len(b) - 1)


def stage2(b, t, hs, ls):
    lo = min(x["l"] for x in b[t - 251:t + 1])
    near = b[t]["c"] <= lo * 1.20
    c = [x["c"] for x in b]
    st, last_low = SB.stage_at(hs, ls, t)
    slowing = SB.slope(c[t - 19:t + 1]) > SB.slope(c[t - 39:t - 19])
    return near and st >= 2 and slowing and last_low is not None, last_low


def bounced_before(b, t):
    for k in range(max(252, t - 500), t - 60):
        lo = min(x["l"] for x in b[k - 251:k + 1])
        if b[k]["c"] <= lo * 1.20 and max(x["c"] for x in b[k + 1:k + 61]) >= b[k]["c"] * 1.20:
            return True
    return False


def screen(b):
    """Daily screen on the LAST bar. Returns (info dict or None, reason)."""
    t = len(b) - 1
    if t < 300:
        return None, "history < 300 bars"
    c = b[t]["c"]
    if c > MAX_PRICE:
        return None, "price > $60"
    hs, ls = SB.pivots(b)
    ok, last_low = stage2(b, t, hs, ls)
    if not ok:
        return None, "no stage-2 structure"
    if stage2(b, t - 1, hs, ls)[0]:
        return None, "stage 2 not new today"
    if c >= max(x["h"] for x in b[t - 20:t]):
        return None, "new 20-day high (no chasing)"
    if sum(x["v"] for x in b[t - 19:t + 1]) / 20 < MIN_VOL:
        return None, "avg volume < 1M"
    if c < 5 and min(x["l"] for x in b[t - 4:t + 1]) <= min(x["l"] for x in b[t - 251:t - 4]):
        return None, "penny: new 52-week low in last 5 days"
    if not bounced_before(b, t):
        return None, "never bounced from similar lows before"
    res = sorted(p for i, p in hs if t - 252 <= i <= t - SB.K)
    return {"atr": atr14(b), "higher_low": last_low, "swing_highs": res, "close": c}, None


def plan(entry, info):
    """Master-rules stop/target for this entry price. Returns (stop, target, reason)."""
    a = info["atr"]
    stop = entry - 2 * a
    hl = info["higher_low"] - 0.5 * a
    if hl > stop:
        stop = hl
    stop = min(stop, entry - a)  # never closer than 1 ATR
    if stop <= 0 or (entry - stop) / entry > MAX_STOP_PCT:
        return None, None, f"stop {100 * (entry - stop) / entry:.0f}% away (> 15%)"
    need = entry + RR * (entry - stop)
    above = [p for p in info["swing_highs"] if p > entry]
    if above and above[0] < need:
        return None, None, f"resistance {above[0]:.2f} below the 2:1 target {need:.2f}"
    target = above[0] if above else need
    return round(stop, 2), round(target, 2), None


def quotes(syms):
    out = {}
    for i in range(0, len(syms), 50):
        s, j = api(DATA, "GET", f"/v2/stocks/snapshots?symbols={','.join(syms[i:i + 50])}&feed=iex")
        if s == 200 and isinstance(j, dict):
            for sym, snap in j.items():
                q = (snap or {}).get("latestQuote") or {}
                if q.get("ap") and q.get("bp") and q["ap"] >= q["bp"] > 0:
                    out[sym] = (float(q["bp"]), float(q["ap"]))
    return out


def most_active():
    """Owner 2026-12-05: add Alpaca's top-100 most-active stocks (by volume) to what KCkim looks at."""
    try:
        s, j = api(DATA, "GET", "/v1beta1/screener/stocks/most-actives?by=volume&top=100")
        return {x["symbol"] for x in (j or {}).get("most_actives", []) if x.get("symbol", "").isalpha()} if s == 200 else set()
    except Exception:
        return set()


def stop_leg(stop):
    return {"stop_price": str(stop), "limit_price": str(round(stop * (1 - STOP_LIMIT_GAP), 2))}


def main(dry_run, trial=False):
    log = {"run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "dry_run": dry_run,
           "rules": "MASTER 2026-11-30", "actions": [], "notes": []}
    today = date.today().isoformat()
    s, cal = api(PAPER, "GET", f"/v2/calendar?start={(date.today() - timedelta(days=30)).isoformat()}&end={today}")
    if s != 200 or not cal:
        raise SystemExit(f"calendar error {s} {cal}")
    _, clock = api(PAPER, "GET", "/v2/clock")
    now = datetime.now(ET)
    hm = now.hour * 60 + now.minute
    if cal[-1]["date"] != today:
        if not (dry_run and trial):
            log["notes"].append("market closed today; nothing to do")
            return log
        last_session, can_exit, can_buy = cal[-1]["date"], True, True
        log["notes"].append(f"TRIAL (dry run, market closed): bars through {last_session}; no orders")
    else:
        last_session = cal[-2]["date"]
        is_open = isinstance(clock, dict) and bool(clock.get("is_open"))
        close_hm = int(cal[-1].get("close", "16:00")[:2]) * 60 + int(cal[-1].get("close", "16:00")[3:5])
        can_exit = is_open or (isinstance(clock, dict) and str(clock.get("next_open", ""))[:10] == today)
        can_buy = is_open and 9 * 60 + 45 <= hm <= close_hm - 10
        if dry_run and trial:
            can_exit = can_buy = True
            log["notes"].append(f"TRIAL (dry run): bars through {last_session}; no orders")
    _, positions = api(PAPER, "GET", "/v2/positions")
    _, open_orders = api(PAPER, "GET", "/v2/orders?status=open&nested=true&limit=200")
    _, hist = api(PAPER, "GET", f"/v2/orders?status=closed&limit=500&direction=desc&nested=true&after={LIVE_FROM}")
    hist, open_orders, positions = hist or [], open_orders or [], positions or []

    # --- KCkim book from kc- tagged buys ---
    buys = [o for o in hist if (o.get("client_order_id") or "").startswith(TAG + "-") and o.get("side") == "buy"
            and o.get("filled_at") and o["filled_at"] >= LIVE_FROM[:19]]
    last_buy = {}
    for o in sorted(buys, key=lambda o: o["filled_at"]):
        last_buy[o["symbol"]] = o
    held = {p["symbol"]: p for p in positions if p["symbol"] in last_buy}
    realized = 0.0
    for o in buys:
        if o["symbol"] in held and o is last_buy[o["symbol"]]:
            continue
        sells = [x for x in flat(hist) if x.get("symbol") == o["symbol"] and x.get("side") == "sell" and x.get("filled_at")
                 and x["filled_at"] >= o["filled_at"]]
        nxt = [b for b in buys if b["symbol"] == o["symbol"] and b["filled_at"] > o["filled_at"]]
        if nxt:
            sells = [x for x in sells if x["filled_at"] < min(b["filled_at"] for b in nxt)]
        realized += sum(float(x["filled_qty"]) * float(x["filled_avg_price"]) for x in sells) \
            - float(o["filled_qty"]) * float(o["filled_avg_price"])
    cost_open = sum(float(p["cost_basis"]) for p in held.values())
    unreal = sum(float(p["unrealized_pl"]) for p in held.values())
    pending = [o for o in open_orders if (o.get("client_order_id") or "").startswith(TAG + "-") and o["side"] == "buy"]
    pending_cost = sum(float(o["qty"]) * float(o.get("limit_price") or 0) for o in pending)
    balance = START + realized + unreal
    cash = START + realized - cost_open - pending_cost
    log["kckim"] = {"balance": round(balance, 2), "cash": round(cash, 2), "realized": round(realized, 2),
                    "unrealized": round(unreal, 2), "open": sorted(held), "pending_buys": [o["symbol"] for o in pending],
                    "closed_trades": len(buys) - len(held)}

    universe = sorted(set(strategy_v42.NAMES) | set(KIM_UNI) | set(SB.UNIVERSE) | set(KC_UNI) | most_active())
    start = (date.fromisoformat(last_session) - timedelta(days=800)).isoformat()
    data = v4.fetch_alpaca(universe, start, f"{last_session}T23:00:00Z")
    data = {k: [x for x in sorted(v, key=lambda x: x["d"]) if x["d"] <= last_session] for k, v in data.items() if v}

    # --- manage open positions ---
    for sym, p in held.items():
        b = last_buy[sym]
        px = float(b["filled_avg_price"])
        cid = b["client_order_id"]
        try:
            stop = int(cid.split("-s")[1].split("-")[0]) / 100
            target = int(cid.split("-t")[1].split("-")[0]) / 100
        except (IndexError, ValueError):
            a = atr14(data.get(sym) or []) or px * 0.05
            stop = round(max(px - 2 * a, px * (1 - MAX_STOP_PCT)), 2)  # master: no written stop -> volatility stop
            target = round(px + RR * (px - stop), 2)
        mine = [o for o in open_orders if o["symbol"] == sym and o["side"] == "sell"]
        qty = str(abs(int(float(p["qty"]))))
        bars = data.get(sym) or []
        if any((o.get("client_order_id") or "").startswith("kcexit-") for o in mine):
            continue
        if can_exit and bars and SB.K and len(bars) > 4 and all(bars[-4 + i]["h"] > bars[-3 + i]["h"] for i in range(3)) \
                and bars[-1]["d"] > b["filled_at"][:10]:
            lim = round(bars[-1]["c"] * (1 - EXIT_LIMIT), 2)
            act = {"type": "exit", "bot": "kckim", "symbol": sym, "qty": qty, "limit": lim,
                   "reason": "3 consecutive lower daily highs", "unrealized_pl": p.get("unrealized_pl")}
            if not dry_run:
                for o in mine:
                    api(PAPER, "DELETE", f"/v2/orders/{o['id']}")
                act["http"], res = api(PAPER, "POST", "/v2/orders", {
                    "symbol": sym, "qty": qty, "side": "sell", "type": "limit", "limit_price": str(lim),
                    "time_in_force": "day", "client_order_id": f"kcexit-{sym}-{today.replace('-', '')}"})
                if act["http"] != 200:
                    act["result"] = res
            log["actions"].append(act)
            continue
        legs = list(flat(mine))
        if any(o.get("type") in ("stop", "stop_limit") and o.get("time_in_force") == "gtc" for o in legs) and \
                any(o.get("type") == "limit" and o.get("time_in_force") == "gtc" for o in legs):
            continue
        act = {"type": "protect", "bot": "kckim", "symbol": sym, "stop": stop, "stop_limit": stop_leg(stop)["limit_price"],
               "target": target, "replaced": [o["id"] for o in mine]}
        if not dry_run:
            for o in mine:
                api(PAPER, "DELETE", f"/v2/orders/{o['id']}")
            act["http"], res = api(PAPER, "POST", "/v2/orders", {
                "symbol": sym, "qty": qty, "side": "sell", "type": "limit", "limit_price": str(target),
                "time_in_force": "gtc", "order_class": "oco", "stop_loss": stop_leg(stop),
                "client_order_id": f"kcstop-{sym}-{today.replace('-', '')}"})
            if act["http"] != 200:
                act["result"] = res
        log["actions"].append(act)

    # --- entries: 09:45-15:50 ET only, on yesterday's completed bar + live quote ---
    if not can_buy:
        log["notes"].append("KCkim buys only 09:45-15:50 ET (no buys first 15 / last 10 minutes)")
        return log
    today_cids = {(o.get("client_order_id") or "") for o in hist + open_orders}
    new = sum(1 for c in today_cids if c.startswith(f"{TAG}-") and c.split("-")[2:3] == [today.replace('-', '')])
    n_open = len(held) + len(pending)
    taken = {p["symbol"] for p in positions} | {o["symbol"] for o in open_orders if o["side"] == "buy"}
    cands, why = [], {}
    for sym in universe:
        b = data.get(sym) or []
        if sym == "SPY" or not b or b[-1]["d"] != last_session:
            why["no data"] = why.get("no data", 0) + 1
            continue
        info, reason = screen(b)
        if reason:
            why[reason] = why.get(reason, 0) + 1
            continue
        lo = min(x["l"] for x in b[-252:])
        cands.append((info["close"] / lo, sym, info))
    cands.sort()
    log["kckim_signals"] = [s for _, s, _ in cands]
    log["screened"] = {"symbols": len(universe), "rejected_by": why}
    q = quotes([s for _, s, _ in cands]) if cands else {}
    for _, sym, info in cands:
        if sym in taken:
            log["notes"].append(f"{sym}: signal but already held/being bought - skipped")
            continue
        if n_open >= MAX_POS or new >= MAX_NEW:
            log["notes"].append(f"{sym}: signal but {'12 positions open' if n_open >= MAX_POS else '2 buys already today'}")
            continue
        if sym not in q:
            log["notes"].append(f"{sym}: signal but no live quote - skipped")
            continue
        bid, ask = q[sym]
        spread = ask - bid
        if spread / ask > (PENNY_SPREAD if ask < 5 else SPREAD_MAX):
            log["notes"].append(f"{sym}: spread {100 * spread / ask:.1f}% too wide - skipped")
            continue
        if ask > MAX_PRICE:
            log["notes"].append(f"{sym}: ask {ask} > $60 - skipped")
            continue
        stop, target, reason = plan(ask, info)
        if reason:
            log["notes"].append(f"{sym}: {reason} - skipped")
            continue
        qty = int(min(balance * RISK / (ask - stop + spread), balance * POS_CAP / ask, max(cash, 0) / ask))
        if qty < 1:
            log["notes"].append(f"{sym}: size < 1 share (risk/25% cap/cash) - skipped")
            continue
        order = {"symbol": sym, "qty": str(qty), "side": "buy", "type": "limit", "limit_price": str(round(ask, 2)),
                 "time_in_force": "day", "order_class": "oto", "stop_loss": stop_leg(stop),
                 "client_order_id": f"{TAG}-{sym}-{today.replace('-', '')}-s{int(round(stop * 100))}-t{int(round(target * 100))}"}
        act = {"type": "entry", "bot": "kckim", "symbol": sym, "qty": qty, "limit": round(ask, 2), "bid": bid,
               "spread_pct": round(100 * spread / ask, 2), "atr14": round(info["atr"], 2), "stop": stop,
               "stop_pct": round(100 * (ask - stop) / ask, 1), "target": target, "rr": round((target - ask) / (ask - stop), 2),
               "risk_usd": round(qty * (ask - stop + spread), 2), "cost_usd": round(qty * ask, 2),
               "pct_of_balance": round(100 * qty * ask / balance, 1)}
        if not dry_run:
            act["http"], res = api(PAPER, "POST", "/v2/orders", order)
            act["order_id"] = res.get("id") if isinstance(res, dict) else res
        log["actions"].append(act)
        cash -= qty * ask
        n_open += 1
        new += 1
        taken.add(sym)
    if not log["actions"]:
        log["notes"].append("no KCkim actions")
    return log


if __name__ == "__main__":
    req = json.load(open(sys.argv[1])) if len(sys.argv) > 1 else {}
    print("KCKIM " + json.dumps(main(bool(req.get("dry_run", False)), bool(req.get("trial", False)))))
