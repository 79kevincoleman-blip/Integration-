# alpaca_paper_bot

Reset 2026-12-06 (owner: "Get rid of all the mess. Go back to simple."). New system comes from another source.

## What's here
- `virtual_ledger.py` - owner's new risk module: $1,000 virtual book, 4% risk per trade, 35% position cap
  (20% under $5), max 4 open positions, R:R >= 2, daily circuit breaker (-6% or 3 stop-outs).
- `tests/test_virtual_ledger.py` - checks for that module (`python -m pytest alpaca_paper_bot/tests`).
- `bot/bridge.py` + `.github/workflows/alpaca-bridge.yml` - the only link to Alpaca: PAPER URL hard-coded,
  keys from GitHub secrets. Push `bridge_request.json` to run an action (account, positions, orders, bars, ...).

## Not here any more
Kim, KCkim, trailing stops, v4.x bots, all backtests, results and journals: deleted 2026-12-06. Git history has them.
