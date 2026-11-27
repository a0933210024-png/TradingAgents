"""Daily bars (2009 onward) and historical earnings dates for the swing backtests."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

CACHE = Path(__file__).resolve().parents[1] / ".cache"
DAILY_DIR = CACHE / "daily_2009"
EARN_DIR = CACHE / "earnings"
COLS = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]


def load_daily_history(symbols: list[str], start: str = "2009-01-01", refresh: bool = False) -> dict[str, pd.DataFrame]:
    """Split-adjusted OHLC (not dividend-adjusted) plus Adj Close (total return), cached per symbol."""
    import yfinance as yf

    DAILY_DIR.mkdir(parents=True, exist_ok=True)
    out, need = {}, []
    for s in symbols:
        path = DAILY_DIR / f"{s}.pkl"
        if path.exists() and not refresh:
            out[s] = pd.read_pickle(path)
        else:
            need.append(s)
    for i in range(0, len(need), 100):
        batch = need[i : i + 100]
        raw = yf.download(batch, start=start, interval="1d", auto_adjust=False, group_by="ticker",
                          progress=False, threads=True)
        for s in batch:
            try:
                df = raw[s] if isinstance(raw.columns, pd.MultiIndex) else raw
                df = df[[c for c in COLS if c in df.columns]].dropna(subset=["Close"])
            except KeyError:
                continue
            if df.empty:
                continue
            df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
            df.to_pickle(DAILY_DIR / f"{s}.pkl")
            out[s] = df
        print(f"  daily bars: {min(i + 100, len(need))}/{len(need)}", flush=True)
    return out


def _earnings_one(symbol: str) -> pd.DataFrame | None:
    import yfinance as yf

    path = EARN_DIR / f"{symbol}.pkl"
    if path.exists():
        return pd.read_pickle(path)
    for attempt in range(3):
        try:
            e = yf.Ticker(symbol).get_earnings_dates(limit=100)
            break
        except Exception:
            time.sleep(2 * (attempt + 1))
    else:
        return None
    if e is None or e.empty:
        e = pd.DataFrame(columns=["EPS Estimate", "Reported EPS", "Surprise(%)"])
    e = e.copy()
    e.to_pickle(path)
    return e


def load_earnings(symbols: list[str], workers: int = 4) -> pd.DataFrame:
    """One row per report: symbol, report time (NY), reaction day (first regular session to see it), surprise %."""
    EARN_DIR.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        results = list(ex.map(_earnings_one, symbols))
    rows = []
    for s, e in zip(symbols, results):
        if e is None or e.empty:
            continue
        for ts, r in e.iterrows():
            ts = pd.Timestamp(ts)
            ts = ts.tz_convert("America/New_York") if ts.tzinfo else ts.tz_localize("America/New_York")
            rows.append({"symbol": s, "report_time": ts, "report_day": ts.tz_localize(None).normalize(),
                         "after_close": ts.hour >= 12, "surprise_pct": r.get("Surprise(%)"),
                         "reported": pd.notna(r.get("Reported EPS"))})
    return pd.DataFrame(rows)


def reaction_days(earn: pd.DataFrame, trading_days: pd.DatetimeIndex) -> pd.DataFrame:
    """Map each report to the first regular session that can react to it.

    Before-the-open (or unknown-time) reports move that day; after-the-close reports
    move the next trading day. Reports outside the price history are dropped.
    """
    if earn.empty:
        return earn.assign(day=pd.NaT)
    days = trading_days.sort_values()
    e = earn[(earn["report_day"] >= days[0]) & (earn["report_day"] <= days[-1])].copy()
    pos = days.searchsorted(e["report_day"].to_numpy(), side="left")
    is_trading = days[pos] == e["report_day"].to_numpy()
    idx = pos + (e["after_close"].to_numpy() & is_trading).astype(int)
    ok = idx < len(days)
    e = e[ok].copy()
    e["day"] = days[idx[ok]]
    return e
