"""EV + half-Kelly strategy test. Owner 2026-12-06: "Reason and come to more profitable measures using complex decision
making formulas" -> chose: expected-value score, half-Kelly sizing capped at 4% risk, backtest 5+ years first.

RULES FIXED BEFORE THE RUN (no re-tuning afterwards):
Daily bars, decided at the close of day t, entered at the open of day t+1.
Setups (any can fire):
  PB  pullback in uptrend : close > SMA200, close < SMA20, RSI14 < 40
  BO  breakout            : close = highest close of 55 days, close > SMA200
  RV  oversold reversal   : close < SMA200, RSI14 < 30, close > prior day's high
Same trade mechanics for every setup: stop = entry - 2 ATR14, target = entry + 4 ATR14 (2:1, as virtual_risk requires),
  max hold 20 days (exit at that close), stop checked first; gaps fill at the open. Costs 10 bps per side, in R.
EXPECTED VALUE at decision time (only trades that already CLOSED before that day count - no look-ahead):
  from this stock's own past trades of the same setup, shrunk toward all stocks' past trades of that setup
  (Bayesian, weight k=10): p = (wins + 10 x p_all) / (n + 10); W, L = average win / loss in R (also shrunk).
  EV = p x W - (1 - p) x L.  Trade only if EV >= +0.10R and the setup has >= 30 closed trades across all stocks.
KELLY: b = W / L; f* = p - (1 - p) / b; risk fraction = 0.5 x f*, capped at 4% (virtual_risk), skip if f* <= 0.
PORTFOLIO (virtual_risk + alpaca_bot): $1,000 start, whole shares, position <= 35% of equity (20% under $5),
  all positions together <= equity (no margin), max 20 open, one per symbol, best EV first.
  Daily breaker: no new buys the day after 3 stop-outs.
BASELINE (same mechanics, no EV filter, fixed 4% risk, first-come order) shows whether the EV formula adds value.
Window: decisions 2019-01-01 .. last close (history from 2016 builds the EV tables). Survivorship bias: today's names.
PASS (decided now): EV strategy avg R 95% CI lower bound > 0, avg R > 0 in both halves, avg R > baseline avg R,
  max drawdown < 30%. Otherwise FAIL and nothing goes live.
"""
import json, math, os, sys, urllib.parse, urllib.request
from collections import defaultdict
from datetime import date

UNIVERSE = sorted(set("""
SPY QQQ IWM DIA XLF XLE XLK XLV XLI XLY XLP XLU XLB GLD SLV GDX TLT
AAPL MSFT NVDA AMZN GOOGL META TSLA AMD INTC MU QCOM AVGO ORCL CRM ADBE CSCO IBM TXN AMAT LRCX KLAC
NFLX DIS CMCSA T VZ PYPL SQ SHOP UBER LYFT SNAP PINS ROKU ZM DOCU PLTR SOFI HOOD AFRM UPST NU COIN
JPM BAC WFC C GS MS SCHW AXP COF USB PNC KEY HBAN RF CFG FITB ALLY
XOM CVX COP OXY DVN HAL SLB EOG APA MRO KMI WMB
JNJ PFE MRK ABBV LLY BMY AMGN GILD CVS UNH MRNA VTRS TEVA
WMT COST TGT HD LOW DG DLTR NKE SBUX MCD KO PEP MO PM KHC GIS
BA CAT DE GE HON MMM UPS FDX LMT RTX F GM RIVN LCID NIO
AAL DAL UAL CCL NCLH RCL MGM WYNN LVS PENN DKNG ABNB
FCX NEM AA CLF X MP VALE
PLUG FCEL RUN ENPH CHPT JOBY ACHR ASTS RKLB MARA RIOT CLSK
O VICI AGNC NLY SPG PLD AMT
""".split()))
START, COST, K, MIN_POOL, EV_MIN, RISK_CAP, MAX_POS, PB_DAYS = 1000.0, 0.0010, 10, 30, 0.10, 0.04, 20, 20
# Run 2 (owner 2026-12-06 "Yes" to the one pre-declared follow-up): identical rules, risk cap 2% instead of 4%.
RISK_CAP = float(os.environ.get("RISK_CAP", RISK_CAP))


