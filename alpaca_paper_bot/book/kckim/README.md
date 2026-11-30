# KCkim (separate Alpaca PAPER bot)
2026-11-30 owner: "Use [MASTER RULES] as master rule and strategy for kckim. 1000.00 is starting balance."
Owner: KCkim makes the final call on its own on the PAPER account (no confirmation). Switched without a backtest.
Full rules: top of bot/kckim_live.py. Summary:
- BUY (yesterday's completed daily bar, all true): close within 20% of its own 1-year low; fall slowing
  (20-day slope rising); 2 higher lows + 2 higher highs; bounced >= 20% from similar lows before;
  20-day avg volume >= 300k sh and >= $1M/day; under $5: no new 52-week low in 5 days; NOT a new 20-day high; price <= $60.
- STOP = last swing low - 0.1 ATR (skip if > 3 ATR or > 30% away). TARGET = 2 x risk (2:1).
- SIZE: risk 5% of balance; each buy <= 25% of balance; never more than KCkim cash; whole shares.
- Max 12 positions, max 2 new buys/day. LIMIT orders only (buy limit = yesterday's close +1%).
- SELL: stop, target, or 3 consecutive lower daily highs (limit sell at yesterday's close -3%).
- Reputation: Claude adds news/filings/market-cap notes to each buy push (information, not a gate).
- Own $1,000 inside the shared paper account (counts kc- orders from 2026-11-30 on). Tags kc-, kcstop-, kcexit-.
  Runs 08:25 (buys + exits) and 11:25 (protect) ET weekdays. Skips symbols anyone else holds.
History: 2026-11-27..30 version B (Kim signal <= $15, 50% size, tier stops, 50%-range target) - no trades filled.
