"""PULLBACK-IN-UPTREND + BUY-STOP + PROBABILITY MODEL. PRE-REGISTERED 2026-12-11 before the run.

Owner 2026-12-11: "Why buy at the beginning of day? ... Why buy it at all if it's going to steadily fall. What would bring
it up?" -> "Y, and put out simple logic that a program will read ... an algorithm is used to give the probability of the
price increasing rather decreasing".
Rules are read from strategy/pullback_v1.json (the same file a live bot would read).
Data: Alpaca SIP daily bars, split/dividend adjusted, 2016-01-01 -> today. Universe: strategy_v42.NAMES stocks (no ETFs).
Model: logistic regression, walk-forward by calendar year: for test year Y it is trained ONLY on candidate trades that
EXITED before Jan 1 of Y. Test period 2019-01-01 -> today (both variants, same period).
Variants: PB_all = every setup (ranked by 63d relative strength); PB_prob = only setups with EV >= 0.10R (ranked by EV).
Portfolio: 0.5% risk, <= 10% equity per position, max 10 positions, max 2 new/day, max 2 per sector, notional <= equity.
PASS (all required, for PB_prob): avg R 95% CI low > 0; avg R > 0 in both halves; max drawdown < 20%;
return/maxDD better than SPY buy-and-hold; PB_prob avg R > PB_all avg R; >= 100 trades.
If PASS -> shown to owner for go/no-go (new strategy: not auto-live).
"""
import json, math, os, statistics, sys
from datetime import date, timedelta
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
sys.path.insert(0, HERE)
import strategy_v42  # noqa: E402
from kim_value_backtest import bars  # noqa: E402

CFG = json.load(open(os.path.join(HERE, "..", "strategy", "pullback_v1.json")))
SLIP = CFG["costs"]["slippage_bps_per_side"] / 1e4
FEATS = CFG["probability_model"]["features"]
TEST_START = "2019-01-01"


def sma(a, n, i):
    return sum(a[i - n + 1:i + 1]) / n if i >= n - 1 else None


def indicators(B):
    o = [b["o"] for b in B]; h = [b["h"] for b in B]; l = [b["l"] for b in B]; c = [b["c"] for b in B]; v = [b["v"] for b in B]
    n = len(B)
    tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, n)]
    atr = [None] * n
    for i in range(14, n):
        atr[i] = sum(tr[i - 13:i + 1]) / 14
    rsi = [None] * n
    for i in range(15, n):
        g = [max(c[k] - c[k - 1], 0) for k in range(i - 13, i + 1)]; d = [max(c[k - 1] - c[k], 0) for k in range(i - 13, i + 1)]
        rsi[i] = 100.0 if sum(d) == 0 else 100 - 100 / (1 + sum(g) / sum(d))
    s50 = [sma(c, 50, i) for i in range(n)]; s200 = [sma(c, 200, i) for i in range(n)]
    return dict(o=o, h=h, l=l, c=c, v=v, atr=atr, rsi=rsi, s50=s50, s200=s200, d=[b["d"] for b in B])


