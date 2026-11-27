"""Unit tests for the Trend Join Long backtester (synthetic bars, no network)."""

import math

import numpy as np
import pandas as pd
import pytest

from daytrader.engine import DayBars, Simulator, run_backtest
from daytrader.features import N_REG_BARS, build_features, entry_signals
from daytrader.params import load_params

TZ = "America/New_York"
FLAT_PROFILE = np.linspace(1 / N_REG_BARS, 1.0, N_REG_BARS)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def make_symbol(day="2026-03-10", gap_open=105.0, pmh=104.0, prev_high=101.0,
                prev_close=100.0, reg=None, bar_volume=3000, adv=78_000):
    """One trading day of 5m bars (premarket + regular) plus 220 daily bars."""
    day_ts = pd.Timestamp(day)
    pre_idx = pd.date_range(f"{day} 04:00", f"{day} 09:25", freq="5min", tz=TZ)
    pre = pd.DataFrame(
        {"Open": pmh - 1, "High": pmh - 1, "Low": pmh - 2, "Close": pmh - 1, "Volume": 0},
        index=pre_idx,
    )
    pre.iloc[10, pre.columns.get_loc("High")] = pmh
    reg_idx = pd.date_range(f"{day} 09:30", f"{day} 15:55", freq="5min", tz=TZ)
    if reg is None:
        reg = default_regular(gap_open)
    o, h, l, c = (np.array(x, dtype=float) for x in zip(*reg))
    regular = pd.DataFrame(
        {"Open": o, "High": h, "Low": l, "Close": c, "Volume": bar_volume}, index=reg_idx
    )
    intra = pd.concat([pre, regular])
    days = pd.bdate_range(end=day_ts - pd.Timedelta(days=1), periods=220)
    daily = pd.DataFrame(
        {
            "Open": np.linspace(80, prev_close, 220),
            "High": np.linspace(81, prev_high, 220),
            "Low": np.linspace(79, prev_close - 1, 220),
            "Close": np.linspace(80, prev_close, 220),
            "Volume": adv,
        },
        index=days,
    )
    daily.loc[day_ts] = [gap_open, h.max(), l.min(), c[-1], adv]
    return intra, daily


def default_regular(gap_open=105.0):
    """Opens at 105, dips to 103.5, then breaks the HOD on the 10:00 bar."""
    bars = []
    # 09:30-09:55 (idx 0-5): range 103.5-105.8
    bars += [(gap_open, 105.8, 104.5, 105.0)]
    bars += [(105.0, 105.2, 103.5, 104.0)]
    bars += [(104.0, 104.8, 103.8, 104.5)] * 4
    # 10:00 bar (idx 6) closes above the 105.8 HOD -> signal at 10:05
    bars += [(104.6, 106.2, 104.6, 106.0)]
    # rest of day: quiet drift around 106.1-106.3
    for _ in range(7, N_REG_BARS):
        bars += [(106.1, 106.3, 106.0, 106.2)]
    return bars


def features_for(intra, daily):
    return build_features(intra, daily, FLAT_PROFILE, 14, vol_ratio=1.0)


def bars_from(feat, params):
    sig = entry_signals(feat, params).to_numpy()
    return DayBars.from_frame(feat, sig, "rvol_tod")


# ---------------------------------------------------------------------------
# config
# ---------------------------------------------------------------------------
def test_rules_json_loads_her_values():
    p = load_params("base_bot")
    assert p.d3_min_gap_pct == 3.0 and p.i3_rvol_min == 2.0
    assert (p.earliest_entry.hour, p.earliest_entry.minute) == (10, 5)
    assert (p.force_close.hour, p.force_close.minute) == (15, 51)
    assert p.stop_rule == "lod_minus_1pct" and p.partial_trigger_r == 0.75
    assert p.max_concurrent == 5 and p.max_trades_per_day == 5
    assert load_params("no_gap_filter").d3_min_gap_pct is None
    assert load_params("report_exits").stop_rule == "min_pmh_minus_1pct_lod"