def fetch(symbols, start, end):
    key, sec = os.environ["ALPACA_KEY_ID"].strip(), os.environ["ALPACA_SECRET_KEY"].strip()
    out = defaultdict(list)
    for i in range(0, len(symbols), 50):
        token = None
        while True:
            q = {"symbols": ",".join(symbols[i:i + 50]), "timeframe": "1Day", "start": start, "end": end,
                 "limit": 10000, "adjustment": "all", "feed": "sip"}
            if token:
                q["page_token"] = token
            r = urllib.request.Request("https://data.alpaca.markets/v2/stocks/bars?" + urllib.parse.urlencode(q),
                                       headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": sec})
            j = json.loads(urllib.request.urlopen(r, timeout=60).read())
            for s, bars in (j.get("bars") or {}).items():
                out[s] += [{"d": b["t"][:10], "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"]} for b in bars]
            token = j.get("next_page_token")
            if not token:
                break
    return {s: sorted(v, key=lambda x: x["d"]) for s, v in out.items() if len(v) > 260}


def indicators(b):
    n, c = len(b), [x["c"] for x in b]
    sma = lambda k, i: sum(c[i - k + 1:i + 1]) / k if i >= k - 1 else None
    atr, rsi = [None] * n, [None] * n
    tr = [0] + [max(b[i]["h"] - b[i]["l"], abs(b[i]["h"] - c[i - 1]), abs(b[i]["l"] - c[i - 1])) for i in range(1, n)]
    for i in range(14, n):
        atr[i] = sum(tr[i - 13:i + 1]) / 14
        g = sum(max(c[k] - c[k - 1], 0) for k in range(i - 13, i + 1))
        l = sum(max(c[k - 1] - c[k], 0) for k in range(i - 13, i + 1))
        rsi[i] = 100 if l == 0 else 100 - 100 / (1 + g / l)
    s20 = [sma(20, i) for i in range(n)]
    s200 = [sma(200, i) for i in range(n)]
    return atr, rsi, s20, s200


def setups_at(b, i, atr, rsi, s20, s200):
    c = b[i]["c"]
    out = []
    if s200[i] is None or atr[i] is None:
        return out
    if c > s200[i] and c < s20[i] and rsi[i] < 40:
        out.append("PB")
    if c > s200[i] and c >= max(x["c"] for x in b[i - 54:i + 1]):
        out.append("BO")
    if c < s200[i] and rsi[i] < 30 and c > b[i - 1]["h"]:
        out.append("RV")
    return out


def trade(b, i, atr):
    """Signal at close of i; enter at open of i+1. Returns dict or None."""
    if i + 1 >= len(b):
        return None
    e = b[i + 1]["o"]
    a = atr[i]
    if not a or a <= 0 or e <= 0:
        return None  # data guard: no price movement (halted/flat bars) -> no stop distance
    stop, tgt = e - 2 * a, e + 4 * a
    if stop <= 0:
        return None
    ex, why, j = None, None, i + 1
    for j in range(i + 1, min(i + 21, len(b))):
        bar = b[j]
        if j > i + 1 and bar["o"] <= stop:
            ex, why = bar["o"], "stop"
            break
        if bar["l"] <= stop:
            ex, why = stop, "stop"
            break
        if j > i + 1 and bar["o"] >= tgt:
            ex, why = bar["o"], "target"
            break
        if bar["h"] >= tgt:
            ex, why = tgt, "target"
            break
    if ex is None:
        if j < i + 20:
            return None  # ran out of data: trade not finished
        ex, why = b[j]["c"], "time"
    rps = e - stop
    r = (ex - e) / rps - COST * (e + ex) / rps
    return {"entry_d": b[i + 1]["d"], "exit_d": b[j]["d"], "sig_d": b[i]["d"], "e": e, "stop": stop, "ex": ex,
            "r": r, "why": why}


