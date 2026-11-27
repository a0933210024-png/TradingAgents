"""Unit tests for the short side and the long/short playbook (synthetic bars)."""

import math

import numpy as np
import pandas as pd
import pytest

from daytrader.engine import Simulator, run_backtest
from daytrader.features import N_REG_BARS, build_features
from daytrader.params import load_params
from daytrader.setups import SetupConfig, load_playbook, market_regime_up, setup_arrays

TZ = "America/New_York"
FLAT_PROFILE = np.linspace(1 / N_REG_BARS, 1.0, N_REG_BARS)
SLIP = 0.0005


def long_template():
    """The long test day from test_daytrader_tjl (opens 105, LOD 103.5, breaks HOD at 10:00)."""
    bars = [(105.0, 105.8, 104.5, 105.0), (105.0, 105.2, 103.5, 104.0)]
    bars += [(104.0, 104.8, 103.8, 104.5)] * 4
    bars += [(104.6, 106.2, 104.6, 106.0)]
    bars += [(106.1, 106.3, 106.0, 106.2)] * (N_REG_BARS - 7)
    return bars


def mirror(bars):
    """Reflect a day around 100: highs become lows, a breakout becomes a breakdown."""
    return [(200 - o, 200 - l, 200 - h, 200 - c) for o, h, l, c in bars]


def make_day(reg, day="2026-03-10", pm_low=96.0, pm_high=97.5, prev_close=100.0,
             prev_high=101.0, prev_low=99.0, trend="down", bar_volume=3000, adv=78_000,
             prev2_close=None):
    day_ts = pd.Timestamp(day)
    pre_idx = pd.date_range(f"{day} 04:00", f"{day} 09:25", freq="5min", tz=TZ)
    pre = pd.DataFrame({"Open": pm_low + 0.5, "High": pm_high, "Low": pm_low + 0.5,
                        "Close": pm_low + 0.5, "Volume": 0}, index=pre_idx)
    pre.iloc[10, pre.columns.get_loc("Low")] = pm_low
    reg_idx = pd.date_range(f"{day} 09:30", f"{day} 15:55", freq="5min", tz=TZ)
    o, h, l, c = (np.array(x, dtype=float) for x in zip(*reg))
    regular = pd.DataFrame({"Open": o, "High": h, "Low": l, "Close": c, "Volume": bar_volume}, index=reg_idx)
    days = pd.bdate_range(end=day_ts - pd.Timedelta(days=1), periods=220)
    start = 120.0 if trend == "down" else 80.0
    closes = np.linspace(start, prev_close, 220)
    daily = pd.DataFrame({"Open": closes, "High": closes + 1, "Low": closes - 1,
                          "Close": closes, "Volume": adv}, index=days)
    daily.iloc[-1, daily.columns.get_loc("High")] = prev_high
    daily.iloc[-1, daily.columns.get_loc("Low")] = prev_low
    if prev2_close is not None:
        daily.iloc[-2, daily.columns.get_loc("Close")] = prev2_close
    daily.loc[day_ts] = [o[0], h.max(), l.min(), c[-1], adv]
    return pd.concat([pre, regular]), daily


def feats(intra, daily):
    return build_features(intra, daily, FLAT_PROFILE, 14, vol_ratio=1.0)


S1 = SetupConfig(id="S1", type="tjs", side=-1, trend_filter="below_sma200", rvol_min=2.0, block_on_ssr=True)


def run_s1(reg, **day_kwargs):
    intra, daily = make_day(reg, **day_kwargs)
    return run_backtest({"TEST": feats(intra, daily)}, load_params("base_bot"), setups=[S1])


# ---------------------------------------------------------------------------
def test_swing_high_needs_two_bars_after():
    highs = np.full(N_REG_BARS, np.nan)
    highs[:6] = [10, 10.5, 11.0, 10.4, 10.2, 10.1]
    assert Simulator.newest_swing_high(highs, 3) is None
    assert Simulator.newest_swing_high(highs, 4) == pytest.approx(11.0)


def test_short_entry_mirrors_long():
    res = run_s1(mirror(long_template()))
    t = res.trades.iloc[0]
    assert t["side"] == "short" and t["setup"] == "S1"
    assert t["fill_time"].strftime("%H:%M") == "10:05"
    assert t["entry"] == pytest.approx(93.9 * (1 - SLIP))  # short sale fills below the open
    assert t["initial_stop"] == pytest.approx(96.5 * 1.01)  # HOD + 1%
    r = 96.5 * 1.01 - 94.0
    assert t["qty"] == min(math.floor(250 / r), math.floor(2500 / 94.0)) == 26
    assert t["exit_reason"] == "eod"
    cover = 93.8 * (1 + SLIP)  # buy to cover pays up
    assert res.legs.iloc[0]["price"] == pytest.approx(cover)
    assert t["pnl_gross"] == pytest.approx((t["entry"] - cover) * 26)


def test_short_stop_out_when_price_rallies():
    reg = mirror(long_template())
    reg[9] = (94.0, 99.0, 93.9, 98.5)  # squeezes through HOD+1% = 97.465
    res = run_s1(reg)
    t = res.trades.iloc[0]
    assert t["exit_reason"] == "stop"
    assert res.legs.iloc[0]["price"] == pytest.approx(96.5 * 1.01 * (1 + SLIP))
    assert t["pnl_net"] < 0


