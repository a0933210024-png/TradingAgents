#!/usr/bin/env python3
"""Generate index.html listing all reports."""

import json
import os
import re
import sys

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, PROJECT_ROOT)

from jinja2 import Environment, FileSystemLoader


def get_decision_class(decision: str) -> str:
    d = decision.upper().strip()
    if "BUY" in d:
        return "buy"
    elif "SELL" in d:
        return "sell"
    return "hold"


def main():
    reports_dir = os.path.join(PROJECT_ROOT, "reports")
    analysis_dir = os.path.join(PROJECT_ROOT, "analysis")
    template_dir = os.path.join(PROJECT_ROOT, "templates")

    reports = []

    # Scan for HTML report files
    for filename in sorted(os.listdir(reports_dir), reverse=True):
        if not filename.endswith(".html") or filename == "index.html":
            continue

        # Extract ticker and date from filename: GOOGL_2026-03-21.html
        match = re.match(r"^([A-Z]+)_(\d{4}-\d{2}-\d{2})\.html$", filename)
        if not match:
            continue

        ticker = match.group(1)
        date = match.group(2)

        # Try to get decision from analysis JSON
        decision = "N/A"
        analysis_file = os.path.join(analysis_dir, f"{ticker}_{date}_analysis.json")
        if os.path.exists(analysis_file):
            try:
                with open(analysis_file, "r", encoding="utf-8") as f:
                    analysis = json.load(f)
                decision = analysis.get("final_decision", "N/A")
            except (json.JSONDecodeError, KeyError):
                pass

        reports.append({
            "filename": filename,
            "ticker": ticker,
            "date": date,
            "decision": decision,
            "decision_class": get_decision_class(decision),
        })

    # Render template
    env = Environment(loader=FileSystemLoader(template_dir))
    template = env.get_template("index_template.html")
    html = template.render(reports=reports)

    output_file = os.path.join(reports_dir, "index.html")
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"Index generated: {output_file} ({len(reports)} reports)")


if __name__ == "__main__":
    main()
