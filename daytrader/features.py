"""Per-bar features for the Trend Join Long rules (no lookahead).

Every value attached to a 5-minute bar uses only information available when
that bar closes: prior-day daily data, today's premarket, and regular-session
bars up to and including the current one (HOD uses bars *before* it).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .params import Params

PRE_START_MIN = 4 * 60  # 04:00
REG_START_MIN = 9 * 60 + 30  # 09:30
REG_END_MIN = 16 * 60  # 16:00
BAR_MIN = 5
N_REG_BARS = (REG_END_MIN - REG_START_MIN) // BAR_MIN  # 78
RVOL_COLUMNS = {"time_of_day": "rvol_tod", "full_day": "rvol_full", "bar": "rvol_bar"}


def _minutes(index: pd.DatetimeIndex) -> np.ndarray:
    return np.asarray(index.hour * 60 + index.minute)


def _session_dates(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return index.tz_localize(None).normalize() if index.tz is not None else index.normalize()


def regular_session(intra: pd.DataFrame) -> pd.DataFrame:
    m = _minutes(intra.index)
    return intra[(m >= REG_START_MIN) & (m < REG_END_MIN)]


def volume_profile(intraday: dict[str, pd.DataFrame]) -> np.ndarray:
    """Median share of the day's regular-session volume traded by each bar's end.

    Pooled over every complete symbol-day. Used to turn a 14-day average daily
    volume into an "expected volume by this time of day" for RVOL.
    """
    curves = []
    for df in intraday.values():
        reg = regular_session(df)
        if reg.empty:
            continue
        idx = (_minutes(reg.index) - REG_START_MIN) // BAR_MIN
        dates = _session_dates(reg.index)
        vol = reg["Volume"].to_numpy(dtype=float)
        frame = pd.DataFrame({"d": dates, "i": idx, "v": vol})
        piv = frame.pivot_table(index="d", columns="i", values="v", aggfunc="sum")
        piv = piv.reindex(columns=range(N_REG_BARS))
        piv = piv[piv.notna().all(axis=1)]
        totals = piv.sum(axis=1)
        piv = piv[totals > 0]
        if piv.empty:
            continue
        curves.append(piv.cumsum(axis=1).div(piv.sum(axis=1), axis=0).to_numpy())
    if not curves:
        # flat fallback
        return np.linspace(1 / N_REG_BARS, 1.0, N_REG_BARS)
    allc = np.vstack(curves)
    prof = np.median(allc, axis=0)
    prof[-1] = 1.0
    return np.maximum.accumulate(prof)


def intraday_to_daily_volume_ratio(intra: pd.DataFrame, daily: pd.DataFrame) -> float:
    """Yahoo's 5m volume undercounts its daily volume; measure by how much."""
    reg = regular_session(intra)
    if reg.empty:
        return 1.0
    day_sum = reg["Volume"].groupby(_session_dates(reg.index)).sum()
    dv = daily["Volume"].reindex(day_sum.index)
    ratio = (day_sum / dv).replace([np.inf, -np.inf], np.nan).dropna()
    ratio = ratio[(ratio > 0.05) & (ratio < 2.0)]
    return float(ratio.median()) if len(ratio) else 1.0


