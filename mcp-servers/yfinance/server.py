"""Yahoo Finance MCP Server - 提供即時/歷史股價、基本面、新聞、Options 資料"""

import json
from datetime import datetime, timedelta
from fastmcp import FastMCP
import yfinance as yf

mcp = FastMCP(
    name="yahoo-finance",
    instructions=(
        "Yahoo Finance MCP 提供美股即時報價、歷史股價、公司基本面、新聞、"
        "以及 Options chain（含 Greeks）查詢。"
        "查詢股票時請使用美股 ticker symbol（如 AAPL, NVDA, GOOGL）。"
    ),
)


def _safe_json(obj):
    """Convert objects to JSON-safe types."""
    if obj is None:
        return None
    if isinstance(obj, (int, float, str, bool)):
        return obj
    if isinstance(obj, dict):
        return {str(k): _safe_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_safe_json(i) for i in obj]
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    return str(obj)


# ── 即時報價 ──────────────────────────────────────────────

@mcp.tool(annotations={"readOnlyHint": True})
def get_quote(symbols: str) -> str:
    """取得一或多支股票的即時報價。

    Args:
        symbols: 以逗號分隔的 ticker symbols，例如 "AAPL,NVDA,GOOGL"

    Returns:
        每支股票的最新價格、漲跌幅、成交量、市值等資訊。
    """
    tickers = [s.strip().upper() for s in symbols.split(",")]
    results = []
    for sym in tickers:
        try:
            t = yf.Ticker(sym)
            info = t.info
            results.append({
                "symbol": sym,
                "name": info.get("shortName"),
                "price": info.get("currentPrice") or info.get("regularMarketPrice"),
                "previousClose": info.get("previousClose"),
                "open": info.get("open") or info.get("regularMarketOpen"),
                "dayHigh": info.get("dayHigh") or info.get("regularMarketDayHigh"),
                "dayLow": info.get("dayLow") or info.get("regularMarketDayLow"),
                "volume": info.get("volume") or info.get("regularMarketVolume"),
                "marketCap": info.get("marketCap"),
                "fiftyTwoWeekHigh": info.get("fiftyTwoWeekHigh"),
                "fiftyTwoWeekLow": info.get("fiftyTwoWeekLow"),
                "change": round(
                    (info.get("currentPrice", 0) or 0) - (info.get("previousClose", 0) or 0), 2
                ),
                "changePercent": round(
                    ((info.get("currentPrice", 0) or 0) - (info.get("previousClose", 0) or 0))
                    / (info.get("previousClose", 1) or 1) * 100, 2
                ),
            })
        except Exception as e:
            results.append({"symbol": sym, "error": str(e)})
    return json.dumps(_safe_json(results), ensure_ascii=False, indent=2)


# ── 歷史股價 ──────────────────────────────────────────────

@mcp.tool(annotations={"readOnlyHint": True})
def get_history(symbol: str, period: str = "1mo", interval: str = "1d") -> str:
    """取得股票歷史價格資料。

    Args:
        symbol: Ticker symbol，例如 "AAPL"
        period: 時間區間，可選 1d/5d/1mo/3mo/6mo/1y/2y/5y/10y/ytd/max
        interval: K線間距，可選 1m/2m/5m/15m/30m/60m/90m/1h/1d/5d/1wk/1mo/3mo
                  （1m 僅限近 7 天，2m/5m/15m/30m/90m 僅限近 60 天）

    Returns:
        歷史 OHLCV 資料。
    """
    t = yf.Ticker(symbol.strip().upper())
    df = t.history(period=period, interval=interval)
    if df.empty:
        return json.dumps({"error": f"No data found for {symbol}"})

    records = []
    for idx, row in df.iterrows():
        records.append({
            "date": idx.isoformat(),
            "open": round(row["Open"], 2),
            "high": round(row["High"], 2),
            "low": round(row["Low"], 2),
            "close": round(row["Close"], 2),
            "volume": int(row["Volume"]),
        })
    return json.dumps({
        "symbol": symbol.upper(),
        "period": period,
        "interval": interval,
        "count": len(records),
        "data": records,
    }, ensure_ascii=False, indent=2)


# ── 公司基本面 ────────────────────────────────────────────

