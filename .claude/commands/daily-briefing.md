啟動每日投資摘要排程，發送到 Telegram (chat_id: 8452983244)。

## 排程設定

建立兩個 CronCreate 排程（durable: true）：

### 早報 — cron: "57 5 * * *"（每天早上 5:57 AM PDT）

執行以下步驟，用繁體中文彙整成一則 Telegram 訊息發送：

1. **國際重大新聞**：用 WebSearch 搜尋今日科技、經濟、地緣政治等會影響金融及股價的重大新聞，整理 5-8 則重點。

2. **美股持倉建議**（Wheel Strategy）：
   讀取 memory 中的 user_portfolio.md 取得最新持倉資訊，用 yfinance MCP 或 WebSearch 查詢盤前數據，給出分析和操作建議。
   重點關注：options 到期狀況、是否需要 roll、新的 wheel 機會（sell put / covered call）。

3. 結尾附上主要指數期貨表現。

### 晚報 — cron: "3 18 * * *"（每天晚上 6:03 PM PDT）

執行以下步驟，用繁體中文彙整成一則 Telegram 訊息發送：

1. **Gmail 重要信件彙整**：用 Gmail MCP 搜尋過去 24 小時的信件，依判斷挑出重要的，摘要內容。

2. **持股當日表現**：讀取 memory 中的 user_portfolio.md 取得持倉資訊，用 yfinance MCP 或 WebSearch 查詢收盤數據，計算每個持倉的當日損益和總損益。

3. **大盤追蹤**：
   - 美股：S&P 500, NASDAQ, 道瓊 + 板塊表現
   - 國際：日經、恆生、歐洲主要指數
   - Crypto：BTC, ETH
   - 黃金期貨

4. **美國及國際重大新聞**：今日科技、經濟、地緣政治等影響金融的重大新聞，5-8 則重點。

## 格式要求

- 繁體中文
- 簡潔有力，用 emoji 分隔段落
- 適合手機 Telegram 閱讀
- 使用 mcp__plugin_telegram_telegram__reply 發送，chat_id: "8452983244"

## 自動續期

每次排程執行時，先用 CronList 檢查現有排程。如果早報或晚報的排程不存在或即將過期（剩餘不到 2 天），自動用 CronCreate 重新建立，確保排程永不中斷。

## 注意事項

- 只要 session 存活，排程會自動續期，無需手動介入
- 如果 session 被關閉，重新執行 /daily-briefing 即可恢復
- MacBook 需保持喚醒（caffeinate -d -i -s &）
- 持倉如有變動，更新 memory/user_portfolio.md
