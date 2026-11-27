"""Combine TradingView Strategy Tester "List of trades" CSV exports into one analysis.

Usage:
    python -m daytrader.tv_import research/tv_exports

Each CSV is one symbol (file name = ticker, e.g. NVDA.csv), exported from the
Strategy Tester while running daytrader/tradingview/ht_long_short_v1.pine.
TradingView writes two rows per trade (entry and exit) and splits a partial
exit into its own trade number; this script stitches those back into whole
positions, then reports results by setup, side and year.

Column names differ between TradingView versions, so they are matched loosely.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

from .metrics import profit_factor


def _find(cols: list[str], *patterns: str, exclude: tuple[str, ...] = ()) -> str | None:
    for pat in patterns:
        for c in cols:
            lc = c.lower()
            if re.search(pat, lc) and not any(x in lc for x in exclude):
                return c
    return None


def read_tv_trades(path: Path) -> pd.DataFrame:
    """One row per exit fill: symbol, trade_no, side, setup, entry/exit time+price, qty, pnl."""
    raw = pd.read_csv(path)
    cols = list(raw.columns)
    c_no = _find(cols, r"trade\s*#", r"^trade")
    c_type = _find(cols, r"^type")
    c_sig = _find(cols, r"signal")
    c_time = _find(cols, r"date")
    c_price = _find(cols, r"^price")
    c_qty = _find(cols, r"contracts", r"qty", r"quantity", r"position size", exclude=("value",))
    c_pnl = _find(cols, r"net p&l", r"net pnl", r"^profit", r"p&l", exclude=("%", "cum"))
    missing = [n for n, c in [("trade #", c_no), ("type", c_type), ("date/time", c_time), ("price", c_price)] if c is None]
    if missing:
        raise ValueError(f"{path.name}: cannot find columns {missing} in {cols}")
    df = raw.rename(columns={c_no: "no", c_type: "type", c_time: "time", c_price: "price"})
    df["signal"] = raw[c_sig].astype(str) if c_sig else ""
    df["qty"] = pd.to_numeric(raw[c_qty], errors="coerce") if c_qty else float("nan")
    df["pnl"] = pd.to_numeric(raw[c_pnl], errors="coerce") if c_pnl else float("nan")
    df["time"] = pd.to_datetime(df["time"], errors="coerce")
    df["is_entry"] = df["type"].str.lower().str.contains("entry")
    df["is_long"] = df["type"].str.lower().str.contains("long")
    rows = []
    for no, g in df.groupby("no", sort=True):
        ent = g[g["is_entry"]]
        ex = g[~g["is_entry"]]
        if ent.empty or ex.empty:
            continue  # open trade at the end of the test
        e, x = ent.iloc[0], ex.iloc[-1]
        side = 1 if bool(e["is_long"]) else -1
        qty = x["qty"] if pd.notna(x["qty"]) else e["qty"]
        pnl = x["pnl"] if pd.notna(x["pnl"]) else (x["price"] - e["price"]) * qty * side
        rows.append(
            {
                "symbol": path.stem.upper(),
                "trade_no": no,
                "side": "long" if side == 1 else "short",
                "setup": str(e["signal"]).split()[0] if str(e["signal"]).strip() else "?",
                "exit_signal": str(x["signal"]),
                "entry_time": e["time"],
                "entry_price": float(e["price"]),
                "exit_time": x["time"],
                "exit_price": float(x["price"]),
                "qty": qty,
                "pnl": float(pnl),
            }
        )
    return pd.DataFrame(rows)


def stitch_positions(fills: pd.DataFrame) -> pd.DataFrame:
    """Partial exits share the entry time/price/side: merge them into one position."""
    if fills.empty:
        return fills
    key = ["symbol", "side", "setup", "entry_time", "entry_price"]
    g = fills.groupby(key, sort=False)
    pos = g.agg(
        qty=("qty", "sum"),
        pnl=("pnl", "sum"),
        exits=("trade_no", "size"),
        exit_time=("exit_time", "max"),
        last_exit=("exit_signal", "last"),
    ).reset_index()
    pos["year"] = pos["entry_time"].dt.year
    return pos.sort_values("entry_time").reset_index(drop=True)


def _stats(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"positions": 0}
    return {
        "positions": len(df),
        "win_rate_%": (df["pnl"] > 0).mean() * 100,
        "profit_factor": profit_factor(df["pnl"]),
        "net_pnl_$": df["pnl"].sum(),
        "avg_pnl_$": df["pnl"].mean(),
    }


def summarize(pos: pd.DataFrame) -> dict[str, pd.DataFrame]:
    def table(by) -> pd.DataFrame:
        return pd.DataFrame({k: _stats(g) for k, g in pos.groupby(by)}).T

    out = {"overall": pd.DataFrame({"all": _stats(pos)}).T}
    for name, by in [("by_setup", "setup"), ("by_side", "side"), ("by_year", "year"), ("by_symbol", "symbol")]:
        out[name] = table(by)
    out["year_x_side"] = pos.pivot_table(index="year", columns="side", values="pnl", aggfunc="sum").fillna(0.0)
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", nargs="?", default="research/tv_exports")
    ap.add_argument("--out", default="research/tv_backtest_tables.md")
    args = ap.parse_args(argv)
    files = sorted(p for p in Path(args.folder).glob("*.csv") if p.stem.lower() != "summary")
    if not files:
        sys.exit(f"no CSV files in {args.folder}")
    fills = pd.concat([read_tv_trades(p) for p in files], ignore_index=True)
    pos = stitch_positions(fills)
    tables = summarize(pos)
    lines = [
        "# TradingView multi-year backtest - combined\n",
        f"{len(files)} symbols, {len(pos)} positions ({len(fills)} exit fills), "
        f"{pos['entry_time'].min():%Y-%m-%d} to {pos['exit_time'].max():%Y-%m-%d}.\n",
    ]
    for name, t in tables.items():
        lines.append(f"\n## {name.replace('_', ' ')}\n")
        try:
            lines.append(t.round(2).to_markdown())
        except ImportError:  # tabulate not installed
            lines.append("```\n" + t.round(2).to_string() + "\n```")
    Path(args.out).write_text("\n".join(lines) + "\n")
    pos.to_csv(Path(args.folder) / "combined_positions.csv", index=False)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
