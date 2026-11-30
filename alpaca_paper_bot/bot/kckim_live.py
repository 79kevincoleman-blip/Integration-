"""KCkim - separate paper bot. Owner 2026-11-30: "Use [MASTER RULES] as master rule and strategy for kckim.
1000.00 is starting balance." Owner chose: KCkim decides on its own on the PAPER account (no confirmation needed),
switch now without a backtest, reputation = data filters here + Claude's news/filings notes in the push.
(Replaces version B, 2026-11-27..30. The Nov-25 structure backtest of a close cousin of this screen: +0.18R/trade,
not significant - FAIL. This paper run is the test.)

ENTRY SCREEN (daily bars, decided on yesterday's COMPLETED bar, all must pass):
 1 LOW vs OWN HISTORY: close <= 1.20 x the stock's own 252-day low.
 2 SLOWING: 20-day close slope now > the previous 20-day slope (the fall is losing speed).
 3+4 STRUCTURE: 2 higher lows AND 2 higher highs (swing pivots, 3 bars each side, last 90 bars). First day only.
 5 OWN HISTORY: in the past (60-500 bars ago) the stock was within 20% of its 1-year low and then rose >= 20%
   within 60 bars at least once.
 6 REPUTATION (data part): 20-day avg volume >= 300k shares and >= $1M/day. Under $5 also: no new 52-week low in
   the last 5 trading days. Market cap / news / filings / analysts: Claude adds notes to the trade push.
 NEVER a new 20-day high (close >= highest high of the prior 20 days = skip).
 Price <= $60.
STOP: last confirmed swing low - 0.1 ATR(14); skip if more than 3 ATR or more than 30% away.
TARGET: entry + 2 x (entry - stop)  (reward:risk 2:1).
SIZE: risk 5% of KCkim balance per trade: shares = (5% x balance) / (entry - stop); each buy <= 25% of balance;
      never more than KCkim cash. Whole shares. Max 12 open positions, max 2 new entries per day.
ORDERS: LIMIT only. Buy limit = yesterday's close + 1% (day order, placed pre-market) with an attached stop.
      Next run: GTC stop + target as one OCO. Exit when 3 consecutive lower daily highs: limit sell at
      yesterday's close - 3% (day order; retried next run if unfilled).
BOOK: own $1,000 inside the shared paper account; balance = 1,000 + realized + unrealized of kc-tagged trades.
Tags: kc-SYM-YYYYMMDD-s<stop cents> (buys), kcstop- (OCO), kcexit- (sells). Skips symbols anyone else holds.
"""
import json, os, sys
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
from live_v41 import api, PAPER  # noqa: E402
import backtest_v4 as v4  # noqa: E402
import strategy_v42  # noqa: E402
from kim_backtest import UNIVERSE as KIM_UNI  # noqa: E402
import structure_backtest as SB  # noqa: E402

START, TAG = 1000.0, "kc"
RISK, POS_CAP, MAX_POS, MAX_NEW, MAX_PRICE, RR = 0.05, 0.25, 12, 2, 60.0, 2.0
LIMIT_UP, EXIT_LIMIT = 0.01, 0.03
MIN_VOL, MIN_DOLLAR_VOL = 300_000, 1_000_000
LIVE_FROM = "2026-11-30T20:00:00Z"  # kc- orders before this belong to version B (none filled)


def flat(orders):
    for o in orders or []:
        yield o
        for leg in o.get("legs") or []:
            yield leg


def bounced_before(b, t):
    """Rule 5: earlier (60-500 bars back) within 20% of its 1y low and then +20% within 60 bars."""
    for k in range(max(252, t - 500), t - 60):
        lo = min(x["l"] for x in b[k - 251:k + 1])
        if b[k]["c"] <= lo * 1.20 and max(x["c"] for x in b[k + 1:k + 61]) >= b[k]["c"] * 1.20:
            return True
    return False