def simulate(sym, X, spy):
    """All candidate trades for one symbol (independent of portfolio)."""
    o, h, l, c, v, atr, d = X["o"], X["h"], X["l"], X["c"], X["v"], X["atr"], X["d"]
    U, T, P, E, R = CFG["universe"], CFG["uptrend_filter"], CFG["pullback_setup"], CFG["entry"], CFG["exit"]
    out = []
    for i in range(252, len(c) - 2):
        a = atr[i]
        if not a or c[i] < U["min_price"] or not X["s200"][i] or not X["s200"][i - 10]:
            continue
        sp = spy.get(d[i])
        if not sp or not sp["above"]:
            continue
        if sum(c[k] * v[k] for k in range(i - 19, i + 1)) / 20 < U["min_avg_dollar_volume_20d"]:
            continue
        if not (c[i] > X["s200"][i] and X["s50"][i] > X["s200"][i]):
            continue
        hi252 = max(h[i - 251:i + 1])
        if c[i] < hi252 * (1 - T["max_pct_below_52w_high"]):
            continue
        hi20 = max(h[i - 19:i + 1])
        if not (c[i] <= hi20 * (1 - P["min_pct_below_20d_high"]) and hi20 - c[i] >= P["min_atr_below_20d_high"] * a):
            continue
        # entry day j = i+1: buy-stop
        j = i + 1
        trig = h[i] + 0.1 * a
        if o[j] > trig + E["skip_if_open_above_trigger_by_atr"] * a or h[j] < trig:
            continue
        fill = max(o[j], trig) * (1 + SLIP)
        stop = min(l[i - 2:i + 1]) - 0.2 * a
        risk = fill - stop
        if risk <= 0 or risk > CFG["stop"]["max_risk_atr"] * a:
            continue
        sp0 = spy[d[i]]
        f = dict(pullback_atr=(hi20 - c[i]) / a, pullback_pct=1 - c[i] / hi20, dist_sma200=c[i] / X["s200"][i] - 1,
                 dist_52w_high=1 - c[i] / hi252, rel_strength_63d_vs_spy=(c[i] / c[i - 63]) / sp0["r63"] - 1,
                 sma50_slope_10d=X["s50"][i] / X["s50"][i - 10] - 1, atr_pct=a / c[i], rsi14=X["rsi"][i] / 100,
                 volume_ratio_20d=v[i] / (sum(v[i - 19:i + 1]) / 20), spy_dist_sma200=sp0["dist"], spy_return_5d=sp0["r5"],
                 down_days_last5=sum(1 for k in range(i - 4, i + 1) if c[k] < c[k - 1]) / 5)
        target, half, best, path = fill + R["half_at_R"] * risk, None, c[j], []
        ex = None
        if l[j] <= stop:  # conservative: filled and stopped the same day
            ex = (j, (stop * (1 - SLIP) - fill) / risk)
        else:
            path.append((d[j], (c[j] - fill) / risk))
            for k in range(j + 1, min(len(c), j + 1 + R["max_days"])):
                if o[k] <= stop:
                    px = o[k]
                elif l[k] <= stop:
                    px = stop
                else:
                    px = None
                if px is not None:
                    r = (px * (1 - SLIP) - fill) / risk
                    ex = (k, 0.5 * half + 0.5 * r if half is not None else r)
                    break
                if half is None and h[k] >= target:
                    half = (max(o[k], target) * (1 - SLIP) - fill) / risk
                    stop = max(stop, fill)
                best = max(best, c[k])
                if half is not None:
                    stop = max(stop, best - 2 * a)
                cur = (c[k] - fill) / risk
                path.append((d[k], 0.5 * half + 0.5 * cur if half is not None else cur))
                if k == j + R["max_days"]:
                    r = (c[k] * (1 - SLIP) - fill) / risk
                    ex = (k, 0.5 * half + 0.5 * r if half is not None else r)
                    break
            if ex is None:
                continue  # still open at data end
        k, r = ex
        path = [p for p in path if p[0] < d[k]] + [(d[k], r)]
        out.append(dict(sym=sym, sig=d[i], ent=d[j], ext=d[k], r=r, fill=fill, risk=risk, f=f, path=path))
    return out


def fit_logit(Xm, y, lam=1.0, it=3000, lr=0.1):
    mu, sd = Xm.mean(0), Xm.std(0) + 1e-9
    Z = np.hstack([np.ones((len(Xm), 1)), (Xm - mu) / sd])
    w = np.zeros(Z.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-Z @ w))
        g = Z.T @ (p - y) / len(y) + lam / len(y) * np.r_[0, w[1:]]
        w -= lr * g
    return lambda F: 1 / (1 + np.exp(-(np.hstack([np.ones((len(F), 1)), (F - mu) / sd]) @ w)))


