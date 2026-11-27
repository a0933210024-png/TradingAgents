"""Download and cache bars from Yahoo Finance (via yfinance, free, no API key).

Limits worth knowing:
* 5-minute bars only go back about 60 trading days on Yahoo.
* Premarket bars have prices but (almost) no volume.
* Intraday volume sums to roughly 70-90% of Yahoo's daily volume.

The 5-minute cache *accumulates*: every run merges the new 60-day window into
what is already stored, so running this regularly slowly builds a longer
intraday history for free.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Iterable

import pandas as pd

CACHE_DIR = Path(__file__).resolve().parent / ".cache"
COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


def _store_path(kind: str, symbol: str) -> Path:
    return CACHE_DIR / kind / f"{symbol}.pkl"


def _split_download(raw: pd.DataFrame, symbols: list[str]) -> dict[str, pd.DataFrame]:
    out: dict[str, pd.DataFrame] = {}
    if raw is None or raw.empty:
        return out
    if isinstance(raw.columns, pd.MultiIndex):
        level0 = set(raw.columns.get_level_values(0))
        for sym in symbols:
            if sym not in level0:
                continue
            df = raw[sym]
            df = df[[c for c in COLUMNS if c in df.columns]].dropna(how="all")
            if not df.empty:
                out[sym] = df
    else:  # single symbol, flat columns
        df = raw[[c for c in COLUMNS if c in raw.columns]].dropna(how="all")
        if not df.empty and len(symbols) == 1:
            out[symbols[0]] = df
    return out


def _download_batches(
    symbols: list[str], batch_size: int, retries: int = 3, **kwargs
) -> dict[str, pd.DataFrame]:
    import yfinance as yf

    result: dict[str, pd.DataFrame] = {}
    for start in range(0, len(symbols), batch_size):
        batch = symbols[start : start + batch_size]
        missing = list(batch)
        for attempt in range(retries):
            raw = yf.download(
                missing,
                group_by="ticker",
                auto_adjust=False,
                progress=False,
                threads=True,
                **kwargs,
            )
            got = _split_download(raw, missing)
            result.update(got)
            missing = [s for s in missing if s not in got]
            if not missing:
                break
            time.sleep(2 * (attempt + 1))
        print(
            f"  downloaded {min(start + batch_size, len(symbols))}/{len(symbols)}"
            + (f" (no data: {', '.join(missing)})" if missing else ""),
            flush=True,
        )
    return result


def load_daily(
    symbols: Iterable[str], period: str = "2y", refresh: bool = False
) -> dict[str, pd.DataFrame]:
    """Daily bars (split-adjusted, not dividend-adjusted) for SMA200/PDH/ADV."""
    symbols = list(dict.fromkeys(symbols))
    today = pd.Timestamp.now(tz="America/New_York").normalize().tz_localize(None)
    data: dict[str, pd.DataFrame] = {}
    need: list[str] = []
    for sym in symbols:
        path = _store_path("daily", sym)
        if path.exists() and not refresh:
            df = pd.read_pickle(path)
            # reuse if it was refreshed within the last 3 days
            if df.attrs.get("fetched", pd.Timestamp(0)) >= today - pd.Timedelta(days=3):
                data[sym] = df
                continue
        need.append(sym)
    if need:
        print(f"Downloading daily bars for {len(need)} symbols ...", flush=True)
        fresh = _download_batches(need, batch_size=100, period=period, interval="1d")
        for sym, df in fresh.items():
            df = df.copy()
            df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
            df.attrs["fetched"] = today
            path = _store_path("daily", sym)
            path.parent.mkdir(parents=True, exist_ok=True)
            df.to_pickle(path)
            data[sym] = df
    return data


def load_intraday(
    symbols: Iterable[str],
    interval: str = "5m",
    refresh: bool = False,
    max_age_hours: float = 12.0,
) -> dict[str, pd.DataFrame]:
    """5-minute bars incl. pre/post market, merged into an accumulating cache."""
    symbols = list(dict.fromkeys(symbols))
    now = pd.Timestamp.now(tz="America/New_York")
    data: dict[str, pd.DataFrame] = {}
    need: list[str] = []
    for sym in symbols:
        path = _store_path(f"intraday_{interval}", sym)
        if path.exists():
            df = pd.read_pickle(path)
            data[sym] = df
            fetched = df.attrs.get("fetched")
            if not refresh and fetched is not None and now - fetched < pd.Timedelta(hours=max_age_hours):
                continue
        need.append(sym)
    if need:
        print(f"Downloading {interval} bars (incl. premarket) for {len(need)} symbols ...", flush=True)
        fresh = _download_batches(
            need, batch_size=40, period="60d", interval=interval, prepost=True
        )
        for sym, df in fresh.items():
            df = df.copy()
            if df.index.tz is None:
                df.index = df.index.tz_localize("America/New_York")
            else:
                df.index = df.index.tz_convert("America/New_York")
            if sym in data:
                df = pd.concat([data[sym], df])
                df = df[~df.index.duplicated(keep="last")].sort_index()
            df.attrs["fetched"] = now
            path = _store_path(f"intraday_{interval}", sym)
            path.parent.mkdir(parents=True, exist_ok=True)
            df.to_pickle(path)
            data[sym] = df
    return data