def screen(b):
    """Return (stop, why-not) for the LAST bar of b. stop is None if it does not qualify."""
    t = len(b) - 1
    if t < 300:
        return None, "history < 300 bars"
    c = b[t]["c"]
    if c > MAX_PRICE:
        return None, "price > $60"
    sig = SB.signals(b, "S2")  # rules 1-4, first day of stage 2, stop = last swing low - 0.1 ATR, <= 3 ATR away
    if t not in sig:
        return None, "no stage-2 structure today"
    stop = round(sig[t], 2)
    if c >= max(x["h"] for x in b[t - 20:t]):
        return None, "new 20-day high (no chasing)"
    if (c - stop) / c > 0.30:
        return None, "stop more than 30% away"
    vol = sum(x["v"] for x in b[t - 19:t + 1]) / 20
    if vol < MIN_VOL or vol * c < MIN_DOLLAR_VOL:
        return None, "volume too low"
    if c < 5 and min(x["l"] for x in b[t - 4:t + 1]) <= min(x["l"] for x in b[t - 251:t - 4]):
        return None, "penny: new 52-week low in last 5 days"
    if not bounced_before(b, t):
        return None, "never bounced from similar lows before"
    return stop, None


def lower_highs(b, n=3):
    h = [x["h"] for x in b[-(n + 1):]]
    return len(h) == n + 1 and all(h[i] > h[i + 1] for i in range(n))


