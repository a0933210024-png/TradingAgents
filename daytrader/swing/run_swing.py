"""Backtest her swing setups on daily bars and compare them with buy and hold.

Two stock universes are tested:
* "pit": S&P 500 members, each usable only from the date it joined the index
  (no look-ahead of future index additions; removed members are still missing).
* "survivor": today's S&P 500 + Nasdaq-100 + her momentum list for the whole
  period (biased upwards: it already knows which stocks became big winners).

Usage (from the repo root):
    python -m daytrader.swing.run_swing
"""

from __future__ import annotations

import argparse
import copy
import dataclasses
import json
import time
from pathlib import Path

import pandas as pd

from ..universe import load_sp500_date_added, load_universe
from .data import load_daily_history, load_earnings, reaction_days
from .engine import SwingConfig, simulate
from .report import benchmark, equal_weight, perf_stats, trade_stats, yearly_returns
from .rules import Panel, StrategySignals, build_panel, build_signals, compute_features

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "daytrader" / "config" / "swing_v1.json"
RESULTS = ROOT / "daytrader" / "results" / "swing"
BENCH = ["SPY", "QQQ", "RSP"]
EDGE_KEYS = ["trades", "win_%", "profit_factor", "avg_ret_%", "median_ret_%", "avg_win_%", "avg_loss_%",
             "avg_R", "avg_hold_days", "trades_per_year"]
UNIVERSE_LABEL = {"pit": "S&P 500, each stock only after it joined the index",
                  "survivor": "today's S&P 500 + Nasdaq-100 + momentum list, whole period (biased)"}


def md_table(df: pd.DataFrame, nd: int = 2) -> str:
    d = df.copy()
    for c in d.columns:
        if d[c].dtype.kind == "f":
            d[c] = d[c].map(lambda v: "-" if pd.isna(v) else (f"{v:,.0f}" if abs(v) >= 1000 else f"{v:.{nd}f}"))
    d = d.reset_index()
    lines = ["| " + " | ".join(map(str, d.columns)) + " |", "|" + "---|" * len(d.columns)]
    lines += ["| " + " | ".join(map(str, r)) + " |" for r in d.itertuples(index=False)]
    return "\n".join(lines)


def slice_perf(eq: pd.Series, start=None, end=None) -> dict:
    s = eq.loc[start:end]
    return perf_stats(s / s.iloc[0]) if len(s) > 2 else {}


def masked(sig: StrategySignals, mask: pd.DataFrame | None) -> StrategySignals:
    if mask is None:
        return sig
    return dataclasses.replace(sig, signal=sig.signal & mask)


