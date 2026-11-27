"""Performance statistics and buy-and-hold benchmarks for the swing backtests."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..metrics import profit_factor
from .rules import Panel


def perf_stats(equity: pd.Series) -> dict:
    equity = equity.dropna()
    if len(equity) < 2:
        return {}
    rets = equity.pct_change().dropna()
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    total = equity.iloc[-1] / equity.iloc[0] - 1
    dd = equity / equity.cummax() - 1
    yearly = yearly_returns(equity)
    return {
        "total_return_%": total * 100,
        "cagr_%": ((1 + total) ** (1 / years) - 1) * 100 if years > 0 and total > -1 else np.nan,
        "max_dd_%": dd.min() * 100,
        "sharpe": rets.mean() / rets.std() * np.sqrt(252) if rets.std() > 0 else np.nan,
        "vol_%": rets.std() * np.sqrt(252) * 100,
        "worst_year_%": yearly.min(),
        "best_year_%": yearly.max(),
        "losing_years": int((yearly < 0).sum()),
    }


def yearly_returns(equity: pd.Series) -> pd.Series:
    equity = equity.dropna()
    ends = equity.groupby(equity.index.year).last()
    starts = pd.concat([pd.Series([equity.iloc[0]], index=[equity.index[0].year - 1]), ends]).shift(1).iloc[1:]
    return (ends / starts.values - 1) * 100


def trade_stats(trades: pd.DataFrame) -> dict:
    if trades is None or trades.empty:
        return {"trades": 0}
    t = trades
    wins = t["pnl"] > 0
    return {
        "trades": len(t),
        "win_%": wins.mean() * 100,
        "profit_factor": profit_factor(t["pnl"]),
        "avg_ret_%": t["ret_pct"].mean(),
        "median_ret_%": t["ret_pct"].median(),
        "avg_win_%": t.loc[wins, "ret_pct"].mean() if wins.any() else np.nan,
        "avg_loss_%": t.loc[~wins, "ret_pct"].mean() if (~wins).any() else np.nan,
        "avg_R": t["r_mult"].mean() if t["r_mult"].notna().any() else np.nan,
        "avg_hold_days": t["hold_days"].mean(),
        "trades_per_year": len(t) / max(1e-9, (t["exit_date"].max() - t["entry_date"].min()).days / 365.25),
    }


def benchmark(p: Panel, symbol: str, index: pd.DatetimeIndex, start_equity: float) -> pd.Series:
    px = p.adj_close[symbol].reindex(index).ffill()
    return px / px.iloc[0] * start_equity


def equal_weight(p: Panel, symbols: list[str], index: pd.DatetimeIndex, start_equity: float) -> pd.Series:
    """Daily-rebalanced equal weight of the (today's-members) universe, total return."""
    px = p.adj_close[symbols].reindex(index)
    rets = px.pct_change().where(px.shift(1).notna())
    daily = rets.mean(axis=1).fillna(0.0)
    return (1 + daily).cumprod() * start_equity