def main(dry_run, trial=False):
    log = {"run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "dry_run": dry_run, "rules": "MASTER",
           "actions": [], "notes": []}
    today = date.today().isoformat()
    s, cal = api(PAPER, "GET", f"/v2/calendar?start={(date.today() - timedelta(days=30)).isoformat()}&end={today}")
    if s != 200 or not cal:
        raise SystemExit(f"calendar error {s} {cal}")
    _, clock = api(PAPER, "GET", "/v2/clock")
    if cal[-1]["date"] != today:
        if not (dry_run and trial):
            log["notes"].append("market closed today; nothing to do")
            return log
        last_session, pre_open = cal[-1]["date"], True
        log["notes"].append(f"TRIAL (dry run, market closed): using bars through {last_session}; no orders")
    else:
        last_session = cal[-2]["date"]
        pre_open = isinstance(clock, dict) and not clock.get("is_open") and str(clock.get("next_open", ""))[:10] == today
        if dry_run and trial:
            pre_open = True
            log["notes"].append(f"TRIAL (dry run): screening bars through {last_session}; no orders")
    _, positions = api(PAPER, "GET", "/v2/positions")
    _, open_orders = api(PAPER, "GET", "/v2/orders?status=open&nested=true&limit=200")
    _, hist = api(PAPER, "GET", f"/v2/orders?status=closed&limit=500&direction=desc&nested=true&after={LIVE_FROM}")
    hist, open_orders, positions = hist or [], open_orders or [], positions or []

    # --- KCkim book from kc- tagged buys (master-rules era only) ---
    buys = [o for o in hist if (o.get("client_order_id") or "").startswith(TAG + "-") and o.get("side") == "buy"
            and o.get("filled_at") and o["filled_at"] >= LIVE_FROM[:19]]
    last_buy = {}
    for o in sorted(buys, key=lambda o: o["filled_at"]):
        last_buy[o["symbol"]] = o
    held = {p["symbol"]: p for p in positions if p["symbol"] in last_buy}
    realized = 0.0
    for o in buys:
        sells = [x for x in flat(hist) if x.get("symbol") == o["symbol"] and x.get("side") == "sell" and x.get("filled_at")
                 and x["filled_at"] >= o["filled_at"]]
        if o["symbol"] in held and o is last_buy[o["symbol"]]:
            continue
        nxt = [b for b in buys if b["symbol"] == o["symbol"] and b["filled_at"] > o["filled_at"]]
        if nxt:
            sells = [x for x in sells if x["filled_at"] < nxt[0]["filled_at"]]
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

    universe = sorted(set(strategy_v42.NAMES) | set(KIM_UNI) | set(SB.UNIVERSE))
    start = (date.fromisoformat(last_session) - timedelta(days=800)).isoformat()
    data = v4.fetch_alpaca(universe, start, f"{last_session}T23:00:00Z")
    data = {k: [x for x in sorted(v, key=lambda x: x["d"]) if x["d"] <= last_session] for k, v in data.items() if v}

    # --- manage open positions: GTC OCO stop + 2R target; exit on 3 consecutive lower highs ---
    for sym, p in held.items():
        b = last_buy[sym]
        px = float(b["filled_avg_price"])
        try:
            stop = int(b["client_order_id"].rsplit("-s", 1)[1]) / 100
        except (IndexError, ValueError):
            stop = round(px * 0.70, 2)  # master rule: no written exit -> the ~30% drawdown line
        target = round(px + RR * (px - stop), 2)
        mine = [o for o in open_orders if o["symbol"] == sym and o["side"] == "sell"]
        qty = str(abs(int(float(p["qty"]))))
        bars = data.get(sym) or []
        if pre_open and bars and lower_highs(bars) and bars[-1]["d"] > b["filled_at"][:10]:
            if any((o.get("client_order_id") or "").startswith("kcexit-") for o in mine):
                continue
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
        if any(o.get("type") == "stop" and o.get("time_in_force") == "gtc" for o in legs) and \
                any(o.get("type") == "limit" and o.get("time_in_force") == "gtc" for o in legs):
            continue
        if any((o.get("client_order_id") or "").startswith("kcexit-") for o in mine):
            continue
        act = {"type": "protect", "bot": "kckim", "symbol": sym, "stop": stop, "target": target,
               "replaced": [o["id"] for o in mine]}
        if not dry_run:
            for o in mine:
                api(PAPER, "DELETE", f"/v2/orders/{o['id']}")
            act["http"], res = api(PAPER, "POST", "/v2/orders", {
                "symbol": sym, "qty": qty, "side": "sell", "type": "limit", "limit_price": str(target),
                "time_in_force": "gtc", "order_class": "oco", "stop_loss": {"stop_price": str(stop)},
                "client_order_id": f"kcstop-{sym}-{today.replace('-', '')}"})
            if act["http"] != 200:
                act["result"] = res
        log["actions"].append(act)

    # --- entries: pre-market only, on yesterday's completed bar ---
    if not pre_open:
        log["notes"].append("KCkim buys only in the pre-market run")
        return log
    n_open = len(held) + len(pending)
    taken = {p["symbol"] for p in positions} | {o["symbol"] for o in open_orders if o["side"] == "buy"}
    picks, why = [], {}
    for sym in universe:
        b = data.get(sym) or []
        if sym == "SPY" or not b or b[-1]["d"] != last_session:
            why["no data"] = why.get("no data", 0) + 1
            continue
        stop, reason = screen(b)
        if reason:
            why[reason] = why.get(reason, 0) + 1
        if stop:
            lo = min(x["l"] for x in b[-252:])
            picks.append((b[-1]["c"] / lo, sym, b[-1]["c"], stop))
    picks.sort()
    log["kckim_signals"] = [s for _, s, _, _ in picks]
    log["screened"] = {"symbols": len(universe), "rejected_by": why}
    new = 0
    for _, sym, ref, stop in picks:
        if sym in taken:
            log["notes"].append(f"{sym}: signal but already held/being bought by another bot - skipped")
            continue
        if n_open >= MAX_POS:
            log["notes"].append(f"{sym}: signal but 12 positions open")
            continue
        if new >= MAX_NEW:
            log["notes"].append(f"{sym}: signal but 2 new entries already today")
            continue
        lim = round(ref * (1 + LIMIT_UP), 2)
        rps = lim - stop
        qty = int(min(balance * RISK / rps, balance * POS_CAP / lim, max(cash, 0) / lim))
        if qty < 1:
            log["notes"].append(f"{sym}: signal but size < 1 share (risk/cap/cash)")
            continue
        order = {"symbol": sym, "qty": str(qty), "side": "buy", "type": "limit", "limit_price": str(lim),
                 "time_in_force": "day", "order_class": "oto", "stop_loss": {"stop_price": str(stop)},
                 "client_order_id": f"{TAG}-{sym}-{today.replace('-', '')}-s{int(round(stop * 100))}"}
        act = {"type": "entry", "bot": "kckim", "symbol": sym, "qty": qty, "limit": lim, "stop": stop,
               "target_est": round(lim + RR * rps, 2), "risk_usd": round(qty * rps, 2), "cost_usd": round(qty * lim, 2),
               "pct_of_balance": round(100 * qty * lim / balance, 1)}
        if not dry_run:
            act["http"], res = api(PAPER, "POST", "/v2/orders", order)
            act["order_id"] = res.get("id") if isinstance(res, dict) else res
        log["actions"].append(act)
        cash -= qty * lim
        n_open += 1
        new += 1
        taken.add(sym)
    if not log["actions"]:
        log["notes"].append("no KCkim actions")
    return log


if __name__ == "__main__":
    req = json.load(open(sys.argv[1])) if len(sys.argv) > 1 else {}
    print("KCKIM " + json.dumps(main(bool(req.get("dry_run", False)), bool(req.get("trial", False)))))