def build_features(
    intra: pd.DataFrame,
    daily: pd.DataFrame,
    profile: np.ndarray,
    rvol_lookback_days: int = 14,
    vol_ratio: float | None = None,
) -> pd.DataFrame:
    """Return regular-session 5m bars with every column the rules need."""
    if intra.empty or daily.empty:
        return pd.DataFrame()
    intra = intra.sort_index()
    mins = _minutes(intra.index)
    dates = _session_dates(intra.index)

    pre_mask = (mins >= PRE_START_MIN) & (mins < REG_START_MIN)
    pmh = intra.loc[pre_mask, "High"].groupby(dates[pre_mask]).max()
    pml = intra.loc[pre_mask, "Low"].groupby(dates[pre_mask]).min()

    reg_mask = (mins >= REG_START_MIN) & (mins < REG_END_MIN)
    reg = intra.loc[reg_mask, ["Open", "High", "Low", "Close", "Volume"]].copy()
    reg["date"] = dates[reg_mask]
    reg["bar_idx"] = (mins[reg_mask] - REG_START_MIN) // BAR_MIN
    g = reg.groupby("date", sort=False)
    reg["n_bars"] = g["Close"].transform("size")
    reg["first_idx"] = g["bar_idx"].transform("min")
    reg["open_today"] = g["Open"].transform("first")
    reg["hod_prev"] = g["High"].cummax()
    reg["hod_prev"] = reg.groupby("date", sort=False)["hod_prev"].shift(1)
    reg["lod"] = g["Low"].cummin()
    reg["lod_prev"] = reg.groupby("date", sort=False)["lod"].shift(1)
    reg["hod"] = g["High"].cummax()
    reg["cumvol"] = g["Volume"].cumsum()
    reg["pmh"] = reg["date"].map(pmh)
    reg["pml"] = reg["date"].map(pml)
    # regular-session VWAP (typical price), resets at 09:30
    pv = (reg["High"] + reg["Low"] + reg["Close"]) / 3.0 * reg["Volume"]
    reg["vwap"] = pv.groupby(reg["date"], sort=False).cumsum() / reg["cumvol"].replace(0, np.nan)
    # opening range = first 30 minutes (09:30-10:00), known from the 09:55 bar's close on
    first6 = reg["bar_idx"] < 6
    reg["or_high"] = reg["date"].map(reg.loc[first6, "High"].groupby(reg.loc[first6, "date"]).max())
    reg["or_low"] = reg["date"].map(reg.loc[first6, "Low"].groupby(reg.loc[first6, "date"]).min())
    reg.loc[reg["bar_idx"] < 5, ["or_high", "or_low"]] = np.nan

    # prior trading day's daily values
    dly = daily.sort_index()
    ctx = pd.DataFrame(
        {
            "pdh": dly["High"],
            "pdl": dly["Low"],
            "prev_close": dly["Close"],
            "prev2_close": dly["Close"].shift(1),
            "sma200": dly["Close"].rolling(200, min_periods=200).mean(),
            "sma50": dly["Close"].rolling(50, min_periods=50).mean(),
            "sma20": dly["Close"].rolling(20, min_periods=20).mean(),
            "adv": dly["Volume"].rolling(rvol_lookback_days, min_periods=rvol_lookback_days).mean(),
            "daily_close_same_day": dly["Close"],
        }
    )
    days = pd.DatetimeIndex(sorted(reg["date"].unique()))
    pos = ctx.index.searchsorted(days, side="left") - 1
    prior_cols = ["pdh", "pdl", "prev_close", "prev2_close", "sma200", "sma50", "sma20", "adv"]
    prior = ctx.iloc[np.clip(pos, 0, None)][prior_cols].copy()
    prior.index = days
    prior.loc[pos < 0] = np.nan
    prior_date = pd.Series(ctx.index[np.clip(pos, 0, None)], index=days)
    stale = (days - pd.DatetimeIndex(prior_date.values)) > pd.Timedelta(days=6)
    prior.loc[stale] = np.nan
    reg = reg.join(prior, on="date")

    # data sanity: today's last 5m close should match Yahoo's daily close
    last_close = g["Close"].last()
    same_day = ctx["daily_close_same_day"].reindex(last_close.index)
    good = ((last_close / same_day - 1).abs() < 0.02) | same_day.isna()
    reg["data_ok"] = reg["date"].map(good).fillna(False).astype(bool)
    reg["complete_day"] = (reg["n_bars"] == N_REG_BARS) & (reg["first_idx"] == 0) & reg["data_ok"]

    reg["gap_open"] = reg["open_today"] / reg["prev_close"] - 1.0
    # SEC Rule 201 short-sale restriction: a 10% drop vs the prior close triggers it for
    # the rest of the day and the next day (shorts may then only sell above the bid).
    reg["ssr_active"] = (reg["pdl"] <= 0.9 * reg["prev2_close"]) | (reg["lod"] <= 0.9 * reg["prev_close"])
    reg["chg"] = reg["Close"] / reg["prev_close"] - 1.0

    if vol_ratio is None:
        vol_ratio = intraday_to_daily_volume_ratio(intra, daily)
    adv_intraday = reg["adv"] * vol_ratio
    frac = np.asarray(profile)[reg["bar_idx"].to_numpy()]
    reg["rvol_tod"] = reg["cumvol"] / (adv_intraday * frac)
    reg["rvol_full"] = reg["cumvol"] / adv_intraday
    # Pine-style: this 5m bar's volume vs the average of the last 14 bars (incl. this one)
    reg["rvol_bar"] = reg["Volume"] / reg["Volume"].rolling(14, min_periods=14).mean()
    reg["ema21"] = reg["Close"].ewm(span=21, adjust=False).mean()
    reg["end_min"] = REG_START_MIN + reg["bar_idx"] * BAR_MIN + BAR_MIN
    return reg


def entry_signals(feat: pd.DataFrame, p: Params) -> pd.Series:
    """True on bars whose close satisfies every entry rule (decision at bar end)."""
    if feat.empty:
        return pd.Series(dtype=bool)
    c = feat["Close"]
    earliest = p.earliest_entry.hour * 60 + p.earliest_entry.minute
    latest = p.latest_entry.hour * 60 + p.latest_entry.minute
    ok = feat["complete_day"] & (feat["end_min"] >= earliest) & (feat["end_min"] <= latest)
    ok &= c >= p.min_price
    if p.d1_above_pdh:
        ok &= c > feat["pdh"]
    if p.d2_prev_close_above_sma200:
        ok &= feat["prev_close"] > feat["sma200"]
    if p.d3_min_gap_pct is not None:
        gap = feat["gap_open"] if p.gap_mode == "open" else feat["chg"]
        ok &= gap * 100.0 >= p.d3_min_gap_pct
    if p.i1_above_pmh:
        ok &= c > feat["pmh"]
    if p.i2_above_hod:
        ok &= c > feat["hod_prev"]
    if p.i3_rvol_min is not None:
        rv = feat[RVOL_COLUMNS[p.rvol_mode]]
        ok &= rv >= p.i3_rvol_min
    return ok.fillna(False).astype(bool)