def test_short_partial_then_stop_at_entry_plus_1pct():
    reg = mirror(long_template())
    entry = 93.9 * (1 - SLIP)
    r = 96.5 * 1.01 - 94.0
    tc = entry - 0.85 * r  # between 0.75R and 1R in our favour
    reg[8] = (93.8, 93.9, tc - 0.1, tc)
    for k in range(9, N_REG_BARS):
        reg[k] = (tc, tc + 0.1, tc - 0.1, tc)
    reg[20] = (tc, entry * 1.01 + 1.0, tc, entry * 1.01 + 0.5)  # rallies through entry+1%
    res = run_s1(reg)
    legs = res.legs
    assert list(legs["reason"]) == ["partial_0.75R", "stop_after_partial"]
    assert legs.iloc[0]["qty"] == math.ceil(26 / 3)
    assert legs.iloc[1]["price"] == pytest.approx(entry * 1.01 * (1 + SLIP))


def test_ssr_blocks_breakdown_shorts():
    reg = mirror(long_template())
    # same day, but yesterday's low (99) was >10% below the close two days ago (112):
    # SSR carries over into today
    res = run_s1(reg, prev2_close=112.0)
    assert res.trades.empty
    s1_free = SetupConfig(id="S1", type="tjs", side=-1, trend_filter="below_sma200", rvol_min=2.0, block_on_ssr=False)
    intra, daily = make_day(reg, prev2_close=112.0)
    res2 = run_backtest({"TEST": feats(intra, daily)}, load_params("base_bot"), setups=[s1_free])
    assert len(res2.trades) == 1


def test_s1_trend_filter():
    reg = mirror(long_template())
    intra, daily = make_day(reg, trend="up")  # prior close above SMA200
    f = feats(intra, daily)
    sig, _ = setup_arrays(f, S1, load_params("base_bot"))
    assert not sig.any()
    sig2, _ = setup_arrays(f, SetupConfig(id="S1n", type="tjs", side=-1, trend_filter="none", rvol_min=2.0), load_params("base_bot"))
    assert sig2.any()


def vwap_reject_day():
    """Gap down to 95, fades to ~93.7, bounces into VWAP at 10:00 and closes red below it."""
    bars = [(95.0, 95.5, 94.0, 94.5), (94.5, 94.6, 93.8, 94.0), (94.0, 94.2, 93.6, 93.8),
            (93.8, 94.0, 93.5, 93.7), (93.7, 93.9, 93.4, 93.6), (93.6, 93.8, 93.3, 93.5)]
    bars += [(94.0, 94.4, 93.6, 93.7)]  # 10:00 bar: tests VWAP (~93.9) and closes red below
    bars += [(93.6, 93.7, 93.4, 93.5)] * (N_REG_BARS - 7)
    return bars


def test_vwap_rejection_short_triggers_on_red_close_below_vwap():
    intra, daily = make_day(vwap_reject_day(), pm_low=95.5, pm_high=96.0)
    f = feats(intra, daily)
    assert f.iloc[6]["High"] >= f.iloc[6]["vwap"] > f.iloc[6]["Close"]
    s2 = SetupConfig(id="S2", type="vwap_short", side=-1, require_gap_hold=True, window=("10:05", "14:00"), stop_buffer_pct=0.2)
    res = run_backtest({"TEST": f}, load_params("base_bot"), setups=[s2])
    t = res.trades.iloc[0]
    assert t["setup"] == "S2" and t["side"] == "short"
    assert t["fill_time"].strftime("%H:%M") == "10:05"
    assert t["initial_stop"] == pytest.approx(max(94.4, 93.8) * 1.002)


def test_playbook_loads_and_combines_long_and_short():
    pb = load_playbook(portfolio="all")
    assert [s.id for s in pb.setups][:2] == ["L1_trend_join_long", "L2_vwap_hold_long"]
    assert {s.side for s in pb.setups} == {1, -1}
    v = load_playbook(portfolio="all", variant="s1_no_trend_filter")
    assert next(s for s in v.setups if s.id == "S1_trend_join_short").trend_filter == "none"
    assert load_playbook(portfolio="all", variant="spy_regime_switch").regime == "spy_sma20_switch"
    # one long day + one short day in the same account
    li, ld = make_day(long_template(), pm_low=103.0, pm_high=104.0, prev_close=100.0, prev_high=101.0,
                      prev_low=98.0, trend="up")
    si, sd = make_day(mirror(long_template()))
    res = run_backtest({"LONG": feats(li, ld), "SHORT": feats(si, sd)}, load_params("base_bot"), setups=pb.setups)
    assert set(res.trades["side"]) == {"long", "short"}


def test_market_regime_uses_yesterday():
    idx = pd.bdate_range("2026-01-01", periods=30)
    spy = pd.DataFrame({"Close": np.r_[np.linspace(100, 120, 25), [90, 90, 90, 90, 90]]}, index=idx)
    up = market_regime_up(spy, ma=20)
    assert bool(up.iloc[25]) is True  # day 25 uses day 24's close (still above)
    assert bool(up.iloc[26]) is False  # day 26 sees the drop on day 25
