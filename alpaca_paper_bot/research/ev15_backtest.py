"""EV + half-Kelly on 15-MINUTE bars, trading only in 30-minute windows every other hour. Owner 2026-12-07:
"Make it trading on 15 min bars. Every other HR for 30 min (2 - 15 min bars)." Owner chose: windows 9:30, 11:30,
1:30, 3:30 ET; same EV formula; close everything by 4:00 (day trades); backtest 2 years first.

RULES FIXED BEFORE THE RUN (no re-tuning afterwards):
Bars: 15-min, regular hours only (bar starts 09:30..15:45 ET), SIP, split-adjusted. Indicators run continuously over bars.
Setups at the close of bar i (same three as the daily test, on 15-min bars):
  PB close > SMA200, close < SMA20, RSI14 < 40 | BO close = highest close of 55 bars, close > SMA200
  RV close < SMA200, RSI14 < 30, close > prior bar's high
Entry: open of bar i+1, ONLY if bar i+1 starts in a window: 09:30, 09:45, 11:30, 11:45, 13:30, 13:45, 15:30, 15:45 ET,
  and bar i+1 is the same day as bar i, except the 09:30 bar may use the prior day's 15:45 signal.
Exit: stop = entry - 2 ATR14, target = entry + 4 ATR14 (2:1), checked every bar (stop first, gaps at the open);
  anything still open is sold at the close of the day's 15:45 bar (4:00). Costs 10 bps per side, in R.
EV (only trades CLOSED before the decision bar count): own stock+setup history shrunk toward all stocks (k=10),
  EV = p x W - (1-p) x L; trade only if EV >= +0.10R and the setup has >= 30 closed trades in total.
Kelly: risk fraction = 0.5 x (p - (1-p)/(W/L)), capped at 4%; skip if <= 0.
Portfolio (virtual_risk + alpaca_bot): $1,000 start, whole shares, <= 35% of equity per position (20% under $5),
  all positions <= equity, max 20 open, one per symbol, best EV first.
  Circuit breaker (virtual_risk): no new buys for the rest of the day after 3 stop-outs or equity -6% vs day start.
Baseline: same mechanics, no EV filter, fixed 4% risk.
Window: data from 2024-06-01 (builds EV tables); decisions 2025-01-01 .. last bar (~2 years).
PASS (decided now): EV avg R 95% CI lower > 0, avg R > 0 in both halves, avg R > baseline, max drawdown < 30%.
"""
import json, math, os, time, urllib.error, urllib.parse, urllib.request
from collections import defaultdict
from datetime import datetime, date
from zoneinfo import ZoneInfo
from ev_backtest import UNIVERSE, Stats, ev_kelly, summary

ET = ZoneInfo("America/New_York")
START, COST, EV_MIN, RISK_CAP, MAX_POS = 1000.0, 0.0010, 0.10, 0.04, 20
# Run 2 (owner 2026-12-07 "rerun but hold on at end of day if no stop was reached"): no 4:00 forced exit;
# hold through the night until stop or target; safety time exit after 10 trading days (260 bars) at that bar's close.
HOLD_OVERNIGHT = os.environ.get("HOLD_OVERNIGHT", "1") == "1"
MAX_BARS = 260
WINDOW = {"09:30", "09:45", "11:30", "11:45", "13:30", "13:45", "15:30", "15:45"}


def fetch15(symbols, start, end):
    key, sec = os.environ["ALPACA_KEY_ID"].strip(), os.environ["ALPACA_SECRET_KEY"].strip()
    out = defaultdict(list)
    for i in range(0, len(symbols), 25):
        token = None
        while True:
            q = {"symbols": ",".join(symbols[i:i + 25]), "timeframe": "15Min", "start": start, "end": end,
                 "limit": 10000, "adjustment": "all", "feed": "sip"}
            if token:
                q["page_token"] = token
            r = urllib.request.Request("https://data.alpaca.markets/v2/stocks/bars?" + urllib.parse.urlencode(q),
                                       headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": sec})
            for attempt in range(8):  # data-fetch fix: back off on HTTP 429 rate limits
                try:
                    j = json.loads(urllib.request.urlopen(r, timeout=90).read())
                    break
                except urllib.error.HTTPError as e:
                    if e.code != 429 or attempt == 7:
                        raise
                    time.sleep(15 * (attempt + 1))
            for s, bars in (j.get("bars") or {}).items():
                for b in bars:
                    t = datetime.fromisoformat(b["t"].replace("Z", "+00:00")).astimezone(ET)
                    hm = t.strftime("%H:%M")
                    if "09:30" <= hm <= "15:45":
                        out[s].append({"d": t.strftime("%Y-%m-%d %H:%M"), "day": hm and t.strftime("%Y-%m-%d"),
                                       "hm": hm, "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"]})
            token = j.get("next_page_token")
            if not token:
                break
    return {s: sorted(v, key=lambda x: x["d"]) for s, v in out.items() if len(v) > 2000}


