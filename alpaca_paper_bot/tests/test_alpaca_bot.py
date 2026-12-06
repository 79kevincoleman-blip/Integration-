import os, sys
from types import SimpleNamespace as NS
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import alpaca_bot as vt
from alpaca.trading.enums import OrderSide


class FakeClient:
    def __init__(self, positions=(), orders=()):
        self.positions, self._orders, self.orders = list(positions), list(orders), []

    def get_all_positions(self):
        return self.positions

    def get_orders(self, req):
        return self._orders

    def submit_order(self, order_data):
        self.orders.append(order_data)
        return NS(id="abc")


def pos(sym, cost):
    return NS(symbol=sym, cost_basis=str(cost))


def buy(sym, tagged=True, status="filled", qty=0, limit=0):
    return NS(symbol=sym, side=OrderSide.BUY, client_order_id=("vb-buy-" if tagged else "kd-") + sym,
              status=status, qty=qty, limit_price=limit)


def test_buy_limit_tagged(tmp_path, monkeypatch):
    c = FakeClient()
    monkeypatch.setattr(vt, "get_trading_client", lambda: c)
    r = vt.execute_virtual_buy("F", 10, 9, 12, ledger_path=str(tmp_path / "l.json"))
    o = c.orders[0]
    assert r["submitted"] and r["qty"] == 35 and o.limit_price == 10 and o.client_order_id.startswith("vb-buy-F-")


def test_old_positions_ignored(tmp_path, monkeypatch):
    old = [pos(s, 5000) for s in "ASTS JOBY PLUG AFRM SLV GILD TGT DLTR MARA SKYD TNMG".split()]
    c = FakeClient(old, [buy(s, tagged=False) for s in "ASTS JOBY".split()])
    monkeypatch.setattr(vt, "get_trading_client", lambda: c)
    assert vt.execute_virtual_buy("F", 10, 9, 12, ledger_path=str(tmp_path / "l.json"))["submitted"]


def test_never_over_balance(tmp_path, monkeypatch):
    # bot already holds $900 of its own -> only $100 left of the $1,000 -> 10 sh at $10 (not 35)
    c = FakeClient([pos("AAA", 600), pos("BBB", 300)], [buy("AAA"), buy("BBB")])
    monkeypatch.setattr(vt, "get_trading_client", lambda: c)
    r = vt.execute_virtual_buy("F", 10, 9, 12, ledger_path=str(tmp_path / "l.json"))
    assert r["submitted"] and r["qty"] == 10


def test_full_balance_rejects(tmp_path, monkeypatch):
    c = FakeClient([pos("AAA", 1000)], [buy("AAA"), buy("CCC", status="new", qty=1, limit=5)])
    monkeypatch.setattr(vt, "get_trading_client", lambda: c)
    r = vt.execute_virtual_buy("F", 10, 9, 12, ledger_path=str(tmp_path / "l.json"))
    assert not r["submitted"] and "too small" in r["reason"]


def test_20_cap(tmp_path, monkeypatch):
    syms = [f"S{i}" for i in range(20)]
    c = FakeClient([pos(s, 1) for s in syms], [buy(s) for s in syms])
    monkeypatch.setattr(vt, "get_trading_client", lambda: c)
    r = vt.execute_virtual_buy("F", 10, 9, 12, ledger_path=str(tmp_path / "l.json"))
    assert not r["submitted"] and "20" in r["reason"]


def test_sell_tagged(monkeypatch):
    c = FakeClient()
    monkeypatch.setattr(vt, "get_trading_client", lambda: c)
    r = vt.sell_position("F", 35)
    assert r["submitted"] and c.orders[0].side.value == "sell" and c.orders[0].client_order_id.startswith("vb-sell-F")


def test_paper_only(monkeypatch):
    monkeypatch.setenv("APCA_API_KEY_ID", "x")
    monkeypatch.setenv("APCA_API_SECRET_KEY", "y")
    assert "paper" in vt.get_trading_client()._base_url