class Stats:
    def __init__(self):
        self.n = self.w = 0
        self.sw = self.sl = 0.0

    def add(self, r):
        self.n += 1
        if r > 0:
            self.w += 1
            self.sw += r
        else:
            self.sl += -r


def ev_kelly(own, pool):
    if pool.n < MIN_POOL or pool.w == 0 or pool.w == pool.n:
        return None
    pp = pool.w / pool.n
    pw, pl = pool.sw / pool.w, pool.sl / (pool.n - pool.w)
    p = (own.w + K * pp) / (own.n + K)
    W = (own.sw + K * pw) / (own.w + K)
    L = (own.sl + K * pl) / ((own.n - own.w) + K)
    ev = p * W - (1 - p) * L
    f = p - (1 - p) / (W / L)
    return ev, f, p, W, L


def simulate(cands, closes, days, mode):
    """cands: list of candidate trades with sym, setup, sig_d... mode 'ev' or 'base'."""
    by_sig = defaultdict(list)
    for t in cands:
        by_sig[t["sig_d"]].append(t)
    hist = sorted(cands, key=lambda t: t["exit_d"])  # all hypothetical trades, for EV tables
    hi, own, pool = 0, defaultdict(Stats), defaultdict(Stats)
    cash, opn, taken, curve, stopouts = START, [], [], [], defaultdict(int)
    prev = None
    for d in days:
        # 1) exits on d
        for o in [o for o in opn if o["exit_d"] == d]:
            cash += o["sh"] * o["ex"] - COST * o["sh"] * o["ex"]
            opn.remove(o)
            if o["why"] == "stop":
                stopouts[d] += 1
        # 2) EV tables learn every trade that closed BEFORE d
        while hi < len(hist) and hist[hi]["exit_d"] < d:
            t = hist[hi]
            own[(t["sym"], t["setup"])].add(t["r"])
            pool[t["setup"]].add(t["r"])
            hi += 1
        # 3) entries at today's open from yesterday's signals
        if prev is not None and stopouts.get(prev, 0) < 3:
            eq = cash + sum(o["sh"] * closes[o["sym"]].get(prev, o["e"]) for o in opn)
            pick = []
            for t in by_sig.get(prev, []):
                if t["entry_d"] != d or any(o["sym"] == t["sym"] for o in opn):
                    continue
                if mode == "ev":
                    k = ev_kelly(own[(t["sym"], t["setup"])], pool[t["setup"]])
                    if not k or k[0] < EV_MIN or k[1] <= 0:
                        continue
                    pick.append((-k[0], t, min(0.5 * k[1], RISK_CAP), k))
                else:
                    pick.append((0, t, RISK_CAP, None))
            pick.sort(key=lambda x: x[0])
            for _, t, frac, k in pick:
                if len(opn) >= MAX_POS or any(o["sym"] == t["sym"] for o in opn):
                    continue
                rps = t["e"] - t["stop"]
                cap = 0.20 if t["e"] < 5 else 0.35
                in_use = sum(o["sh"] * o["e"] for o in opn)
                sh = math.floor(min(eq * frac / rps, eq * cap / t["e"], max(0, min(cash, eq - in_use)) / t["e"]))
                if sh < 1:
                    continue
                cash -= sh * t["e"] + COST * sh * t["e"]
                o = dict(t, sh=sh, risk_frac=frac, ev=k[0] if k else None, pnl=sh * (t["ex"] - t["e"]))
                opn.append(o)
                taken.append(o)
        eq = cash + sum(o["sh"] * closes[o["sym"]].get(d, o["e"]) for o in opn)
        curve.append((d, eq))
        prev = d
    return taken, curve


