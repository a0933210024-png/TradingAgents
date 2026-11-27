"""Run the Trend Join Long backtests and write the results tables.

Usage (from the repo root):
    python -m daytrader.run_backtest                      # all variants, both universes
    python -m daytrader.run_backtest --variants base_bot  # one variant
    python -m daytrader.run_backtest --refresh            # re-download data first
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .data_yahoo import load_daily, load_intraday
from .engine import run_backtest
from .features import build_features, intraday_to_daily_volume_ratio, volume_profile
from .metrics import standard_breakdowns, summarize
from .params import list_variants, load_params
from .universe import load_universe

ROOT = Path(__file__).resolve().parent
RESULTS_DIR = ROOT / "results"
UNIVERSE_LABELS = {"sp500": "S&P 500", "ht40": "HT momentum 40"}

COST_SCENARIOS = {
    "no_costs": {"execution": {"slippage_bps": 0.0, "commission_per_share": 0.0, "commission_min_per_order": 0.0}},
    "base_costs": {},
    "double_costs": {"execution": {"slippage_bps": 10.0, "commission_per_share": 0.01, "commission_min_per_order": 0.7}},
}


def build_all_features(symbols: list[str], refresh: bool = False) -> tuple[dict[str, pd.DataFrame], dict]:
    daily = load_daily(symbols, refresh=refresh)
    intra = load_intraday(symbols, refresh=refresh)
    usable = [s for s in symbols if s in daily and s in intra]
    profile = volume_profile({s: intra[s] for s in usable})
    feats = {}
    for s in usable:
        ratio = intraday_to_daily_volume_ratio(intra[s], daily[s])
        feats[s] = build_features(intra[s], daily[s], profile, 14, ratio)
    days = sorted({d for f in feats.values() for d in f.loc[f["complete_day"], "date"].unique()})
    meta = {
        "symbols_requested": len(symbols),
        "symbols_with_data": len(usable),
        "first_day": str(pd.Timestamp(days[0]).date()) if days else None,
        "last_day": str(pd.Timestamp(days[-1]).date()) if days else None,
        "trading_days": len(days),
        "volume_profile_share_by_10_05": float(profile[6]),
    }
    return feats, meta


def fmt(x, nd=2, pct=False):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "-"
    if isinstance(x, tuple):
        return f"{fmt(x[0], nd)} ~ {fmt(x[1], nd)}"
    if isinstance(x, (int, np.integer)):
        return f"{x:,}"
    return f"{x * 100:.1f}%" if pct else f"{x:,.{nd}f}"


SUMMARY_COLS = [
    ("trades", "Trades", lambda v: fmt(v)),
    ("win_rate", "Win rate", lambda v: fmt(v, pct=True)),
    ("profit_factor", "Profit factor", lambda v: fmt(v)),
    ("avg_r", "Avg R", lambda v: fmt(v, 3)),
    ("avg_r_ci", "Avg R 95% CI", lambda v: fmt(v, 3)),
    ("pf_ci", "PF 95% CI", lambda v: fmt(v)),
    ("total_pnl", "Net P&L $", lambda v: fmt(v, 0)),
    ("return_pct", "Return on $25K", lambda v: f"{v:.2f}%" if v is not None else "-"),
    ("max_dd_pct", "Max DD", lambda v: f"{v:.2f}%" if v is not None else "-"),
    ("pct_exit_eod", "Held to close", lambda v: f"{v:.0f}%" if v is not None else "-"),
    ("leg_win_rate", "Win rate per exit (TV-style)", lambda v: fmt(v, pct=True)),
]


def summary_table(rows: list[dict], first_col: str) -> str:
    head = "| " + first_col + " | " + " | ".join(c[1] for c in SUMMARY_COLS) + " |"
    sep = "|" + "---|" * (len(SUMMARY_COLS) + 1)
    lines = [head, sep]
    for r in rows:
        cells = [r.get("_label", r.get("variant", ""))]
        for key, _, f in SUMMARY_COLS:
            v = r.get(key)
            cells.append(f(v) if v is not None else "-")
        lines.append("| " + " | ".join(str(c) for c in cells) + " |")
    return "\n".join(lines)


def df_to_md(df: pd.DataFrame) -> str:
    if df.empty:
        return "_no trades_"
    d = df.copy()
    for col in d.columns:
        if d[col].dtype.kind == "f":
            nd = 0 if "$" in col else (1 if "%" in col else 2)
            d[col] = d[col].map(lambda v: fmt(v, nd))
    d = d.reset_index()
    head = "| " + " | ".join(map(str, d.columns)) + " |"
    sep = "|" + "---|" * len(d.columns)
    rows = ["| " + " | ".join(map(str, r)) + " |" for r in d.itertuples(index=False)]
    return "\n".join([head, sep, *rows])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--universes", nargs="+", default=["sp500", "ht40"])
    ap.add_argument("--variants", nargs="+", default=["all"])
    ap.add_argument("--refresh", action="store_true", help="re-download data")
    ap.add_argument("--out", default=str(ROOT.parent / "research" / "tjl_backtest_tables.md"))
    args = ap.parse_args()

    variants = list_variants() if args.variants == ["all"] else args.variants
    t0 = time.time()
    universes = {u: load_universe(u) for u in args.universes}
    all_symbols = sorted({s for syms in universes.values() for s in syms})
    feats, meta = build_all_features(all_symbols, refresh=args.refresh)
    print(f"features ready for {meta['symbols_with_data']} symbols in {time.time() - t0:.0f}s", flush=True)

    RESULTS_DIR.mkdir(exist_ok=True)
    md: list[str] = []
    md.append("# Trend Join Long backtest - auto-generated tables\n")
    md.append(
        f"Data: Yahoo Finance 5-minute bars with premarket, {meta['first_day']} to {meta['last_day']} "
        f"({meta['trading_days']} trading days), {meta['symbols_with_data']} symbols with data. "
        f"Generated {pd.Timestamp.now(tz='America/New_York'):%Y-%m-%d %H:%M} ET by `python -m daytrader.run_backtest`.\n"
    )
    md.append("Fixed $25,000 account, 1% risk per trade, max 10% per position, 5 positions, 5 trades/day (her .env). "
              "Base costs: 5 bps slippage per side on market/stop fills + $0.005/share commission (min $0.35/order).\n")

    all_summaries = {}
    for uni, syms in universes.items():
        sub = {s: feats[s] for s in syms if s in feats}
        label = UNIVERSE_LABELS.get(uni, uni)
        rows = []
        for v in variants:
            p = load_params(v)
            res = run_backtest(sub, p)
            s = summarize(res)
            s["_label"] = v
            rows.append(s)
            all_summaries[(uni, v)] = s
            if not res.trades.empty:
                res.trades.to_csv(RESULTS_DIR / f"{uni}_{v}_trades.csv", index=False)
            print(f"[{uni}] {v}: {s.get('trades', 0)} trades, PF {fmt(s.get('profit_factor'))}, avgR {fmt(s.get('avg_r'), 3)}", flush=True)
        md.append(f"\n## {label}: rule variants ({len(sub)} symbols)\n")
        md.append(summary_table(rows, "Variant"))

        # cost sensitivity on the base rules
        cost_rows = []
        for name, ov in COST_SCENARIOS.items():
            p = load_params("base_bot", overrides=ov or None)
            s = summarize(run_backtest(sub, p))
            s["_label"] = name
            cost_rows.append(s)
        md.append(f"\n### {label}: base_bot under different trading costs\n")
        md.append(summary_table(cost_rows, "Costs"))

        # breakdowns for the base rules
        base = run_backtest(sub, load_params("base_bot"))
        for name, table in standard_breakdowns(base.trades).items():
            md.append(f"\n### {label}: base_bot by {name.replace('_', ' ')}\n")
            md.append(df_to_md(table))
        if not base.trades.empty:
            t = base.trades
            md.append(f"\n### {label}: base_bot trade facts\n")
            s = all_summaries.get((uni, "base_bot")) or summarize(base)
            facts = {
                "Signal symbol-days": s.get("signal_symbol_days"),
                "Trades per day": fmt(s.get("trades_per_day")),
                "Average stop distance (entry to LOD-1%)": f"{s.get('avg_stop_dist_pct', float('nan')):.2f}%",
                "Average position size": f"${s.get('avg_position_usd', 0):,.0f}",
                "Average $ at risk per trade": f"${s.get('avg_risk_usd', 0):,.0f}",
                "Trades that ever reached +0.75R": f"{s.get('pct_reached_075r', float('nan')):.0f}%",
                "Average win / average loss (R)": f"{fmt(s.get('avg_win_r'), 3)} / {fmt(s.get('avg_loss_r'), 3)}",
                "Average holding time": f"{s.get('avg_hold_min', 0):.0f} min",
                "Green days (days with trades)": f"{s.get('green_day_pct', float('nan')):.0f}%",
                "Sharpe (daily, annualised)": fmt(s.get("sharpe")),
                "Chance avg R <= 0 (bootstrap)": f"{s.get('prob_avg_r_le_0', float('nan')) * 100:.0f}%",
                "Most traded": ", ".join(f"{k} ({v})" for k, v in t["symbol"].value_counts().head(8).items()),
            }
            md.append("| Fact | Value |\n|---|---|\n" + "\n".join(f"| {k} | {v} |" for k, v in facts.items()))

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(md) + "\n")
    serial = {f"{u}|{v}": {k: (list(x) if isinstance(x, tuple) else x) for k, x in s.items() if not k.startswith("_")}
              for (u, v), s in all_summaries.items()}
    (RESULTS_DIR / "summary.json").write_text(json.dumps({"meta": meta, "runs": serial}, indent=2, default=str))
    print(f"wrote {args.out} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
