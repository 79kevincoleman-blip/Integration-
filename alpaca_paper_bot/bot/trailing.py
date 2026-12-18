"""Trailing stops on rising stocks (owner 2026-12-03: "Let's put a trailing order on stocks on a rise. What would a
good trailing order be and use that").

Rule (Kim positions and the owner's manual positions; KCkim keeps its own stop+target OCO):
- "On a rise" = current price >= entry + 1 x ATR14 (a real move, not one day's noise).
- Trail distance = 2 x ATR14 as a % of price, floored at 3% and capped at 10% (owner 2026-12-05 "2 yea";
  was 2.5 x ATR capped at 15%). A fixed % would be too tight on PLUG/ASTS and too loose on GILD/TGT.
- An existing trailing stop that is wider than the current rule is tightened (never loosened).
- Placed as an Alpaca GTC trailing_stop SELL order (moves up with every new high intraday, never down).
- Only replaces the current stop when the trailing level (price x (1 - trail %)) is ABOVE it, so protection never drops.
- Once a stock has a trailing stop, Kim's daily raise-stop leaves it alone; Kim's fade / 30-day exits still apply.
Tag: trail-SYM-YYYYMMDD.
"""

def atr14(b):
    if len(b) < 15:
        return None
    return sum(max(b[k]["h"] - b[k]["l"], abs(b[k]["h"] - b[k - 1]["c"]), abs(b[k]["l"] - b[k - 1]["c"]))
               for k in range(len(b) - 14, len(b))) / 14


def trail_pct(a, px):
    return round(min(max(2.0 * a / px, 0.03), 0.10) * 100, 1)


def apply(api, PAPER, data, positions, skip, today, dry_run, log):
    _, oo = api(PAPER, "GET", "/v2/orders?status=open&nested=true&limit=200")
    oo = oo or []
    for p in positions:
        sym = p["symbol"]
        if sym in skip:
            continue
        mine = [o for o in oo if o["symbol"] == sym and o["side"] == "sell"]
        if any((o.get("client_order_id") or "").startswith("hold-") for o in mine):
            continue  # owner-pinned exit (e.g. KEP 2026-12-18: fixed -30% stop, hold to target) - never replaced by a trail
        legs = mine + [l for o in mine for l in (o.get("legs") or [])]
        b = [x for x in data.get(sym) or [] if x["d"] < today]
        a = atr14(b)
        px, entry = float(p.get("current_price") or 0), float(p["avg_entry_price"])
        trails = [o for o in legs if o.get("type") == "trailing_stop"]
        if trails:  # already trailing; tighten if the rule is now tighter, never loosen
            t = trails[0]
            if a and px > 0 and float(t.get("trail_percent") or 0) > trail_pct(a, px) + 0.05:
                act = {"type": "trailing-tighten", "symbol": sym, "from_pct": float(t["trail_percent"]),
                       "to_pct": trail_pct(a, px)}
                if not dry_run:
                    act["http"], res = api(PAPER, "PATCH", f"/v2/orders/{t['id']}", {"trail": str(trail_pct(a, px))})
                    if act["http"] != 200:
                        act["result"] = res
                log["actions"].append(act)
            continue
        if not a or px <= 0 or px < entry + a:
            continue
        pct = trail_pct(a, px)
        level = round(px * (1 - pct / 100), 2)
        cur = max([float(o["stop_price"]) for o in legs if o.get("stop_price")] or [0])
        if level <= cur:
            log["notes"].append(f"{sym}: rising but a {pct}% trail ({level}) would sit below the current stop {cur}; stop kept")
            continue
        qty = str(abs(int(float(p["qty"]))))
        act = {"type": "trailing-stop", "symbol": sym, "qty": qty, "trail_pct": pct, "atr14": round(a, 2),
               "price": px, "entry": entry, "start_level": level, "replaced_stop": cur}
        if not dry_run:
            for o in mine:
                api(PAPER, "DELETE", f"/v2/orders/{o['id']}")
            act["http"], res = api(PAPER, "POST", "/v2/orders", {
                "symbol": sym, "qty": qty, "side": "sell", "type": "trailing_stop", "trail_percent": str(pct),
                "time_in_force": "gtc", "client_order_id": f"trail-{sym}-{today.replace('-', '')}"})
            if act["http"] != 200:
                act["result"] = res
        log["actions"].append(act)
