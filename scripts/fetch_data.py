#!/usr/bin/env python3
"""Fetch all market data for a given ticker and date, output as JSON."""

import argparse
import json
import os
import sys
from datetime import datetime
from dateutil.relativedelta import relativedelta

import yfinance as yf
import pandas as pd
from stockstats import wrap

# Add project root to path so we can import tradingagents modules
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, PROJECT_ROOT)


def fetch_price_data(symbol: str, end_date: str, months: int = 6) -> dict:
    """Fetch OHLCV price data."""
    end_dt = datetime.strptime(end_date, "%Y-%m-%d")
    start_dt = end_dt - relativedelta(months=months)
    start_date = start_dt.strftime("%Y-%m-%d")

    ticker = yf.Ticker(symbol.upper())
    data = ticker.history(start=start_date, end=end_date)

    if data.empty:
        return {"csv": "", "records": [], "latest_close": None}

    if data.index.tz is not None:
        data.index = data.index.tz_localize(None)

    # Build records for charting
    records = []
    for idx, row in data.iterrows():
        records.append({
            "date": idx.strftime("%Y-%m-%d"),
            "open": round(float(row.get("Open", 0)), 2),
            "high": round(float(row.get("High", 0)), 2),
            "low": round(float(row.get("Low", 0)), 2),
            "close": round(float(row.get("Close", 0)), 2),
            "volume": int(row.get("Volume", 0)),
        })

    # CSV string for analysis text
    numeric_columns = ["Open", "High", "Low", "Close"]
    for col in numeric_columns:
        if col in data.columns:
            data[col] = data[col].round(2)
    csv_string = data.to_csv()

    latest_close = records[-1]["close"] if records else None

    return {
        "csv": csv_string,
        "records": records,
        "latest_close": latest_close,
        "start_date": start_date,
        "end_date": end_date,
    }


def fetch_technical_indicators(symbol: str, end_date: str, look_back_days: int = 30) -> dict:
    """Fetch all technical indicators using stockstats."""
    indicators_list = [
        "close_50_sma", "close_200_sma", "close_10_ema",
        "macd", "macds", "macdh",
        "rsi",
        "boll", "boll_ub", "boll_lb",
        "atr", "vwma",
    ]

    # Fetch 15 years of data for accurate indicator calculation
    today = pd.Timestamp.today()
    start_date = (today - pd.DateOffset(years=15)).strftime("%Y-%m-%d")
    end_date_fetch = today.strftime("%Y-%m-%d")

    try:
        data = yf.download(
            symbol, start=start_date, end=end_date_fetch,
            multi_level_index=False, progress=False, auto_adjust=True,
        )
        if data.empty:
            return {}
        data = data.reset_index()
    except Exception as e:
        print(f"Error downloading data for indicators: {e}", file=sys.stderr)
        return {}

    # Clean dataframe for stockstats
    if "Date" in data.columns:
        data["Date"] = pd.to_datetime(data["Date"])
    elif "date" in data.columns:
        data.rename(columns={"date": "Date"}, inplace=True)
        data["Date"] = pd.to_datetime(data["Date"])

    # Standardize column names
    rename_map = {}
    for col in data.columns:
        lower = col.lower()
        if lower in ("open", "high", "low", "close", "volume", "date"):
            rename_map[col] = lower.capitalize() if lower != "date" else "Date"
    if rename_map:
        data.rename(columns=rename_map, inplace=True)

    df = wrap(data)
    df["Date"] = pd.to_datetime(df["Date"])

    # Calculate date window
    end_dt = datetime.strptime(end_date, "%Y-%m-%d")
    start_dt = end_dt - relativedelta(days=look_back_days)

    results = {}
    for indicator in indicators_list:
        try:
            df[indicator]  # trigger calculation
            # Filter to date window
            mask = (df["Date"] >= pd.Timestamp(start_dt)) & (df["Date"] <= pd.Timestamp(end_dt))
            subset = df[mask][["Date", indicator]].copy()

            records = []
            for _, row in subset.iterrows():
                val = row[indicator]
                records.append({
                    "date": row["Date"].strftime("%Y-%m-%d"),
                    "value": round(float(val), 4) if pd.notna(val) else None,
                })
            results[indicator] = records
        except Exception as e:
            print(f"Warning: failed to compute {indicator}: {e}", file=sys.stderr)
            results[indicator] = []

    return results


