"""Turn TradingView Strategy Tester XLSX exports into the CSVs tv_import reads.

Newer TradingView Desktop versions only offer "Download data as XLSX" in the
strategy report menu. Each workbook has the sheets Performance, Trades analysis,
Risk-adjusted performance, Trades and Properties.

Usage:
    python -m daytrader.tv_xlsx research/tv_exports/xlsx research/tv_exports

For every <SYMBOL>.xlsx this writes <SYMBOL>.csv (the Trades sheet, unchanged)
and one row in summary.csv (the Performance Summary, with long and short columns).
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

# column positions in the Performance / Trades analysis / Risk-adjusted sheets
ALL, ALL_PCT, LONG, LONG_PCT, SHORT, SHORT_PCT = 1, 2, 3, 4, 5, 6


def _rows(sheet: pd.DataFrame) -> dict[str, pd.Series]:
    return {str(r[0]).strip(): r for _, r in sheet.iterrows() if isinstance(r[0], str)}


def _get(rows: dict[str, pd.Series], label: str, col: int):
    r = rows.get(label)
    if r is None:
        return None
    v = r[col]
    return None if pd.isna(v) else v


def _range_start(text: str | None) -> str | None:
    """'Feb 26, 2021, 07:25 — Nov 27, 2026, 03:25' -> '2021-02-26'."""
    if not text:
        return None
    start = str(text).split("—")[0].strip()
    for fmt in ("%b %d, %Y, %H:%M", "%b %d, %Y"):
        try:
            return datetime.strptime(start, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return start


def convert(xlsx: Path, out_dir: Path) -> dict:
    book = pd.read_excel(xlsx, sheet_name=None, header=None)
    symbol = xlsx.stem.upper()
    trades = pd.read_excel(xlsx, sheet_name="Trades")
    trades.to_csv(out_dir / f"{symbol}.csv", index=False)

    perf = _rows(book["Performance"])
    ta = _rows(book["Trades analysis"])
    risk = _rows(book["Risk-adjusted performance"])
    props = {str(r[0]).strip(): r[1] for _, r in book["Properties"].iterrows()}

    data_start = _range_start(props.get("Backtesting range"))
    row = {
        "symbol": symbol,
        "tv_symbol": props.get("Symbol"),
        "timeframe": props.get("Timeframe"),
        "data_start": data_start,
        "first_trade": _range_start(props.get("Trading range")),
        "history_starts_late": bool(data_start and data_start > "2021-01-05"),
        "net_profit": _get(perf, "Net profit", ALL),
        "net_profit_pct": _get(perf, "Net profit", ALL_PCT),
        "total_trades": _get(ta, "Total trades", ALL),
        "pct_profitable": _get(ta, "Percent profitable", ALL_PCT),
        "profit_factor": _get(risk, "Profit factor", ALL),
        "max_drawdown": _get(perf, "Max drawdown (intrabar)", ALL),
        "max_drawdown_pct": _get(perf, "Max drawdown (intrabar)", ALL_PCT),
        "long_net_profit": _get(perf, "Net profit", LONG),
        "long_trades": _get(ta, "Total trades", LONG),
        "long_pct_profitable": _get(ta, "Percent profitable", LONG_PCT),
        "long_profit_factor": _get(risk, "Profit factor", LONG),
        "short_net_profit": _get(perf, "Net profit", SHORT),
        "short_trades": _get(ta, "Total trades", SHORT),
        "short_pct_profitable": _get(ta, "Percent profitable", SHORT_PCT),
        "short_profit_factor": _get(risk, "Profit factor", SHORT),
        "commission_paid": _get(perf, "Commission paid", ALL),
        "margin_calls": _get(risk, "Margin calls", ALL),
        "max_position_pct": props.get("Max position % of account"),
        "buy_hold_pct": _get(perf, "Buy and hold % gain", ALL_PCT),
    }
    # sanity check: two rows (entry + exit) per closed trade
    n_rows, n_trades = len(trades), row["total_trades"] or 0
    if n_rows != 2 * n_trades:
        print(f"warning: {symbol}: {n_rows} trade rows for {n_trades} trades", file=sys.stderr)
    return row


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("xlsx_dir", nargs="?", default="research/tv_exports/xlsx")
    ap.add_argument("out_dir", nargs="?", default="research/tv_exports")
    args = ap.parse_args(argv)
    out = Path(args.out_dir)
    files = sorted(Path(args.xlsx_dir).glob("*.xlsx"))
    if not files:
        sys.exit(f"no .xlsx files in {args.xlsx_dir}")
    rows = [convert(p, out) for p in files]
    summary = pd.DataFrame(rows)
    summary.to_csv(out / "summary.csv", index=False)
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
