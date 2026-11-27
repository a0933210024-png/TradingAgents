"""Audit TradingView backtest trades the way Humbled Trader audits her own P&L.

Adds information that was known before each entry (from Yahoo daily bars and
historical earnings dates) and shows where the strategy makes or loses money:
volatility (ADR), earnings catalyst, gap size, breakout above the 20-day range,
prior run, market regime, entry time. Also looks at favorable/adverse excursion
to see whether exits give back profits.

Usage:
    python -m daytrader.tv_diagnose research/tv_exports [--chart-tz America/Los_Angeles]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .metrics import profit_factor
from .tv_import import read_tv_trades, stitch_positions

CACHE = Path(__file__).resolve().parent / ".cache" / "daily_long"
NY = "America/New_York"


def daily_history(symbols: list[str], start: str = "2019-06-01") -> dict[str, pd.DataFrame]:
    import yfinance as yf

    CACHE.mkdir(parents=True, exist_ok=True)
    out = {}
    for s in symbols:
        path = CACHE / f"{s}.pkl"
        if path.exists():
            out[s] = pd.read_pickle(path)
            continue
        df = yf.download(s, start=start, interval="1d", auto_adjust=False, progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
        df.to_pickle(path)
        out[s] = df
    return out


def earnings_reaction_days(symbols: list[str]) -> pd.DataFrame:
    """Trading day on which each earnings report first hits the regular session."""
    import yfinance as yf

    path = CACHE / "earnings.pkl"
    if path.exists():
        cached = pd.read_pickle(path)
        if set(symbols) <= set(cached["symbol"]):
            return cached
    rows = []
    for s in symbols:
        try:
            e = yf.Ticker(s).get_earnings_dates(limit=60)
        except Exception as exc:  # network / scraping issues
            print(f"  earnings dates unavailable for {s}: {exc}")
            continue
        for ts, r in e.iterrows():
            ts = pd.Timestamp(ts).tz_convert(NY)
            day = ts.tz_localize(None).normalize()
            after_close = ts.hour >= 12  # reports at 16:00 move the next session
            rows.append({"symbol": s, "report_time": ts, "day": day, "after_close": after_close,
                         "surprise_pct": r.get("Surprise(%)")})
    df = pd.DataFrame(rows)
    CACHE.mkdir(parents=True, exist_ok=True)
    df.to_pickle(path)
    return df


def add_features(pos: pd.DataFrame, chart_tz: str) -> pd.DataFrame:
    pos = pos.copy()
    t = pd.to_datetime(pos["entry_time"])
    pos["entry_ny"] = t.dt.tz_localize(chart_tz).dt.tz_convert(NY)
    pos["date"] = pos["entry_ny"].dt.tz_localize(None).dt.normalize()
    pos["entry_hhmm"] = pos["entry_ny"].dt.strftime("%H:%M")
    symbols = sorted(pos["symbol"].unique())
    daily = daily_history(symbols + ["SPY"])
    earn = earnings_reaction_days(symbols)

    feats = []
    for _, r in pos.iterrows():
        d = daily[r["symbol"]]
        i = d.index.searchsorted(r["date"])
        if i >= len(d) or d.index[i] != r["date"] or i < 60:
            feats.append({})
            continue
        prev = d.iloc[i - 1]
        hist = d.iloc[i - 20 : i]
        f = {
            "gap_pct": (d["Open"].iloc[i] / prev["Close"] - 1) * 100,
            "adr20_pct": ((hist["High"] - hist["Low"]) / hist["Close"]).mean() * 100,
            "dollar_vol_m": (hist["Close"] * hist["Volume"]).mean() / 1e6,
            "above_sma50": prev["Close"] > d["Close"].iloc[i - 50 : i].mean(),
            "open_above_20d_high": d["Open"].iloc[i] > hist["High"].max(),
            "open_below_20d_low": d["Open"].iloc[i] < hist["Low"].min(),
            "run5_pct": (prev["Close"] / d["Close"].iloc[i - 6] - 1) * 100,
        }
        # earnings: the report first trades in this session
        e = earn[earn["symbol"] == r["symbol"]]
        same = e[(~e["after_close"]) & (e["day"] == r["date"])]
        prev_day = d.index[i - 1]
        after = e[(e["after_close"]) & (e["day"] == prev_day)]
        hit = pd.concat([same, after])
        f["earnings_day"] = not hit.empty
        f["eps_surprise_pct"] = float(hit["surprise_pct"].iloc[0]) if not hit.empty else np.nan
        spy = daily["SPY"]
        j = spy.index.searchsorted(r["date"])
        if j < len(spy) and spy.index[j] == r["date"] and j >= 50:
            f["spy_above_sma20"] = spy["Close"].iloc[j - 1] > spy["Close"].iloc[j - 20 : j].mean()
            f["spy_gap_pct"] = (spy["Open"].iloc[j] / spy["Close"].iloc[j - 1] - 1) * 100
        feats.append(f)
    return pd.concat([pos.reset_index(drop=True), pd.DataFrame(feats)], axis=1)


def stats(df: pd.DataFrame) -> pd.Series:
    return pd.Series(
        {
            "positions": len(df),
            "win_%": (df["pnl"] > 0).mean() * 100 if len(df) else np.nan,
            "PF": profit_factor(df["pnl"]) if len(df) else np.nan,
            "net_$": df["pnl"].sum(),
            "avg_$": df["pnl"].mean() if len(df) else np.nan,
        }
    )


def bucket_table(df: pd.DataFrame, key, label: str) -> pd.DataFrame:
    t = df.groupby(key, observed=True).apply(stats, include_groups=False)
    t.index.name = label
    return t


def excursions(folder: Path) -> pd.DataFrame:
    """Per exit fill: favorable/adverse excursion vs final P&L (single-exit positions only)."""
    rows = []
    for p in sorted(folder.glob("*.csv")):
        if p.stem.lower() in ("summary", "combined_positions"):
            continue
        raw = pd.read_csv(p)
        if "Favorable excursion %" not in raw.columns:
            continue
        ex = raw[raw["Type"].str.lower().str.startswith("exit")].copy()
        ent = raw[raw["Type"].str.lower().str.startswith("entry")].set_index("Trade number")
        ex["setup"] = ex["Trade number"].map(ent["Signal"]).astype(str).str.split().str[0]
        ex["symbol"] = p.stem.upper()
        rows.append(ex)
    if not rows:
        return pd.DataFrame()
    df = pd.concat(rows, ignore_index=True)
    return df.rename(columns={"Favorable excursion %": "mfe_pct", "Adverse excursion %": "mae_pct",
                              "Return %": "ret_pct", "Signal": "exit_signal"})


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--chart-tz", default="America/Los_Angeles")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    folder = Path(args.folder)
    files = sorted(p for p in folder.glob("*.csv") if p.stem.lower() not in ("summary", "combined_positions"))
    pos = stitch_positions(pd.concat([read_tv_trades(p) for p in files], ignore_index=True))
    df = add_features(pos, args.chart_tz)
    df.to_csv(folder / "positions_with_features.csv", index=False)

    long = df["side"] == "long"
    tables = {
        "overall": stats(df).to_frame("all").T,
        "setup": bucket_table(df, "setup", "setup"),
        "ADR(20) of the stock": bucket_table(df, pd.cut(df["adr20_pct"], [0, 2.5, 3.5, 4.5, 100], labels=["<2.5%", "2.5-3.5%", "3.5-4.5%", ">=4.5%"]), "adr20"),
        "earnings day (catalyst) by side": bucket_table(df, [df["side"], df["earnings_day"]], "side, earnings_day"),
        "earnings day by setup": bucket_table(df, [df["setup"], df["earnings_day"]], "setup, earnings_day"),
        "opening gap size (abs)": bucket_table(df, pd.cut(df["gap_pct"].abs(), [0, 4, 6, 10, 100], labels=["3-4%", "4-6%", "6-10%", ">=10%"]), "abs gap"),
        "gap breaks the 20-day range (longs: above high, shorts: below low)": bucket_table(
            df, np.where(long, df["open_above_20d_high"], df["open_below_20d_low"]), "breakaway gap"),
        "prior 5-day run (longs)": bucket_table(df[long], pd.cut(df.loc[long, "run5_pct"], [-100, 0, 5, 15, 1000], labels=["down", "0-5%", "5-15%", ">15%"]), "run5"),
        "prior 5-day run (shorts)": bucket_table(df[~long], pd.cut(df.loc[~long, "run5_pct"], [-1000, -15, -5, 0, 1000], labels=["<-15%", "-15..-5%", "-5..0%", "up"]), "run5"),
        "SPY above 20-day average (prior close) by side": bucket_table(df, [df["side"], df["spy_above_sma20"]], "side, spy_up"),
        "entry time (NY)": bucket_table(df, pd.cut(df["entry_ny"].dt.hour * 60 + df["entry_ny"].dt.minute, [0, 630, 660, 720, 780, 1000], labels=["10:00-10:30", "10:30-11:00", "11:00-12:00", "12:00-13:00", ">=13:00"], right=False), "entry"),
        "symbol": bucket_table(df, "symbol", "symbol"),
    }
    exc = excursions(folder)
    lines = [f"# Trade audit: {folder}\n", f"{len(df)} positions from {len(files)} symbols.\n"]
    for name, t in tables.items():
        lines.append(f"\n## {name}\n")
        lines.append("```\n" + t.round(2).to_string() + "\n```")
    if not exc.empty:
        single = exc.copy()
        losers = single[single["ret_pct"] < 0]
        winners = single[single["ret_pct"] > 0]
        lines.append("\n## Excursions (per exit fill)\n")
        lines.append("```\n" + pd.DataFrame({
            "fills": [len(single)],
            "losers that were up >=1% first (%)": [(losers["mfe_pct"] >= 1).mean() * 100],
            "losers that were up >=0.5% first (%)": [(losers["mfe_pct"] >= 0.5).mean() * 100],
            "median MFE of losers %": [losers["mfe_pct"].median()],
            "median MFE of winners %": [winners["mfe_pct"].median()],
            "winners: median kept share of MFE": [(winners["ret_pct"] / winners["mfe_pct"]).median()],
        }).round(2).T.to_string() + "\n```")
    text = "\n".join(lines) + "\n"
    out = Path(args.out) if args.out else folder / "audit.md"
    out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