def summary(taken, curve, spy, t0, t1):
    tr = [t for t in taken if t0 <= t["entry_d"] <= t1]
    out = {"trades": len(tr)}
    if len(tr) < 2:
        return out
    rs = [t["r"] for t in tr]
    n, m = len(rs), sum(rs) / len(rs)
    sd = math.sqrt(sum((x - m) ** 2 for x in rs) / (n - 1))
    eq = [v for d, v in curve if t0 <= d <= t1]
    pk, dd = eq[0], 0
    for v in eq:
        pk, dd = max(pk, v), max(dd, (pk - v) / pk)
    yrs = max((date.fromisoformat(t1) - date.fromisoformat(t0)).days / 365.25, 0.1)
    sp = [x["c"] for x in spy if t0 <= x["d"] <= t1]
    out.update(win_pct=round(100 * sum(r > 0 for r in rs) / n, 1), avg_r=round(m, 3),
               ci95=[round(m - 1.96 * sd / math.sqrt(n), 3), round(m + 1.96 * sd / math.sqrt(n), 3)],
               start_usd=round(eq[0], 2), end_usd=round(eq[-1], 2), return_pct=round((eq[-1] / eq[0] - 1) * 100, 1),
               cagr_pct=round(((eq[-1] / eq[0]) ** (1 / yrs) - 1) * 100, 1), max_dd_pct=round(dd * 100, 1),
               spy_return_pct=round((sp[-1] / sp[0] - 1) * 100, 1),
               by_setup={s: round(sum(t["r"] for t in tr if t["setup"] == s) / max(1, sum(t["setup"] == s for t in tr)), 3)
                         for s in ("PB", "BO", "RV")},
               by_setup_n={s: sum(t["setup"] == s for t in tr) for s in ("PB", "BO", "RV")})
    return out


if __name__ == "__main__":
    end = date.today().isoformat()
    data = fetch(UNIVERSE, "2016-01-01", end + "T00:00:00Z")
    cands, closes = [], {}
    for s, b in data.items():
        closes[s] = {x["d"]: x["c"] for x in b}
        atr, rsi, s20, s200 = indicators(b)
        busy = {}
        for i in range(200, len(b) - 1):
            for st in setups_at(b, i, atr, rsi, s20, s200):
                if busy.get(st, -1) >= i:
                    continue  # one open hypothetical trade per stock and setup at a time
                t = trade(b, i, atr)
                if t:
                    t.update(sym=s, setup=st)
                    cands.append(t)
                    busy[st] = next(k for k in range(i, len(b)) if b[k]["d"] == t["exit_d"])
    days = sorted({x["d"] for x in data["SPY"]})
    t0, t1 = "2019-01-01", days[-1]
    mid = [d for d in days if d >= t0][len([d for d in days if d >= t0]) // 2]
    res = {"risk_cap": RISK_CAP, "symbols": len(data), "candidate_trades": len(cands), "window": f"{t0} to {t1}"}
    for mode in ("ev", "base"):
        taken, curve = simulate([c for c in cands], closes, [d for d in days if d >= t0], mode)
        res[mode] = {"full": summary(taken, curve, data["SPY"], t0, t1),
                     "half1": summary(taken, curve, data["SPY"], t0, mid),
                     "half2": summary(taken, curve, data["SPY"], mid, t1)}
        if mode == "ev":
            res[mode]["avg_risk_pct"] = round(100 * sum(t["risk_frac"] for t in taken) / max(1, len(taken)), 2)
            yr = defaultdict(float)
            for d, v in curve:
                yr[d[:4]] = v
            res[mode]["year_end_usd"] = {y: round(v, 2) for y, v in sorted(yr.items())}
    e, bse = res["ev"], res["base"]
    res["PASS"] = bool(e["full"].get("ci95") and e["full"]["ci95"][0] > 0 and e["half1"].get("avg_r", -1) > 0
                       and e["half2"].get("avg_r", -1) > 0 and e["full"]["avg_r"] > bse["full"].get("avg_r", 9)
                       and e["full"]["max_dd_pct"] < 30)
    os.makedirs("out", exist_ok=True)
    json.dump(res, open("out/ev_backtest.json", "w"), indent=1)
    print("EV_RESULT " + json.dumps(res))
