"""Run one buy or sell from trade_request.json (pushed to the branch -> GitHub Actions runs this on the PAPER account).
{"action": "buy", "symbol": "F", "entry": 10.0, "stop": 9.0, "target": 12.0}
{"action": "sell", "symbol": "F", "qty": 35}
"""
import json, sys
from virtual_trade import execute_virtual_buy, sell_position

req = json.load(open(sys.argv[1]))
if req["action"] == "buy":
    out = execute_virtual_buy(req["symbol"], req["entry"], req["stop"], req["target"],
                              is_crypto=req.get("is_crypto", False), use_limit=req.get("use_limit", True),
                              low_priced_ok=req.get("low_priced_ok", True),
                              ledger_path="virtual_ledger.json")
elif req["action"] == "sell":
    out = sell_position(req["symbol"], req["qty"], is_crypto=req.get("is_crypto", False))
else:
    raise SystemExit("action must be buy or sell")
print("TRADE " + json.dumps(out))
