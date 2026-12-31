# Project memory - Alpaca Paper Bot (reset 2026-12-06)

Owner: repo 79kevincoleman-blip/Integration-, branch claude/webull-paper-trading-lvj9ad.

## Owner preferences
- Direct, concise, no filler. Phone push for anything that needs attention.
- Paper only. Webull real money: never touched; owner confirms every Webull order.

## Current state
- 2026-12-06 owner: "Get rid of all the mess. Go back to simple. Code from another source is replacing and taking over."
  Deleted: Kim, KCkim, trailing, v4.x live bots, backtests, results, journals, live/kckim/backtest workflows.
  Kept: bot/bridge.py + alpaca-bridge.yml (paper-only link). Added: virtual_ledger.py (owner's module) + 6 tests.
  More code coming from the owner's other source (signals, order placement).
- All 6 scheduled tasks PAUSED (not deleted): trig_01NriUq2ctyew3WhxAKn6pkZ 08:15, trig_01GLVo6nSf2d7TTHa93fPb2R 11:15,
  trig_01DjiAsqLDt66HZYq2QgYJDQ 13:00, trig_01T7CadfzyK4SWSSReYDM6Ws 16:00, trig_01Uc5xohUzviPJbZdxi5SMMa 09:52,
  trig_01G7FvtbpLbEp1AXYsunKLSh 11:25. Their prompts point at deleted code - rewrite before re-enabling.
- Alpaca paper account at reset (12-04 close): equity ~$99,000, 11 open positions, all with GTC stops on Alpaca
  (owner chose: keep them; stops protect without code). Kim: ASTS 25.74, JOBY 3.24, PLUG 0.96, AFRM 57.73,
  SLV 38.47, GILD 167.63, TGT 162.99, DLTR 141.14 (stop levels). Manual: MARA trailing 15%, SKYD 5.47, TNMG 1.69.
  Nothing raises or trails these stops any more.

- 2026-12-06 owner sent alpaca_bot.py (alpaca-py order module). Added as-is; virtual_ledger.py renamed virtual_risk.py
  (its import name). run_trade.py + alpaca-trade.yml run a pushed trade_request.json on PAPER. 10 tests pass.
  Open issues told to owner: (1) MAX_OPEN_POSITIONS=1 counts ALL 11 account positions -> every buy blocked;
  (2) buys place no stop/target order; (3) virtual_ledger.json is not saved between Actions runs; (4) realized/
  unrealized P&L and stop-outs are never written back to the ledger.

- 2026-12-06 owner: order module named alpaca_bot.py (was virtual_trade.py). Owner answers: max positions "20 but can't
  go over balance" -> MAX_OPEN_POSITIONS=20 (virtual_risk max_positions param, was hard 4) + new buys capped so own
  positions + pending own buys <= virtual equity ($1,000 + P&L); count only own trades (tag vb-), old 11 ignored.
  14 tests pass. Still open: no stop/target order on buys; ledger not saved between Actions runs; P&L not written back.

- 2026-12-06 owner: "more profitable measures using complex decision making formulas" -> chose EV score + half-Kelly
  (cap 4%) + backtest first. research/ev_backtest.py (pre-registered), alpaca-research.yml. RESULT: FAIL on drawdown only:
  +0.189R/trade CI +0.09..+0.29, both halves +, beats baseline (+0.097R), $1k->$4,803 (21.9%/yr) vs SPY $3,261, but
  max DD 42.9% (> 30% limit). Kelly always hit the 4% cap. Not live. research/results/2026-12-06_ev_kelly.md.

- 2026-12-06 run 2 (2% cap): FAIL again - max DD 36.6%; EV +0.127R barely beats baseline +0.109R; $1k->$3,739 vs SPY $3,261.
  DD is exposure-driven (fully invested, correlated), not per-trade risk. Stopped per pre-registration. Nothing live.

- 2026-12-07 owner: 15-min bars, windows 9:30/11:30/1:30/3:30 (2 bars each), EV formula, flat by 4:00, test first.
  research/ev15_backtest.py. FAIL: EV 53 trades -0.091R ($1k->$963); baseline 3,480 trades -0.20R ($1k->$257, DD 76%);
  SPY +27%. All setups negative intraday. 3rd failed 15-min test (Kim -56%, KCkim -54%). Not live.

- 2026-12-07 run 2 (hold overnight to stop/target): FAIL, worse: EV 1,346 trades -0.20R, $1k->$377, DD 62.5%.
  Stops hit ~2x as often as targets (34% win rate vs 33% breakeven at 2:1, before costs/gaps). 15-min approach closed.

- 2026-12-07 owner: unpause -> "Restore Kim exactly as before", KCkim stays off. Restored from git (pre-reset fb58678^):
  bot/live_v41.py, kim_live.py, trailing.py (2x ATR, cap 10%), backtest/{backtest,backtest_v4,strategy_v42,strategy_v43,
  kim_daily,kim_backtest}.py, alpaca-live.yml, book/journal.csv + ledger.json. Dry run OK (stops AFRM/DLTR/JOBY/PLUG/TGT
  up, MARA trail 15->10%, INTU skipped at 8-position cap). Re-enabled 08:15, 11:15, 13:00, 16:00 (prompts now use gh api).
  KCkim triggers (trig_01Uc5xohUzviPJbZdxi5SMMa, trig_01G7FvtbpLbEp1AXYsunKLSh) stay paused. alpaca_bot.py/virtual_risk.py
  kept but idle (vb- positions would be treated as 'manual' by Kim: trailing only).

- 2026-12-07 owner: "buy throughout the day if a stock is within parameters" -> answers: re-check every hour at live price,
  max 20 Kim positions (never more than cash), hourly 10-3. kim_live.entries: in market hours LIMIT buy at live +0.3%
  (OTO day stop, made GTC next run), skip if live <= stop or > 3% above signal close; MAX_POS 8 -> 20. live_v41 allows
  entries pre-market AND market-open. Schedules: 08:15 (trig_01NriUq2ctyew3WhxAKn6pkZ), HOURLY 10:02-15:02
  (trig_01GLVo6nSf2d7TTHa93fPb2R, was 11:15), 16:00 recap (trig_01T7CadfzyK4SWSSReYDM6Ws); 13:00 trigger disabled.
  Dry run: INTU 44 sh stop 260.40 at today's open. Untested change: backtest bought only at the open, max 8.

- 2026-12-07 08:15 run: KIM ENTRY INTU 44 sh market OTO stop 260.40 (~$715 risk, $12,173). Stops up AFRM 57.82, DLTR 141.32,
  JOBY 3.26, PLUG 0.97, TGT 163.38; MARA trail 15%->10% (all http 200). Equity $98,747.41.

- 2026-12-07 10:02 hourly: INTU FILLED 44 @ 285.02 (gapped +3% over signal close; risk ~$1,083 vs $715 planned); GTC stop 260.40.
  MARA (manual) SOLD 15 @ 4.782 by 10% trailing stop (-$4.62). No new signals. Equity $98,881.91; 11 positions.

- 2026-12-07 11:02 hourly: no exits/signals/fills. Equity $98,276.79; 11 positions.

- 2026-12-07 12:02 hourly: no exits/signals/fills. Equity $98,070.19; 11 positions.

- 2026-12-07 13:02 hourly: no exits/signals/fills. Equity $97,651.16; 11 positions.

- 2026-12-07 14:02 hourly: no exits/signals/fills. Equity $97,750.88; 11 positions.

- 2026-12-07 15:02 hourly: no exits/signals/fills. Equity $97,675.71; 11 positions.

- 2026-12-07 CLOSE: equity $97,816.11 (day -$1,184; -2.18% since start vs SPY +0.75% since 11-19; SPY -0.95% today).
  11 open: TGT +$205, ASTS +$202, PLUG +$30; INTU -$495 (day 1), JOBY -$372, GILD -$270, DLTR -$260, AFRM -$40, SLV -$36.
  Closed Kim/bot: HPQ -0.43R, PATH -1.00R; manual MARA -$4.62. Live entries 11/30.

- 2026-12-08 08:15 run: KIM EXIT ASTS 174 market sell at open (momentum fade, 7 days, ~+$254 pre-market). Stops up AFRM 58.06,
  GILD 167.70, JOBY 3.29, TGT 165.69. No signals. Equity $98,198.27.

- 2026-12-08 10:02 hourly: ASTS SOLD 174 @ 26.5223 (entry 25.74, initial stop 21.74) = +$136.12, +0.20R (first Kim winner).
  Closed: HPQ -0.43R, PATH -1.00R, ASTS +0.20R. No signals. Equity $97,932.97; 10 positions.

- 2026-12-08 11:02 hourly: no exits/signals/fills. Equity $97,502.18; 10 positions.

- 2026-12-08 12:02 hourly: no exits/signals/fills. Equity $97,458.40; 10 positions.

- 2026-12-08 13:02 hourly: no exits/signals/fills. Equity $97,399.99; 10 positions.

- 2026-12-08 14:02 hourly: no exits/signals/fills. Equity $97,526.28; 10 positions.

- 2026-12-08 15:02 hourly: no exits/signals/fills. Equity $97,548.23; 10 positions.

- 2026-12-08 CLOSE: equity $97,541.27 (day -$274.84; -2.46% since start vs SPY +1.19% since 11-19). 10 open: AFRM +$1,
  INTU -$102, PLUG -$58, SLV -$90, TGT -$183, JOBY -$292, DLTR -$317, GILD -$406. Closed R: -0.43, -1.00, +0.20. Live entries 11/30.

- 2026-12-09 08:15 run: no exits, no signals. Stops up AFRM 58.17, DLTR 141.64, GILD 167.81, JOBY 3.30, PLUG 0.98, TGT 165.71.
  Equity $97,736.55; 10 positions.

- 2026-12-09 10:02 hourly: no exits/signals/fills. Equity $97,919.69; 10 positions.

- 2026-12-09 11:02 hourly: no exits/signals/fills. Equity $97,730.91; 10 positions.

- 2026-12-09 12:02 hourly: TNMG (manual) SOLD 15 @ 1.56 by stop 1.69 at 11:22 ET (entry 2.51) = -$14.25. No Kim exits/signals.
  Equity $97,316.34; 9 positions.

- 2026-12-09 13:02 hourly: no exits/signals/fills. Equity $97,061.10; 9 positions.

- 2026-12-09 14:02 hourly: no exits/signals/fills. Equity $96,961.24; 9 positions.

- 2026-12-09 15:02 hourly: no exits/signals/fills. Equity $97,060.72; 9 positions.

- 2026-12-09 CLOSE: equity $97,486.34 (day -$54.93; -2.51% since start vs SPY +1.24% since 11-19). 9 open: SLV +$344, INTU -$45,
  AFRM -$56, PLUG -$176, TGT -$271, JOBY -$324, GILD -$379, DLTR -$590, SKYD -$2. Manual TNMG stopped -$14.25. Kim closed R: -0.43, -1.00, +0.20. Live 11/30.

- 2026-12-10 owner "Do it" -> GAP LIMIT: 08:15 pre-market Kim buys are now LIMIT at signal close +1% (day, OTO stop) instead of
  market; a bigger gap leaves it unfilled unless price comes back that day. Hourly intraday buys unchanged (live +0.3%, max 3% chase).

- 2026-12-10 08:15 run: 4 KIM ENTRIES (first with gap limit): COIN 36 lim 108.46 stop 88.60; HOOD 76 lim 75.09 stop 65.65;
  MSTR 63 lim 70.80 stop 59.38; SOFI 620 lim 13.46 stop 12.48 (~$2,760 total risk, crypto-correlated). Stops up AFRM 58.19, GILD 167.94;
  TGT raise rejected (pre-market 165.62 < stop 165.71 -> likely stops out at open). Equity $96,637.18.

- 2026-12-10 10:02 hourly: ALL 4 FILLED at/below signal (gap limit worked): SOFI 620 @ 13.33, MSTR 63 @ 68.44, HOOD 76 @ 74.11,
  COIN 36 @ 106.19; stops made GTC. TGT STOPPED 68 @ 165.64 at 10:01 (entry 175.69, initial stop 161.45) = -$683.28, -0.70R.
  SKYD (manual) 8.6% trailing stop placed. Closed R: -0.43, -1.00, +0.20, -0.70. Live entries 15/30. Equity $95,722.65; 12 positions.

- 2026-12-10 11:02 hourly: no exits/signals/fills. Equity $94,564.23; 12 positions.

- 2026-12-10 12:02 hourly: no exits/signals/fills. Equity $94,981.36; 12 positions.

- 2026-12-10 13:02 hourly: no exits/signals/fills. Equity $94,378.44; 12 positions.

- 2026-12-10 14:02 hourly: no exits/signals/fills. Equity $94,052.85; 12 positions.

- 2026-12-10 15:02 hourly: no exits/signals/fills. Equity $94,556.84; 12 positions.

- 2026-12-10 CLOSE: equity $94,472.10 (day -$3,014.24; SPY -2.9% today; -5.53% since start vs SPY -1.69% since 11-19). 12 open, all red
  except SKYD +$5; biggest: GILD -$538, DLTR -$517, JOBY -$479, SOFI -$422, SLV -$404. Closed R: -0.43,-1.00,+0.20,-0.70. Live 15/30.

- 2026-12-11 owner "Horrible needs to be better": answers - SELL THE LOSERS NOW (all 11 Kim, keep SKYD manual green); only buy a
  drop if UNDERVALUED (test 2y, auto-live on paper if pass). KIM_PAUSED=True (no new buys; exits still managed). 00:59 UTC: 11 GTC
  stops cancelled (pending_cancel until open, still protective); market sells 403 (shares held) -> one-off task 09:31 ET re-sends sells.

- 2026-12-11 UNDERVALUED test (P/E < own 5y median + FCF>0, SEC point-in-time, 2y): FAIL. Kim now +24.2% (303 tr, +0.139R,
  DD 14.3%; yr1 +19.7%, yr2 +3.8%) vs Kim+value +17.1% (194 tr, +0.174R but +0.095R without one GME +15.4R, DD 20%); SPY +19.4%.
  Not live. Kim stays PAUSED for buys. research/results/2026-12-11_kim_value.md.

- 2026-12-11 08:15: overnight cancels completed; Kim re-placed stops, then cancelled; 11 MARKET SELLS queued for the 9:30 open
  (all http 200). 09:31 task (trig_01YV2TW5YQ2FesPntEY2ZxTW) confirms fills. SKYD kept. Equity pre-market $94,597.94.

- 2026-12-11 09:30-09:35: ALL 11 KIM SOLD (owner): realized -3,992.55; R [-0.7, -0.37, -0.63, -0.51, -0.18, -0.06, -0.78, -0.4, -0.75, -0.58, -0.71]. Kim book now empty, PAUSED. Only SKYD (manual,
  trailing) open. Equity $94,314.37, cash $94,208.84. All Kim closed R: [-0.43, -1.0, 0.2, -0.7, -0.7, -0.37, -0.63, -0.51, -0.18, -0.06, -0.78, -0.4, -0.75, -0.58, -0.71].

- 2026-12-11 10:02 hourly: no exits/signals/fills. Equity $94,315.12; 1 positions.

- 2026-12-11 11:02 hourly: no exits/signals/fills. Equity $94,314.67; 1 positions.

- 2026-12-11 12:02 hourly: no exits/signals/fills. Equity $94,315.79; 1 positions.

- 2026-12-11 13:02 hourly: no exits/signals/fills. Equity $94,316.39; 1 positions.

- 2026-12-11 14:02 hourly: no exits/signals/fills. Equity $94,315.31; 1 positions.

- 2026-12-11 15:02 hourly: no exits/signals/fills. Equity $94,315.12; 1 positions.

- 2026-12-11 CLOSE: equity $94,315.27 (day -$156.83 vs 12-10 close marks; -5.68% since start vs SPY -1.46%). Cash $94,208.84.
  Only SKYD (manual, +$7.88). Kim paused, book empty. 15 Kim closed trades: 1 win, avg ~-0.53R.

- 2026-12-11 owner "Y" -> PULLBACK-IN-UPTREND + buy-stop + walk-forward logistic P(win) (strategy/pullback_v1.json,
  research/pullback_backtest.py): FAIL. 2019-now: PB_prob 976 tr -0.010R, -6.7%, DD 31%; PB_all -0.032R, -10.4%; SPY +215%.
  30,240 setups avg +0.016R (coin flip); model calibration flat (pred 37->63% = actual 49->53%). Not live. results/2026-12-11_pullback_prob.md.

- 2026-12-14 08:15 run: Kim paused, no entries/exits. SKYD (manual) trail 8.5%->8.3%. Equity $94,316.21; 1 position.

- 2026-12-14 10:02 hourly: no exits/signals/fills. SKYD trail 8.3%->7.9% (SKYD +$16). Equity $94,321.91; 1 position.

- 2026-12-14 11:02 hourly: no exits/signals/fills. SKYD trail 7.9%->7.7% (SKYD +$19). Equity $94,324.84; 1 position.

- 2026-12-14 12:02 hourly: no exits/signals/fills. SKYD trail 7.7%->7.6% (SKYD +$20). Equity $94,326.04; 1 position.

- 2026-12-14 13:02 hourly: no exits/signals/fills. Equity $94,325.51; 1 position.

- 2026-12-14 14:02 hourly: no exits/signals/fills. Equity $94,324.46; 1 position.

- 2026-12-14 15:02 hourly: no exits/signals/fills. Equity $94,324.69; 1 position.

- 2026-12-14 CLOSE: equity $94,323.71 (day +$8.44; -5.68% since start vs SPY -2.59% since 11-19). Only SKYD (manual, +$17.85, trail 7.6%).
  Kim paused, no trades. Live entries 15/30.

- 2026-12-15 08:15 run: Kim paused, no entries/exits. Equity $94,323.86; 1 position (SKYD).

- 2026-12-15 10:02 hourly: no exits/signals/fills. Equity $94,327.91; 1 position (SKYD +$22).

- 2026-12-15 11:02 hourly: no exits/signals/fills. Equity $94,324.84; 1 position (SKYD +$19).

- 2026-12-15 12:02 hourly: no exits/signals/fills. Equity $94,324.31; 1 position (SKYD +$19).

- 2026-12-15 13:02 hourly: no exits/signals/fills. Equity $94,325.06; 1 position (SKYD +$19).

- 2026-12-15 14:02 hourly: no exits/signals/fills. Equity $94,324.54; 1 position (SKYD +$19).

- 2026-12-15 15:02 hourly: no exits/signals/fills. Equity $94,324.69; 1 position (SKYD +$19).

- 2026-12-15 CLOSE: equity $94,324.76 (day +$1.05; -5.68% since start vs SPY -3.81% since 11-19). Only SKYD (manual, +$18.90).
  Kim paused, no trades. Live entries 15/30.

- 2026-12-16 08:15 run: Kim paused, no entries/exits. Equity $94,323.57; 1 position (SKYD).

- 2026-12-16 10:02 hourly: no exits/signals/fills. Equity $94,325.44; 1 position (SKYD +$20).

- 2026-12-16 11:02 hourly: no exits/signals/fills. Equity $94,322.36; 1 position (SKYD +$17).

- 2026-12-16 12:02 hourly: no exits/signals/fills. Equity $94,323.04; 1 position (SKYD +$17).

- 2026-12-16 13:02 hourly: no exits/signals/fills. Equity $94,322.69; 1 position (SKYD +$17).

- 2026-12-16 14:02 hourly: no exits/signals/fills. Equity $94,323.04; 1 position (SKYD +$17).

- 2026-12-16 15:02 hourly: no exits/signals/fills. Equity $94,323.11; 1 position (SKYD +$17).

- 2026-12-16 CLOSE: equity $94,321.31 (day -$3.45; -5.68% since start vs SPY -2.75% since 11-19). Only SKYD (manual, +$15.45).
  Kim paused, no trades. Live entries 15/30.

- 2026-12-17 08:15 run: Kim paused, no entries/exits. Equity $94,323.34; 1 position (SKYD).

- 2026-12-17 10:02 hourly: no exits/signals/fills. Equity $94,327.39; 1 position (SKYD +$22).

- 2026-12-17 11:02 hourly: no exits/signals/fills. Equity $94,329.64; 1 position (SKYD +$24).

- 2026-12-17 12:02 hourly: no exits/signals/fills. Equity $94,330.84; 1 position (SKYD +$25).

- 2026-12-17 13:02 hourly: no exits/signals/fills. Equity $94,330.84; 1 position (SKYD +$25).

- 2026-12-17 14:02 hourly: no exits/signals/fills. Equity $94,331.89; 1 position (SKYD +$26).

- 2026-12-17 15:02 hourly: no exits/signals/fills. Equity $94,333.24; 1 position (SKYD +$27).

- 2026-12-17 CLOSE: equity $94,334.66 (day +$13.35; -5.67% since start vs SPY +0.45% since 11-19). Only SKYD (manual, +$28.80).
  Kim paused, no trades. Live entries 15/30.

- 2026-12-18 08:15 run: Kim paused, no entries/exits. Equity $94,334.59; 1 position (SKYD).

- 2026-12-18 09:23 ET owner "Buy kep 10 shares": KEP (Korea Electric Power, NYSE) 10 sh MARKET day buy queued for the 9:30 open (http 200,
  client_id manual-KEP-20261218). Manual position: Kim leaves it alone except trailing stop management.

- 2026-12-18 10:02 hourly: KEP FILLED 10 @ 9.78 (09:31). Owner: "Put a stop on kep. If it goes down 30% sell them. Keep until it reaches
  its avg historical high." -> GTC STOP 6.85 (-30%, client_id hold-KEP-stop-20261218). trailing.py now SKIPS any position with a
  'hold-' sell order (no auto-trail replacing owner exits). Target still to confirm with owner (avg yearly high 2016-26 = $16.26;
  52w high $23.41; 10y high $28.37). Bridge has a new 'stop' action (fixed price GTC). Equity $94,337.16; 2 positions.

- 2026-12-18 11:02 hourly: no exits/signals/fills. Equity $94,335.29; 2 positions (KEP -$0.05, stop 6.85; SKYD +$29).

- 2026-12-18 12:02 hourly: no exits/signals/fills. Equity $94,334.79; 2 positions (KEP +$0.05, stop 6.85; SKYD +$29).

- 2026-12-18 13:02 hourly: no exits/signals/fills. Equity $94,333.54; 2 positions (KEP -$0.15, stop 6.85; SKYD +$28).

- 2026-12-18 14:02 hourly: no exits/signals/fills. Equity $94,333.59; 2 positions (KEP +$0.20, stop 6.85; SKYD +$28).

- 2026-12-18 14:20 ET owner "Sell sky d": SKYD trailing stop cancelled (204), 15 sh SOLD @ 8.36 market (entry 6.57) = +$26.85.
  Only KEP open (10 @ 9.78, stop 6.85, target pending owner).

- 2026-12-18 owner "Make the stop at 9:00 ... let it keep going up ... trailing stop": KEP 6.85 fixed stop CANCELLED; GTC TRAILING STOP
  $0.80 (client_id hold-KEP-trail-20261218), started at 9.015 under hwm 9.815; rises with price, never drops. Replaces the
  "hold to avg historical high" target. Only open order: KEP trail. Bridge has a new 'trail' action.

- 2026-12-18 15:02 hourly: - 2026-12-18 15:02 hourly: no exits/signals/fills. Equity $94,333.13; 1 position (KEP +$0.42, $0.80 trailing stop).

- 2026-12-18 CLOSE: equity $94,332.61 (day -$2.05; -5.67% since start vs SPY +1.61% since 11-19). Only KEP (manual, 10 @ 9.78,
  -$0.10, $0.80 trailing stop ~9.02, day 1). Closed today: SKYD manual +$26.85. Kim paused, no trades. Live entries 15/30.

- 2026-12-21 08:15 hourly: - 2026-12-21 08:15 run: Kim paused, no entries/exits. Equity $94,335.49; 1 position (KEP, $0.80 trailing stop).

- 2026-12-21 10:02 hourly: - 2026-12-21 10:02 hourly: no exits/signals/fills. Equity $94,335.14; 1 position (KEP +$2.45 @ 10.025, $0.80 trailing stop).

- 2026-12-21 11:02 hourly: - 2026-12-21 11:02 hourly: no exits/signals/fills. Equity $94,335.44; 1 position (KEP +$2.75 @ 10.055, $0.80 trailing stop).

- 2026-12-21 12:02 hourly: - 2026-12-21 12:02 hourly: no exits/signals/fills. Equity $94,335.19; 1 position (KEP +$2.50 @ 10.03, $0.80 trailing stop).

- 2026-12-21 13:02 hourly: - 2026-12-21 13:02 hourly: no exits/signals/fills. Equity $94,335.54; 1 position (KEP +$2.85 @ 10.065, $0.80 trailing stop).

- 2026-12-21 14:02 hourly: - 2026-12-21 14:02 hourly: no exits/signals/fills. Equity $94,335.64; 1 position (KEP +$2.95 @ 10.075, $0.80 trailing stop).

- 2026-12-21 15:02 hourly: - 2026-12-21 15:02 hourly: no exits/signals/fills. Equity $94,335.64; 1 position (KEP +$2.95 @ 10.075, $0.80 trailing stop).

- 2026-12-21 CLOSE: equity $94,335.29 (day +$2.68; -5.66% since start vs SPY +2.18% since 11-19). Only KEP (manual, 10 @ 9.78,
  +$2.60 @ 10.04, trail stop 9.41 / hwm 10.21, day 2). Kim paused, no trades. Live entries 15/30.

- 2026-12-22 08:15 hourly: - 2026-12-22 08:15 run: Kim paused, no entries/exits. Equity $94,333.59; 1 position (KEP, trail stop 9.41).

- 2026-12-22 10:02 hourly: - 2026-12-22 10:02 hourly: no exits/signals/fills. Equity $94,332.24; 1 position (KEP -$0.45 @ 9.735, trail stop 9.41).

- 2026-12-22 11:02 hourly: - 2026-12-22 11:02 hourly: no exits/signals/fills. Equity $94,332.49; 1 position (KEP -$0.20 @ 9.76, trail stop 9.41).

- 2026-12-22 12:02 hourly: - 2026-12-22 12:02 hourly: no exits/signals/fills. Equity $94,332.39; 1 position (KEP -$0.25 @ 9.755, trail stop 9.41).

- 2026-12-22 13:02 hourly: - 2026-12-22 13:02 hourly: no exits/signals/fills. Equity $94,332.44; 1 position (KEP -$0.25 @ 9.755, trail stop 9.41).

- 2026-12-22 14:02 hourly: - 2026-12-22 14:02 hourly: no exits/signals/fills. Equity $94,332.84; 1 position (KEP +$0.15 @ 9.795, trail stop 9.41).

- 2026-12-22 15:02 hourly: - 2026-12-22 15:02 hourly: no exits/signals/fills. Equity $94,332.84; 1 position (KEP +$0.10 @ 9.79, trail stop 9.41).

- 2026-12-22 CLOSE: equity $94,333.19 (day -$2.10; -5.67% since start vs SPY +1.78% since 11-19). Only KEP (manual, 10 @ 9.78,
  +$0.50 @ 9.83, trail stop 9.41 / hwm 10.21, day 3). Kim paused, no trades. Live entries 15/30.

- 2026-12-23 08:15 hourly: - 2026-12-23 08:15 run: Kim paused, no entries/exits. Equity $94,335.59; 1 position (KEP, trail stop 9.41).

- 2026-12-23 10:02 hourly: - 2026-12-23 10:02 hourly: no exits/signals/fills. Equity $94,335.89; 1 position (KEP +$3.20 @ 10.10, trail stop >=9.41).

- 2026-12-23 11:02 hourly: - 2026-12-23 11:02 hourly: no exits/signals/fills. Equity $94,335.64; 1 position (KEP +$2.95 @ 10.075, trail stop >=9.41).

- 2026-12-23 11:30 hourly: - 2026-12-23 owner "Pause": HOURLY trigger trig_01GLVo6nSf2d7TTHa93fPb2R DISABLED. 08:15 daily + 16:00 recap still on. KEP trailing stop runs on Alpaca regardless.

- 2026-12-23 CLOSE: equity $94,336.49 (day +$3.30; -5.66% since start vs SPY +2.60% since 11-19). Only KEP (manual, 10 @ 9.78,
  +$3.80 @ 10.16, trail stop 9.41 / hwm 10.21, day 4). Kim paused, hourly paused, no trades. Live entries 15/30.

- 2026-12-24 08:15 hourly: - 2026-12-24 08:15 run: Kim paused, no entries/exits. Equity $94,336.40; 1 position (KEP, trail stop 9.41). Half-day session (1pm close).

- 2026-12-24 CLOSE (half day): equity $94,336.49 (day $0.00; -5.66% since start vs SPY +3.41% since 11-19). Only KEP (manual, 10 @ 9.78,
  +$3.80 @ 10.16, trail stop 9.41 / hwm 10.21, day 5). Kim + hourly paused, no trades. Live entries 15/30. Market closed 12-25.

- 2026-12-28 08:15 hourly: - 2026-12-28 08:15 run: Kim paused, no entries/exits. Equity $94,335.68; 1 position (KEP, trail stop 9.41).

- 2026-12-28 CLOSE: equity $94,335.59 (day -$0.90; -5.66% since start vs SPY +3.19% since 11-19). Only KEP (manual, 10 @ 9.78,
  +$2.90 @ 10.07, trail stop 9.41 / hwm 10.21, day 6). Kim + hourly paused, no trades. Live entries 15/30.

- 2026-12-29 08:15 hourly: - 2026-12-29 08:15 run: Kim paused, no entries/exits. Equity $94,336.94; 1 position (KEP, trail stop 9.41).

- 2026-12-29 CLOSE: equity $94,336.19 (day +$0.60; -5.66% since start vs SPY +2.85% since 11-19). Only KEP (manual, 10 @ 9.78,
  +$3.50 @ 10.13, trail stop up to 9.475 / hwm 10.275, day 7). Kim + hourly paused, no trades. Live entries 15/30.

- 2026-12-30 08:15 hourly: - 2026-12-30 08:15 run: Kim paused, no entries/exits. Equity $94,336.29; 1 position (KEP, trail stop 9.475).

- 2026-12-30 CLOSE: equity $94,334.59 (day -$1.60; -5.67% since start vs SPY +1.94% since 11-19). Only KEP (manual, 10 @ 9.78,
  +$1.90 @ 9.97, trail stop 9.475 / hwm 10.275, day 8). Kim + hourly paused, no trades. Live entries 15/30.

- 2026-12-31 08:15 hourly: - 2026-12-31 08:15 run: Kim paused, no entries/exits. Equity $94,334.29; 1 position (KEP, trail stop 9.475).

- 2026-12-31 CLOSE (year end): equity $94,334.19 (day -$0.40; -5.67% since start vs SPY +1.05% since 11-19). Only KEP (manual,
  10 @ 9.78, +$1.50 @ 9.93, trail stop 9.475 / hwm 10.275, day 9). Kim + hourly paused, no trades. Live entries 15/30. Market closed 1-1.

## Gotchas
- Root-level files (alpaca_client.py, risk.py, config.py, ...) are the owner's Oct-2026 uploads - left untouched.
- Workflows run only from this branch (push trigger). Secret may be ALPACA_SECRET; workflow accepts both.
- Bridge 'bars' uses SIP data (IEX fallback).
