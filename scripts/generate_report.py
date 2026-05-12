#!/usr/bin/env python3
"""Generate an HTML report from analysis JSON and data JSON."""

import argparse
import json
import os
import sys
from datetime import datetime

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, PROJECT_ROOT)

try:
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    import plotly.io as pio
except ImportError:
    print("Please install plotly: pip install plotly", file=sys.stderr)
    sys.exit(1)

try:
    from jinja2 import Environment, FileSystemLoader
except ImportError:
    print("Please install jinja2: pip install jinja2", file=sys.stderr)
    sys.exit(1)

import markdown


def build_price_chart(price_records: list) -> str:
    """Build candlestick + volume chart, return Plotly JSON."""
    if not price_records:
        return ""

    dates = [r["date"] for r in price_records]
    opens = [r["open"] for r in price_records]
    highs = [r["high"] for r in price_records]
    lows = [r["low"] for r in price_records]
    closes = [r["close"] for r in price_records]
    volumes = [r["volume"] for r in price_records]

    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=[0.7, 0.3],
    )

    # Candlestick
    fig.add_trace(go.Candlestick(
        x=dates, open=opens, high=highs, low=lows, close=closes,
        name="K線", increasing_line_color="#26a69a", decreasing_line_color="#ef5350",
    ), row=1, col=1)

    # Volume bars
    colors = ["#26a69a" if c >= o else "#ef5350" for o, c in zip(opens, closes)]
    fig.add_trace(go.Bar(
        x=dates, y=volumes, name="成交量", marker_color=colors, opacity=0.7,
    ), row=2, col=1)

    fig.update_layout(
        height=500, xaxis_rangeslider_visible=False,
        template="plotly_dark", paper_bgcolor="#1a1a2e", plot_bgcolor="#16213e",
        font=dict(color="#e0e0e0"),
        showlegend=False, margin=dict(l=50, r=20, t=30, b=30),
    )
    fig.update_yaxes(title_text="價格", row=1, col=1)
    fig.update_yaxes(title_text="成交量", row=2, col=1)

    return pio.to_json(fig)


def build_technical_chart(price_records: list, indicators: dict) -> str:
    """Build price + SMA/EMA/Bollinger overlay chart."""
    if not price_records:
        return ""

    dates = [r["date"] for r in price_records]
    closes = [r["close"] for r in price_records]

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=dates, y=closes, name="收盤價", line=dict(color="#42a5f5", width=2),
    ))

    # Overlay indicators
    indicator_styles = {
        "close_10_ema": ("10 EMA", "#ffd54f", "dot"),
        "close_50_sma": ("50 SMA", "#ff7043", "dash"),
        "close_200_sma": ("200 SMA", "#ab47bc", "dashdot"),
        "boll_ub": ("布林上軌", "#80cbc4", "dot"),
        "boll_lb": ("布林下軌", "#80cbc4", "dot"),
        "boll": ("布林中軌", "#4db6ac", "dash"),
    }

    for key, (name, color, dash) in indicator_styles.items():
        if key in indicators and indicators[key]:
            ind_dates = [r["date"] for r in indicators[key] if r["value"] is not None]
            ind_values = [r["value"] for r in indicators[key] if r["value"] is not None]
            if ind_dates:
                fig.add_trace(go.Scatter(
                    x=ind_dates, y=ind_values, name=name,
                    line=dict(color=color, width=1, dash=dash),
                ))

    fig.update_layout(
        height=400, template="plotly_dark",
        paper_bgcolor="#1a1a2e", plot_bgcolor="#16213e",
        font=dict(color="#e0e0e0"),
        legend=dict(orientation="h", y=-0.15),
        margin=dict(l=50, r=20, t=30, b=60),
        yaxis_title="價格",
    )
    return pio.to_json(fig)


def build_macd_chart(indicators: dict) -> str:
    """Build MACD chart."""
    macd_data = indicators.get("macd", [])
    macds_data = indicators.get("macds", [])
    macdh_data = indicators.get("macdh", [])

    if not macd_data:
        return ""

    fig = go.Figure()

    # MACD line
    dates = [r["date"] for r in macd_data if r["value"] is not None]
    values = [r["value"] for r in macd_data if r["value"] is not None]
    fig.add_trace(go.Scatter(x=dates, y=values, name="MACD", line=dict(color="#42a5f5", width=2)))

    # Signal line
    if macds_data:
        s_dates = [r["date"] for r in macds_data if r["value"] is not None]
        s_values = [r["value"] for r in macds_data if r["value"] is not None]
        fig.add_trace(go.Scatter(x=s_dates, y=s_values, name="信號線", line=dict(color="#ff7043", width=2)))

    # Histogram
    if macdh_data:
        h_dates = [r["date"] for r in macdh_data if r["value"] is not None]
        h_values = [r["value"] for r in macdh_data if r["value"] is not None]
        colors = ["#26a69a" if v >= 0 else "#ef5350" for v in h_values]
        fig.add_trace(go.Bar(x=h_dates, y=h_values, name="MACD柱", marker_color=colors, opacity=0.6))

    fig.update_layout(
        height=300, template="plotly_dark",
        paper_bgcolor="#1a1a2e", plot_bgcolor="#16213e",
        font=dict(color="#e0e0e0"),
        legend=dict(orientation="h", y=-0.2),
        margin=dict(l=50, r=20, t=30, b=50),
        yaxis_title="MACD",
    )
    return pio.to_json(fig)


