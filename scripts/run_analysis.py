#!/usr/bin/env python3
"""Run multi-agent trading analysis using Claude Code CLI (claude -p).
Uses Max plan subscription — zero API cost."""

import json
import logging
import os
import subprocess
import sys
from typing import Callable, Optional

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
logger = logging.getLogger(__name__)

CLAUDE_TIMEOUT = 600  # 10 minutes max


def ask_claude(prompt: str, system_prompt: str = "", timeout: int = CLAUDE_TIMEOUT) -> dict:
    """Call Claude Code CLI in headless mode via subprocess."""
    cmd = ["claude", "-p", prompt, "--output-format", "json"]

    if system_prompt:
        cmd.extend(["--system-prompt", system_prompt])

    logger.info("Calling Claude CLI (timeout=%ds)...", timeout)

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

        if result.returncode != 0:
            error_msg = result.stderr.strip() or "Claude CLI returned non-zero exit code"
            logger.error("Claude CLI error (rc=%d): %s", result.returncode, error_msg)
            return {"error": True, "message": error_msg}

        response = json.loads(result.stdout)
        return {"error": False, "data": response}

    except subprocess.TimeoutExpired:
        logger.warning("Claude CLI timeout (%ds)", timeout)
        return {"error": True, "message": f"Claude timeout ({timeout}s)"}
    except json.JSONDecodeError:
        raw = result.stdout.strip() if result.stdout else ""
        return {"error": False, "data": {"result": raw}}
    except FileNotFoundError:
        return {"error": True, "message": "claude CLI not found. Install: npm install -g @anthropic-ai/claude-code"}


def extract_text(response: dict) -> str:
    """Extract text content from Claude CLI response."""
    if response.get("error"):
        return ""
    data = response.get("data", {})
    if isinstance(data, dict):
        if "result" in data:
            return data["result"]
        if "content" in data and isinstance(data["content"], list):
            texts = [b.get("text", "") for b in data["content"] if b.get("type") == "text"]
            return "\n".join(texts)
    return str(data)


def build_analysis_prompt(ticker: str, date: str, data: dict) -> str:
    """Build the full multi-agent analysis prompt with embedded data."""

    # Truncate large CSV data to keep prompt manageable
    price_csv = data.get("price_data", {}).get("csv", "")
    if len(price_csv) > 8000:
        price_csv = price_csv[:8000] + "\n... (truncated)"

    balance_sheet = data.get("balance_sheet", "")
    if len(balance_sheet) > 5000:
        balance_sheet = balance_sheet[:5000] + "\n... (truncated)"

    income_stmt = data.get("income_statement", "")
    if len(income_stmt) > 5000:
        income_stmt = income_stmt[:5000] + "\n... (truncated)"

    cashflow = data.get("cashflow", "")
    if len(cashflow) > 5000:
        cashflow = cashflow[:5000] + "\n... (truncated)"

    insider = data.get("insider_transactions", "")
    if len(insider) > 3000:
        insider = insider[:3000] + "\n... (truncated)"

    # Format technical indicators
    indicators_text = ""
    for ind_name, records in data.get("technical_indicators", {}).items():
        if records:
            vals = [f"  {r['date']}: {r['value']}" for r in records[-10:] if r.get("value") is not None]
            indicators_text += f"\n{ind_name} (最近10日):\n" + "\n".join(vals) + "\n"

    # Format fundamentals
    fund = data.get("fundamentals", {})
    fund_text = "\n".join(f"  {k}: {v}" for k, v in fund.items())

    # Format news
    company_news = "\n".join(
        f"- {a['title']} ({a.get('publisher', '')}) — {a.get('summary', '')[:200]}"
        for a in data.get("company_news", [])[:15]
    )
    global_news = "\n".join(
        f"- {a['title']} ({a.get('publisher', '')}) — {a.get('summary', '')[:200]}"
        for a in data.get("global_news", [])[:10]
    )

    prompt = f"""你是一個多角色交易分析系統。請對 {ticker} 在 {date} 的市場狀況進行完整分析。

**所有分析內容請使用繁體中文撰寫。**

以下是已收集的完整市場數據：

═══════════════════════════════════════
一、股價數據（OHLCV）
═══════════════════════════════════════
{price_csv}

═══════════════════════════════════════
二、技術指標
═══════════════════════════════════════
{indicators_text}

═══════════════════════════════════════
三、公司基本面
═══════════════════════════════════════
{fund_text}

═══════════════════════════════════════
四、資產負債表（季度）
═══════════════════════════════════════
{balance_sheet}

═══════════════════════════════════════
五、損益表（季度）
═══════════════════════════════════════
{income_stmt}

═══════════════════════════════════════
六、現金流量表（季度）
═══════════════════════════════════════
{cashflow}

═══════════════════════════════════════
七、內部人交易
═══════════════════════════════════════
{insider}

═══════════════════════════════════════
八、公司新聞
═══════════════════════════════════════
{company_news}

═══════════════════════════════════════
九、全球宏觀新聞
═══════════════════════════════════════
{global_news}

═══════════════════════════════════════

請依序扮演以下 9 個角色完成分析：

【角色 A：市場/技術分析師】分析技術指標、趨勢、支撐阻力、動量波動率。
【角色 B：社群情緒分析師】分析公司新聞和社群情緒傾向。
【角色 C：新聞分析師】分析全球宏觀經濟環境對該股票的影響。
【角色 D：基本面分析師】分析財務報表、估值、獲利趨勢、現金流。
【角色 E-1：多方研究員】建立看多論點，反駁看空觀點。
【角色 E-2：空方研究員】建立看空論點，反駁看多觀點。
【角色 F：研究主管】評估多空辯論，做出明確 Buy/Sell/Hold 決策和投資計畫。
【角色 G：交易員】制定具體交易建議（倉位、進出場價、停損）。
【角色 H-1：激進派風控】強調高報酬機會。
【角色 H-2：保守派風控】強調資產保護。
【角色 H-3：中立派風控】提供平衡觀點。
【角色 I：風控裁判】做出最終 BUY/SELL/HOLD 決策。

**重要：最終輸出必須是嚴格的 JSON 格式（不要加 markdown code fence），包含以下欄位：**

{{
  "ticker": "{ticker}",
  "analysis_date": "{date}",
  "final_decision": "BUY 或 SELL 或 HOLD",
  "market_report": "角色 A 的完整分析文字（使用 markdown 格式）",
  "sentiment_report": "角色 B 的完整分析文字",
  "news_report": "角色 C 的完整分析文字",
  "fundamentals_report": "角色 D 的完整分析文字",
  "bull_case": "角色 E-1 的完整論點",
  "bear_case": "角色 E-2 的完整論點",
  "research_manager_verdict": "角色 F 的裁決和投資計畫",
  "trader_decision": "角色 G 的交易建議",
  "risk_aggressive": "角色 H-1 的觀點",
  "risk_conservative": "角色 H-2 的觀點",
  "risk_neutral": "角色 H-3 的觀點",
  "final_trade_decision": "角色 I 的最終決策和完整理由",
  "executive_summary": "2-3段的執行摘要，概述最終決策和關鍵理由"
}}

每個欄位的內容都要詳盡完整，不要省略。直接輸出 JSON，不要加任何前後綴。"""

    return prompt


