import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from virtual_risk import VirtualState, calculate_position, load_or_init_state, save_state


def test_sizing_risk_capped():
    r = calculate_position(VirtualState(), entry=10, stop=9, target=12, open_positions_count=0)
    # 4% of $1,000 = $40 risk -> 40 sh, but 35% cap = $350 -> 35 sh
    assert r["approved"] and r["units"] == 35 and r["risk_dollars"] == 35.0 and r["rr"] == 2.0


def test_under_5_cap_20pct():
    r = calculate_position(VirtualState(), entry=4, stop=3.5, target=5, open_positions_count=0)
    assert r["units"] == 50 and r["notional"] == 200.0  # 20% of $1,000


def test_rejections():
    st = VirtualState()
    assert not calculate_position(st, 10, 9, 11, 0)["approved"]          # R:R 1.0
    assert not calculate_position(st, 10, 9, 12, 20)["approved"]         # 20 open (owner)
    assert not calculate_position(st, 4, 3.5, 5, 0, low_priced_ok=False)["approved"]


def test_circuit_breaker():
    st = VirtualState(unrealized_pnl=-61.0)  # -6.1% vs $1,000 day start
    r = calculate_position(st, 10, 9, 12, 0)
    assert not r["approved"] and st.halted_today
    st2 = VirtualState(daily_stopped_outs=3)
    assert "3 stopped-out" in calculate_position(st2, 10, 9, 12, 0)["reason"]


def test_crypto_fractional():
    r = calculate_position(VirtualState(), 60000, 58000, 64000, 0, is_crypto=True)
    assert r["approved"] and r["units"] == 0.0058  # $350 cap / 60000, floored to 4 dp


def test_state_roundtrip(tmp_path):
    p = str(tmp_path / "v.json")
    st = load_or_init_state(p)
    st.realized_pnl = 25.0
    save_state(st, p)
    assert load_or_init_state(p).realized_pnl == 25.0


def test_balance_cap_in_use():
    r = calculate_position(VirtualState(), 10, 9, 12, 3, in_use=950.0)
    assert r["approved"] and r["units"] == 5  # only $50 of the $1,000 left
