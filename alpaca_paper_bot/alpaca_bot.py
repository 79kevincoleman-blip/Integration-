import os
from datetime import datetime, timezone
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide, QueryOrderStatus, TimeInForce
from alpaca.trading.requests import GetOrdersRequest, LimitOrderRequest, MarketOrderRequest

from virtual_risk import calculate_position, load_or_init_state

MAX_OPEN_POSITIONS = 20  # owner 2026-12-06: "20 but can't go over balance"
TAG = "vb"  # client_order_id prefix: only positions bought by this bot count (the 11 old positions are ignored)


def own_book(client: TradingClient) -> tuple[list, float]:
    """This bot's open positions (symbols it bought with a vb- order) and the dollars they tie up,
    including its own unfilled buy orders."""
    orders = client.get_orders(GetOrdersRequest(status=QueryOrderStatus.ALL, limit=500))
    mine = {o.symbol for o in orders if (o.client_order_id or "").startswith(TAG + "-") and o.side == OrderSide.BUY}
    pos = [p for p in client.get_all_positions() if p.symbol in mine]
    pending = [o for o in orders if (o.client_order_id or "").startswith(TAG + "-") and o.side == OrderSide.BUY
               and o.status in ("new", "accepted", "pending_new", "partially_filled")]
    in_use = sum(float(p.cost_basis) for p in pos) + sum(float(o.qty or 0) * float(o.limit_price or 0) for o in pending)
    return pos + pending, in_use


def tag(symbol: str, side: str) -> str:
    return f"{TAG}-{side}-{symbol.replace('/', '')}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"


def get_trading_client() -> TradingClient:
    api_key = os.getenv("APCA_API_KEY_ID")
    secret_key = os.getenv("APCA_API_SECRET_KEY")
    if not api_key or not secret_key:
        raise RuntimeError("Missing APCA_API_KEY_ID or APCA_API_SECRET_KEY environment variables.")
    return TradingClient(api_key, secret_key, paper=True)


def execute_virtual_buy(
    symbol: str,
    entry: float,
    stop: float,
    target: float,
    is_crypto: bool = False,
    use_limit: bool = True,
    low_priced_ok: bool = True,
    ledger_path: str = "virtual_ledger.json",
) -> dict:
    client = get_trading_client()
    state = load_or_init_state(ledger_path)
    open_positions, in_use = own_book(client)

    if len(open_positions) >= MAX_OPEN_POSITIONS:
        return {
            "submitted": False,
            "reason": f"Already holding {len(open_positions)} open position(s) (cap: {MAX_OPEN_POSITIONS}).",
        }

    plan = calculate_position(
        st=state,
        entry=entry,
        stop=stop,
        target=target,
        open_positions_count=len(open_positions),
        is_crypto=is_crypto,
        low_priced_ok=low_priced_ok,
        max_positions=MAX_OPEN_POSITIONS,
        in_use=in_use,
    )
    if not plan["approved"]:
        return {"submitted": False, "reason": plan["reason"]}

    qty = plan["units"]
    # Alpaca crypto orders use GTC or IOC; standard US equity orders use DAY or GTC
    tif = TimeInForce.GTC if is_crypto else TimeInForce.DAY

    if use_limit and not is_crypto:
        order_req = LimitOrderRequest(
            symbol=symbol,
            qty=qty,
            side=OrderSide.BUY,
            time_in_force=tif,
            limit_price=round(entry, 2),
            client_order_id=tag(symbol, "buy"),
        )
    else:
        order_req = MarketOrderRequest(
            symbol=symbol,
            qty=qty,
            side=OrderSide.BUY,
            time_in_force=tif,
            client_order_id=tag(symbol, "buy"),
        )

    order = client.submit_order(order_data=order_req)
    return {
        "submitted": True,
        "order_id": str(order.id),
        "symbol": symbol,
        "qty": qty,
        "virtual_notional": plan["notional"],
        "virtual_risk": plan["risk_dollars"],
        "rr": plan["rr"],
    }


def sell_position(symbol: str, qty: float, is_crypto: bool = False) -> dict:
    client = get_trading_client()
    tif = TimeInForce.GTC if is_crypto else TimeInForce.DAY
    order_req = MarketOrderRequest(
        symbol=symbol,
        qty=qty,
        side=OrderSide.SELL,
        time_in_force=tif,
        client_order_id=tag(symbol, "sell"),
    )
    order = client.submit_order(order_data=order_req)
    return {"submitted": True, "order_id": str(order.id), "symbol": symbol, "qty": qty}