def run_universe(uni: str, panel: Panel, feats, cfg: dict, base_cfg: SwingConfig, mask, spy_up,
                 bench_panel: Panel, members: list[str]) -> tuple[list[str], dict, pd.DataFrame]:
    start, is_end = cfg["period"]["start"], cfg["period"]["in_sample_end"]
    oos_start = str((pd.Timestamp(is_end) + pd.Timedelta(days=1)).date())
    strategies = cfg["strategies"]
    base = {s.name: masked(s, mask) for s in build_signals(panel, feats, strategies)}
    runs = {name: [sig] for name, sig in base.items()}
    for vname, v in cfg["variants"].items():
        sc = copy.deepcopy(strategies[v["strategy"]])
        sc.update(v["set"])
        runs[vname] = [masked(s, mask) for s in build_signals(panel, feats, {v["strategy"]: sc})]

    md = [f"\n# Universe: {UNIVERSE_LABEL[uni]}\n"]
    # ---- raw edge
    uncon = dataclasses.replace(base_cfg, unconstrained=True)
    rows, by_year, by_tag = {}, {}, {}
    for name, sigs in runs.items():
        t = simulate(panel, feats, sigs, uncon, start).trades
        if not t.empty:
            t.to_csv(RESULTS / f"{uni}_edge_{name}.csv", index=False)
        empty = t.iloc[0:0] if len(t) else t
        for label, sub in [("all", t), ("2010-2018", t[t["entry_date"] <= is_end] if len(t) else empty),
                           ("2019-", t[t["entry_date"] > is_end] if len(t) else empty)]:
            rows[(name, label)] = trade_stats(sub)
        if not t.empty:
            by_year[name] = t.groupby(t["entry_date"].dt.year)["ret_pct"].mean()
            if name.startswith("GS_gap") and t["tag"].astype(bool).any():
                by_tag[name] = pd.DataFrame({k: trade_stats(g) for k, g in t.groupby("tag")}).T
        print(f"[{uni}] edge {name}: {len(t)} trades", flush=True)
    edge = pd.DataFrame(rows).T
    edge.index.names = ["strategy", "period"]
    md.append("\n## 1. Raw edge per trade (every signal, $10K each, no capital limits)\n")
    md.append(md_table(edge[[k for k in EDGE_KEYS if k in edge.columns]]))
    for name, tb in by_tag.items():
        md.append(f"\n### {name}: earnings vs news gaps\n")
        md.append(md_table(tb[[k for k in EDGE_KEYS if k in tb.columns]]))
    md.append("\n### Average return per trade by entry year (%)\n")
    md.append(md_table(pd.DataFrame(by_year).round(2)))

    # ---- portfolios
    books = {"GS": ["GS_gap_up_swing"], "LB": ["LB_leader_breakout"], "ON": ["ON_overnight"],
             "GS+LB": ["GS_gap_up_swing", "LB_leader_breakout"]}
    equities, exposures, ntrades = {}, {}, {}
    for bname, names in books.items():
        res = simulate(panel, feats, [base[n] for n in names], base_cfg, start)
        equities[bname], exposures[bname], ntrades[bname] = res.equity, res.exposure.mean() * 100, len(res.trades)
        res.trades.to_csv(RESULTS / f"{uni}_book_{bname.replace('+', '_')}.csv", index=False)
    res = simulate(panel, feats, [base[n] for n in books["GS+LB"]],
                   dataclasses.replace(base_cfg, market_filter=spy_up), start)
    equities["GS+LB, SPY>200d"], exposures["GS+LB, SPY>200d"], ntrades["GS+LB, SPY>200d"] = (
        res.equity, res.exposure.mean() * 100, len(res.trades))
    res.trades.to_csv(RESULTS / f"{uni}_book_GS_LB_spyfilter.csv", index=False)
    idx = equities["GS"].index
    for b in BENCH:
        equities[f"buy&hold {b}"], exposures[f"buy&hold {b}"] = benchmark(bench_panel, b, idx, base_cfg.start_equity), 100.0
    ew = "buy&hold equal-weight of this universe*"
    equities[ew], exposures[ew] = equal_weight(panel, members, idx, base_cfg.start_equity) if mask is None else \
        _equal_weight_masked(panel, mask, idx, base_cfg.start_equity), 100.0
    perf = {}
    for name, eq in equities.items():
        full, ins, oos = perf_stats(eq), slice_perf(eq, None, is_end), slice_perf(eq, oos_start, None)
        perf[name] = {"final_$": eq.iloc[-1], "CAGR_%": full.get("cagr_%"), "max_DD_%": full.get("max_dd_%"),
                      "sharpe": full.get("sharpe"), "losing_years": full.get("losing_years"),
                      "CAGR 2010-18_%": ins.get("cagr_%"), "CAGR 2019-_%": oos.get("cagr_%"),
                      "avg_exposure_%": exposures[name], "trades": ntrades.get(name)}
    perf = pd.DataFrame(perf).T
    perf.index.name = "portfolio ($25K start)"
    md.append("\n## 2. Portfolios with her account rules ($25K, 1% risk, max 20% per position, no margin) vs buy and hold\n")
    md.append(md_table(perf))
    md.append("\n*Equal weight of the same stocks the strategy could pick (same survivorship as the strategy). "
              "SPY, QQQ and RSP (equal-weight S&P 500) are real funds without survivorship bias.\n")
    yr = pd.DataFrame({n: yearly_returns(equities[n]) for n in
                       ["GS", "LB", "GS+LB", "GS+LB, SPY>200d", "buy&hold SPY", "buy&hold QQQ", "buy&hold RSP"]})
    md.append("\n### Returns by year (%)\n")
    md.append(md_table(yr.round(1), nd=1))
    return md, equities, perf


