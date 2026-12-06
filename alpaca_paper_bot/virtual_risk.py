import json
import math
import os
from dataclasses import dataclass, asdict
from datetime import date


@dataclass
class VirtualState:
    base_capital: float = 1000.0
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    day_start_equity: float = 1000.0
    last_session_date: str = ""
    daily_stopped_outs: int = 0
    halted_today: bool = False


def load_or_init_state(path: str = "virtual_ledger.json") -> VirtualState:
    today_str = date.today().isoformat()
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        st = VirtualState(**data)
    else:
        st = VirtualState()

    if st.last_session_date != today_str:
        st.last_session_date = today_str
        st.day_start_equity = st.base_capital + st.realized_pnl + st.unrealized_pnl
        st.daily_stopped_outs = 0
        st.halted_today = False
        save_state(st, path)

    return st


def save_state(st: VirtualState, path: str = "virtual_ledger.json") -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(asdict(st), fh, indent=2)


def virtual_equity(st: VirtualState) -> float:
    return max(0.0, st.base_capital + st.realized_pnl + st.unrealized_pnl)


def check_circuit_breaker(st: VirtualState) -> tuple[bool, str]:
    eq = virtual_equity(st)
    day_dd_pct = (eq - st.day_start_equity) / st.day_start_equity if st.day_start_equity > 0 else 0.0
    if st.halted_today:
        return False, "Daily circuit breaker already triggered."
    if day_dd_pct <= -0.06:
        st.halted_today = True
        return False, f"Daily drawdown hit {day_dd_pct:.1%} (<= -6.0%)."
    if st.daily_stopped_outs >= 3:
        st.halted_today = True
        return False, "Hit 3 stopped-out trades today."
    return True, "OK"


def calculate_position(
    st: VirtualState,
    entry: float,
    stop: float,
    target: float,
    open_positions_count: int,
    is_crypto: bool = False,
    low_priced_ok: bool = True,
    max_positions: int = 20,
    in_use: float = 0.0,
) -> dict:
    ok, reason = check_circuit_breaker(st)
    if not ok:
        return {"approved": False, "reason": reason}
    if open_positions_count >= max_positions:
        return {"approved": False, "reason": f"Max {max_positions} open positions reached."}
    if entry <= stop or target <= entry:
        return {"approved": False, "reason": "Invalid stop/target levels for long setup."}

    risk_per_unit = entry - stop
    reward_per_unit = target - entry
    rr = reward_per_unit / risk_per_unit
    if rr < 2.0:
        return {"approved": False, "reason": f"R:R {rr:.2f} below 2.0:1 minimum."}

    eq = virtual_equity(st)
    max_risk_dollars = eq * 0.04

    if is_crypto:
        pos_cap_pct = 0.35
    elif entry < 5.0:
        if not low_priced_ok:
            return {"approved": False, "reason": "Sub-$5 stock failed quality/liquidity check."}
        pos_cap_pct = 0.20
    else:
        pos_cap_pct = 0.35

    # owner 2026-12-06: "20 but can't go over balance" - all open positions together never exceed virtual equity
    max_notional = min(eq * pos_cap_pct, max(0.0, eq - in_use))
    risk_units = max_risk_dollars / risk_per_unit
    cap_units = max_notional / entry

    if is_crypto:
        # Fractional crypto sizing rounded down to 4 decimals
        units = math.floor(min(risk_units, cap_units) * 10000) / 10000.0
        min_units = 0.0001
    else:
        # Whole shares for clean stop/limit management
        units = math.floor(min(risk_units, cap_units))
        min_units = 1

    if units < min_units:
        return {"approved": False, "reason": "Calculated size too small under risk/position caps."}

    notional = round(units * entry, 2)
    actual_risk = round(units * risk_per_unit, 2)

    return {
        "approved": True,
        "virtual_equity": round(eq, 2),
        "units": units,
        "notional": notional,
        "position_pct": round((notional / eq) * 100, 1) if eq > 0 else 0.0,
        "risk_dollars": actual_risk,
        "rr": round(rr, 2),
    }
