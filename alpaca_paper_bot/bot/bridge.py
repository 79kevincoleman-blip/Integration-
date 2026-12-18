"""Alpaca PAPER bridge, run by GitHub Actions with repo secrets.

Reads alpaca_paper_bot/bridge_request.json, calls the Alpaca paper API, prints one JSON result line.
Paper URL is hard-coded; anything else is refused. Keys come only from env vars.
"""
import json, os, sys, urllib.request, urllib.error

PAPER = "https://paper-api.alpaca.markets"
DATA = "https://data.alpaca.markets"


def call(base, method, path, body=None):
    key = (os.environ.get("ALPACA_KEY_ID") or "").strip()
    sec = (os.environ.get("ALPACA_SECRET_KEY") or "").strip()
    if not key or not sec:
        raise SystemExit("missing ALPACA_KEY_ID / ALPACA_SECRET_KEY secrets")
    req = urllib.request.Request(base + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": sec,
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            txt = r.read().decode()
            return r.status, json.loads(txt) if txt else None
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:500]


def trim_account(a):
    keep = ["status", "currency", "cash", "equity", "buying_power", "portfolio_value",
            "pattern_day_trader", "trading_blocked", "account_blocked", "shorting_enabled"]
    out = {k: a.get(k) for k in keep} if isinstance(a, dict) else a
    if isinstance(a, dict):
        out["account_number_last4"] = str(a.get("account_number", ""))[-4:]
    return out


def run(req):
    act = req["action"]
    if act == "account":
        s, a = call(PAPER, "GET", "/v2/account")
        return s, trim_account(a)
    if act == "positions":
        return call(PAPER, "GET", "/v2/positions")
    if act == "orders":
        return call(PAPER, "GET", "/v2/orders?status=" + req.get("status", "all") + "&limit=50&nested=true")
    if act == "bracket":  # limit entry + stop + take-profit, all server-side at Alpaca
        o = {"symbol": req["symbol"], "qty": str(req["qty"]), "side": req.get("side", "buy"),
             "type": "limit", "limit_price": str(req["limit"]), "time_in_force": req.get("tif", "gtc"),
             "order_class": "bracket", "client_order_id": req.get("client_id"),
             "take_profit": {"limit_price": str(req["target"])},
             "stop_loss": {"stop_price": str(req["stop"])}}
        return call(PAPER, "POST", "/v2/orders", o)
    if act == "asset":
        s, a = call(PAPER, "GET", "/v2/assets/" + req["symbol"])
        keep = ["symbol", "name", "exchange", "status", "tradable", "fractionable", "shortable"]
        return s, ({k: a.get(k) for k in keep} if isinstance(a, dict) else a)
    if act == "market":  # owner's manual paper order
        o = {"symbol": req["symbol"], "qty": str(req["qty"]), "side": req.get("side", "buy"), "type": "market",
             "time_in_force": "day", "client_order_id": req.get("client_id")}
        return call(PAPER, "POST", "/v2/orders", o)
    if act == "stop":  # owner's manual position: fixed GTC stop at an exact price
        o = {"symbol": req["symbol"], "qty": str(req["qty"]), "side": "sell", "type": "stop",
             "stop_price": str(req["stop"]), "time_in_force": "gtc", "client_order_id": req.get("client_id")}
        return call(PAPER, "POST", "/v2/orders", o)
    if act == "trail":  # owner's manual position: GTC trailing stop (trail_price in $ or trail_percent)
        o = {"symbol": req["symbol"], "qty": str(req["qty"]), "side": "sell", "type": "trailing_stop",
             "time_in_force": "gtc", "client_order_id": req.get("client_id")}
        o.update({"trail_price": str(req["trail_price"])} if req.get("trail_price") else {"trail_percent": str(req["trail_percent"])})
        return call(PAPER, "POST", "/v2/orders", o)
    if act == "stop_atr":  # owner's manual positions: fixed GTC stop = last close - mult x ATR(14)
        from datetime import date, timedelta
        end = (date.today() - timedelta(days=1)).isoformat() + "T23:00:00Z"
        start = (date.today() - timedelta(days=60)).isoformat()
        s, j = call(DATA, "GET", f"/v2/stocks/{req['symbol']}/bars?timeframe=1Day&start={start}&end={end}&limit=100&feed=sip&adjustment=all")
        bars = (j or {}).get("bars") or [] if isinstance(j, dict) else []
        if len(bars) < 15:
            return 400, f"not enough bars ({len(bars)})"
        tr = [max(b["h"], p["c"]) - min(b["l"], p["c"]) for p, b in zip(bars[:-1], bars[1:])][-14:]
        atr = sum(tr) / len(tr)
        stop = round(bars[-1]["c"] - req.get("mult", 2.5) * atr, 2)
        if stop <= 0:
            return 400, f"stop would be <= 0 (close {bars[-1]['c']}, ATR {atr:.3f})"
        o = {"symbol": req["symbol"], "qty": str(req["qty"]), "side": "sell", "type": "stop",
             "stop_price": str(stop), "time_in_force": "gtc", "client_order_id": req.get("client_id")}
        st, res = call(PAPER, "POST", "/v2/orders", o)
        return st, {"last_close": bars[-1]["c"], "atr14": round(atr, 4), "stop": stop,
                    "order_id": res.get("id") if isinstance(res, dict) else res, "status": res.get("status") if isinstance(res, dict) else None}
    if act == "cancel":
        return call(PAPER, "DELETE", "/v2/orders/" + req["order_id"])
    if act == "close":
        return call(PAPER, "DELETE", "/v2/positions/" + req["symbol"])
    if act == "bars":
        # 2026-12-05 fix: IEX-only bars were stale/wrong for thin stocks (TNMG showed a flat 2.34 for a week while
        # the position traded 2.09). Use the full SIP feed (ending 20 min ago, the free-plan limit); IEX only as fallback.
        from datetime import datetime, timedelta, timezone
        start = f"&start={req['start']}" if req.get("start") else ""
        end = (datetime.now(timezone.utc) - timedelta(minutes=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
        q = f"/v2/stocks/{req['symbol']}/bars?timeframe={req.get('tf','1Day')}&limit={req.get('limit',60)}{start}"
        s, j = call(DATA, "GET", q + f"&feed=sip&end={end}")
        if s == 200 and (j or {}).get("bars"):
            return s, dict(j, feed="sip")
        s, j = call(DATA, "GET", q + "&feed=iex")
        return s, dict(j, feed="iex") if isinstance(j, dict) else j
    raise SystemExit("unknown action " + act)


if __name__ == "__main__":
    reqs = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "alpaca_paper_bot/bridge_request.json"))
    for r in reqs if isinstance(reqs, list) else [reqs]:
        status, result = run(r)
        print("RESULT " + json.dumps({"request": r, "http": status, "result": result}))