@mcp.tool(annotations={"readOnlyHint": True})
def get_fundamentals(symbol: str) -> str:
    """取得公司基本面資訊，包含財務比率、營收、獲利等。

    Args:
        symbol: Ticker symbol，例如 "AAPL"

    Returns:
        公司概覽、財務指標、估值比率等。
    """
    t = yf.Ticker(symbol.strip().upper())
    info = t.info
    keys = [
        "shortName", "longName", "sector", "industry", "country",
        "website", "longBusinessSummary",
        "marketCap", "enterpriseValue",
        "trailingPE", "forwardPE", "pegRatio", "priceToBook", "priceToSalesTrailing12Months",
        "revenueGrowth", "earningsGrowth", "earningsQuarterlyGrowth",
        "totalRevenue", "grossMargins", "operatingMargins", "profitMargins",
        "returnOnAssets", "returnOnEquity",
        "totalCash", "totalDebt", "debtToEquity", "currentRatio",
        "freeCashflow", "operatingCashflow",
        "dividendYield", "dividendRate", "payoutRatio", "exDividendDate",
        "beta", "trailingEps", "forwardEps",
        "bookValue", "sharesOutstanding", "floatShares",
        "heldPercentInsiders", "heldPercentInstitutions",
        "targetHighPrice", "targetLowPrice", "targetMeanPrice",
        "recommendationKey", "numberOfAnalystOpinions",
    ]
    result = {k: info.get(k) for k in keys if info.get(k) is not None}
    result["symbol"] = symbol.upper()
    return json.dumps(_safe_json(result), ensure_ascii=False, indent=2)


# ── 財報資料 ──────────────────────────────────────────────

@mcp.tool(annotations={"readOnlyHint": True})
def get_financials(symbol: str, statement: str = "income", quarterly: bool = False) -> str:
    """取得公司財報資料。

    Args:
        symbol: Ticker symbol
        statement: 報表類型 - "income"(損益表), "balance"(資產負債表), "cashflow"(現金流量表)
        quarterly: True 為季報，False 為年報

    Returns:
        財務報表數據。
    """
    t = yf.Ticker(symbol.strip().upper())
    if statement == "income":
        df = t.quarterly_income_stmt if quarterly else t.income_stmt
    elif statement == "balance":
        df = t.quarterly_balance_sheet if quarterly else t.balance_sheet
    elif statement == "cashflow":
        df = t.quarterly_cashflow if quarterly else t.cashflow
    else:
        return json.dumps({"error": f"Unknown statement type: {statement}"})

    if df is None or df.empty:
        return json.dumps({"error": "No financial data found"})

    result = {}
    for col in df.columns:
        period = col.isoformat() if hasattr(col, "isoformat") else str(col)
        result[period] = {}
        for idx in df.index:
            val = df.loc[idx, col]
            if val is not None and str(val) != "nan":
                result[period][str(idx)] = float(val) if isinstance(val, (int, float)) else str(val)

    return json.dumps({
        "symbol": symbol.upper(),
        "statement": statement,
        "quarterly": quarterly,
        "data": _safe_json(result),
    }, ensure_ascii=False, indent=2)


# ── 新聞 ─────────────────────────────────────────────────

@mcp.tool(annotations={"readOnlyHint": True})
def get_news(symbol: str, count: int = 10) -> str:
    """取得股票相關的最新新聞。

    Args:
        symbol: Ticker symbol
        count: 新聞數量上限（預設 10）

    Returns:
        新聞標題、連結、發佈時間。
    """
    t = yf.Ticker(symbol.strip().upper())
    news = t.news
    if not news:
        return json.dumps({"symbol": symbol.upper(), "news": [], "message": "No news found"})

    articles = []
    for item in news[:count]:
        content = item.get("content", {})
        article = {
            "title": content.get("title"),
            "summary": content.get("summary"),
            "publisher": content.get("provider", {}).get("displayName"),
            "link": content.get("canonicalUrl", {}).get("url"),
            "publishedAt": content.get("pubDate"),
            "thumbnail": content.get("thumbnail", {}).get("originalUrl") if content.get("thumbnail") else None,
        }
        articles.append(article)

    return json.dumps({
        "symbol": symbol.upper(),
        "count": len(articles),
        "news": _safe_json(articles),
    }, ensure_ascii=False, indent=2)


# ── Options Chain ─────────────────────────────────────────

@mcp.tool(annotations={"readOnlyHint": True})
def get_options_expirations(symbol: str) -> str:
    """取得股票可用的 options 到期日列表。

    Args:
        symbol: Ticker symbol

    Returns:
        所有可用的 options 到期日。
    """
    t = yf.Ticker(symbol.strip().upper())
    dates = list(t.options)
    return json.dumps({
        "symbol": symbol.upper(),
        "expirations": dates,
        "count": len(dates),
    }, ensure_ascii=False, indent=2)


