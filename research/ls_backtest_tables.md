# Long/short playbook v1 - auto-generated tables

Data: Yahoo Finance 5-minute bars with premarket, 2026-09-02 to 2026-11-25 (60 trading days). Generated 2026-11-27 04:53 ET by `python -m daytrader.run_playbook`. Same account rules as before ($25K, 1% risk, max 10% per position, 5 positions, 5 trades/day, longs and shorts share these limits). Base costs: 5 bps slippage + $0.005/share.

Setups: L1 Trend Join Long (her rules.json), S1 Trend Join Short (mirror), L2 gap-up VWAP hold long, S2 gap-down VWAP rejection short, S3 failed gap-up short. See `daytrader/config/playbook_ls_v1.json`.


## S&P 500: each setup alone, and combined

| Setups | Trades | Win rate | Profit factor | Avg R | Avg R 95% CI | PF 95% CI | Net P&L $ | Return on $25K | Max DD | Held to close | Win rate per exit (TV-style) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| L1 | 45 | 55.6% | 1.07 | 0.011 | -0.116 ~ 0.144 | 0.37 ~ 2.73 | 59 | 0.24% | -1.49% | 98% | 57.4% |
| L2 | 147 | 44.2% | 1.06 | -0.043 | -0.263 ~ 0.170 | 0.65 ~ 1.64 | 100 | 0.40% | -1.35% | 6% | 55.1% |
| S1 | 36 | 58.3% | 1.50 | 0.043 | -0.279 ~ 0.262 | 0.40 ~ 4.54 | 388 | 1.55% | -1.17% | 64% | 66.7% |
| S2 | 202 | 44.6% | 1.22 | 0.054 | -0.224 ~ 0.371 | 0.65 ~ 2.17 | 613 | 2.45% | -2.41% | 6% | 54.4% |
| S3 | 58 | 50.0% | 0.94 | -0.005 | -0.085 ~ 0.082 | 0.47 ~ 1.69 | -53 | -0.21% | -1.42% | 95% | 50.8% |
| long_only | 149 | 46.3% | 1.23 | -0.065 | -0.268 ~ 0.137 | 0.70 ~ 2.02 | 373 | 1.49% | -1.30% | 17% | 55.4% |
| short_only | 231 | 45.0% | 1.11 | 0.042 | -0.195 ~ 0.310 | 0.66 ~ 1.81 | 418 | 1.67% | -4.19% | 24% | 53.5% |
| tj_long_short | 74 | 55.4% | 1.18 | 0.010 | -0.154 ~ 0.147 | 0.49 ~ 2.45 | 274 | 1.10% | -1.21% | 82% | 60.7% |
| all | 263 | 44.1% | 1.15 | 0.025 | -0.180 ~ 0.256 | 0.72 ~ 1.78 | 626 | 2.50% | -3.08% | 21% | 53.5% |

### S&P 500: by month (Sept up, Oct-Nov down)

| month | long_only trades | long_only PF | long_only P&L $ | short_only trades | short_only PF | short_only P&L $ | all trades | all PF | all P&L $ |
|---|---|---|---|---|---|---|---|---|---|
| 2026-09 | 44 | 1.91 | 480 | 67 | 0.39 | -682 | 83 | 0.87 | -173 |
| 2026-10 | 53 | 1.46 | 196 | 89 | 1.29 | 336 | 98 | 1.20 | 254 |
| 2026-11 | 52 | 0.55 | -303 | 75 | 1.57 | 763 | 82 | 1.37 | 545 |

### S&P 500: 'all' portfolio by setup (when they compete for the same 5 slots)

| setup | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| L1_trend_join_long | 13 | 61.5 | 2.93 | 0.16 | 280 |
| L2_vwap_hold_long | 69 | 42.0 | 1.06 | -0.05 | 51 |
| S1_trend_join_short | 7 | 28.6 | 0.46 | -0.35 | -182 |
| S2_vwap_reject_short | 145 | 43.4 | 1.23 | 0.08 | 525 |
| S3_failed_gap_up_short | 29 | 48.3 | 0.91 | -0.01 | -48 |

### S&P 500: 'all' portfolio by exit reason

