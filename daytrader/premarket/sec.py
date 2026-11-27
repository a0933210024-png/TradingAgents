"""Company filings from SEC EDGAR (free, full history, timestamps to the second).

Used as a point-in-time catalyst source: which companies filed something
material between yesterday's close and today's open.

SEC asks automated clients to send a User-Agent and to stay under 10
requests per second; we send a generic research client name and ~5 req/s.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd
import requests

CACHE = Path(__file__).resolve().parents[1] / ".cache" / "sec"
UA = {"User-Agent": "TradingAgents-research research-bot@example.com"}
NY = "America/New_York"


def _get(url: str, pause: float = 0.45) -> dict | None:
    for attempt in range(4):
        r = requests.get(url, headers=UA, timeout=30)
        time.sleep(pause)
        if r.status_code == 200:
            return r.json()
        if r.status_code == 404:
            return None
        time.sleep(2 * (attempt + 1))
    return None


def ticker_to_cik() -> dict[str, int]:
    path = CACHE / "company_tickers.json"
    CACHE.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        data = _get("https://www.sec.gov/files/company_tickers.json")
        path.write_text(json.dumps(data))
    data = json.loads(path.read_text())
    return {v["ticker"].upper().replace(".", "-"): int(v["cik_str"]) for v in data.values()}


KEEP_FORMS = ("8-K", "8-K/A", "424B", "S-3", "S-1", "SC 13D", "6-K")


def _rows(block: dict) -> pd.DataFrame:
    df = pd.DataFrame({k: block.get(k, []) for k in ("form", "items", "acceptanceDateTime", "filingDate")})
    return df[df["form"].astype(str).str.startswith(KEEP_FORMS)]


def company_filings(symbol: str, cik: int, since: str = "2009-01-01") -> pd.DataFrame:
    path = CACHE / f"{symbol}.pkl"
    if path.exists():
        return pd.read_pickle(path)
    sub = _get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
    if sub is None:
        return pd.DataFrame()
    parts = [_rows(sub["filings"]["recent"])]
    for f in sub["filings"].get("files", []):
        if f.get("filingTo", "9999") < since:
            continue
        extra = _get(f"https://data.sec.gov/submissions/{f['name']}")
        if extra:
            parts.append(_rows(extra))
    df = pd.concat(parts, ignore_index=True)
    df["symbol"] = symbol
    df["accepted"] = pd.to_datetime(df["acceptanceDateTime"], utc=True, errors="coerce").dt.tz_convert(NY)
    df = df[df["accepted"] >= pd.Timestamp(since, tz=NY)].drop(columns=["acceptanceDateTime"])
    df.to_pickle(path)
    return df


def load_filings(symbols: list[str], workers: int = 4) -> pd.DataFrame:
    """Filings for many companies; 4 parallel workers with a pause each stay under SEC's 10 req/s."""
    from concurrent.futures import ThreadPoolExecutor

    ciks = ticker_to_cik()
    todo = [(s, ciks.get(s) or ciks.get(s.replace("-", ""))) for s in symbols]
    missing = [s for s, c in todo if c is None]
    todo = [(s, c) for s, c in todo if c is not None]
    out = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for i, df in enumerate(ex.map(lambda sc: company_filings(*sc), todo)):
            if df is not None and not df.empty:
                out.append(df)
            if (i + 1) % 50 == 0:
                print(f"  SEC filings: {i + 1}/{len(todo)}", flush=True)
    if missing:
        print(f"  no CIK for: {', '.join(missing)}")
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()
