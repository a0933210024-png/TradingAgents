"""Unit tests for the daily swing engine (synthetic panels, no network)."""

import numpy as np
import pandas as pd
import pytest

from daytrader.swing.engine import SwingConfig, simulate
from daytrader.swing.rules import Features, Panel, StrategySignals, compute_features, gap_swing, leader_breakout

DATES = pd.bdate_range("2020-01-01", periods=12)


def panel_from(rows, sym="AAA"):
    """rows: list of (open, high, low, close) for one symbol."""
    o, h, l, c = (np.array(x, dtype=float) for x in zip(*rows))
    idx = DATES[: len(rows)]
    df = lambda a: pd.DataFrame({sym: a}, index=idx)  # noqa: E731
    return Panel(df(o), df(h), df(l), df(c), df(c), df(np.full(len(rows), 1e6)))


def flat_features(p: Panel, ema=None) -> Features:
    z = pd.DataFrame(np.nan, index=p.dates, columns=p.symbols)
    e = z.copy() if ema is None else pd.DataFrame({p.symbols[0]: ema}, index=p.dates)
    f = Features(*([z] * 15), earnings_day=z.fillna(False).astype(bool), eps_surprise=z)
    f.ema10 = e
    f.ema21 = e
    return f


def one_signal(p: Panel, day: int, stop: float, entry="close", trail="ema21", exit="trail", max_hold=60):
    sig = pd.DataFrame(False, index=p.dates, columns=p.symbols)
    sig.iloc[day, 0] = True
    stp = pd.DataFrame(np.nan, index=p.dates, columns=p.symbols)
    stp.iloc[day, 0] = stop
    score = pd.DataFrame(1.0, index=p.dates, columns=p.symbols)
    return StrategySignals("T", entry, sig, stp, score, trail, max_hold, exit=exit)


CFG = SwingConfig(start_equity=100_000, slippage_bps=0.0, commission_per_share=0.0, commission_min=0.0)


def test_close_entry_risk_sizing_and_stop():
    rows = [(10, 10.5, 9.5, 10)] * 3 + [(10, 11, 9.8, 11)] + [(11, 11.2, 10.6, 11)] + [(11, 11, 9.0, 9.2)] + [(9.2, 9.5, 9, 9.3)] * 6
    p = panel_from(rows)
    s = one_signal(p, 3, stop=9.8)  # buy at the 11.00 close, stop 9.80
    res = simulate(p, flat_features(p), [s], CFG, "2020-01-01")
    t = res.trades.iloc[0]
    assert t["entry"] == pytest.approx(11.0)
    assert t["shares"] == int(min(1000 / 1.2, 20_000 / 11))  # 1% risk vs 20% cap -> 833 shares
    assert t["exit_reason"] == "stop" and t["exit"] == pytest.approx(9.8)
    assert t["exit_date"] == DATES[5]
    assert t["r_mult"] == pytest.approx(-1.0)


def test_gap_through_stop_fills_at_open():
    rows = [(10, 10.5, 9.5, 10)] * 3 + [(10, 11, 9.8, 11)] + [(9.0, 9.4, 8.8, 9.2)] + [(9.2, 9.5, 9, 9.3)] * 7
    p = panel_from(rows)
    res = simulate(p, flat_features(p), [one_signal(p, 3, stop=9.8)], CFG, "2020-01-01")
    t = res.trades.iloc[0]
    assert t["exit_reason"] == "stop_gap" and t["exit"] == pytest.approx(9.0)


def test_trailing_exit_sells_next_open_after_close_below_ema():
    rows = [(10, 10.5, 9.5, 10)] * 3 + [(10, 11, 9.8, 11)] + [(11, 12, 10.9, 12)] + [(12, 12.1, 11.4, 11.5)] + [(11.3, 11.6, 11.2, 11.4)] * 6
    p = panel_from(rows)
    ema = np.array([10] * 3 + [10.5, 11.0, 11.8] + [11.6] * 6)  # day 5 closes 11.5 < 11.8
    res = simulate(p, flat_features(p, ema), [one_signal(p, 3, stop=9.8)], CFG, "2020-01-01")
    t = res.trades.iloc[0]
    assert t["exit_reason"] == "trail" and t["exit_date"] == DATES[6] and t["exit"] == pytest.approx(11.3)