def fetch_fundamentals(symbol: str) -> dict:
    """Fetch company fundamentals from yfinance."""
    try:
        ticker = yf.Ticker(symbol.upper())
        info = ticker.info or {}

        fields = {
            "name": info.get("longName"),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "market_cap": info.get("marketCap"),
            "pe_ratio_ttm": info.get("trailingPE"),
            "forward_pe": info.get("forwardPE"),
            "peg_ratio": info.get("pegRatio"),
            "price_to_book": info.get("priceToBook"),
            "eps_ttm": info.get("trailingEps"),
            "forward_eps": info.get("forwardEps"),
            "dividend_yield": info.get("dividendYield"),
            "beta": info.get("beta"),
            "week_52_high": info.get("fiftyTwoWeekHigh"),
            "week_52_low": info.get("fiftyTwoWeekLow"),
            "day_50_avg": info.get("fiftyDayAverage"),
            "day_200_avg": info.get("twoHundredDayAverage"),
            "revenue_ttm": info.get("totalRevenue"),
            "gross_profit": info.get("grossProfits"),
            "ebitda": info.get("ebitda"),
            "net_income": info.get("netIncomeToCommon"),
            "profit_margin": info.get("profitMargins"),
            "operating_margin": info.get("operatingMargins"),
            "roe": info.get("returnOnEquity"),
            "roa": info.get("returnOnAssets"),
            "debt_to_equity": info.get("debtToEquity"),
            "current_ratio": info.get("currentRatio"),
            "book_value": info.get("bookValue"),
            "free_cash_flow": info.get("freeCashflow"),
        }

        # Remove None values
        return {k: v for k, v in fields.items() if v is not None}
    except Exception as e:
        print(f"Error fetching fundamentals: {e}", file=sys.stderr)
        return {}


def fetch_financial_statement(symbol: str, stmt_type: str, freq: str = "quarterly") -> str:
    """Fetch a financial statement as CSV string."""
    try:
        ticker = yf.Ticker(symbol.upper())
        if stmt_type == "balance_sheet":
            data = ticker.quarterly_balance_sheet if freq == "quarterly" else ticker.balance_sheet
        elif stmt_type == "cashflow":
            data = ticker.quarterly_cashflow if freq == "quarterly" else ticker.cashflow
        elif stmt_type == "income_statement":
            data = ticker.quarterly_income_stmt if freq == "quarterly" else ticker.income_stmt
        else:
            return ""

        if data is None or data.empty:
            return ""
        return data.to_csv()
    except Exception as e:
        print(f"Error fetching {stmt_type}: {e}", file=sys.stderr)
        return ""


def fetch_insider_transactions(symbol: str) -> str:
    """Fetch insider transactions as CSV string."""
    try:
        ticker = yf.Ticker(symbol.upper())
        data = ticker.insider_transactions
        if data is None or data.empty:
            return ""
        return data.to_csv()
    except Exception as e:
        print(f"Error fetching insider transactions: {e}", file=sys.stderr)
        return ""


def fetch_company_news(symbol: str) -> list:
    """Fetch company-specific news."""
    try:
        stock = yf.Ticker(symbol.upper())
        news = stock.get_news(count=20)
        if not news:
            return []

        articles = []
        for article in news:
            if "content" in article:
                content = article["content"]
                title = content.get("title", "")
                summary = content.get("summary", "")
                provider = content.get("provider", {})
                publisher = provider.get("displayName", "Unknown")
                url_obj = content.get("canonicalUrl") or content.get("clickThroughUrl") or {}
                link = url_obj.get("url", "")
                pub_date = content.get("pubDate", "")
            else:
                title = article.get("title", "")
                summary = article.get("summary", "")
                publisher = article.get("publisher", "Unknown")
                link = article.get("link", "")
                pub_date = ""

            if title:
                articles.append({
                    "title": title,
                    "summary": summary,
                    "publisher": publisher,
                    "link": link,
                    "pub_date": pub_date,
                })
        return articles
    except Exception as e:
        print(f"Error fetching company news: {e}", file=sys.stderr)
        return []