def build_rsi_chart(indicators: dict) -> str:
    """Build RSI chart with threshold lines."""
    rsi_data = indicators.get("rsi", [])
    if not rsi_data:
        return ""

    dates = [r["date"] for r in rsi_data if r["value"] is not None]
    values = [r["value"] for r in rsi_data if r["value"] is not None]

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=dates, y=values, name="RSI", line=dict(color="#ab47bc", width=2)))

    # Threshold lines
    fig.add_hline(y=70, line_dash="dash", line_color="#ef5350", annotation_text="超買 (70)")
    fig.add_hline(y=30, line_dash="dash", line_color="#26a69a", annotation_text="超賣 (30)")
    fig.add_hline(y=50, line_dash="dot", line_color="#666", opacity=0.5)

    fig.update_layout(
        height=250, template="plotly_dark",
        paper_bgcolor="#1a1a2e", plot_bgcolor="#16213e",
        font=dict(color="#e0e0e0"),
        margin=dict(l=50, r=20, t=30, b=30),
        yaxis=dict(title="RSI", range=[0, 100]),
        showlegend=False,
    )
    return pio.to_json(fig)


def md_to_html(text: str) -> str:
    """Convert markdown text to HTML."""
    if not text:
        return ""
    return markdown.markdown(text, extensions=["tables", "fenced_code"])


def decision_color(decision: str) -> str:
    """Return CSS color class for decision."""
    d = decision.upper().strip()
    if "BUY" in d:
        return "buy"
    elif "SELL" in d:
        return "sell"
    return "hold"


def main():
    parser = argparse.ArgumentParser(description="Generate HTML report from analysis")
    parser.add_argument("ticker", help="Stock ticker symbol")
    parser.add_argument("--date", required=True, help="Analysis date YYYY-MM-DD")
    parser.add_argument("--data-dir", default=os.path.join(PROJECT_ROOT, "data"))
    parser.add_argument("--analysis-dir", default=os.path.join(PROJECT_ROOT, "analysis"))
    parser.add_argument("--output-dir", default=os.path.join(PROJECT_ROOT, "reports"))
    args = parser.parse_args()

    ticker = args.ticker.upper()
    date = args.date

    # Load data and analysis JSON
    data_file = os.path.join(args.data_dir, f"{ticker}_{date}_data.json")
    analysis_file = os.path.join(args.analysis_dir, f"{ticker}_{date}_analysis.json")

    if not os.path.exists(data_file):
        print(f"Error: Data file not found: {data_file}", file=sys.stderr)
        sys.exit(1)
    if not os.path.exists(analysis_file):
        print(f"Error: Analysis file not found: {analysis_file}", file=sys.stderr)
        sys.exit(1)

    with open(data_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    with open(analysis_file, "r", encoding="utf-8") as f:
        analysis = json.load(f)

    # Build charts
    price_records = data.get("price_data", {}).get("records", [])
    indicators = data.get("technical_indicators", {})

    charts = {
        "price_chart": build_price_chart(price_records),
        "technical_chart": build_technical_chart(price_records, indicators),
        "macd_chart": build_macd_chart(indicators),
        "rsi_chart": build_rsi_chart(indicators),
    }

    # Prepare template context
    context = {
        "ticker": ticker,
        "date": date,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "final_decision": analysis.get("final_decision", "N/A"),
        "decision_class": decision_color(analysis.get("final_decision", "")),
        "latest_close": data.get("price_data", {}).get("latest_close", "N/A"),
        "fundamentals": data.get("fundamentals", {}),
        # Charts
        **charts,
        # Analysis sections (convert markdown to HTML)
        "executive_summary": md_to_html(analysis.get("executive_summary", "")),
        "market_report": md_to_html(analysis.get("market_report", "")),
        "sentiment_report": md_to_html(analysis.get("sentiment_report", "")),
        "news_report": md_to_html(analysis.get("news_report", "")),
        "fundamentals_report": md_to_html(analysis.get("fundamentals_report", "")),
        "bull_case": md_to_html(analysis.get("bull_case", "")),
        "bear_case": md_to_html(analysis.get("bear_case", "")),
        "research_manager_verdict": md_to_html(analysis.get("research_manager_verdict", "")),
        "trader_decision": md_to_html(analysis.get("trader_decision", "")),
        "risk_aggressive": md_to_html(analysis.get("risk_aggressive", "")),
        "risk_conservative": md_to_html(analysis.get("risk_conservative", "")),
        "risk_neutral": md_to_html(analysis.get("risk_neutral", "")),
        "final_trade_decision": md_to_html(analysis.get("final_trade_decision", "")),
    }

    # Render template
    template_dir = os.path.join(PROJECT_ROOT, "templates")
    env = Environment(loader=FileSystemLoader(template_dir))
    template = env.get_template("report_template.html")
    html = template.render(**context)

    # Write output
    os.makedirs(args.output_dir, exist_ok=True)
    output_file = os.path.join(args.output_dir, f"{ticker}_{date}.html")
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"Report generated: {output_file}")


if __name__ == "__main__":
    main()