def portfolio(cands, days, sector, rank_key, start_eq=100000.0):
    RK = CFG["risk"]
    by_day = {}
    for t in cands:
        by_day.setdefault(t["ent"], []).append(t)
    eq_real, open_, taken, curve = start_eq, [], [], []
    for dd in days:
        # mark-to-market from previous close for sizing
        mtm = sum(p["dollars"] * p["last"] for p in open_)
        eq = eq_real + mtm
        todays = sorted(by_day.get(dd, []), key=rank_key, reverse=True)
        new = 0
        for t in todays:
            if new >= RK["max_new_per_day"] or len(open_) >= RK["max_positions"]:
                break
            if any(p["t"]["sym"] == t["sym"] for p in open_):
                continue
            if sum(1 for p in open_ if sector[p["t"]["sym"]] == sector[t["sym"]]) >= RK["max_per_sector"]:
                continue
            sh = min(RK["risk_per_trade_pct_equity"] * eq / t["risk"], RK["max_position_pct_equity"] * eq / t["fill"])
            if sum(p["notional"] for p in open_) + sh * t["fill"] > eq:
                continue
            open_.append(dict(t=t, dollars=sh * t["risk"], notional=sh * t["fill"], last=0.0, pi=0))
            new += 1
        still = []
        for p in open_:
            pa = p["t"]["path"]
            while p["pi"] < len(pa) and pa[p["pi"]][0] <= dd:
                p["last"] = pa[p["pi"]][1]; p["pi"] += 1
            if p["t"]["ext"] <= dd:
                eq_real += p["dollars"] * p["t"]["r"]
                taken.append(p["t"])
            else:
                still.append(p)
        open_ = still
        curve.append((dd, eq_real + sum(p["dollars"] * p["last"] for p in open_)))
    return taken, curve