# ---------------------------------------------------------------------------
# features + signals
# ---------------------------------------------------------------------------
def test_features_use_only_past_information():
    intra, daily = make_symbol()
    f = features_for(intra, daily)
    first = f.iloc[0]
    assert first["pmh"] == 104.0
    assert first["pdh"] == pytest.approx(101.0)
    assert first["prev_close"] == pytest.approx(100.0)
    assert first["gap_open"] == pytest.approx(0.05)
    assert math.isnan(first["hod_prev"])  # nothing before the first bar
    assert f.iloc[6]["hod_prev"] == pytest.approx(105.8)  # bars 0-5 only
    assert f.iloc[6]["lod"] == pytest.approx(103.5)
    assert f.iloc[6]["rvol_tod"] == pytest.approx(3.0)  # 3000/bar vs 1000/bar expected
    assert bool(f["complete_day"].all())


def test_signal_fires_on_first_close_above_hod_inside_window():
    intra, daily = make_symbol()
    p = load_params("base_bot")
    sig = entry_signals(features_for(intra, daily), p)
    fired = sig[sig].index
    assert len(fired) >= 1
    assert fired[0].strftime("%H:%M") == "10:00"  # bar ending 10:05


def test_no_signal_without_gap():
    intra, daily = make_symbol(gap_open=102.0)  # only +2%
    p = load_params("base_bot")
    assert not entry_signals(features_for(intra, daily), p).any()
    assert entry_signals(features_for(intra, daily), load_params("no_gap_filter")).any()


def test_no_signal_below_sma200():
    intra, daily = make_symbol()
    daily.loc[daily.index[:-2], "Close"] = 150.0  # SMA200 far above yesterday's close
    p = load_params("base_bot")
    assert not entry_signals(features_for(intra, daily), p).any()


def test_no_signal_before_10_05():
    reg = default_regular()
    reg[3] = (104.0, 106.5, 104.0, 106.4)  # breaks HOD at 09:45, too early
    intra, daily = make_symbol(reg=reg)
    p = load_params("base_bot")
    sig = entry_signals(features_for(intra, daily), p)
    assert not sig.iloc[:6].any()


# ---------------------------------------------------------------------------
# engine: entries, stops, partials, trailing, force close
# ---------------------------------------------------------------------------
def run_single(reg, variant="base_bot", **param_overrides):
    intra, daily = make_symbol(reg=reg)
    p = load_params(variant, overrides=param_overrides or None)
    f = features_for(intra, daily)
    return run_backtest({"TEST": f}, p)


def test_entry_fills_next_open_and_exits_at_force_close():
    res = run_single(default_regular())
    t = res.trades.iloc[0]
    p = load_params("base_bot")
    assert t["fill_time"].strftime("%H:%M") == "10:05"
    assert t["entry"] == pytest.approx(106.1 * (1 + p.slippage_bps / 1e4))
    assert t["initial_stop"] == pytest.approx(103.5 * 0.99)
    assert t["exit_reason"] == "eod"
    assert t["exit_time"].strftime("%H:%M") == "15:50"


def test_position_size_respects_risk_and_10pct_cap():
    res = run_single(default_regular())
    t = res.trades.iloc[0]
    r = 106.0 - 103.5 * 0.99  # decision price minus stop
    expected = min(math.floor(250 / r), math.floor(2500 / 106.0))
    assert t["qty"] == expected == 23


def test_stop_out_inside_a_bar():
    reg = default_regular()
    reg[9] = (106.0, 106.1, 101.0, 101.5)  # crashes through LOD-1% = 102.465
    res = run_single(reg)
    t = res.trades.iloc[0]
    p = load_params("base_bot")
    assert t["exit_reason"] == "stop"
    assert t["exit_time"].strftime("%H:%M") == "10:15"
    assert res.legs.iloc[0]["price"] == pytest.approx(103.5 * 0.99 * (1 - p.slippage_bps / 1e4))
    assert t["pnl_net"] < 0


def test_gap_through_stop_fills_at_the_open():
    reg = default_regular()
    reg[9] = (100.0, 100.5, 99.5, 100.2)  # opens below the stop
    res = run_single(reg)
    p = load_params("base_bot")
    assert res.legs.iloc[0]["price"] == pytest.approx(100.0 * (1 - p.slippage_bps / 1e4))


