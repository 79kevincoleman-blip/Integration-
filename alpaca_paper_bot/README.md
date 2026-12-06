# alpaca_paper_bot

Reset 2026-12-06 (owner: "Get rid of all the mess. Go back to simple."). New system comes from another source.

## What's here
- `alpaca_bot.py` - owner's order module (alpaca-py, paper=True): `execute_virtual_buy` (sized by virtual_risk,
  limit DAY buy), `sell_position` (market DAY sell). MAX_OPEN_POSITIONS = 20; all its positions together never
  exceed the $1,000 virtual balance. Only its own trades count (client_order_id prefix `vb-`); older positions are ignored.
- `run_trade.py` + `trade_request.json` + `.github/workflows/alpaca-trade.yml` - push a buy/sell request to run it.
- `virtual_risk.py` - owner's new risk module: $1,000 virtual book, 4% risk per trade, 35% position cap
  (20% under $5), max 4 open positions, R:R >= 2, daily circuit breaker (-6% or 3 stop-outs).
- `tests/` - 14 checks for both modules (fake Alpaca client, no real orders) (`python -m pytest alpaca_paper_bot/tests`).
- `bot/bridge.py` + `.github/workflows/alpaca-bridge.yml` - the only link to Alpaca: PAPER URL hard-coded,
  keys from GitHub secrets. Push `bridge_request.json` to run an action (account, positions, orders, bars, ...).

## Not here any more
Kim, KCkim, trailing stops, v4.x bots, all backtests, results and journals: deleted 2026-12-06. Git history has them.