def stats(name, taken, curve, start_eq=100000.0):
    rs = [t["r"] for t in taken]
    n = len(rs)
    m = statistics.mean(rs) if rs else 0
    ci = 1.96 * statistics.stdev(rs) / math.sqrt(n) if n > 1 else 9
    peak, dd = start_eq, 0
    for _, e in curve:
        peak = max(peak, e); dd = max(dd, 1 - e / peak)
    mid = curve[len(curve) // 2][0]
    h1 = [t["r"] for t in taken if t["ent"] < mid]; h2 = [t["r"] for t in taken if t["ent"] >= mid]
    ret = curve[-1][1] / start_eq - 1
    win = sum(1 for r in rs if r > 0) / n if n else 0
    s = dict(name=name, n=n, avg=m, lo=m - ci, h1=statistics.mean(h1) if h1 else 0, h2=statistics.mean(h2) if h2 else 0,
             ret=ret, dd=dd, win=win)
    print(f"RESULT {name}: trades {n} win {win:.0%} avgR {m:+.3f} (CI {m - ci:+.3f}..{m + ci:+.3f}) halves {s['h1']:+.3f}/{s['h2']:+.3f} "
          f"return {ret:+.1%} maxDD {dd:.1%} ret/DD {ret / dd if dd else 0:.2f}")
    return s


def main():
    sector = {s: sec for s, sec in strategy_v42.NAMES.items() if not sec.startswith("etf")}
    syms = sorted(sector)
    end = (date.today() - timedelta(days=1)).isoformat()
    data = bars(syms + ["SPY"], "2016-01-01", f"{end}T23:00:00Z", "all")
    S = indicators(data["SPY"])
    spy = {}
    for i in range(200, len(S["c"])):
        spy[S["d"][i]] = dict(above=S["c"][i] > S["s200"][i], dist=S["c"][i] / S["s200"][i] - 1,
                              r5=S["c"][i] / S["c"][i - 5] - 1, r63=S["c"][i] / S["c"][i - 63])
    cands = []
    for s in syms:
        if s in data and len(data[s]) > 300:
            cands += simulate(s, indicators(data[s]), spy)
    print(f"CANDIDATES {len(cands)} trades from {len(syms)} symbols; all-candidate avgR {statistics.mean(t['r'] for t in cands):+.3f} "
          f"win {sum(1 for t in cands if t['r'] > 0) / len(cands):.0%}")
    # walk-forward probability
    years = sorted({t["ent"][:4] for t in cands if t["ent"] >= TEST_START})
    calib = []
    for y in years:
        tr = [t for t in cands if t["ext"] < f"{y}-01-01"]
        te = [t for t in cands if t["ent"][:4] == y]
        Xtr = np.array([[t["f"][k] for k in FEATS] for t in tr]); ytr = np.array([1.0 if t["r"] > 0 else 0.0 for t in tr])
        model = fit_logit(Xtr, ytr)
        aw = statistics.mean(t["r"] for t in tr if t["r"] > 0); al = -statistics.mean(t["r"] for t in tr if t["r"] <= 0)
        ps = model(np.array([[t["f"][k] for k in FEATS] for t in te])) if te else []
        for t, p in zip(te, ps):
            t["p"] = float(p); t["ev"] = float(p) * aw - (1 - float(p)) * al
            calib.append((t["p"], t["r"] > 0, t["r"]))
        print(f"YEAR {y}: trained on {len(tr)} (win {ytr.mean():.0%}, avgWin {aw:+.2f}R avgLoss {-al:+.2f}R), tested {len(te)}")
    print("CALIBRATION (out-of-sample, all candidates): predicted P -> actual win rate, avg R")
    for lo, hi in [(0, .40), (.40, .45), (.45, .50), (.50, .55), (.55, .60), (.60, 1.01)]:
        b = [x for x in calib if lo <= x[0] < hi]
        if b:
            print(f"  P {lo:.2f}-{min(hi, 1):.2f}: n {len(b):5d} predicted {statistics.mean(x[0] for x in b):.0%} "
                  f"actual {sum(x[1] for x in b) / len(b):.0%} avgR {statistics.mean(x[2] for x in b):+.3f}")
    test = [t for t in cands if t["ent"] >= TEST_START]
    days = sorted({dd for dd in S["d"] if dd >= TEST_START})
    tA, cA = portfolio(test, days, sector, lambda t: t["f"]["rel_strength_63d_vs_spy"])
    thr = float(CFG["probability_model"]["take_trade_if"].split(">=")[1].split()[0])
    tP, cP = portfolio([t for t in test if t.get("ev", -9) >= thr], days, sector, lambda t: t["ev"])
    A = stats("PB_all", tA, cA); P = stats("PB_prob", tP, cP)
    sc = [(dd, S["c"][S["d"].index(dd)]) for dd in days]
    peak, sdd = sc[0][1], 0
    for _, x in sc:
        peak = max(peak, x); sdd = max(sdd, 1 - x / peak)
    sret = sc[-1][1] / sc[0][1] - 1
    print(f"RESULT SPY buy&hold: return {sret:+.1%} maxDD {sdd:.1%} ret/DD {sret / sdd:.2f}")
    checks = {"CI low > 0": P["lo"] > 0, "both halves > 0": P["h1"] > 0 and P["h2"] > 0, "maxDD < 20%": P["dd"] < 0.20,
              "ret/DD > SPY": P["ret"] / P["dd"] > sret / sdd if P["dd"] else False,
              "PB_prob avgR > PB_all": P["avg"] > A["avg"], ">= 100 trades": P["n"] >= 100}
    for k, ok in checks.items():
        print(f"CHECK {k}: {'PASS' if ok else 'FAIL'}")
    yrs = {}
    for t in tP:
        yrs.setdefault(t["ext"][:4], []).append(t["r"])
    print("PB_prob BY YEAR: " + "  ".join(f"{y} n{len(v)} {statistics.mean(v):+.2f}R" for y, v in sorted(yrs.items())))
    print(f"SUMMARY {'PASS' if all(checks.values()) else 'FAIL'}")


if __name__ == "__main__":
    main()
