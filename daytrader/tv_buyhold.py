"""Compare TradingView strategy runs with buying and holding the same stocks.

Usage:
    python -m daytrader.tv_buyhold research/tv_exports_v2 research/tv_exports_v2_cap50 \
        --labels "v2 (10% cap)" "v2 (50% cap)" --out research/tv_vs_buyhold.md

Each folder is one run made by tv_xlsx + tv_import (summary.csv and
combined_positions.csv). Every symbol starts with its own $25,000 account on
2021-01-04. Buy and hold buys at the 2021-01-04 open and holds to the last
close, using Yahoo prices adjusted for splits and dividends.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

CAPITAL = 25_000.0
START = "2021-01-04"
SESSION_MIN = 390  # regular session minutes per day


def load_prices(symbols: list[str], end: str) -> dict[str, pd.DataFrame]:
    import yfinance as yf

    out = {}
    for s in symbols:
        df = yf.download(s, start=START, end=end, interval="1d", auto_adjust=True, progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        out[s] = df[["Open", "Close"]].dropna()
    return out


def max_drawdown(equity: pd.Series) -> float:
    return float((equity / equity.cummax() - 1).min() * 100)


def cagr(total_ret_pct: float, years: float) -> float:
    return ((1 + total_ret_pct / 100) ** (1 / years) - 1) * 100


def buy_hold(px: pd.DataFrame) -> dict:
    shares = CAPITAL / px["Open"].iloc[0]
    eq = px["Close"] * shares
    eq = pd.concat([pd.Series([CAPITAL], index=[px.index[0] - pd.Timedelta(days=1)]), eq])
    years = (px.index[-1] - px.index[0]).days / 365.25
    ret = (eq.iloc[-1] / CAPITAL - 1) * 100
    yearly = eq.groupby(eq.index.year).last()
    prev = yearly.shift(1).fillna(CAPITAL)
    return {
        "return_pct": ret,
        "cagr_pct": cagr(ret, years),
        "max_dd_pct": max_drawdown(eq),
        "yearly_pct": ((yearly / prev - 1) * 100).to_dict(),
        "years": years,
        "days": len(px),
    }


def strategy(pos: pd.DataFrame, summary_row: pd.Series, years: float, days: int) -> dict:
    ret = float(summary_row["net_profit_pct"])
    yearly_pnl = pos.groupby(pos["exit_time"].dt.year)["pnl"].sum()
    eq_start = CAPITAL + yearly_pnl.cumsum().shift(1).fillna(0.0)
    minutes = (pos["exit_time"] - pos["entry_time"]).dt.total_seconds() / 60
    value = pos["entry_price"] * pos["qty"]
    exposure = float((value * minutes).sum() / (CAPITAL * SESSION_MIN * days) * 100)
    return {
        "return_pct": ret,
        "cagr_pct": cagr(ret, years),
        "max_dd_pct": -float(summary_row["max_drawdown_pct"]),
        "yearly_pct": (yearly_pnl / eq_start * 100).to_dict(),
        "exposure_pct": exposure,
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--labels", nargs="+")
    ap.add_argument("--end", default=None, help="last day (exclusive) for prices, default today")
    ap.add_argument("--out", default="research/tv_vs_buyhold.md")
    args = ap.parse_args(argv)
    labels = args.labels or [Path(f).name for f in args.folders]
    runs = []
    for f, label in zip(args.folders, labels):
        summ = pd.read_csv(Path(f) / "summary.csv").set_index("symbol")
        pos = pd.read_csv(Path(f) / "combined_positions.csv", parse_dates=["entry_time", "exit_time"])
        runs.append((label, summ, pos))
    symbols = sorted(runs[0][1].index)
    end = args.end or (pd.Timestamp.today().normalize() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    prices = load_prices(symbols, end)

    rows, yearly_rows = [], []
    for s in symbols:
        bh = buy_hold(prices[s])
        rows.append({"symbol": s, "version": "buy and hold", "return_%": bh["return_pct"], "CAGR_%": bh["cagr_pct"],
                     "max_DD_%": bh["max_dd_pct"], "return/maxDD": bh["return_pct"] / -bh["max_dd_pct"], "exposure_%": 100.0})
        for y, v in bh["yearly_pct"].items():
            yearly_rows.append({"symbol": s, "version": "buy and hold", "year": y, "return_%": v})
        for label, summ, pos in runs:
            st = strategy(pos[pos.symbol == s], summ.loc[s], bh["years"], bh["days"])
            rows.append({"symbol": s, "version": label, "return_%": st["return_pct"], "CAGR_%": st["cagr_pct"],
                         "max_DD_%": st["max_dd_pct"],
                         "return/maxDD": st["return_pct"] / -st["max_dd_pct"] if st["max_dd_pct"] else float("nan"),
                         "exposure_%": st["exposure_pct"]})
            for y, v in st["yearly_pct"].items():
                yearly_rows.append({"symbol": s, "version": label, "year": y, "return_%": v})
    table = pd.DataFrame(rows)
    yearly = pd.DataFrame(yearly_rows)
    # equal-weight portfolio of the symbols (one $25K account each)
    port = table.groupby("version", sort=False)[["return_%", "CAGR_%", "exposure_%"]].mean()
    # portfolio drawdown on daily closes: sum of the per-symbol accounts
    dates = prices[symbols[0]].index
    bh_eq = sum((prices[s]["Close"] * (CAPITAL / prices[s]["Open"].iloc[0])).reindex(dates).ffill() for s in symbols)
    dd = {"buy and hold": max_drawdown(pd.concat([pd.Series([CAPITAL * len(symbols)]), bh_eq.reset_index(drop=True)]))}
    for label, _, pos in runs:
        daily = pos.groupby(pos["exit_time"].dt.normalize())["pnl"].sum().reindex(dates, fill_value=0.0)
        dd[label] = max_drawdown(CAPITAL * len(symbols) + pd.concat([pd.Series([0.0]), daily.cumsum().reset_index(drop=True)]))
    port["portfolio_max_DD_% (daily)"] = pd.Series(dd)
    port_year = yearly.pivot_table(index="year", columns="version", values="return_%", aggfunc="mean")
    port_year = port_year[[c for c in ["buy and hold", *labels] if c in port_year.columns]]

    def md(df: pd.DataFrame) -> str:
        try:
            return df.round(2).to_markdown()
        except ImportError:
            return "```\n" + df.round(2).to_string() + "\n```"

    lines = [
        "# Strategy vs buy and hold\n",
        f"{len(symbols)} symbols, each with its own ${CAPITAL:,.0f} account, "
        f"{prices[symbols[0]].index[0]:%Y-%m-%d} to {prices[symbols[0]].index[-1]:%Y-%m-%d}. "
        "Buy and hold uses Yahoo prices adjusted for splits and dividends. "
        "Strategy max drawdown is TradingView's intrabar figure. "
        "Exposure = average share of the account invested during regular hours.\n",
        "\n## By symbol\n", md(table.set_index(["symbol", "version"])),
        "\n## Equal-weight average of the symbols\n", md(port),
        "\n## Average return by year (%)\n", md(port_year),
    ]
    Path(args.out).write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
