#!/usr/bin/env python3
"""Flask web server for TradingAgents — input ticker in browser, get full analysis."""

import json
import os
import re
import uuid
import threading
import logging
from datetime import datetime

from flask import Flask, render_template, request, jsonify, send_from_directory, redirect, url_for

# Setup
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
app = Flask(
    __name__,
    template_folder=os.path.join(PROJECT_ROOT, "templates"),
    static_folder=os.path.join(PROJECT_ROOT, "reports", "assets"),
    static_url_path="/reports/assets",
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# In-memory task tracking
tasks = {}  # task_id -> {status, ticker, date, report_path, error, started_at}


def run_analysis_task(task_id: str, ticker: str, date: str):
    """Background thread: run the full analysis pipeline."""
    from run_analysis import run_full_analysis

    def progress_callback(status):
        tasks[task_id]["status"] = status

    result = run_full_analysis(ticker, date, progress_callback=progress_callback)

    if result["success"]:
        tasks[task_id]["status"] = "done"
        tasks[task_id]["report_path"] = result["report_path"]
    else:
        tasks[task_id]["status"] = "error"
        tasks[task_id]["error"] = result.get("error", "Unknown error")


# --- Routes ---

@app.route("/")
def index():
    """Home page: input form + report list."""
    reports = _get_report_list()
    today = datetime.now().strftime("%Y-%m-%d")
    return render_template("web_input.html", reports=reports, today=today)


@app.route("/analyze", methods=["POST"])
def analyze():
    """Start analysis in background, redirect to processing page."""
    ticker = request.form.get("ticker", "").strip().upper()
    date = request.form.get("date", "").strip() or datetime.now().strftime("%Y-%m-%d")

    if not ticker or not re.match(r"^[A-Z]{1,5}$", ticker):
        return redirect(url_for("index"))

    # Check if report already exists
    report_file = os.path.join(PROJECT_ROOT, "reports", f"{ticker}_{date}.html")
    if os.path.exists(report_file):
        return redirect(f"/reports/{ticker}_{date}.html")

    # Create background task
    task_id = str(uuid.uuid4())[:8]
    tasks[task_id] = {
        "status": "starting",
        "ticker": ticker,
        "date": date,
        "report_path": None,
        "error": None,
        "started_at": datetime.now().isoformat(),
    }

    thread = threading.Thread(target=run_analysis_task, args=(task_id, ticker, date), daemon=True)
    thread.start()

    return render_template("processing.html", task_id=task_id, ticker=ticker, date=date)


@app.route("/status/<task_id>")
def status(task_id):
    """JSON API for polling task status."""
    task = tasks.get(task_id)
    if not task:
        return jsonify({"status": "not_found"}), 404
    return jsonify(task)


@app.route("/reports/<path:filename>")
def serve_report(filename):
    """Serve generated HTML reports."""
    reports_dir = os.path.join(PROJECT_ROOT, "reports")
    return send_from_directory(reports_dir, filename)


# --- Helpers ---

def _get_report_list():
    """Scan reports/ for existing reports, return sorted list."""
    reports_dir = os.path.join(PROJECT_ROOT, "reports")
    analysis_dir = os.path.join(PROJECT_ROOT, "analysis")
    reports = []

    if not os.path.isdir(reports_dir):
        return reports

    for filename in sorted(os.listdir(reports_dir), reverse=True):
        if not filename.endswith(".html") or filename == "index.html":
            continue
        match = re.match(r"^([A-Z]+)_(\d{4}-\d{2}-\d{2})\.html$", filename)
        if not match:
            continue

        ticker = match.group(1)
        date = match.group(2)
        decision = "N/A"

        analysis_file = os.path.join(analysis_dir, f"{ticker}_{date}_analysis.json")
        if os.path.exists(analysis_file):
            try:
                with open(analysis_file, "r", encoding="utf-8") as f:
                    analysis = json.load(f)
                decision = analysis.get("final_decision", "N/A")
            except (json.JSONDecodeError, KeyError):
                pass

        dec_upper = decision.upper()
        if "BUY" in dec_upper:
            decision_class = "buy"
        elif "SELL" in dec_upper:
            decision_class = "sell"
        else:
            decision_class = "hold"

        reports.append({
            "filename": filename,
            "ticker": ticker,
            "date": date,
            "decision": decision,
            "decision_class": decision_class,
        })

    return reports


if __name__ == "__main__":
    print(f"\n  TradingAgents Web Server")
    print(f"  http://localhost:8000\n")
    app.run(host="0.0.0.0", port=8000, debug=False)
