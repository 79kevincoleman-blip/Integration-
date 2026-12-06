import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import virtual_trade as vt


class FakeClient:
    def __init__(self, positions=0):
        self.positions = [object()] * positions
        self.orders = []

    def get_all_positions(self):
        return self.positions

    def submit_order(self, order_data):
        self.orders.append(order_data)
        return type("O", (), {"id": "abc"})()


def test_buy_limit(tmp_path, monkeypatch):
    c = FakeClient(0)
    monkeypatch.setattr(vt, "get_trading_client", lambda: c)
    r = vt.execute_virtual_buy("F", 10, 9, 12, ledger_path=str(tmp_path / "l.json"))
    assert r["submitted"] and r["qty"] == 35
    o = c.orders[0]
    assert o.limit_price == 10 and o.side.value == "buy" and o.time_in_force.value == "day"


def test_blocked_when_holding(tmp_path, monkeypatch):
    monkeypatch.setattr(vt, "get_trading_client", lambda: FakeClient(11))
    r = vt.execute_virtual_buy("F", 10, 9, 12, ledger_path=str(tmp_path / "l.json"))
    assert not r["submitted"] and "11 open" in r["reason"]


def test_sell(monkeypatch):
    c = FakeClient(1)
    monkeypatch.setattr(vt, "get_trading_client", lambda: c)
    r = vt.sell_position("F", 35)
    assert r["submitted"] and c.orders[0].side.value == "sell" and c.orders[0].qty == 35


def test_paper_only(monkeypatch):
    monkeypatch.setenv("APCA_API_KEY_ID", "x")
    monkeypatch.setenv("APCA_API_SECRET_KEY", "y")
    assert "paper" in vt.get_trading_client()._base_url
