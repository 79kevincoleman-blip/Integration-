"""KIM + UNDERVALUED filter. PRE-REGISTERED 2026-12-11 before the run.

Owner 2026-12-11 after the 12-10 loss ("Horrible needs to be better"): "Only buy after a drop only if the price is
under valued". Chosen definition: "Cheap vs own history":
  At the trigger day's close (the day before the buy), with point-in-time data only (SEC filings already FILED by then):
  - Market cap = unadjusted close x latest reported shares outstanding (dei:EntityCommonStockSharesOutstanding).
  - TTM net income, revenue, free cash flow (operating cash flow - capex) from 10-K/10-Q (TTM = last FY + YTD - prior YTD).
  - PROFITABLE: TTM free cash flow > 0. Required.
  - CHEAP: if TTM net income > 0: P/E < its own median P/E over the prior 5 years (month-end samples, >= 24 samples with
    positive earnings); otherwise P/Sales < its own 5-year median P/Sales (>= 24 samples).
  - No SEC data (ETFs, foreign filers) = not undervalued = no buy.
Kim's other rules are unchanged (backtest/kim_daily.py KD_nohist = what runs live). Live sizing: 0.75% risk, each
position <= 12.5% of equity, max 20 positions, total positions <= equity (no leverage). 10 bps slippage per side.
Period: last 2 years (owner). Halves split by trading days.
PASS (all required): KIM_value return > 0; KIM_value beats KIM_now on return AND avg R; max drawdown < 30%;
avg R > 0 in both halves; >= 20 trades. If PASS -> goes live on paper (owner: "auto if it passes").
"""
import gzip, json, math, os, statistics, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import date, timedelta
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
import kim_daily as kd  # noqa: E402
import strategy_v42  # noqa: E402
from kim_backtest import UNIVERSE as KIM_UNI  # noqa: E402

UA = {"User-Agent": "IntegrationResearch backtest research-bot@example.com", "Accept-Encoding": "gzip"}
RISK, CAP, MAX_POS = kd.RISK, 0.125, 20
TAGS = {"ni": ["NetIncomeLoss"], "rev": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"],
        "ocf": ["NetCashProvidedByUsedInOperatingActivities"], "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"]}


def get(url, headers, tries=5):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=90) as r:
                raw = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and k < tries - 1:
                time.sleep(3 * (k + 1)); continue
            if e.code == 404:
                return None
            raise
        except urllib.error.URLError:
            time.sleep(3 * (k + 1))
    return None