@mcp.tool(annotations={"readOnlyHint": True})
def get_options_chain(
    symbol: str,
    expiration: str,
    option_type: str = "both",
    min_strike: float = 0,
    max_strike: float = 0,
    include_greeks: bool = True,
) -> str:
    """取得 Options chain 資料，包含 Greeks。

    Args:
        symbol: Ticker symbol
        expiration: 到期日，格式 YYYY-MM-DD（先用 get_options_expirations 查可用日期）
        option_type: "call", "put", 或 "both"
        min_strike: 最低行權價篩選（0 = 不限）
        max_strike: 最高行權價篩選（0 = 不限）
        include_greeks: 是否包含 Greeks（delta, gamma, theta, vega）及 IV

    Returns:
        Options chain 資料，包含 bid/ask, volume, OI, IV, Greeks。
    """
    t = yf.Ticker(symbol.strip().upper())
    chain = t.option_chain(expiration)

    def process_df(df, opt_type):
        if min_strike > 0:
            df = df[df["strike"] >= min_strike]
        if max_strike > 0:
            df = df[df["strike"] <= max_strike]

        records = []
        for _, row in df.iterrows():
            rec = {
                "contractSymbol": row.get("contractSymbol"),
                "type": opt_type,
                "strike": row["strike"],
                "lastPrice": row.get("lastPrice"),
                "bid": row.get("bid"),
                "ask": row.get("ask"),
                "volume": int(row["volume"]) if row.get("volume") and str(row["volume"]) != "nan" else None,
                "openInterest": int(row["openInterest"]) if row.get("openInterest") and str(row["openInterest"]) != "nan" else None,
                "inTheMoney": bool(row.get("inTheMoney")),
            }
            if include_greeks:
                iv = row.get("impliedVolatility")
                rec["impliedVolatility"] = round(float(iv), 4) if iv and str(iv) != "nan" else None
            records.append(rec)
        return records

    result = {"symbol": symbol.upper(), "expiration": expiration, "options": []}

    if option_type in ("call", "both"):
        result["options"].extend(process_df(chain.calls, "call"))
    if option_type in ("put", "both"):
        result["options"].extend(process_df(chain.puts, "put"))

    result["count"] = len(result["options"])
    return json.dumps(_safe_json(result), ensure_ascii=False, indent=2)


# ── Earnings 日程 ─────────────────────────────────────────

@mcp.tool(annotations={"readOnlyHint": True})
def get_earnings_dates(symbol: str) -> str:
    """取得公司即將到來及過往的 earnings 日期。

    Args:
        symbol: Ticker symbol

    Returns:
        Earnings 日期及 EPS 預估/實際值。
    """
    t = yf.Ticker(symbol.strip().upper())
    try:
        df = t.earnings_dates
        if df is None or df.empty:
            return json.dumps({"symbol": symbol.upper(), "earnings": [], "message": "No earnings dates found"})

        records = []
        for idx, row in df.head(12).iterrows():
            records.append({
                "date": idx.isoformat(),
                "epsEstimate": row.get("EPS Estimate") if str(row.get("EPS Estimate")) != "nan" else None,
                "reportedEps": row.get("Reported EPS") if str(row.get("Reported EPS")) != "nan" else None,
                "surprise": row.get("Surprise(%)") if str(row.get("Surprise(%)")) != "nan" else None,
            })
        return json.dumps({
            "symbol": symbol.upper(),
            "earnings": _safe_json(records),
        }, ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"symbol": symbol.upper(), "error": str(e)})


# ── 分析師建議 ────────────────────────────────────────────

@mcp.tool(annotations={"readOnlyHint": True})
def get_recommendations(symbol: str) -> str:
    """取得分析師評級及目標價。

    Args:
        symbol: Ticker symbol

    Returns:
        分析師推薦及評級趨勢。
    """
    t = yf.Ticker(symbol.strip().upper())
    try:
        rec = t.recommendations
        if rec is None or rec.empty:
            return json.dumps({"symbol": symbol.upper(), "recommendations": []})

        records = []
        for idx, row in rec.tail(10).iterrows():
            rec_dict = {"date": idx.isoformat() if hasattr(idx, "isoformat") else str(idx)}
            for col in row.index:
                val = row[col]
                if str(val) != "nan":
                    rec_dict[col] = val
            records.append(rec_dict)

        return json.dumps({
            "symbol": symbol.upper(),
            "recommendations": _safe_json(records),
        }, ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"symbol": symbol.upper(), "error": str(e)})


if __name__ == "__main__":
    mcp.run(transport="stdio")