| exit_reason | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| be_stop | 8 | 0.0 | 0.00 | -0.11 | -15 |
| eod | 55 | 50.9 | 1.43 | 0.14 | 343 |
| stop | 102 | 0.0 | 0.00 | -1.08 | -3,287 |
| stop_after_partial | 11 | 36.4 | 0.31 | -0.06 | -13 |
| trail_stop | 87 | 96.6 | 1,664.45 | 1.28 | 3,598 |

### S&P 500: variants of the combined playbook

| Variant | Trades | Win rate | Profit factor | Avg R | Avg R 95% CI | PF 95% CI | Net P&L $ | Return on $25K | Max DD | Held to close | Win rate per exit (TV-style) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 263 | 44.1% | 1.15 | 0.025 | -0.180 ~ 0.256 | 0.72 ~ 1.78 | 626 | 2.50% | -3.08% | 21% | 53.5% |
| all + s1_no_trend_filter | 265 | 45.3% | 1.22 | 0.029 | -0.173 ~ 0.253 | 0.78 ~ 1.90 | 902 | 3.61% | -2.32% | 26% | 53.8% |
| all + spy_regime_switch | 194 | 39.2% | 1.05 | -0.087 | -0.305 ~ 0.158 | 0.56 ~ 1.82 | 141 | 0.57% | -4.49% | 23% | 48.1% |
| all + ssr_ignored | 263 | 44.9% | 1.20 | 0.043 | -0.163 ~ 0.268 | 0.76 ~ 1.84 | 828 | 3.31% | -2.69% | 22% | 54.3% |

### S&P 500: combined playbook under different costs

| Costs | Trades | Win rate | Profit factor | Avg R | Avg R 95% CI | PF 95% CI | Net P&L $ | Return on $25K | Max DD | Held to close | Win rate per exit (TV-style) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| no_costs | 263 | 49.0% | 1.37 | 0.135 | -0.077 ~ 0.370 | 0.87 ~ 2.11 | 1,368 | 5.47% | -1.65% | 21% | 57.4% |
| base_costs | 263 | 44.1% | 1.15 | 0.025 | -0.180 ~ 0.256 | 0.72 ~ 1.78 | 626 | 2.50% | -3.08% | 21% | 53.5% |
| double_costs | 263 | 41.8% | 0.96 | -0.077 | -0.273 ~ 0.141 | 0.60 ~ 1.49 | -182 | -0.73% | -4.86% | 21% | 51.7% |

## HT momentum 40: each setup alone, and combined

| Setups | Trades | Win rate | Profit factor | Avg R | Avg R 95% CI | PF 95% CI | Net P&L $ | Return on $25K | Max DD | Held to close | Win rate per exit (TV-style) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| L1 | 21 | 66.7% | 3.77 | 0.131 | -0.058 ~ 0.319 | 1.07 ~ 17.73 | 487 | 1.95% | -0.42% | 100% | 68.2% |
| L2 | 44 | 38.6% | 0.96 | -0.104 | -0.494 ~ 0.357 | 0.31 ~ 2.34 | -30 | -0.12% | -1.67% | 9% | 51.7% |
| S1 | 9 | 33.3% | 0.43 | -0.191 | -0.625 ~ 0.150 | 0.00 ~ 2.76 | -176 | -0.71% | -1.10% | 56% | 45.5% |
| S2 | 106 | 54.7% | 1.47 | 0.235 | -0.182 ~ 0.685 | 0.64 ~ 3.17 | 723 | 2.89% | -1.67% | 10% | 62.9% |
| S3 | 23 | 43.5% | 0.85 | 0.004 | -0.222 ~ 0.170 | 0.09 ~ 2.41 | -92 | -0.37% | -1.71% | 96% | 48.0% |
| long_only | 53 | 47.2% | 1.47 | 0.006 | -0.372 ~ 0.403 | 0.56 ~ 3.64 | 372 | 1.49% | -1.54% | 32% | 56.7% |
| short_only | 127 | 53.5% | 1.32 | 0.211 | -0.141 ~ 0.586 | 0.66 ~ 2.44 | 673 | 2.69% | -2.90% | 25% | 62.0% |
| tj_long_short | 30 | 56.7% | 1.64 | 0.035 | -0.145 ~ 0.204 | 0.58 ~ 4.96 | 311 | 1.24% | -1.10% | 87% | 60.6% |
| all | 163 | 53.4% | 1.47 | 0.190 | -0.102 ~ 0.500 | 0.86 ~ 2.52 | 1,238 | 4.95% | -1.69% | 25% | 62.1% |

