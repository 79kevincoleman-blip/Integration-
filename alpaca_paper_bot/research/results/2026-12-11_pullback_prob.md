# Pullback-in-uptrend + buy-stop + probability model — 2026-12-11 — FAIL

Rules: strategy/pullback_v1.json. Script: research/pullback_backtest.py (pre-registered). Test 2019-01-01 -> 2026-12-10,
284 large caps, walk-forward logistic model (trained only on trades exited before each test year).

| Variant | Trades | Win | Avg R (95% CI) | Halves | Return | Max DD | Ret/DD |
|---|---|---|---|---|---|---|---|
| PB_all | 1,767 | 48% | -0.032 (-0.088..+0.025) | +0.024 / -0.071 | -10.4% | 37.6% | -0.28 |
| PB_prob (EV >= 0.10R) | 976 | 48% | -0.010 (-0.087..+0.068) | +0.078 / -0.076 | -6.7% | 31.2% | -0.22 |
| SPY buy & hold | - | - | - | - | +215.1% | 33.8% | 6.36 |

All 30,240 candidate setups (2017-2026): avg +0.016R, win 50% = coin flip.

Calibration (out-of-sample): predicted 37% -> actual 49%; predicted 63% -> actual 53%. The model has almost no
predictive power: daily price/volume features do not tell up from down in large caps.

PB_prob by year: 2019 +0.21R, 2020 +0.37R, 2021 -0.05R, 2022 -0.19R, 2023 -0.23R, 2024 +0.10R, 2025 +0.03R, 2026 -0.11R.

Checks: CI low > 0 FAIL; both halves FAIL; DD < 20% FAIL; ret/DD > SPY FAIL; prob > all PASS; >= 100 trades PASS.
Not live.