def indicators(b):
    n, c = len(b), [x["c"] for x in b]
    atr, rsi, s20, s200, hi55 = [None] * n, [None] * n, [None] * n, [None] * n, [None] * n
    tr = [0] + [max(b[i]["h"] - b[i]["l"], abs(b[i]["h"] - c[i - 1]), abs(b[i]["l"] - c[i - 1])) for i in range(1, n)]
    cs = [0.0]
    for x in c:
        cs.append(cs[-1] + x)
    gains = [0] + [max(c[i] - c[i - 1], 0) for i in range(1, n)]
    losses = [0] + [max(c[i - 1] - c[i], 0) for i in range(1, n)]
    for i in range(n):
        if i >= 19:
            s20[i] = (cs[i + 1] - cs[i - 19]) / 20
        if i >= 199:
            s200[i] = (cs[i + 1] - cs[i - 199]) / 200
        if i >= 14:
            atr[i] = sum(tr[i - 13:i + 1]) / 14
            g, l = sum(gains[i - 13:i + 1]), sum(losses[i - 13:i + 1])
            rsi[i] = 100 if l == 0 else 100 - 100 / (1 + g / l)
        if i >= 54:
            hi55[i] = max(c[i - 54:i + 1])
    return atr, rsi, s20, s200, hi55


def setups(b, i, atr, rsi, s20, s200, hi55):
    if s200[i] is None or atr[i] is None or hi55[i] is None:
        return []
    c, out = b[i]["c"], []
    if c > s200[i] and c < s20[i] and rsi[i] < 40:
        out.append("PB")
    if c > s200[i] and c >= hi55[i]:
        out.append("BO")
    if c < s200[i] and rsi[i] < 30 and c > b[i - 1]["h"]:
        out.append("RV")
    return out


def trade(b, i, atr):
    if i + 1 >= len(b):
        return None
    nb = b[i + 1]
    if nb["hm"] not in WINDOW:
        return None
    if nb["day"] != b[i]["day"] and nb["hm"] != "09:30":
        return None
    e, a = nb["o"], atr[i]
    if not a or a <= 0 or e <= 0:
        return None
    stop, tgt = e - 2 * a, e + 4 * a
    if stop <= 0:
        return None
    ex = why = None
    j = i + 1
    for j in range(i + 1, len(b)):
        bar = b[j]
        if not HOLD_OVERNIGHT and bar["day"] != nb["day"]:
            j -= 1
            ex, why = b[j]["c"], "eod"
            break
        if HOLD_OVERNIGHT and j - (i + 1) >= MAX_BARS:
            ex, why = bar["c"], "time"
            break
        if j > i + 1 and bar["o"] <= stop:
            ex, why = bar["o"], "stop"; break
        if bar["l"] <= stop:
            ex, why = stop, "stop"; break
        if j > i + 1 and bar["o"] >= tgt:
            ex, why = bar["o"], "target"; break
        if bar["h"] >= tgt:
            ex, why = tgt, "target"; break
        if not HOLD_OVERNIGHT and bar["hm"] == "15:45":
            ex, why = bar["c"], "eod"; break
    if ex is None:
        return None
    rps = e - stop
    return {"entry_d": nb["d"], "exit_d": b[j]["d"], "sig_d": b[i]["d"], "day": nb["day"], "e": e, "stop": stop,
            "ex": ex, "why": why, "r": (ex - e) / rps - COST * (e + ex) / rps}


