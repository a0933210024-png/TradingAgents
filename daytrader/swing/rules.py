"""Daily-bar signals for her swing setups, computed on date x symbol panels.

Every input to a signal is known at the moment the order is placed:
* 'open' entries only use yesterday's data plus today's open;
* 'close' entries use today's full bar (orders placed just before the close).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class Panel:
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    adj_close: pd.DataFrame
    volume: pd.DataFrame

    @property
    def dates(self) -> pd.DatetimeIndex:
        return self.close.index

    @property
    def symbols(self) -> list[str]:
        return list(self.close.columns)


def build_panel(daily: dict[str, pd.DataFrame], symbols: list[str] | None = None) -> Panel:
    symbols = symbols or sorted(daily)
    fields = {}
    for name, col in [("open", "Open"), ("high", "High"), ("low", "Low"), ("close", "Close"),
                      ("adj_close", "Adj Close"), ("volume", "Volume")]:
        fields[name] = pd.DataFrame({s: daily[s][col] for s in symbols if s in daily}).sort_index()
    calendar = fields["close"].index
    return Panel(**{k: v.reindex(calendar) for k, v in fields.items()})


@dataclass
class Features:
    prev_close: pd.DataFrame
    prev_high: pd.DataFrame
    gap_pct: pd.DataFrame
    sma200: pd.DataFrame
    sma200_prev: pd.DataFrame
    adr20_prev: pd.DataFrame
    dollar_vol20_prev_m: pd.DataFrame
    avg_vol20_prev: pd.DataFrame
    high20_prev: pd.DataFrame
    high252: pd.DataFrame
    ret63: pd.DataFrame
    rs_pct: pd.DataFrame
    ema10: pd.DataFrame
    ema21: pd.DataFrame
    close_location: pd.DataFrame
    earnings_day: pd.DataFrame
    eps_surprise: pd.DataFrame


def compute_features(p: Panel, earnings: pd.DataFrame | None = None) -> Features:
    o, h, l, c, v = p.open, p.high, p.low, p.close, p.volume
    prev_close = c.shift(1)
    rng = (h - l) / c
    ret63 = c / c.shift(63) - 1
    day_range = (h - l).replace(0, np.nan)
    earn_day = pd.DataFrame(False, index=p.dates, columns=c.columns)
    surprise = pd.DataFrame(np.nan, index=p.dates, columns=c.columns)
    if earnings is not None and not earnings.empty:
        e = earnings.dropna(subset=["day"])
        e = e[e["symbol"].isin(c.columns) & e["day"].isin(p.dates)]
        for row in e.itertuples():
            earn_day.at[row.day, row.symbol] = True
            if pd.notna(row.surprise_pct):
                surprise.at[row.day, row.symbol] = row.surprise_pct
    sma200 = c.rolling(200, min_periods=200).mean()
    return Features(
        prev_close=prev_close,
        prev_high=h.shift(1),
        gap_pct=(o / prev_close - 1) * 100,
        sma200=sma200,
        sma200_prev=sma200.shift(1),
        adr20_prev=rng.rolling(20, min_periods=20).mean().shift(1) * 100,
        dollar_vol20_prev_m=(c * v).rolling(20, min_periods=20).mean().shift(1) / 1e6,
        avg_vol20_prev=v.rolling(20, min_periods=20).mean().shift(1),
        high20_prev=h.rolling(20, min_periods=20).max().shift(1),
        high252=h.rolling(252, min_periods=200).max(),
        ret63=ret63,
        rs_pct=ret63.rank(axis=1, pct=True) * 100,
        ema10=c.ewm(span=10, adjust=False, min_periods=10).mean(),
        ema21=c.ewm(span=21, adjust=False, min_periods=21).mean(),
        close_location=(c - l) / day_range,
        earnings_day=earn_day,
        eps_surprise=surprise,
    )


@dataclass
class StrategySignals:
    """Entry candidates for one strategy (all frames are date x symbol)."""

    name: str
    entry: str  # "open" or "close"
    signal: pd.DataFrame  # bool
    stop: pd.DataFrame  # initial stop price (NaN = no stop)
    score: pd.DataFrame  # higher = taken first when cash is short
    trail: str  # "ema10", "ema21" or "none"
    max_hold_days: int
    exit: str = "trail"  # "trail", "next_open", "next_close"
    tag: pd.DataFrame | None = None  # e.g. catalyst label


def _catalyst_mask(f: Features, mode: str) -> pd.DataFrame:
    if mode == "any":
        return pd.DataFrame(True, index=f.earnings_day.index, columns=f.earnings_day.columns)
    if mode == "earnings":
        return f.earnings_day
    if mode == "non_earnings":
        return ~f.earnings_day
    if mode == "positive_earnings":
        return f.earnings_day & (f.eps_surprise > 0)
    raise ValueError(f"unknown catalyst mode {mode}")


def gap_swing(p: Panel, f: Features, cfg: dict, name: str) -> StrategySignals:
    base = (
        (f.gap_pct >= cfg["min_gap_pct"])
        & (f.prev_close >= cfg["min_price"])
        & (p.open > f.prev_high)
        & (p.open > f.sma200_prev)
        & (f.dollar_vol20_prev_m >= cfg["min_dollar_volume_m"])
        & _catalyst_mask(f, cfg["catalyst"])
    )
    tag = pd.DataFrame(np.where(f.earnings_day, "earnings", "news"), index=base.index, columns=base.columns)
    if cfg["entry"] == "open":
        sig = base
        stop = f.prev_close  # thesis broken if the gap fills
        entry = "open"
    elif cfg["entry"] == "close_if_held":
        held = (p.low > f.prev_close) & (f.close_location >= 0.5)
        sig = base & held
        stop = p.low
        entry = "close"
    else:
        raise ValueError(cfg["entry"])
    return StrategySignals(name, entry, sig.fillna(False), stop, f.gap_pct, cfg["trail"], cfg["max_hold_days"], tag=tag)


def leader_breakout(p: Panel, f: Features, cfg: dict, name: str) -> StrategySignals:
    c = p.close
    sig = (
        (c > f.high20_prev)
        & (c >= (1 - cfg["within_pct_of_52w_high"] / 100) * f.high252)
        & (c > f.sma200)
        & (f.adr20_prev >= cfg["adr_min_pct"])
        & (f.adr20_prev <= cfg["adr_max_pct"])
        & (f.dollar_vol20_prev_m >= cfg["min_dollar_volume_m"])
        & (p.volume >= cfg["volume_vs_avg_min"] * f.avg_vol20_prev)
    )
    if cfg["rs_min_percentile"] > 0:
        sig &= f.rs_pct >= cfg["rs_min_percentile"]
    return StrategySignals(name, "close", sig.fillna(False), p.low, f.rs_pct, cfg["trail"], cfg["max_hold_days"])


def overnight(p: Panel, f: Features, cfg: dict, name: str) -> StrategySignals:
    c = p.close
    sig = (
        (c > f.high20_prev)
        & (p.volume >= cfg["volume_vs_avg_min"] * f.avg_vol20_prev)
        & (f.avg_vol20_prev >= cfg["min_avg_volume"])
        & (f.prev_close >= cfg["min_price"])
        & (f.close_location >= cfg["close_location_min"])
        & _catalyst_mask(f, cfg["catalyst"])
    )
    nan = pd.DataFrame(np.nan, index=c.index, columns=c.columns)
    score = p.volume / f.avg_vol20_prev
    return StrategySignals(name, "close", sig.fillna(False), nan, score, "none", 1, exit=cfg["exit"])


BUILDERS = {"gap_swing": gap_swing, "leader_breakout": leader_breakout, "overnight": overnight}


def build_signals(p: Panel, f: Features, strategies: dict[str, dict]) -> list[StrategySignals]:
    return [BUILDERS[cfg["type"]](p, f, cfg, name) for name, cfg in strategies.items()]