def _equal_weight_masked(p: Panel, mask: pd.DataFrame, index, start_equity: float) -> pd.Series:
    px = p.adj_close.reindex(index)
    rets = px.pct_change().where(px.shift(1).notna() & mask.reindex(index).shift(1, fill_value=False))
    return (1 + rets.mean(axis=1).fillna(0.0)).cumprod() * start_equity


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(ROOT / "research" / "swing_tables.md"))
    ap.add_argument("--no-chart", action="store_true")
    args = ap.parse_args()
    t0 = time.time()
    cfg = json.loads(CONFIG.read_text())
    acct, costs = cfg["account"], cfg["costs"]
    base_cfg = SwingConfig(start_equity=acct["start_equity"], risk_pct=acct["risk_pct"],
                           max_position_pct=acct["max_position_pct"],
                           overnight_position_pct=acct["overnight_position_pct"],
                           slippage_bps=costs["slippage_bps"], commission_per_share=costs["commission_per_share"],
                           commission_min=costs["commission_min"])

    syms = load_universe("swing")
    daily = load_daily_history(syms + BENCH)
    trade_syms = [s for s in syms if s in daily]
    panel = build_panel(daily, trade_syms)
    bench_panel = build_panel(daily, BENCH)
    earn_days = reaction_days(load_earnings(trade_syms), panel.dates)
    feats = compute_features(panel, earn_days)
    spy = bench_panel.close["SPY"]
    spy_up = (spy > spy.rolling(200).mean()).shift(1)
    added = load_sp500_date_added()
    pit = pd.DataFrame(False, index=panel.dates, columns=panel.symbols)
    for s in panel.symbols:
        if s in added.index:
            pit[s] = panel.dates >= added[s]
    print(f"data ready: {len(trade_syms)} symbols, {len(panel.dates)} days in {time.time() - t0:.0f}s; "
          f"S&P members on 2010-01-04: {int(pit.loc['2010-01-04'].sum())}, today: {int(pit.iloc[-1].sum())}", flush=True)

    RESULTS.mkdir(parents=True, exist_ok=True)
    md = ["# Swing backtests - auto-generated tables\n",
          f"Daily bars from Yahoo, {cfg['period']['start']} to {panel.dates[-1].date()}. In-sample 2010-2018, "
          f"out-of-sample 2019 onward. Costs: {costs['slippage_bps']:.0f} bps slippage per side + "
          f"${costs['commission_per_share']}/share (min ${costs['commission_min']}). "
          f"Generated {pd.Timestamp.now(tz='America/New_York'):%Y-%m-%d %H:%M} ET by `python -m daytrader.swing.run_swing`.\n"]
    all_eq, all_perf = {}, {}
    for uni, mask in [("pit", pit), ("survivor", None)]:
        sec, eqs, perf = run_universe(uni, panel, feats, cfg, base_cfg, mask, spy_up, bench_panel, trade_syms)
        md += sec
        all_eq[uni], all_perf[uni] = eqs, perf
        pd.DataFrame(eqs).to_csv(RESULTS / f"{uni}_equity_curves.csv")
    Path(args.out).write_text("\n".join(md) + "\n")

    if not args.no_chart:
        try:
            import matplotlib

            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            fig, axes = plt.subplots(1, 2, figsize=(14, 5.5), dpi=120, sharey=True)
            for ax, uni in zip(axes, ["pit", "survivor"]):
                eqs = all_eq[uni]
                for name in ["GS+LB, SPY>200d", "GS+LB", "LB", "GS", "buy&hold SPY", "buy&hold QQQ", "buy&hold RSP"]:
                    ax.plot(eqs[name].index, eqs[name].values, label=name,
                            lw=1.6 if "buy" not in name else 1.1, ls="-" if "buy" not in name else "--")
                ax.set_yscale("log")
                ax.set_title(("A. " if uni == "pit" else "B. ") + UNIVERSE_LABEL[uni], fontsize=10)
                ax.grid(alpha=0.3)
            axes[0].legend(loc="upper left", fontsize=8)
            fig.suptitle("Her swing setups vs buy and hold, $25K start (log scale)")
            fig.tight_layout()
            fig.savefig(ROOT / "research" / "swing_equity.png")
        except ImportError:
            print("matplotlib not installed; skipped chart")
    print(f"wrote {args.out} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
