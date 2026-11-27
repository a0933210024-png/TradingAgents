# 讓 Mac 上的 Claude 直接操作 TradingView 跑多年回測

雲端的 Claude session 碰不到你的電腦，所以要在 **Mac 本機**開一個 Claude Code session，用 Humbled Trader 文章裡同一套方法：Claude Code + TradingView MCP，透過 TradingView 桌面版的除錯埠讀寫圖表和 Pine 編輯器。

## 你要做的（約 5 分鐘）

1. 確認 Mac 上裝的是 TradingView **桌面版 App**（瀏覽器版不行），並用 Premium 帳號登入。
2. 在 Mac 上開 Claude Code：Claude 桌面 App 的 Code 分頁，或終端機輸入 `claude`。資料夾選一個工作用的資料夾（不要選家目錄）。
3. 貼上這段話：

   > 請 clone https://github.com/a0933210024-png/TradingAgents ，切到 `claude/keen-allen-id7dl2` 分支，然後照 `daytrader/tradingview/LOCAL_RUN.md` 裡「給 Claude 的步驟」做。每一步要裝東西或重開 TradingView 之前先問我。

4. 過程中 Claude 會請你核准指令；中間要重開一次 Claude Code，讓 MCP 載入。

---

## 給 Claude 的步驟（Steps for the local Claude session）

Backtesting only. Never connect a broker, place orders, or change account settings.

1. **Check prerequisites** (ask before installing anything):
   - macOS with TradingView Desktop at `/Applications/TradingView.app`, signed in to a Premium plan.
   - Node.js 18+ (`node --version`; if missing, propose `brew install node`).
   - Python 3.10+ with `pandas` for the final analysis.
2. **Install the TradingView MCP bridge** (open source, by @tradesdontlie):
   - `git clone https://github.com/tradesdontlie/tradingview-mcp ~/tradingview-mcp && cd ~/tradingview-mcp && npm install`
   - Register it with Claude Code at user scope as its README describes (`claude mcp add ...`).
   - Quit TradingView completely, then relaunch it with `open -a TradingView --args --remote-debugging-port=9222`.
   - Ask the user to restart Claude Code, then run `tv_health_check` and confirm `cdp_connected` and `api_available` are true. If port 9222 is busy, use 9223 in both the MCP config and the launch flag.
3. **Prepare the chart**:
   - Set the symbol to NVDA and the timeframe to 5 minutes.
   - Make sure Extended Trading Hours is on; the strategy needs premarket bars for PMH/PML.
4. **Load the strategy without touching the user's scripts**:
   - Create a NEW Pine script named `HT LS v1` (do not use or overwrite existing slots).
   - Set its source to `daytrader/tradingview/ht_long_short_v1.pine` from this repo and compile.
   - If compilation fails, fix only syntax or type problems, never the trading rules. Write each fix into the repo copy of the `.pine` file and list it in `daytrader/tradingview/CHANGES_FROM_TV.md`.
   - Add the strategy to the chart.
5. **Turn on Deep Backtesting**: in the Strategy Tester, switch on Deep Backtesting, set the range from 2021-01-01 to today, and generate the report.
6. **Run every symbol**: `NVDA AMD TSLA META AMZN AAPL MSFT AVGO MU PLTR COIN NFLX`. For each one, keep 5m + ETH and wait until the deep backtest finishes, then:
   - **Export the trade list.** Use the List of Trades export in the Strategy Tester and save it as `research/tv_exports/<SYMBOL>.csv`. If saving to the repo folder isn't possible, move the downloaded file there.
   - **Record the Performance Summary** (net profit, total trades, percent profitable, profit factor, max drawdown, and the long and short columns) as a row in `research/tv_exports/summary.csv`.
   - The MCP's `data_get_strategy_results` sometimes returns empty (a known bug). If it does, take a screenshot of the Strategy Tester and read the numbers from the image.
   - Note the first trade date. If TradingView's 5-minute history for a symbol starts later than 2021, write that down.
7. **Analyse**: run `python -m daytrader.tv_import research/tv_exports`. This writes `research/tv_backtest_tables.md`, with results by setup, side, year and symbol.
8. **Report and save**: show the user the tables and the main takeaways, then ask before committing and pushing to `claude/keen-allen-id7dl2`.
