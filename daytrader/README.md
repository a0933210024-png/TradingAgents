# daytrader：日內交易策略回測

這個模組獨立於 TradingAgents 主框架，用來回測 Humbled Trader 公開的 **Trend Join Long（TJL）** 日內策略，之後也會用來測我們自己改良的版本。

最新結果：
- 只做多（她原版的 TJL）：[`research/tjl_backtest_report.md`](../research/tjl_backtest_report.md)
- **多空都做（5 個 setup）**：[`research/ls_backtest_report.md`](../research/ls_backtest_report.md)
- TradingView 多年回測（Pine Script）：[`tradingview/`](tradingview/)
- **波段 / 隔夜（日線，2010–2026）**：[`research/swing_report.md`](../research/swing_report.md)，程式在 [`swing/`](swing/)（`python -m daytrader.swing.run_swing`）

## 快速開始

```bash
pip install yfinance pandas numpy lxml requests
python -m daytrader.run_backtest                 # 只做多 TJL：下載/更新資料並跑全部變體
python -m daytrader.run_playbook                 # 多空 playbook：各 setup、只做多、只做空、合併
python -m pytest tests/test_daytrader_tjl.py tests/test_daytrader_shorts.py   # 單元測試
```

## 檔案

| 檔案 | 用途 |
|---|---|
| `config/tjl_rules.json` | 她原始的 `rules.json`，一字不改 |
| `config/backtest_settings.json` | 帳戶設定（照她的 .env：$25K、每天 5 筆）、成本、規則解讀方式 |
| `config/variants.json` | 各種變體（出場方式、跳空/RVOL 的不同解讀、對照組） |
| `universe.py` | 標的池：S&P 500（`universes/sp500.txt`）、她的 40 檔動能名單 |
| `data_yahoo.py` | Yahoo 日 K 和 5 分鐘 K（含盤前）下載與快取 |
| `features.py` | 每根 5 分鐘 K 的指標：PMH、昨高、昨收、SMA200、跳空、當日高低、RVOL（只用當下已知的資料） |
| `engine.py` | 逐根 K 的投組模擬：進場、停損、部分出場、保本、移動停損、強制平倉、部位與次數上限 |
| `metrics.py` | 勝率、PF、平均 R、回撤、bootstrap 信賴區間、分組統計 |
| `run_backtest.py` | 一鍵執行，輸出 `research/tjl_backtest_tables.md` 和 `results/*.csv` |
| `config/playbook_ls_v1.json` | 多空 playbook：5 個 setup（L1、L2、S1、S2、S3）、組合、變體 |
| `setups.py` | 各 setup 的進場訊號和初始停損（多空都有） |
| `run_playbook.py` | 跑多空 playbook，輸出 `research/ls_backtest_tables.md` |
| `tradingview/ht_long_short_v1.pine` | 同一套規則的 Pine Script v6，給 TradingView Deep Backtesting 用 |

## 執行模型（模仿她的 IBKR bot）

- 5 分鐘 K 收盤時判斷進場，下一根開盤成交（含滑價）
- 停損是掛在券商的停損單，K 棒內觸價就成交；跳空跌破停損用開盤價成交
- 0.75R 部分出場、1R 保本、swing low 移動停損，都是在 K 棒收盤時判斷、下一根開盤執行（她的 `cycle.py` 每 5 分鐘跑一次）
- 15:50 那根 K 收盤時全部平倉（對應她 15:51 的強制平倉）
- 同一根 K 同時碰到停損和目標價時，假設先碰停損

## 資料注意事項

- Yahoo 5 分鐘資料只有最近約 60 個交易日；盤前只有價格、沒有成交量
- Yahoo 盤中成交量加總只有日成交量的 70–90%，所以 RVOL 會用各股的比例做校正
- `.cache/` 會**累積**資料：之後每次執行都把新的 60 天合併進來，定期跑就能慢慢累積更長的歷史
- 要做可靠的回測，需要多年 5 分鐘資料（Massive/Polygon、Alpaca 或 IBKR）。資料來源可以替換，只要提供相同欄位的 DataFrame 即可
