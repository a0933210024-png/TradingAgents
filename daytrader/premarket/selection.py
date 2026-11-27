"""Premarket stock selection and long/short bias, the way Humbled Trader builds her watchlist.

For every trading day and every stock that gaps >= 3% at the open we collect
what she looks at before the bell (all known by 09:30 ET):

* catalyst - earnings (Yahoo earnings calendar + EPS surprise) and company
  filings from SEC EDGAR accepted between yesterday's close and the open
  (8-K items: 2.02 results, 1.01 agreements, 7.01/8.01 news, 5.02 management,
  3.02 / 424B / S-3 offerings, SC 13D activist stakes)
* daily chart - trend (200/50-day averages), gap over the 20-day high / under the
  20-day low, how far it already ran in the prior 5 days, ADR
* market - SPY gap and trend, VIX, whether the stock's sector ETF gapped too

Then her playbook (articles: gap strategies, gap up/gap down, premarket analyst,
buy the dip, penny stock psychology) turns that into LONG / SHORT / no trade,
and a confluence score ranks the candidates so only the best 1-2 are traded.

Outcomes are measured on daily bars (open, high, low, close), so execution is
simplified: buy/short at the open and exit at the close, or wait for a
pullback / bounce of half an ADR and exit at the close, or hold longs one more day.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..swing.rules import Features, Panel

GAP_MIN = 3.0
NY = "America/New_York"


# --------------------------------------------------------------------------- catalysts
def premarket_day(accepted: pd.Series, days: pd.DatetimeIndex) -> tuple[pd.Series, pd.Series]:
    """Trading day whose open first sees each filing, and whether it was filed during market hours."""
    t = accepted.dt.tz_convert(NY)
    local_day = t.dt.tz_localize(None).dt.normalize()
    minutes = t.dt.hour * 60 + t.dt.minute
    pos = days.searchsorted(local_day.to_numpy(), side="left")
    pos = np.clip(pos, 0, len(days) - 1)
    is_trading = days[pos] == local_day.to_numpy()
    after_close = minutes >= 16 * 60
    intraday = is_trading & (minutes >= 9 * 60 + 30) & ~after_close
    # after the close (or during the session) of a trading day -> next session's open
    nxt = pos + ((is_trading & (after_close | intraday)).astype(int)).to_numpy()
    nxt = np.clip(nxt, 0, len(days) - 1)
    return pd.Series(days[nxt], index=accepted.index), pd.Series(intraday.to_numpy(), index=accepted.index)


def sec_catalysts(filings: pd.DataFrame, days: pd.DatetimeIndex) -> pd.DataFrame:
    """One row per (day, symbol) with premarket filing flags."""
    if filings.empty:
        return pd.DataFrame(columns=["day", "symbol"])
    f = filings.dropna(subset=["accepted"]).copy()
    f["day"], f["intraday"] = premarket_day(f["accepted"], days)
    f = f[~f["intraday"]]
    items = f["items"].fillna("").astype(str)
    form = f["form"].astype(str)
    is8k = form.str.startswith("8-K")
    flags = pd.DataFrame({
        "day": f["day"], "symbol": f["symbol"],
        "sec_results": is8k & items.str.contains("2.02", regex=False),
        "sec_agreement": is8k & (items.str.contains("1.01", regex=False) | items.str.contains("2.01", regex=False)),
        "sec_news": is8k & (items.str.contains("7.01", regex=False) | items.str.contains("8.01", regex=False)),
        "sec_mgmt": is8k & items.str.contains("5.02", regex=False),
        "sec_offering": (is8k & items.str.contains("3.02", regex=False)) | form.str.startswith(("424B5", "S-3", "S-1")),
        "sec_activist": form.str.startswith("SC 13D"),
    })
    return flags.groupby(["day", "symbol"], as_index=False).any()


# --------------------------------------------------------------------------- candidates
def build_candidates(p: Panel, f: Features, members: pd.DataFrame, earnings: pd.DataFrame,
                     sec: pd.DataFrame, market: dict[str, pd.Series], sector_gap: pd.DataFrame,
                     start: str = "2010-01-01", cost_bps: float = 10.0) -> pd.DataFrame:
    gap = f.gap_pct
    mask = (gap.abs() >= GAP_MIN) & members & (f.prev_close >= 5) & (f.dollar_vol20_prev_m >= 20)
    mask = mask.loc[start:]
    stacked = mask.stack()
    idx = stacked[stacked].index  # (date, symbol)
    if len(idx) == 0:
        return pd.DataFrame()

    def col(df: pd.DataFrame) -> np.ndarray:
        return df.stack(future_stack=True).reindex(idx).to_numpy()

    c = pd.DataFrame(index=idx)
    c.index.names = ["date", "symbol"]
    c["gap_pct"] = col(gap)
    o, h, l, cl = col(p.open), col(p.high), col(p.low), col(p.close)
    c["open"], c["high"], c["low"], c["close"] = o, h, l, cl
    c["next_close"] = col(p.close.shift(-1))
    c["close_5d"] = col(p.close.shift(-5))
    c["prev_close"] = col(f.prev_close)
    sma50_prev = p.close.rolling(50, min_periods=50).mean().shift(1)
    c["above_sma200"] = c["prev_close"] > col(f.sma200_prev)
    c["above_sma50"] = c["prev_close"] > col(sma50_prev)
    c["open_above_20d_high"] = o > col(f.high20_prev)
    c["open_below_20d_low"] = o < col(p.low.rolling(20, min_periods=20).min().shift(1))
    c["run5_pct"] = col(p.close.shift(1) / p.close.shift(6) - 1) * 100
    c["adr_pct"] = col(f.adr20_prev)
    # catalysts
    c["earnings"] = col(f.earnings_day).astype(bool)
    c["eps_surprise"] = col(f.eps_surprise)
    sec_idx = sec.set_index(["day", "symbol"]) if not sec.empty else pd.DataFrame()
    for k in ["sec_results", "sec_agreement", "sec_news", "sec_mgmt", "sec_offering", "sec_activist"]:
        c[k] = sec_idx[k].reindex(idx).fillna(False).astype(bool).to_numpy() if not sec.empty else False
    c["earnings"] |= c["sec_results"]
    # market and sector
    dates = idx.get_level_values(0)
    for k, s in market.items():
        c[k] = s.reindex(dates).to_numpy()
    c["sector_gap_pct"] = sector_gap.stack(future_stack=True).reindex(idx).to_numpy()
    c = c.reset_index()

    # outcomes after costs (% of entry), long = +1, short = -1 decided later
    cost = 2 * cost_bps / 100
    c["ret_o2c_long"] = (c["close"] / c["open"] - 1) * 100 - cost
    c["ret_o2c_short"] = (c["open"] / c["close"] - 1) * 100 - cost
    half = c["adr_pct"] / 200  # half an ADR
    buy_px = c["open"] * (1 - half)
    sell_px = c["open"] * (1 + half)
    c["pullback_fill"] = c["low"] <= buy_px
    c["bounce_fill"] = c["high"] >= sell_px
    c["ret_pullback_long"] = np.where(c["pullback_fill"], (c["close"] / buy_px - 1) * 100 - cost, np.nan)
    c["ret_bounce_short"] = np.where(c["bounce_fill"], (sell_px / c["close"] - 1) * 100 - cost, np.nan)
    c["ret_hold1_long"] = (c["next_close"] / c["open"] - 1) * 100 - cost
    c["ret_hold5_long"] = (c["close_5d"] / c["open"] - 1) * 100 - cost
    return c


# --------------------------------------------------------------------------- her playbook
def classify(c: pd.DataFrame) -> pd.DataFrame:
    """Bias per candidate: bucket name, side (+1 long, -1 short, 0 no trade) and confluence score."""
    c = c.copy()
    up = c["gap_pct"] > 0
    beat = c["earnings"] & (c["eps_surprise"].fillna(0) >= 0)
    miss = c["earnings"] & (c["eps_surprise"] < 0)
    pos_news = c["sec_agreement"] | c["sec_news"] | c["sec_activist"]
    neg_news = c["sec_offering"] | c["sec_mgmt"]
    any_cat = c["earnings"] | pos_news | neg_news
    sector_up = c["sector_gap_pct"] >= 1.0
    sector_dn = c["sector_gap_pct"] <= -1.0
    extended_up = c["run5_pct"] >= 10
    market_dip = c["spy_gap_pct"] <= -1.0

    bucket = np.full(len(c), "", dtype=object)
    side = np.zeros(len(c), dtype=int)

    def put(cond, name, s):
        nonlocal bucket, side
        m = cond & (bucket == "")
        bucket = np.where(m, name, bucket)
        side = np.where(m, s, side)

    # gap ups
    put(up & (miss | c["sec_offering"]), "UP on bad news (trap) -> short", -1)
    put(up & (beat | pos_news) & c["above_sma200"] & c["open_above_20d_high"] & ~extended_up,
        "UP catalyst + gap over resistance (A+) -> long", 1)
    put(up & (beat | pos_news), "UP catalyst, weaker chart -> long", 1)
    put(up & ~any_cat & sector_up, "UP sector sympathy -> long", 1)
    put(up & ~any_cat & extended_up, "UP on air after a run -> short", -1)
    put(up & ~any_cat, "UP on air -> short", -1)
    # gap downs
    put(~up & (miss | neg_news) & ~c["above_sma50"], "DOWN bad news, weak chart -> short", -1)
    put(~up & (miss | neg_news), "DOWN bad news, strong chart -> short", -1)
    put(~up & beat, "DOWN on a beat (sell the news) -> no trade", 0)
    put(~up & ~any_cat & market_dip & c["above_sma200"], "DOWN with the market, strong stock -> long dip", 1)
    put(~up & ~any_cat & sector_dn, "DOWN sector sympathy -> short", -1)
    put(~up & ~any_cat, "DOWN on air -> short", -1)
    put(~up, "DOWN other catalyst -> no trade", 0)
    put(up, "UP other -> no trade", 0)
    c["bucket"], c["side"] = bucket, side

    # confluence score (her premarket analyst: catalyst + chart + market agree)
    long_s = (
        2 * (beat & (c["eps_surprise"] >= 5)) + 1 * (beat | pos_news) + c["above_sma50"].astype(int)
        + c["open_above_20d_high"].astype(int) + (~extended_up).astype(int)
        + (c["spy_above_sma20"] == True).astype(int) + (c["spy_gap_pct"] >= 0).astype(int)  # noqa: E712
    )
    short_s = (
        2 * (miss | c["sec_offering"]) + 1 * (~any_cat) + (~c["above_sma50"]).astype(int)
        + (c["open_below_20d_low"] | extended_up).astype(int)
        + (c["spy_above_sma20"] == False).astype(int) + (c["vix_prev"] >= 20).astype(int)  # noqa: E712
    )
    c["score"] = np.where(c["side"] == 1, long_s, np.where(c["side"] == -1, short_s, 0))
    c["ret_open"] = np.where(c["side"] == 1, c["ret_o2c_long"], np.where(c["side"] == -1, c["ret_o2c_short"], np.nan))
    c["ret_wait"] = np.where(c["side"] == 1, c["ret_pullback_long"], np.where(c["side"] == -1, c["ret_bounce_short"], np.nan))
    return c


def daily_watchlist(c: pd.DataFrame, top_n: int = 2, min_score: int = 0, ret_col: str = "ret_open") -> pd.DataFrame:
    """Trade only the top-N names each day (she focuses on 1-2), equal weight."""
    t = c[(c["side"] != 0) & (c["score"] >= min_score)].copy()
    t["abs_gap"] = t["gap_pct"].abs()
    t = t.sort_values(["date", "score", "abs_gap"], ascending=[True, False, False])
    t = t.groupby("date").head(top_n)
    return t[t[ret_col].notna()]