def bars(syms, start, end, adj):
    key, sec = os.environ["ALPACA_KEY_ID"].strip(), os.environ["ALPACA_SECRET_KEY"].strip()
    out = {s: [] for s in syms}
    for i in range(0, len(syms), 50):
        chunk, token = syms[i:i + 50], None
        while True:
            q = {"symbols": ",".join(chunk), "timeframe": "1Day", "start": start, "end": end, "limit": 10000,
                 "adjustment": adj, "feed": "sip"}
            if token:
                q["page_token"] = token
            j = get("https://data.alpaca.markets/v2/stocks/bars?" + urllib.parse.urlencode(q),
                    {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": sec})
            for s, bb in ((j or {}).get("bars") or {}).items():
                out[s] += [{"d": b["t"][:10], "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"]} for b in bb]
            token = (j or {}).get("next_page_token")
            if not token:
                break
    return {s: sorted(v, key=lambda x: x["d"]) for s, v in out.items() if v}


def days(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def facts(cf, names, unit="USD"):
    """Point-in-time duration facts: first-filed value per (start, end)."""
    seen = {}
    for n in names:
        for f in (((cf.get("facts") or {}).get("us-gaap") or {}).get(n) or {}).get("units", {}).get(unit, []):
            if "start" not in f:
                continue
            k = (f["start"], f["end"])
            if k not in seen or f["filed"] < seen[k]["filed"]:
                seen[k] = f
    return list(seen.values())


def ttm(fs, d):
    known = [f for f in fs if f["filed"] <= d]
    if not known:
        return None
    end = max(f["end"] for f in known)
    if days(end, d) > 200:
        return None
    at_end = [f for f in known if f["end"] == end]
    ann = [f for f in at_end if 350 <= days(f["start"], f["end"]) <= 380]
    if ann:
        return ann[0]["val"]
    f = max(at_end, key=lambda x: days(x["start"], x["end"]))
    dur = days(f["start"], f["end"])
    prior = [p for p in known if abs(days(p["start"], p["end"]) - dur) <= 20 and 345 <= days(p["end"], f["end"]) <= 385]
    fy = [a for a in known if 350 <= days(a["start"], a["end"]) <= 380 and prior and prior[0]["end"] < a["end"] < f["end"]]
    if not prior or not fy:
        return None
    return fy[-1]["val"] + f["val"] - prior[0]["val"]


def shares(cf, d):
    xs = ((cf.get("facts") or {}).get("dei") or {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
    xs = [x for x in xs if x["filed"] <= d]
    if not xs:
        return None
    last = max(xs, key=lambda x: (x["filed"], x["end"]))
    return sum(x["val"] for x in xs if x["accn"] == last["accn"] and x["end"] == last["end"]) or None


class Val:
    def __init__(self, cf, raw):
        self.cf, self.raw = cf, raw
        self.f = {k: facts(cf, v) for k, v in TAGS.items()}
        self.cache = {}

    def at(self, d):
        if d in self.cache:
            return self.cache[d]
        px = next((b["c"] for b in reversed(self.raw) if b["d"] <= d), None)
        sh, ni, rev = shares(self.cf, d), ttm(self.f["ni"], d), ttm(self.f["rev"], d)
        ocf, cx = ttm(self.f["ocf"], d), ttm(self.f["capex"], d)
        r = None
        if px and sh:
            mc = px * sh
            r = {"pe": mc / ni if ni and ni > 0 else None, "ps": mc / rev if rev and rev > 0 else None,
                 "fcf": (ocf - (cx or 0)) if ocf is not None else None, "ni": ni}
        self.cache[d] = r
        return r

    def undervalued(self, d):
        now = self.at(d)
        if not now:
            return False, "no-data"
        if now["fcf"] is None or now["fcf"] <= 0:
            return False, "fcf<=0"
        y, m = int(d[:4]), int(d[5:7])
        samples = []
        for k in range(1, 61):
            mm = (y * 12 + m - 1) - k
            me = date(mm // 12, mm % 12 + 1, 28).isoformat()
            v = self.at(me)
            if v:
                samples.append(v)
        if now["pe"]:
            h = [s["pe"] for s in samples if s["pe"]]
            if len(h) < 24:
                return False, "short-history"
            return (now["pe"] < statistics.median(h)), ("cheap-pe" if now["pe"] < statistics.median(h) else "rich-pe")
        if now["ps"]:
            h = [s["ps"] for s in samples if s["ps"]]
            if len(h) < 24:
                return False, "short-history"
            return (now["ps"] < statistics.median(h)), ("cheap-ps" if now["ps"] < statistics.median(h) else "rich-ps")
        return False, "no-ratio"


def simulate(tr):
    tr = sorted(tr, key=lambda t: t["in"])
    eq, opn, taken, curve = 100000.0, [], [], []
    for t in tr:
        opn = [o for o in opn if o["out"] >= t["in"]]
        if len(opn) >= MAX_POS:
            continue
        risk = min(RISK, CAP * t["rps_pct"])
        notional = eq * risk / t["rps_pct"]
        if sum(o["notional"] for o in opn) + notional > eq:
            continue
        t = dict(t, notional=notional)
        opn.append(t)
        eq += eq * risk * t["r"]
        taken.append(t)
        curve.append((t["out"], eq))
    return taken, curve


if __name__ == "__main__":
    end = date.today() - timedelta(days=1)
    t0 = (end - timedelta(days=730)).isoformat()
    syms = sorted(set(strategy_v42.NAMES) | set(KIM_UNI))
    adj = bars(syms, (end - timedelta(days=730 + 160)).isoformat(), f"{end.isoformat()}T23:00:00Z", "all")
    raw = bars(syms, (end - timedelta(days=365 * 7 + 30)).isoformat(), f"{end.isoformat()}T23:00:00Z", "raw")
    adj = {s: v for s, v in adj.items() if len(v) > 120}
    print(f"bars: adjusted {len(adj)}, raw {len(raw)}", file=sys.stderr)
    tick = get("https://www.sec.gov/files/company_tickers.json", UA) or {}
    cik = {v["ticker"].upper().replace("-", "."): v["cik_str"] for v in tick.values()}
    spy = [x for x in adj["SPY"] if x["d"] >= t0]
    tdays = [x["d"] for x in spy]
    mid = tdays[len(tdays) // 2]
    cand = []
    for s, b in adj.items():
        k = kd.ind(b)
        cand += [t for t in kd.trades(s, b, k, kd.events(b, k), None) if t["in"] >= t0]
    need = sorted({t["sym"] for t in cand})
    vals, reasons, sec_ok = {}, {}, 0
    for s in need:
        c = cik.get(s.replace("/", "."))
        if c is None:
            continue
        cf = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(c):010d}.json", UA)
        time.sleep(0.15)
        if cf and s in raw:
            vals[s] = Val(cf, raw[s])
            sec_ok += 1
    value = []
    for t in cand:
        b = adj[t["sym"]]
        i = next(n for n, x in enumerate(b) if x["d"] == t["in"])
        dsig = b[i - 1]["d"]
        ok, why = vals[t["sym"]].undervalued(dsig) if t["sym"] in vals else (False, "no-sec")
        reasons[why] = reasons.get(why, 0) + 1
        if ok:
            value.append(dict(t, why_value=why))
    P = {"full": (tdays[0], tdays[-1]), "first_half": (tdays[0], mid), "second_half": (mid, tdays[-1])}
    res = {"period": f"{tdays[0]} to {tdays[-1]}", "symbols": len(adj), "candidates": len(cand), "symbols_with_sec": sec_ok,
           "filter_reasons": reasons,
           "SPY_pct": round((spy[-1]["c"] / spy[0]["c"] - 1) * 100, 1)}
    out = {}
    for name, tr in (("KIM_now", cand), ("KIM_value", value)):
        taken, curve = simulate(tr)
        out[name] = taken
        res[name] = {k: kd.stats(taken, curve, *v) for k, v in P.items()}
    f, n = res["KIM_value"]["full"], res["KIM_now"]["full"]
    v = {"return_pos": f.get("return_pct", -1) > 0,
         "beats_now_return": f.get("return_pct", -99) > n.get("return_pct", -99),
         "beats_now_avg_r": f.get("avg_r", -9) > n.get("avg_r", -9),
         "dd_under_30": f.get("max_dd_pct", 100) < 30,
         "both_halves_pos": res["KIM_value"]["first_half"].get("avg_r", -1) > 0 and res["KIM_value"]["second_half"].get("avg_r", -1) > 0,
         "trades_20plus": f.get("trades", 0) >= 20}
    v["PASS"] = all(v.values())
    res["verdict"] = v
    res["value_trades"] = [{k: t[k] for k in ("sym", "in", "out", "r", "why", "why_value")} for t in out["KIM_value"]]
    print("SUMMARY_KIMVALUE " + json.dumps(res))
