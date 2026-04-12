# TradingAgents - 多代理交易分析系統

## 快速使用

### 分析股票（零 API 成本，使用 Claude Code）
```
/analyze GOOGL
/analyze AAPL --date 2026-03-01
```

### 手動步驟
1. 抓取數據：`python3.12 scripts/fetch_data.py GOOGL --date 2026-03-21`
2. 分析後生成報告：`python3.12 scripts/generate_report.py GOOGL --date 2026-03-21`
3. 更新索引：`python3.12 scripts/generate_index.py`
4. 查看報告：`open reports/GOOGL_2026-03-21.html`

## 專案結構

- `.claude/commands/analyze.md` — `/analyze` skill 定義
- `scripts/` — 數據抓取和報告生成腳本
- `templates/` — HTML 報告模板
- `reports/` — 生成的 HTML 報告（可部署到 Vercel）
- `data/` — 原始數據 JSON（gitignore）
- `analysis/` — 分析結果 JSON（gitignore）
- `tradingagents/` — 原始 LangGraph 系統（保留不動）

## 每日投資摘要 (/daily-briefing)

啟動每日排程，透過 Telegram 發送投資摘要。

### 排程時間（美西 PDT）
- 早報 5:57 AM：國際重大新聞 + 持倉盤前分析 & Wheel 操作建議
- 晚報 6:03 PM：Gmail 信件彙整 + 持股表現 + 大盤追蹤 + 重大新聞

### Telegram
- chat_id: 8452983244

### 投資持倉（最後更新：2026-04-12）

策略：大型穩健股 + Wheel Strategy（sell put / covered call）

**用戶的個人帳戶 (Individual)**
- GOOGL：100 股，均價 $305.73
- GOOGL $305 Call 4/24（covered call，賣出）
- 現金：$2,927.32

**用戶的 Roth IRA**
- PFE $25 Put 5/8（sell put，3 口，均價 $0.32）
- 現金：$18,055.37

**用戶的 ESPP**
- TSM：367.06 股

**Dora 的 Roth IRA**
- TSM：15.04 股，均價 $362.61
- 現金：$18,207.66

**Dora 的個人帳戶**
- 空倉，現金：$1,188.27

**Dora 的 ESPP (Walmart)**
- WMT：待更新

### 大盤追蹤範圍
- 美股：S&P 500, NASDAQ, 道瓊 + 板塊表現
- 國際：日經、恆生、歐洲主要指數
- Crypto：BTC, ETH
- 黃金期貨

### 新聞關注領域
科技、經濟、地緣政治等會影響金融及股價的重大新聞

### 報告格式偏好
- 繁體中文
- 漲跌用 🟢/🔴 標示
- 簡潔有力，用 emoji 分隔段落，適合手機閱讀

### 所需 MCP
- Telegram MCP（發送訊息）
- Gmail MCP（信件彙整）
- yfinance / Alpha Vantage MCP（股市數據）

## 技術棧

- Python 3.12+
- yfinance（免費市場數據）
- Plotly（互動圖表）
- Jinja2（HTML 模板）
- Claude Code（LLM 分析，使用 Max 訂閱）
