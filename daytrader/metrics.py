"""Performance statistics for backtest results."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .engine import BacktestResult


def profit_factor(pnl: pd.Series | np.ndarray) -> float:
    pnl = np.asarray(pnl, dtype=float)
    gains = pnl[pnl > 0].sum()
    losses = -pnl[pnl < 0].sum()
    if losses == 0:
        return float("inf") if gains > 0 else float("nan")
    return float(gains / losses)


def bootstrap(trades: pd.DataFrame, n_boot: int = 5000, seed: int = 7) -> dict:
    """Resample whole trading days (trades on one day are correlated)."""
    if trades.empty:
        return {}
    rng = np.random.default_rng(seed)
    by_day = [g for _, g in trades.groupby("date")]
    r_days = [g["r_mult"].to_numpy() for g in by_day]
    pnl_days = [g["pnl_net"].to_numpy() for g in by_day]
    n = len(by_day)
    mean_r, pf = [], []
    for _ in range(n_boot):
        pick = rng.integers(0, n, n)
        r = np.concatenate([r_days[k] for k in pick])
        pnl = np.concatenate([pnl_days[k] for k in pick])
        mean_r.append(r.mean())
        pf.append(profit_factor(pnl))
    mean_r = np.array(mean_r)
    pf = np.array(pf)
    pf = pf[np.isfinite(pf)]
    return {
        "avg_r_ci": (float(np.percentile(mean_r, 2.5)), float(np.percentile(mean_r, 97.5))),
        "pf_ci": (float(np.percentile(pf, 2.5)), float(np.percentile(pf, 97.5))) if len(pf) else (np.nan, np.nan),
        "prob_avg_r_le_0": float((mean_r <= 0).mean()),
    }


def daily_pnl(res: BacktestResult) -> pd.Series:
    days = res.trading_days
    if res.trades.empty:
        return pd.Series(0.0, index=days)
    s = res.trades.groupby("date")["pnl_net"].sum()
    return s.reindex(days.union(s.index), fill_value=0.0).sort_index()


def summarize(res: BacktestResult, with_bootstrap: bool = True) -> dict:
    p = res.params
    t = res.trades
    out: dict = {
        "variant": p.name,
        "trading_days": len(res.trading_days),
        "signal_symbol_days": res.n_signal_symbol_days,
        "trades": len(t),
    }
    if t.empty:
        return out
    pnl = t["pnl_net"]
    wins = pnl > 0
    d = daily_pnl(res)
    equity = p.portfolio_value + d.cumsum()
    peak = equity.cummax()
    dd = equity - peak
    legs = res.legs
    leg_net = legs["pnl_gross"] - legs["commission"]
    out.update(
        {
            "trades_per_day": len(t) / max(1, len(res.trading_days)),
            "win_rate": float(wins.mean()),
            "profit_factor": profit_factor(pnl),
            "avg_r": float(t["r_mult"].mean()),
            "median_r": float(t["r_mult"].median()),
            "avg_win_r": float(t.loc[wins, "r_mult"].mean()) if wins.any() else np.nan,
            "avg_loss_r": float(t.loc[~wins, "r_mult"].mean()) if (~wins).any() else np.nan,
            "total_pnl": float(pnl.sum()),
            "gross_pnl_before_costs": float(t["pnl_gross"].sum()),
            "commissions": float(t["commissions"].sum()),
            "return_pct": float(pnl.sum() / p.portfolio_value * 100),
            "max_dd_usd": float(dd.min()),
            "max_dd_pct": float((dd / peak).min() * 100),
            "sharpe": float(d.mean() / d.std() * np.sqrt(252)) if d.std() > 0 else np.nan,
            "green_day_pct": float((d[d != 0] > 0).mean() * 100) if (d != 0).any() else np.nan,
            "avg_position_usd": float(t["position_usd"].mean()),
            "avg_risk_usd": float(t["risk_usd"].mean()),
            "avg_stop_dist_pct": float(t["stop_dist_pct"].mean()),
            "avg_hold_min": float(t["hold_min"].mean()),
            "pct_exit_eod": float((t["exit_reason"] == "eod").mean() * 100),
            "pct_reached_075r": float((t["mfe_r"] >= 0.75).mean() * 100),
            "legs": len(legs),
            "leg_win_rate": float((leg_net > 0).mean()),
        }
    )
    if with_bootstrap:
        out.update(bootstrap(t))
    return out


def breakdown(trades: pd.DataFrame, by: str | pd.Series, label: str | None = None) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame()
    key = trades[by] if isinstance(by, str) else by
    g = trades.groupby(key, observed=True)
    out = pd.DataFrame(
        {
            "trades": g.size(),
            "win_rate_%": g["pnl_net"].apply(lambda s: (s > 0).mean() * 100),
            "profit_factor": g["pnl_net"].apply(profit_factor),
            "avg_R": g["r_mult"].mean(),
            "total_pnl_$": g["pnl_net"].sum(),
        }
    )
    out.index.name = label or (by if isinstance(by, str) else "bucket")
    return out


def standard_breakdowns(trades: pd.DataFrame) -> dict[str, pd.DataFrame]:
    if trades.empty:
        return {}
    t = trades
    entry_min = t["fill_time"].dt.hour * 60 + t["fill_time"].dt.minute
    time_bucket = pd.cut(
        entry_min,
        bins=[0, 11 * 60, 12 * 60, 14 * 60, 24 * 60],
        labels=["10:05-11:00", "11:00-12:00", "12:00-14:00", "14:00-15:30"],
        right=False,
    )
    gap_bucket = pd.cut(t["gap_open_pct"], bins=[-100, 3, 5, 8, 1000], labels=["<3%", "3-5%", "5-8%", ">=8%"], right=False)
    rvol_bucket = pd.cut(t["rvol_at_signal"], bins=[0, 2, 3, 5, 1e9], labels=["<2", "2-3", "3-5", ">=5"], right=False)
    stop_bucket = pd.cut(t["stop_dist_pct"], bins=[0, 2, 4, 6, 100], labels=["<2%", "2-4%", "4-6%", ">=6%"], right=False)
    month = t["date"].dt.strftime("%Y-%m")
    return {
        "exit_reason": breakdown(t, "exit_reason"),
        "entry_time": breakdown(t, time_bucket, "entry_time_ET"),
        "gap_size": breakdown(t, gap_bucket, "opening_gap"),
        "rvol": breakdown(t, rvol_bucket, "rvol_at_signal"),
        "stop_distance": breakdown(t, stop_bucket, "stop_distance"),
        "month": breakdown(t, month, "month"),
    }