### HT momentum 40: by month (Sept up, Oct-Nov down)

| month | long_only trades | long_only PF | long_only P&L $ | short_only trades | short_only PF | short_only P&L $ | all trades | all PF | all P&L $ |
|---|---|---|---|---|---|---|---|---|---|
| 2026-09 | 25 | 4.55 | 745 | 30 | 0.41 | -459 | 51 | 1.32 | 303 |
| 2026-10 | 11 | 0.46 | -114 | 47 | 1.49 | 283 | 52 | 1.32 | 228 |
| 2026-11 | 17 | 0.31 | -259 | 50 | 2.10 | 849 | 60 | 1.72 | 707 |

### HT momentum 40: 'all' portfolio by setup (when they compete for the same 5 slots)

| setup | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| L1_trend_join_long | 14 | 64.3 | 3.37 | 0.13 | 320 |
| L2_vwap_hold_long | 33 | 45.5 | 1.31 | 0.02 | 162 |
| S1_trend_join_short | 4 | 25.0 | 0.13 | -0.50 | -219 |
| S2_vwap_reject_short | 96 | 56.2 | 1.66 | 0.30 | 869 |
| S3_failed_gap_up_short | 16 | 50.0 | 1.26 | 0.07 | 106 |

### HT momentum 40: 'all' portfolio by exit reason

| exit_reason | trades | win_rate_% | profit_factor | avg_R | total_pnl_$ |
|---|---|---|---|---|---|
| be_stop | 2 | 0.0 | 0.00 | -0.11 | -4 |
| eod | 41 | 61.0 | 2.59 | 0.23 | 751 |
| stop | 57 | 0.0 | 0.00 | -1.07 | -2,143 |
| stop_after_partial | 4 | 75.0 | 4.46 | 0.08 | 14 |
| trail_stop | 59 | 100.0 | - | 1.40 | 2,620 |

### HT momentum 40: variants of the combined playbook

| Variant | Trades | Win rate | Profit factor | Avg R | Avg R 95% CI | PF 95% CI | Net P&L $ | Return on $25K | Max DD | Held to close | Win rate per exit (TV-style) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 163 | 53.4% | 1.47 | 0.190 | -0.102 ~ 0.500 | 0.86 ~ 2.52 | 1,238 | 4.95% | -1.69% | 25% | 62.1% |
| all + s1_no_trend_filter | 165 | 53.3% | 1.51 | 0.184 | -0.105 ~ 0.484 | 0.87 ~ 2.52 | 1,327 | 5.31% | -1.70% | 25% | 62.2% |
| all + spy_regime_switch | 92 | 51.1% | 1.23 | 0.093 | -0.284 ~ 0.483 | 0.51 ~ 2.59 | 400 | 1.60% | -3.48% | 30% | 59.5% |
| all + ssr_ignored | 165 | 53.3% | 1.47 | 0.194 | -0.094 ~ 0.502 | 0.87 ~ 2.53 | 1,259 | 5.04% | -1.88% | 27% | 62.0% |

### HT momentum 40: combined playbook under different costs

| Costs | Trades | Win rate | Profit factor | Avg R | Avg R 95% CI | PF 95% CI | Net P&L $ | Return on $25K | Max DD | Held to close | Win rate per exit (TV-style) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| no_costs | 166 | 53.0% | 1.72 | 0.287 | -0.011 ~ 0.611 | 1.02 ~ 2.94 | 1,736 | 6.94% | -1.36% | 25% | 62.4% |
| base_costs | 163 | 53.4% | 1.47 | 0.190 | -0.102 ~ 0.500 | 0.86 ~ 2.52 | 1,238 | 4.95% | -1.69% | 25% | 62.1% |
| double_costs | 163 | 49.7% | 1.24 | 0.083 | -0.193 ~ 0.378 | 0.72 ~ 2.13 | 690 | 2.76% | -2.21% | 25% | 61.2% |