def test_partial_at_075R_then_stop_at_entry_minus_1pct():
    reg = default_regular()
    entry = 106.1 * 1.0005
    r = 106.0 - 103.5 * 0.99
    # bar 8 closes between 0.75R and 1R -> sell ceil(qty/3) at bar 9 open
    target_close = entry + 0.85 * r
    reg[8] = (106.2, target_close + 0.1, 106.1, target_close)
    reg[9] = (target_close, target_close + 0.1, target_close - 0.2, target_close)
    for k in range(10, N_REG_BARS):
        reg[k] = (target_close, target_close + 0.1, target_close - 0.1, target_close)
    # later a drop through entry*0.99
    reg[20] = (target_close, target_close, entry * 0.99 - 1.0, entry * 0.99 - 0.5)
    res = run_single(reg)
    legs = res.legs
    assert list(legs["reason"]) == ["partial_0.75R", "stop_after_partial"]
    assert legs.iloc[0]["qty"] == math.ceil(23 / 3) == 8
    assert legs.iloc[0]["time"].strftime("%H:%M") == "10:15"
    assert legs.iloc[1]["price"] == pytest.approx(entry * 0.99 * (1 - 0.0005))


def test_breakeven_at_1R_skips_partial_like_her_bot():
    reg = default_regular()
    entry = 106.1 * 1.0005
    r = 106.0 - 103.5 * 0.99
    up = entry + 1.2 * r
    reg[8] = (106.2, up + 0.1, 106.1, up)  # jumps straight past 1R on a close
    for k in range(9, N_REG_BARS):
        reg[k] = (up, up + 0.1, up - 0.1, up)
    reg[15] = (up, up, entry - 1.0, entry - 0.5)  # falls back through breakeven
    res = run_single(reg)
    legs = res.legs
    assert list(legs["reason"]) == ["be_stop"]  # no partial: her cycle.py checks 1R first
    assert legs.iloc[0]["price"] == pytest.approx(entry * (1 - 0.0005))


def test_swing_low_needs_two_bars_after_before_it_counts():
    lows = np.full(N_REG_BARS, np.nan)
    lows[:6] = [10, 9.5, 9.0, 9.6, 9.8, 9.9]  # swing low at idx 2 confirmed at idx 4
    assert Simulator.newest_swing_low(lows, 3) is None
    assert Simulator.newest_swing_low(lows, 4) == pytest.approx(9.0)


def test_trailing_stop_ratchets_up_after_breakeven():
    reg = default_regular()
    entry = 106.1 * 1.0005
    r = 106.0 - 103.5 * 0.99
    base = entry + 1.2 * r  # ~108.8
    reg[8] = (106.2, base + 0.1, 106.1, base)  # past 1R -> breakeven
    # bars 9..13: dip to a swing low at idx 11, confirmed at idx 13
    seq = [base + 0.5, base + 0.3, base - 0.2, base + 0.4, base + 0.8]
    for k, lo in zip(range(9, 14), seq):
        reg[k] = (lo + 0.3, lo + 0.6, lo, lo + 0.4)
    for k in range(14, N_REG_BARS):
        reg[k] = (base + 1.5, base + 1.7, base + 1.2, base + 1.5)
    reg[30] = (base + 1.5, base + 1.5, base - 1.0, base - 0.8)  # drops through trail
    res = run_single(reg)
    last = res.legs.iloc[-1]
    assert last["reason"] == "trail_stop"
    assert last["price"] == pytest.approx((base - 0.2 - 0.01) * (1 - 0.0005))


def test_report_exits_take_targets_and_trail_ema():
    reg = default_regular()
    for k in range(7, N_REG_BARS):
        px = 106.2 + 0.25 * (k - 7)  # steady climb to hit +1R and +2R
        reg[k] = (px - 0.1, px + 0.15, px - 0.15, px)
    res = run_single(reg, variant="report_exits")
    reasons = list(res.legs["reason"])
    assert reasons[:2] == ["target_1R", "target_2R"]
    assert res.trades.iloc[0]["pnl_net"] > 0


def test_max_concurrent_and_trades_per_day_limits():
    p = load_params("base_bot", overrides={"risk": {"max_concurrent_positions": 2}})
    feats = {}
    for k in range(4):
        intra, daily = make_symbol(gap_open=105.0 + 0.1 * k)
        feats[f"S{k}"] = features_for(intra, daily)
    res = run_backtest(feats, p)
    # all four signal at 10:05; only two can be open at once, largest gaps first
    first_wave = res.trades[res.trades["fill_time"].dt.strftime("%H:%M") == "10:05"]
    assert len(first_wave) == 2
    assert set(first_wave["symbol"]) == {"S3", "S2"}
    p5 = load_params("base_bot", overrides={"account": {"max_trades_per_day": 1}})
    assert len(run_backtest(feats, p5).trades) == 1
