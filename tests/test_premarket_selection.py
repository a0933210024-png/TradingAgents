"""Premarket selection: filing timing, catalyst flags, her long/short rules, top-N watchlist."""

import numpy as np
import pandas as pd

from daytrader.premarket.selection import classify, daily_watchlist, premarket_day, sec_catalysts

DAYS = pd.bdate_range("2024-03-04", periods=10)  # Mon 2024-03-04 ...


def ts(s):
    return pd.Timestamp(s, tz="America/New_York")


def test_filing_timing_maps_to_the_right_open():
    acc = pd.Series([ts("2024-03-04 16:05"),   # after close Mon -> Tue open
                     ts("2024-03-05 07:30"),   # before open Tue -> Tue
                     ts("2024-03-05 11:00"),   # during the session -> intraday, not premarket
                     ts("2024-03-09 10:00")])  # Saturday -> Mon 03-11
    day, intraday = premarket_day(acc, DAYS)
    assert list(day.dt.strftime("%m-%d")) == ["03-05", "03-05", "03-06", "03-11"]
    assert list(intraday) == [False, False, True, False]


def test_sec_flags_by_item_and_form():
    f = pd.DataFrame({
        "symbol": ["AAA", "AAA", "BBB", "CCC"],
        "form": ["8-K", "8-K", "424B5", "SC 13D"],
        "items": ["2.02,9.01", "5.02", "", ""],
        "accepted": [ts("2024-03-04 16:30"), ts("2024-03-05 08:00"), ts("2024-03-05 06:00"), ts("2024-03-05 09:00")],
    })
    flags = sec_catalysts(f, DAYS).set_index(["day", "symbol"])
    a = flags.loc[(pd.Timestamp("2024-03-05"), "AAA")]
    assert a["sec_results"] and a["sec_mgmt"] and not a["sec_offering"]
    assert flags.loc[(pd.Timestamp("2024-03-05"), "BBB"), "sec_offering"]
    assert flags.loc[(pd.Timestamp("2024-03-05"), "CCC"), "sec_activist"]


def cand(**kw):
    base = dict(date=pd.Timestamp("2024-03-05"), symbol="X", gap_pct=5.0, earnings=False, eps_surprise=np.nan,
                sec_results=False, sec_agreement=False, sec_news=False, sec_mgmt=False, sec_offering=False,
                sec_activist=False, above_sma200=True, above_sma50=True, open_above_20d_high=True,
                open_below_20d_low=False, run5_pct=2.0, sector_gap_pct=0.0, spy_gap_pct=0.2,
                spy_above_sma20=True, vix_prev=15.0, ret_o2c_long=1.0, ret_o2c_short=-1.2,
                ret_pullback_long=0.5, ret_bounce_short=np.nan)
    base.update(kw)
    return base


def test_her_rules_pick_the_side():
    rows = pd.DataFrame([
        cand(symbol="BEAT", earnings=True, eps_surprise=8.0),                     # A+ long
        cand(symbol="MISSUP", earnings=True, eps_surprise=-5.0),                  # up on bad news -> short
        cand(symbol="AIRRUN", run5_pct=15.0),                                     # gap on air after a run -> short
        cand(symbol="SYMP", sector_gap_pct=1.5),                                  # sector sympathy -> long
        cand(symbol="DNMISS", gap_pct=-6.0, earnings=True, eps_surprise=-3.0, above_sma50=False),
        cand(symbol="DIP", gap_pct=-4.0, spy_gap_pct=-1.5),                       # market dip, strong stock -> long
        cand(symbol="DNBEAT", gap_pct=-4.0, earnings=True, eps_surprise=2.0),     # sell the news -> no trade
    ])
    c = classify(rows).set_index("symbol")
    assert c.loc["BEAT", "side"] == 1 and "A+" in c.loc["BEAT", "bucket"]
    assert c.loc["MISSUP", "side"] == -1 and "trap" in c.loc["MISSUP", "bucket"]
    assert c.loc["AIRRUN", "side"] == -1 and "after a run" in c.loc["AIRRUN", "bucket"]
    assert c.loc["SYMP", "side"] == 1
    assert c.loc["DNMISS", "side"] == -1 and "weak chart" in c.loc["DNMISS", "bucket"]
    assert c.loc["DIP", "side"] == 1
    assert c.loc["DNBEAT", "side"] == 0
    assert c.loc["BEAT", "ret_open"] == 1.0 and c.loc["MISSUP", "ret_open"] == -1.2


def test_watchlist_keeps_top_n_by_score():
    rows = pd.DataFrame([cand(symbol=s, earnings=True, eps_surprise=e, gap_pct=g)
                         for s, e, g in [("A", 10.0, 4.0), ("B", 1.0, 9.0), ("C", 10.0, 6.0)]])
    c = classify(rows)
    w = daily_watchlist(c, top_n=2)
    assert list(w["symbol"]) == ["C", "A"]  # both scored higher than B; ties broken by the bigger gap
