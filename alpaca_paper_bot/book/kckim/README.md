# KCkim (separate Alpaca PAPER bot)
Rules = owner's 00-MASTER-RULES.md, version updated 2026-11-30 (Google Drive). Owner 2026-11-30: "Use the newer
version of 00master rule for kckim runs". $1,000 start. KCkim makes the final call on PAPER (no confirmation).
Full rules: top of bot/kckim_live.py. Summary:
- BUY screen (yesterday's daily bar): within 20% of own 1-year low; fall slowing; 2 higher lows + 2 higher highs
  (first day); bounced >= 20% from similar lows before; avg volume >= 1M shares; under $5 no new 52-week low in 5 days;
  not a new 20-day high; price <= $60.
- STOP per stock: entry - 2 ATR14, or latest higher low - 0.5 ATR if higher, never closer than 1 ATR.
  > 15% below entry = skip. Stop is a STOP-LIMIT (limit 1.5% under the trigger).
- TARGET: >= 2:1. Nearest resistance (swing high) below the 2:1 level = skip; else target = that resistance.
- SIZE: shares = 5% of balance / (entry - stop + spread); <= 25% of balance per buy; never more than cash.
- Max 12 positions, 2 new buys/day. LIMIT buy at the ask; spread <= 1.5% (<= 3% under $5).
- Buys only 09:45-15:50 ET. SELL: stop, target, or 3 lower daily highs in a row (limit at prior close -3%).
- Reputation: Claude adds market cap/news/filings/analyst notes to each buy push (information only).
- Own $1,000 (kc- orders filled after 2026-11-30 20:00 UTC). Runs 09:52 (exits + buys) and 11:25 ET weekdays.
History: 11-27..30 version B (no fills); 11-30 master rules 11-27 version (no fills).
- 2026-12-05 owner: stock list widened (bot/kc_universe.py: liquid names usually <= $60, + Alpaca's top-100 most-active each run). Rules unchanged.
