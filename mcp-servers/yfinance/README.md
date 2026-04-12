# Yahoo Finance MCP Server

提供美股即時報價、歷史股價、公司基本面、新聞、Options chain 查詢。

## 安裝

```bash
cd mcp-servers/yfinance
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## 在 Claude Code 中設定

將以下加入 Claude Code MCP 設定（透過 `claude mcp add`）：

```bash
claude mcp add yfinance -- python /path/to/mcp-servers/yfinance/server.py
```

或手動加入 `.claude/settings.json` 或 `.mcp.json`：

```json
{
  "mcpServers": {
    "yfinance": {
      "command": "python",
      "args": ["/path/to/mcp-servers/yfinance/server.py"]
    }
  }
}
```

## 提供的工具

- `get_quote` — 即時報價（支援多股票）
- `get_history` — 歷史 OHLCV 資料
- `get_fundamentals` — 公司基本面
- `get_financials` — 財報（損益表/資產負債表/現金流量表）
- `get_news` — 相關新聞
- `get_options_expirations` — Options 到期日列表
- `get_options_chain` — Options chain（含 Greeks）
- `get_earnings_dates` — Earnings 日程
- `get_recommendations` — 分析師評級