def fetch_global_news(limit: int = 10) -> list:
    """Fetch global macro news."""
    queries = [
        "stock market economy",
        "Federal Reserve interest rates",
        "inflation economic outlook",
        "global markets trading",
    ]

    all_news = []
    seen_titles = set()

    try:
        for query in queries:
            search = yf.Search(query=query, news_count=limit, enable_fuzzy_query=True)
            if search.news:
                for article in search.news:
                    if "content" in article:
                        content = article["content"]
                        title = content.get("title", "")
                        summary = content.get("summary", "")
                        provider = content.get("provider", {})
                        publisher = provider.get("displayName", "Unknown")
                        url_obj = content.get("canonicalUrl") or content.get("clickThroughUrl") or {}
                        link = url_obj.get("url", "")
                    else:
                        title = article.get("title", "")
                        summary = ""
                        publisher = article.get("publisher", "Unknown")
                        link = article.get("link", "")

                    if title and title not in seen_titles:
                        seen_titles.add(title)
                        all_news.append({
                            "title": title,
                            "summary": summary,
                            "publisher": publisher,
                            "link": link,
                        })

            if len(all_news) >= limit:
                break
    except Exception as e:
        print(f"Error fetching global news: {e}", file=sys.stderr)

    return all_news[:limit]


def main():
    parser = argparse.ArgumentParser(description="Fetch market data for analysis")
    parser.add_argument("ticker", help="Stock ticker symbol (e.g., GOOGL)")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"),
                        help="Analysis date in YYYY-MM-DD format (default: today)")
    parser.add_argument("--output-dir", default=os.path.join(PROJECT_ROOT, "data"),
                        help="Output directory for data JSON")
    args = parser.parse_args()

    ticker = args.ticker.upper()
    analysis_date = args.date
    output_dir = args.output_dir

    print(f"Fetching data for {ticker} as of {analysis_date}...")

    # Fetch all data
    print("  [1/7] Price data...", flush=True)
    price_data = fetch_price_data(ticker, analysis_date)

    print("  [2/7] Technical indicators...", flush=True)
    indicators = fetch_technical_indicators(ticker, analysis_date)

    print("  [3/7] Fundamentals...", flush=True)
    fundamentals = fetch_fundamentals(ticker)

    print("  [4/7] Financial statements...", flush=True)
    balance_sheet = fetch_financial_statement(ticker, "balance_sheet")
    income_statement = fetch_financial_statement(ticker, "income_statement")
    cashflow = fetch_financial_statement(ticker, "cashflow")

    print("  [5/7] Insider transactions...", flush=True)
    insider = fetch_insider_transactions(ticker)

    print("  [6/7] Company news...", flush=True)
    company_news = fetch_company_news(ticker)

    print("  [7/7] Global news...", flush=True)
    global_news = fetch_global_news()

    # Assemble output
    output = {
        "ticker": ticker,
        "analysis_date": analysis_date,
        "fetch_timestamp": datetime.now().isoformat(),
        "price_data": price_data,
        "technical_indicators": indicators,
        "fundamentals": fundamentals,
        "balance_sheet": balance_sheet,
        "income_statement": income_statement,
        "cashflow": cashflow,
        "insider_transactions": insider,
        "company_news": company_news,
        "global_news": global_news,
    }

    # Write output
    os.makedirs(output_dir, exist_ok=True)
    output_file = os.path.join(output_dir, f"{ticker}_{analysis_date}_data.json")
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2, default=str)

    print(f"\nData saved to: {output_file}")
    print(f"  Price records: {len(price_data.get('records', []))}")
    print(f"  Indicators: {len(indicators)}")
    print(f"  Fundamentals fields: {len(fundamentals)}")
    print(f"  Company news: {len(company_news)}")
    print(f"  Global news: {len(global_news)}")


if __name__ == "__main__":
    main()