def test_time_exit_and_overnight_exit():
    rows = [(10, 10.5, 9.5, 10)] * 3 + [(10, 11, 9.8, 11)] + [(11.4, 11.8, 11.2, 11.6)] * 8
    p = panel_from(rows)
    res = simulate(p, flat_features(p), [one_signal(p, 3, stop=9.8, max_hold=3)], CFG, "2020-01-01")
    t = res.trades.iloc[0]
    assert t["exit_reason"] == "time" and t["hold_days"] == 3 and t["exit"] == pytest.approx(11.6)
    on = one_signal(p, 3, stop=np.nan, trail="none", exit="next_open", max_hold=1)
    res2 = simulate(p, flat_features(p), [on], CFG, "2020-01-01")
    t2 = res2.trades.iloc[0]
    assert t2["exit_reason"] == "next_open" and t2["exit"] == pytest.approx(11.4) and t2["exit_date"] == DATES[4]
    assert t2["shares"] == int(10_000 / 11)  # 10% of equity, no stop


def test_costs_and_cash_limit():
    rows = [(10, 10.5, 9.5, 10)] * 3 + [(10, 11, 9.8, 11)] + [(11.4, 11.8, 11.2, 11.6)] * 8
    p = panel_from(rows)
    cfg = SwingConfig(start_equity=1_000, risk_pct=50, max_position_pct=100, slippage_bps=10, commission_per_share=0.01, commission_min=1.0)
    res = simulate(p, flat_features(p), [one_signal(p, 3, stop=9.8, max_hold=2)], cfg, "2020-01-01")
    t = res.trades.iloc[0]
    assert t["entry"] == pytest.approx(11 * 1.001)
    assert t["notional"] <= 1_000  # never spends more than the cash it has
    assert res.equity.iloc[-1] == pytest.approx(1_000 + t["pnl"])


def test_gap_swing_rules_on_real_shapes():
    # 210 quiet days at 50, then an 10% gap that holds -> signal at that close, stop = gap-day low
    n = 212
    idx = pd.bdate_range("2019-01-01", periods=n)
    c = np.full(n, 50.0)
    o, h, l = c.copy(), c + 0.5, c - 0.5
    o[-2], h[-2], l[-2], c[-2] = 55.0, 56.5, 54.5, 56.0
    df = lambda a: pd.DataFrame({"AAA": a}, index=idx)  # noqa: E731
    p = Panel(df(o), df(h), df(l), df(c), df(c), df(np.full(n, 2e6)))
    f = compute_features(p)
    cfg = {"min_gap_pct": 8.0, "min_price": 3.0, "min_dollar_volume_m": 20.0, "catalyst": "any",
           "entry": "close_if_held", "trail": "ema21", "max_hold_days": 60}
    s = gap_swing(p, f, cfg, "GS")
    assert bool(s.signal.iloc[-2, 0]) and s.signal.values.sum() == 1
    assert s.stop.iloc[-2, 0] == pytest.approx(54.5)
    s_open = gap_swing(p, f, {**cfg, "entry": "open"}, "GSo")
    assert s_open.entry == "open" and s_open.stop.iloc[-2, 0] == pytest.approx(50.0)


def test_leader_breakout_needs_adr_floor():
    n = 260
    idx = pd.bdate_range("2019-01-01", periods=n)
    rng = np.random.default_rng(1)
    c = 50 * np.cumprod(1 + rng.normal(0.002, 0.01, n))
    h, l = c * 1.03, c * 0.97  # ADR about 6%
    c[-1] = h[-21:-1].max() * 1.02
    h[-1] = c[-1] * 1.01
    df = lambda a: pd.DataFrame({"AAA": a}, index=idx)  # noqa: E731
    p = Panel(df(c), df(h), df(l), df(c), df(c), df(np.full(n, 3e6)))
    f = compute_features(p)
    cfg = {"within_pct_of_52w_high": 25.0, "adr_min_pct": 4.0, "adr_max_pct": 8.0, "min_dollar_volume_m": 50.0,
           "rs_min_percentile": 0, "volume_vs_avg_min": 1.0, "trail": "ema21", "max_hold_days": 120}
    assert bool(leader_breakout(p, f, cfg, "LB").signal.iloc[-1, 0])
    assert not bool(leader_breakout(p, f, {**cfg, "adr_min_pct": 7.0}, "LB").signal.iloc[-1, 0])
