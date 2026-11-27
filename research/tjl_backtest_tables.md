# Trend Join Long backtest - auto-generated tables

Data: Yahoo Finance 5-minute bars with premarket, 2026-09-02 to 2026-11-25 (60 trading days), 514 symbols with data. Generated 2026-11-27 04:35 ET by `python -m daytrader.run_backtest`.

Fixed $25,000 account, 1% risk per trade, max 10% per position, 5 positions, 5 trades/day (her .env). Base costs: 5 bps slippage per side on market/stop fills + $0.005/share commission (min $0.35/order).


## S&P 500: rule variants (503 symbols)

| Variant | Trades | Win rate | Profit factor | Avg R | Avg R 95% CI | PF 95% CI | Net P&L $ | Return on $25K | Max DD | Held to close | Win rate per exit (TV-style) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| base_bot | 45 | 55.6% | 1.07 | 0.011 | -0.116 ~ 0.144 | 0.37 ~ 2.73 | 59 | 0.24% | -1.49% | 98% | 57.4% |
| report_exits | 45 | 55.6% | 1.05 | 0.016 | -0.139 ~ 0.184 | 0.36 ~ 2.67 | 42 | 0.17% | -1.55% | 98% | 57.4% |
| no_gap_filter | 211 | 41.7% | 0.71 | -0.072 | -0.156 ~ 0.006 | 0.42 ~ 1.14 | -1,207 | -4.83% | -6.99% | 91% | 45.7% |
| live_change_gap | 164 | 43.9% | 0.82 | -0.044 | -0.129 ~ 0.031 | 0.50 ~ 1.29 | -612 | -2.45% | -5.19% | 93% | 47.7% |
| full_day_rvol | 10 | 20.0% | 0.27 | -0.080 | -0.146 ~ 0.070 | 0.00 ~ 14.64 | -133 | -0.53% | -0.71% | 100% | 20.0% |
| bar_volume_rvol | 30 | 33.3% | 0.36 | -0.110 | -0.248 ~ 0.028 | 0.03 ~ 1.10 | -399 | -1.60% | -1.62% | 100% | 35.5% |
| no_gap_bar_rvol | 280 | 41.4% | 0.69 | -0.059 | -0.111 ~ -0.009 | 0.46 ~ 1.01 | -1,159 | -4.64% | -4.32% | 95% | 44.3% |
| control_gap_hold | 148 | 52.7% | 0.95 | 0.044 | -0.132 ~ 0.216 | 0.50 ~ 1.82 | -137 | -0.55% | -4.06% | 54% | 61.6% |

### S&P 500: base_bot under different trading costs

| Costs | Trades | Win rate | Profit factor | Avg R | Avg R 95% CI | PF 95% CI | Net P&L $ | Return on $25K | Max DD | Held to close | Win rate per exit (TV-style) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| no_costs | 45 | 55.6% | 1.26 | 0.035 | -0.093 ~ 0.170 | 0.45 ~ 3.18 | 195 | 0.78% | -1.28% | 98% | 57.4% |
| base_costs | 45 | 55.6% | 1.07 | 0.011 | -0.116 ~ 0.144 | 0.37 ~ 2.73 | 59 | 0.24% | -1.49% | 98% | 57.4% |
| double_costs | 45 | 51.1% | 0.91 | -0.013 | -0.139 ~ 0.119 | 0.31 ~ 2.31 | -79 | -0.32% | -1.78% | 98% | 55.3% |

### S&P 500: base_bot by exit reason

| exit_reason | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| eod | 44 | 54.5 | 0.97 | -0.01 | -21 |
| trail_stop | 1 | 100.0 | - | 0.93 | 80 |

### S&P 500: base_bot by entry time

| entry_time_ET | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| 10:05-11:00 | 32 | 65.6 | 1.60 | 0.07 | 290 |
| 11:00-12:00 | 6 | 16.7 | 0.21 | -0.19 | -135 |
| 12:00-14:00 | 5 | 20.0 | 0.12 | -0.17 | -143 |
| 14:00-15:30 | 2 | 100.0 | - | 0.12 | 47 |

### S&P 500: base_bot by gap size

| opening_gap | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| 3-5% | 31 | 54.8 | 1.21 | 0.01 | 96 |
| 5-8% | 12 | 50.0 | 0.76 | -0.02 | -84 |
| >=8% | 2 | 100.0 | - | 0.12 | 47 |

### S&P 500: base_bot by rvol

| rvol_at_signal | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| 2-3 | 20 | 55.0 | 1.02 | -0.01 | 7 |
| 3-5 | 17 | 41.2 | 0.83 | 0.01 | -73 |
| >=5 | 8 | 87.5 | 4.11 | 0.07 | 125 |

### S&P 500: base_bot by stop distance

| stop_distance | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| 2-4% | 8 | 50.0 | 0.95 | -0.02 | -6 |
| 4-6% | 18 | 66.7 | 1.64 | 0.04 | 143 |
| >=6% | 19 | 47.4 | 0.83 | -0.00 | -78 |

### S&P 500: base_bot by month

| month | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| 2026-09 | 21 | 66.7 | 3.29 | 0.15 | 428 |
| 2026-10 | 12 | 41.7 | 0.31 | -0.16 | -214 |
| 2026-11 | 12 | 50.0 | 0.51 | -0.06 | -155 |

### S&P 500: base_bot trade facts

| Fact | Value |
|---|---|
| Signal symbol-days | 57 |
| Trades per day | 0.75 |
| Average stop distance (entry to LOD-1%) | 5.97% |
| Average position size | $2,344 |
| Average $ at risk per trade | $140 |
| Trades that ever reached +0.75R | 11% |
| Average win / average loss (R) | 0.266 / -0.308 |
| Average holding time | 300 min |
| Green days (days with trades) | 41% |
| Sharpe (daily, annualised) | 0.29 |
| Chance avg R <= 0 (bootstrap) | 48% |
| Most traded | AMD (5), INTC (3), HOOD (2), BE (2), MRNA (2), SMCI (2), DLTR (2), DELL (1) |

