"""Backtest the long/short playbook (config/playbook_ls_v1.json).

Usage (from the repo root):
    python -m daytrader.run_playbook
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import pandas as pd

from .data_yahoo import load_daily
from .engine import run_backtest
from .metrics import breakdown, profit_factor, summarize
from .params import load_params
from .run_backtest import RESULTS_DIR, UNIVERSE_LABELS, build_all_features, df_to_md, fmt, summary_table
from .setups import load_playbook, market_regime_up
from .universe import load_universe

ROOT = Path(__file__).resolve().parent
SINGLE = ["L1", "L2", "S1", "S2", "S3"]
GROUPS = ["long_only", "short_only", "tj_long_short", "all"]
VARIANTS = ["s1_no_trend_filter", "spy_regime_switch", "ssr_ignored"]
COSTS = {
    "no_costs": {"execution": {"slippage_bps": 0.0, "commission_per_share": 0.0, "commission_min_per_order": 0.0}},
    "base_costs": {},
    "double_costs": {"execution": {"slippage_bps": 10.0, "commission_per_share": 0.01, "commission_min_per_order": 0.7}},
}


def run_one(features, portfolio, variant=None, param_overrides=None, market_up=None):
    pb = load_playbook(portfolio=portfolio, variant=variant)
    p = load_params("base_bot", overrides=param_overrides)
    res = run_backtest(features, p, setups=pb.setups, regime=pb.regime, market_up=market_up, playbook_name=pb.name)
    return pb, res


def month_side_table(results: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Rows = month; for each portfolio: trades, PF, net P&L."""
    out = {}
    for name, t in results.items():
        if t.empty:
            continue
        m = t["date"].dt.strftime("%Y-%m")
        g = t.groupby(m)
        out[(name, "trades")] = g.size()
        out[(name, "PF")] = g["pnl_net"].apply(profit_factor)
        out[(name, "P&L $")] = g["pnl_net"].sum()
    df = pd.DataFrame(out).sort_index()
    df.columns = [f"{a} {b}" for a, b in df.columns]
    df.index.name = "month"
    return df


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--universes", nargs="+", default=["sp500", "ht40"])
    ap.add_argument("--out", default=str(ROOT.parent / "research" / "ls_backtest_tables.md"))
    args = ap.parse_args()

    t0 = time.time()
    universes = {u: load_universe(u) for u in args.universes}
    all_symbols = sorted({s for syms in universes.values() for s in syms})
    feats, meta = build_all_features(all_symbols)
    spy = load_daily(["SPY"])["SPY"]
    market_up = market_regime_up(spy, ma=20)
    print(f"features ready in {time.time() - t0:.0f}s", flush=True)

    RESULTS_DIR.mkdir(exist_ok=True)
    md = [
        "# Long/short playbook v1 - auto-generated tables\n",
        f"Data: Yahoo Finance 5-minute bars with premarket, {meta['first_day']} to {meta['last_day']} "
        f"({meta['trading_days']} trading days). Generated {pd.Timestamp.now(tz='America/New_York'):%Y-%m-%d %H:%M} ET "
        "by `python -m daytrader.run_playbook`. Same account rules as before ($25K, 1% risk, max 10% per position, "
        "5 positions, 5 trades/day, longs and shorts share these limits). Base costs: 5 bps slippage + $0.005/share.\n",
        "Setups: L1 Trend Join Long (her rules.json), S1 Trend Join Short (mirror), L2 gap-up VWAP hold long, "
        "S2 gap-down VWAP rejection short, S3 failed gap-up short. See `daytrader/config/playbook_ls_v1.json`.\n",
    ]
    summaries = {}
    for uni, syms in universes.items():
        sub = {s: feats[s] for s in syms if s in feats}
        label = UNIVERSE_LABELS.get(uni, uni)

        rows, trades_by = [], {}
        for name in SINGLE + GROUPS:
            pb, res = run_one(sub, name)
            s = summarize(res)
            s["_label"] = name
            rows.append(s)
            trades_by[name] = res.trades
            summaries[f"{uni}|{name}"] = s
            if not res.trades.empty:
                res.trades.to_csv(RESULTS_DIR / f"ls_{uni}_{name}_trades.csv", index=False)
            print(f"[{uni}] {name}: {s.get('trades', 0)} trades, PF {fmt(s.get('profit_factor'))}, "
                  f"avgR {fmt(s.get('avg_r'), 3)}, P&L {fmt(s.get('total_pnl'), 0)}", flush=True)
        md.append(f"\n## {label}: each setup alone, and combined\n")
        md.append(summary_table(rows, "Setups"))

        md.append(f"\n### {label}: by month (Sept up, Oct-Nov down)\n")
        md.append(df_to_md(month_side_table({k: trades_by[k] for k in ["long_only", "short_only", "all"]})))

        if not trades_by["all"].empty:
            md.append(f"\n### {label}: 'all' portfolio by setup (when they compete for the same 5 slots)\n")
            md.append(df_to_md(breakdown(trades_by["all"], "setup")))
            md.append(f"\n### {label}: 'all' portfolio by exit reason\n")
            md.append(df_to_md(breakdown(trades_by["all"], "exit_reason")))

        vrows = []
        for v in VARIANTS:
            pb, res = run_one(sub, "all", variant=v, market_up=market_up)
            s = summarize(res)
            s["_label"] = f"all + {v}"
            vrows.append(s)
            summaries[f"{uni}|all+{v}"] = s
            if not res.trades.empty:
                res.trades.to_csv(RESULTS_DIR / f"ls_{uni}_all_{v}_trades.csv", index=False)
            print(f"[{uni}] all+{v}: {s.get('trades', 0)} trades, PF {fmt(s.get('profit_factor'))}", flush=True)
        md.append(f"\n### {label}: variants of the combined playbook\n")
        md.append(summary_table([next(r for r in rows if r['_label'] == 'all')] + vrows, "Variant"))

        crows = []
        for cname, ov in COSTS.items():
            pb, res = run_one(sub, "all", param_overrides=ov or None)
            s = summarize(res)
            s["_label"] = cname
            crows.append(s)
        md.append(f"\n### {label}: combined playbook under different costs\n")
        md.append(summary_table(crows, "Costs"))

    Path(args.out).write_text("\n".join(md) + "\n")
    (RESULTS_DIR / "ls_summary.json").write_text(
        json.dumps({"meta": meta, "runs": {k: {kk: (list(vv) if isinstance(vv, tuple) else vv)
                                                for kk, vv in v.items() if not kk.startswith("_")}
                                           for k, v in summaries.items()}}, indent=2, default=str)
    )
    print(f"wrote {args.out} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