def simulate(cands, closes, stamps, mode):
    by_entry = defaultdict(list)
    for t in cands:
        by_entry[t["entry_d"]].append(t)
    hist = sorted(cands, key=lambda t: t["exit_d"])
    hi, own, pool = 0, defaultdict(Stats), defaultdict(Stats)
    cash, opn, taken, curve = START, [], [], []
    day, day_start, stopouts, halted, last_eq = None, START, 0, False, START
    for ts in stamps:
        d = ts[:10]
        if d != day:
            day, day_start, stopouts, halted = d, last_eq, 0, False
        while hi < len(hist) and hist[hi]["exit_d"] < ts:
            t = hist[hi]
            own[(t["sym"], t["setup"])].add(t["r"]); pool[t["setup"]].add(t["r"]); hi += 1
        # entries at this bar's open (signal from the previous bar); exits of earlier trades handled below
        eq = cash + sum(o["sh"] * closes[o["sym"]].get(o["last"], o["e"]) for o in opn)
        if eq < day_start * 0.94 or stopouts >= 3:
            halted = True
        if not halted and ts[11:] in WINDOW:
            pick = []
            for t in by_entry.get(ts, []):
                if any(o["sym"] == t["sym"] for o in opn):
                    continue
                if mode == "ev":
                    k = ev_kelly(own[(t["sym"], t["setup"])], pool[t["setup"]])
                    if not k or k[0] < EV_MIN or k[1] <= 0:
                        continue
                    pick.append((-k[0], t, min(0.5 * k[1], RISK_CAP), k[0]))
                else:
                    pick.append((0, t, RISK_CAP, None))
            pick.sort(key=lambda x: x[0])
            for _, t, frac, ev in pick:
                if len(opn) >= MAX_POS or any(o["sym"] == t["sym"] for o in opn):
                    continue
                rps, cap = t["e"] - t["stop"], (0.20 if t["e"] < 5 else 0.35)
                in_use = sum(o["sh"] * o["e"] for o in opn)
                sh = math.floor(min(eq * frac / rps, eq * cap / t["e"], max(0, min(cash, eq - in_use)) / t["e"]))
                if sh < 1:
                    continue
                cash -= sh * t["e"] * (1 + COST)
                o = dict(t, sh=sh, risk_frac=frac, ev=ev, last=ts, pnl=sh * (t["ex"] - t["e"]))
                opn.append(o); taken.append(o)
        for o in [o for o in opn if o["exit_d"] == ts]:
            cash += o["sh"] * o["ex"] * (1 - COST)
            opn.remove(o)
            if o["why"] == "stop":
                stopouts += 1
        for o in opn:
            if ts in closes[o["sym"]]:
                o["last"] = ts
        last_eq = cash + sum(o["sh"] * closes[o["sym"]].get(o["last"], o["e"]) for o in opn)
        curve.append((ts, last_eq))
    return taken, curve


if __name__ == "__main__":
    end = date.today().isoformat()
    data = fetch15(UNIVERSE, "2024-06-01T00:00:00Z", end + "T00:00:00Z")
    cands, closes = [], {}
    for s, b in data.items():
        closes[s] = {x["d"]: x["c"] for x in b}
        atr, rsi, s20, s200, hi55 = indicators(b)
        busy = {}
        idx = {x["d"]: k for k, x in enumerate(b)}
        for i in range(200, len(b) - 1):
            for st in setups(b, i, atr, rsi, s20, s200, hi55):
                if busy.get(st, -1) >= i:
                    continue
                t = trade(b, i, atr)
                if t:
                    t.update(sym=s, setup=st)
                    cands.append(t)
                    busy[st] = idx[t["exit_d"]]
    stamps = sorted({x["d"] for b in data.values() for x in b})
    t0 = "2025-01-01"
    st = [x for x in stamps if x >= t0]
    mid = st[len(st) // 2][:10]
    spy = [{"d": x["d"][:10], "c": x["c"]} for x in data["SPY"] if x["hm"] == "15:45"]
    res = {"hold_overnight": HOLD_OVERNIGHT, "symbols": len(data), "candidate_trades": len(cands), "window": f"{t0} to {st[-1]}"}
    for mode in ("ev", "base"):
        taken, curve = simulate(cands, closes, st, mode)
        dcurve = {}
        for ts, v in curve:
            dcurve[ts[:10]] = v
        dc = sorted(dcurve.items())
        tk = [dict(t, entry_d=t["entry_d"][:10]) for t in taken]
        res[mode] = {"full": summary(tk, dc, spy, t0, dc[-1][0]), "half1": summary(tk, dc, spy, t0, mid),
                     "half2": summary(tk, dc, spy, mid, dc[-1][0]),
                     "by_exit": {k: sum(t["why"] == k for t in taken) for k in ("stop", "target", "eod", "time")},
                     "trades_per_day": round(len(taken) / max(1, len({t["day"] for t in taken})), 2)}
    e, bse = res["ev"], res["base"]
    res["PASS"] = bool(e["full"].get("ci95") and e["full"]["ci95"][0] > 0 and e["half1"].get("avg_r", -1) > 0
                       and e["half2"].get("avg_r", -1) > 0 and e["full"]["avg_r"] > bse["full"].get("avg_r", 9)
                       and e["full"]["max_dd_pct"] < 30)
    os.makedirs("out", exist_ok=True)
    json.dump(res, open("out/ev15.json", "w"), indent=1)
    print("EV15_RESULT " + json.dumps(res))