def run_full_analysis(
    ticker: str,
    date: str,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> dict:
    """Run the complete analysis pipeline.

    Returns:
        dict with keys: success, report_path, error
    """
    def update(msg):
        logger.info(msg)
        if progress_callback:
            progress_callback(msg)

    ticker = ticker.upper()
    data_dir = os.path.join(PROJECT_ROOT, "data")
    analysis_dir = os.path.join(PROJECT_ROOT, "analysis")
    data_file = os.path.join(data_dir, f"{ticker}_{date}_data.json")
    analysis_file = os.path.join(analysis_dir, f"{ticker}_{date}_analysis.json")

    # Step 1: Fetch data
    update("fetching_data")
    try:
        fetch_cmd = [sys.executable, os.path.join(PROJECT_ROOT, "scripts", "fetch_data.py"),
                     ticker, "--date", date]
        result = subprocess.run(fetch_cmd, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            return {"success": False, "error": f"Data fetch failed: {result.stderr}"}
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "Data fetch timeout"}

    if not os.path.exists(data_file):
        return {"success": False, "error": f"Data file not found: {data_file}"}

    # Step 2: Load data and build prompt
    update("analyzing")
    with open(data_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    prompt = build_analysis_prompt(ticker, date, data)

    # Step 3: Call Claude via CLI
    system_prompt = "你是一個專業的多角色金融分析系統。請嚴格以 JSON 格式輸出分析結果。所有內容使用繁體中文。"
    response = ask_claude(prompt, system_prompt=system_prompt, timeout=CLAUDE_TIMEOUT)

    if response.get("error"):
        return {"success": False, "error": response["message"]}

    # Step 4: Parse response
    update("generating_report")
    text = extract_text(response)

    # Try to parse as JSON
    analysis = None
    try:
        analysis = json.loads(text)
    except json.JSONDecodeError:
        # Try to extract JSON from response (might have markdown fences)
        import re
        json_match = re.search(r'\{[\s\S]*\}', text)
        if json_match:
            try:
                analysis = json.loads(json_match.group())
            except json.JSONDecodeError:
                pass

    if not analysis:
        return {"success": False, "error": "Failed to parse Claude response as JSON"}

    # Ensure required fields
    analysis.setdefault("ticker", ticker)
    analysis.setdefault("analysis_date", date)
    analysis.setdefault("final_decision", "HOLD")

    # Save analysis JSON
    os.makedirs(analysis_dir, exist_ok=True)
    with open(analysis_file, "w", encoding="utf-8") as f:
        json.dump(analysis, f, ensure_ascii=False, indent=2)

    # Step 5: Generate HTML report
    gen_cmd = [sys.executable, os.path.join(PROJECT_ROOT, "scripts", "generate_report.py"),
               ticker, "--date", date]
    subprocess.run(gen_cmd, capture_output=True, text=True, timeout=60)

    # Step 6: Update index
    idx_cmd = [sys.executable, os.path.join(PROJECT_ROOT, "scripts", "generate_index.py")]
    subprocess.run(idx_cmd, capture_output=True, text=True, timeout=30)

    # Step 7: Deploy to Vercel
    update("deploying")
    try:
        reports_dir = os.path.join(PROJECT_ROOT, "reports")
        deploy_cmd = ["vercel", "deploy", "--yes", "--prod"]
        subprocess.run(deploy_cmd, capture_output=True, text=True, timeout=120, cwd=reports_dir)
        logger.info("Vercel deploy completed")
    except Exception as e:
        logger.warning("Vercel deploy failed (non-fatal): %s", e)

    report_path = f"{ticker}_{date}.html"
    update("done")

    return {"success": True, "report_path": report_path}


if __name__ == "__main__":
    import argparse
    logging.basicConfig(level=logging.INFO)

    parser = argparse.ArgumentParser()
    parser.add_argument("ticker")
    parser.add_argument("--date", default=None)
    args = parser.parse_args()

    from datetime import datetime
    date = args.date or datetime.now().strftime("%Y-%m-%d")

    result = run_full_analysis(args.ticker, date, progress_callback=print)
    print(json.dumps(result, ensure_ascii=False, indent=2))
