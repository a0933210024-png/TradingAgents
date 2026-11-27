# 在 TradingView 跑多年回測（Premium 的 Deep Backtesting）

> 想讓 Claude 直接在你 Mac 上操作 TradingView、自動跑完所有股票？請看 [`LOCAL_RUN.md`](LOCAL_RUN.md)。

`ht_long_short_v1.pine` 是 Pine Script v6 版的多空日內策略，規則和 Python 回測（`daytrader/config/playbook_ls_v1.json`）一致。用你的 TradingView Premium 就能跑**多年的 5 分鐘歷史資料**，不需要另外付費買資料。

## 步驟

1. **開圖**：在 TradingView 打開任一檔股票（例如 NVDA），時間框架選 **5 分鐘**。
2. **開啟延長交易時段**：圖表右下角點「ETH」（或「圖表設定 → 商品 → 延長交易時段」）。L1、S1、S3 要用到盤前高低點；沒開的話，圖右上角會出現提醒。
3. **貼上策略**：下方「Pine 編輯器」→ 新增 → 把 `ht_long_short_v1.pine` 全部內容貼上 → 儲存 →「加入圖表」。
   - 如果出現編譯錯誤，把錯誤訊息整段複製給我，我修正後再給你。
4. **開 Deep Backtesting**：下方「策略測試器」→ 打開「Deep Backtesting」開關 → 日期範圍設 **2021-01-01 到今天** → 按「產生報告」。這段期間涵蓋 2021 多頭、2022 空頭、2023–24 反彈和最近的下跌。
5. **記錄結果**：
   - 「績效摘要」頁截圖，或記下淨利、交易次數、勝率、獲利因子、最大回撤
   - 「交易清單」頁按匯出（下載圖示），存成 CSV，檔名用股票代號，例如 `NVDA.csv`
6. **換下一檔股票重複**。建議先跑這 12 檔（熱門動能股加幾檔權值股）：

   `NVDA AMD TSLA META AMZN AAPL MSFT AVGO MU PLTR COIN NFLX`

7. **把 CSV 交給我**：上傳到 GitHub repo 的 `research/tv_exports/` 資料夾（網頁版「Add file → Upload files」）。合併分析用 `python -m daytrader.tv_import research/tv_exports`，會依年份、多空、setup 分開統計。

## 設定說明（策略的「設定」視窗）

| 群組 | 選項 | 預設 |
|---|---|---|
| Setups | 五個 setup 可以各自開關；S1 是否要求昨收在 200 日均線下；SSR 期間是否跳過 S1/S3 | 全開 |
| Entry rules | 最小跳空 3%、RVOL ≥ 2、RVOL 回看 14 天、最低股價 $3、L2/S2 停損緩衝 0.2% | — |
| Exits and sizing | 0.75R 出 1/3、1R 保本、帳戶 $25K、每筆風險 1%、單筆最多 10%、每天最多 5 筆 | — |

- **手續費**：每股 $0.005。
- **滑價**：2 個 tick（$0.02）。TradingView 只能用 tick 設定，沒辦法像 Python 版用 5 bps；高價股的實際滑價可能更大，可以在「屬性」裡調高。

## 和 Python 版的差異（數字不會完全一樣）

- TradingView **一次只測一檔股票**，沒有跨股票的「同時最多 5 檔、每天最多 5 筆」限制（每天 5 筆是以單一股票計）。
- RVOL 用真正的「過去 14 天同一時段累積量」計算。Python 版因為只有 60 天資料，改用平均量 × 日內量能分布估算。
- 停損單在 K 棒內的成交順序，由 TradingView 的模擬器決定。Python 版遇到同一根 K 同時碰到停損和目標價時，一律假設先碰停損，比較保守。
- 收盤平倉：TradingView 在 15:50 那根 K 收盤時送出平倉單，15:55 開盤成交；Python 版用 15:50 那根的收盤價。兩者幾乎一樣。

## 進階（可選）

- 「屬性」裡的 **Bar Magnifier**（Premium 可用）會用更小週期的資料模擬 K 棒內的成交順序，停損成交會更接近真實，但可回測的歷史可能會變短。