## HT momentum 40: rule variants (40 symbols)

| Variant | Trades | Win rate | Profit factor | Avg R | Avg R 95% CI | PF 95% CI | Net P&L $ | Return on $25K | Max DD | Held to close | Win rate per exit (TV-style) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| base_bot | 21 | 66.7% | 3.77 | 0.131 | -0.058 ~ 0.319 | 1.07 ~ 17.73 | 487 | 1.95% | -0.42% | 100% | 68.2% |
| report_exits | 21 | 66.7% | 3.55 | 0.130 | -0.133 ~ 0.374 | 1.00 ~ 17.82 | 478 | 1.91% | -0.47% | 95% | 68.2% |
| no_gap_filter | 69 | 58.0% | 1.33 | 0.023 | -0.117 ~ 0.155 | 0.56 ~ 3.21 | 350 | 1.40% | -1.52% | 91% | 61.3% |
| live_change_gap | 58 | 53.4% | 1.43 | 0.044 | -0.100 ~ 0.182 | 0.59 ~ 3.77 | 392 | 1.57% | -1.37% | 91% | 57.8% |
| full_day_rvol | 4 | 50.0% | 2.35 | 0.001 | -0.107 ~ 0.093 | 0.00 ~ 22.85 | 22 | 0.09% | -0.05% | 100% | 50.0% |
| bar_volume_rvol | 14 | 21.4% | 0.33 | -0.113 | -0.269 ~ 0.029 | 0.02 ~ 1.30 | -209 | -0.84% | -0.84% | 100% | 21.4% |
| no_gap_bar_rvol | 95 | 33.7% | 0.36 | -0.090 | -0.136 ~ -0.047 | 0.17 ~ 0.62 | -923 | -3.69% | -3.71% | 98% | 35.4% |
| control_gap_hold | 59 | 50.8% | 0.98 | 0.011 | -0.330 ~ 0.325 | 0.40 ~ 2.52 | -32 | -0.13% | -3.16% | 42% | 62.3% |

### HT momentum 40: base_bot under different trading costs

| Costs | Trades | Win rate | Profit factor | Avg R | Avg R 95% CI | PF 95% CI | Net P&L $ | Return on $25K | Max DD | Held to close | Win rate per exit (TV-style) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| no_costs | 21 | 66.7% | 4.55 | 0.158 | -0.030 ~ 0.345 | 1.30 ~ 22.46 | 550 | 2.20% | -0.38% | 100% | 68.2% |
| base_costs | 21 | 66.7% | 3.77 | 0.131 | -0.058 ~ 0.319 | 1.07 ~ 17.73 | 487 | 1.95% | -0.42% | 100% | 68.2% |
| double_costs | 21 | 61.9% | 3.13 | 0.104 | -0.085 ~ 0.292 | 0.87 ~ 14.09 | 421 | 1.69% | -0.47% | 100% | 68.2% |

### HT momentum 40: base_bot by exit reason

| exit_reason | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| eod | 21 | 66.7 | 3.77 | 0.13 | 487 |

### HT momentum 40: base_bot by entry time

| entry_time_ET | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| 10:05-11:00 | 17 | 70.6 | 4.04 | 0.14 | 406 |
| 11:00-12:00 | 2 | 50.0 | 4.25 | 0.22 | 72 |
| 12:00-14:00 | 1 | 0.0 | 0.00 | -0.13 | -20 |
| 14:00-15:30 | 1 | 100.0 | - | 0.13 | 29 |

### HT momentum 40: base_bot by gap size

| opening_gap | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| 3-5% | 12 | 58.3 | 2.60 | 0.08 | 199 |
| 5-8% | 8 | 75.0 | 6.00 | 0.20 | 259 |
| >=8% | 1 | 100.0 | - | 0.13 | 29 |

### HT momentum 40: base_bot by rvol

| rvol_at_signal | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| 2-3 | 7 | 42.9 | 1.42 | -0.02 | 43 |
| 3-5 | 7 | 71.4 | 8.86 | 0.30 | 267 |
| >=5 | 7 | 85.7 | 5.42 | 0.12 | 177 |

### HT momentum 40: base_bot by stop distance

| stop_distance | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| 2-4% | 5 | 60.0 | 0.62 | -0.09 | -28 |
| 4-6% | 9 | 55.6 | 3.03 | 0.12 | 167 |
| >=6% | 7 | 85.7 | 18.09 | 0.30 | 348 |

### HT momentum 40: base_bot by month

| month | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| 2026-09 | 15 | 80.0 | 12.70 | 0.24 | 525 |
| 2026-10 | 2 | 0.0 | 0.00 | -0.47 | -71 |
| 2026-11 | 4 | 50.0 | 1.53 | 0.04 | 32 |

### HT momentum 40: base_bot trade facts

| Fact | Value |
|---|---|
| Signal symbol-days | 21 |
| Trades per day | 0.35 |
| Average stop distance (entry to LOD-1%) | 5.60% |
| Average position size | $2,335 |
| Average $ at risk per trade | $130 |
| Trades that ever reached +0.75R | 14% |
| Average win / average loss (R) | 0.332 / -0.270 |
| Average holding time | 315 min |
| Green days (days with trades) | 73% |
| Sharpe (daily, annualised) | 3.65 |
| Chance avg R <= 0 (bootstrap) | 8% |
| Most traded | AMD (5), INTC (3), ARM (3), HOOD (2), SMCI (2), DELL (1), CRWD (1), PANW (1) |
