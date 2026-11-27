"""Backtest Humbled Trader's premarket selection and long/short bias on daily bars.

Usage (from the repo root):
    python -m daytrader.premarket.run_premarket

Universe: S&P 500, each stock only after it joined the index (Wikipedia
'Date added'), 2010 to today. Every gap of >= 3% is a candidate.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..metrics import profit_factor
from ..swing.data import load_daily_history, load_earnings, reaction_days
from ..swing.report import perf_stats, yearly_returns
from ..swing.rules import build_panel, compute_features
from ..universe import SECTOR_ETF, load_sp500, load_sp500_date_added, load_sp500_sectors
from .sec import load_filings
from .selection import build_candidates, classify, daily_watchlist, sec_catalysts

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "daytrader" / "results" / "premarket"
IS_END = "2018-12-31"


def md_table(df: pd.DataFrame, nd: int = 2) -> str:
    d = df.copy()
    for col in d.columns:
        if d[col].dtype.kind == "f":
            d[col] = d[col].map(lambda v: "-" if pd.isna(v) else (f"{v:,.0f}" if abs(v) >= 1000 else f"{v:.{nd}f}"))
    d = d.reset_index()
    out = ["| " + " | ".join(map(str, d.columns)) + " |", "|" + "---|" * len(d.columns)]
    out += ["| " + " | ".join(map(str, r)) + " |" for r in d.itertuples(index=False)]
    return "\n".join(out)


def ret_stats(r: pd.Series) -> dict:
    r = r.dropna()
    if r.empty:
        return {"n": 0}
    t = r.mean() / (r.std(ddof=1) / np.sqrt(len(r))) if len(r) > 2 and r.std() > 0 else np.nan
    return {"n": len(r), "avg_%": r.mean(), "win_%": (r > 0).mean() * 100, "PF": profit_factor(r), "t_stat": t}


def bucket_table(c: pd.DataFrame) -> pd.DataFrame:
    rows = {}
    for (b, s), g in c.groupby(["bucket", "side"]):
        ins, oos = g[g["date"] <= IS_END], g[g["date"] > IS_END]
        row = {"side": {1: "long", -1: "short", 0: "-"}[s]}
        if s == 0:
            long_r, short_r = g["ret_o2c_long"], g["ret_o2c_short"]
            row.update({"n": len(g), "avg_%": np.nan, "if long avg_%": long_r.mean(), "if short avg_%": short_r.mean()})
        else:
            st = ret_stats(g["ret_open"])
            row.update({"n": st["n"], "avg_%": st.get("avg_%"), "win_%": st.get("win_%"), "PF": st.get("PF"),
                        "t_stat": st.get("t_stat"), "2010-18 avg_%": ins["ret_open"].mean(),
                        "2019- avg_%": oos["ret_open"].mean(),
                        "wait fill_%": g["ret_wait"].notna().mean() * 100, "wait avg_%": g["ret_wait"].mean()})
            if s == 1:
                row["hold 1 day avg_%"] = g["ret_hold1_long"].mean()
                row["hold 5 days avg_%"] = g["ret_hold5_long"].mean()
        rows[b] = row
    out = pd.DataFrame(rows).T
    out.index.name = "bucket (her rule)"
    cols = ["side", "n", "avg_%", "win_%", "PF", "t_stat", "2010-18 avg_%", "2019- avg_%", "wait fill_%", "wait avg_%",
            "hold 1 day avg_%", "hold 5 days avg_%", "if long avg_%", "if short avg_%"]
    out = out[[c for c in cols if c in out.columns]]
    for col in out.columns:
        if col != "side":
            out[col] = pd.to_numeric(out[col], errors="coerce")
    return out.sort_values(["side", "avg_%"], ascending=[False, False])


def equity_from_daily(trades: pd.DataFrame, calendar: pd.DatetimeIndex, ret_col: str, alloc: float, start_eq: float) -> pd.Series:
    """Each day the account puts `alloc` of equity into that day's picks (split equally), flat at the close."""
    daily = trades.groupby("date")[ret_col].mean() / 100 * alloc
    daily = daily.reindex(calendar).fillna(0.0)
    return (1 + daily).cumprod() * start_eq


def robustness_sections(cand: pd.DataFrame, mk, cal: pd.DatetimeIndex) -> list[str]:
    """Honest checks: pick buckets on 2010-2018 only, test them on 2019 onward; dose-response of the fade."""
    md = []
    t = cand[cand["side"] != 0]
    ins, oos = t[t["date"] <= IS_END], t[t["date"] > IS_END]
    chosen = [b for b, g in ins.groupby("bucket")
              if (st := ret_stats(g["ret_open"]))["n"] >= 100 and st["avg_%"] > 0.10 and st["t_stat"] > 1.5]
    o = oos[oos["bucket"].isin(chosen)]
    rows = {"chosen buckets, all": ret_stats(o["ret_open"])}
    rows.update({b: ret_stats(g["ret_open"]) for b, g in o.groupby("bucket")})
    tb = pd.DataFrame(rows).T
    tb.index.name = "2019- results of rules chosen on 2010-2018"
    md.append("\n## 5. Out-of-sample check: buckets chosen on 2010-2018 (avg > 0.10%, t > 1.5, n >= 100), traded 2019 onward\n")
    md.append(md_table(tb))
    oos_cal = cal[cal > pd.Timestamp(IS_END)]
    picks = o.assign(ag=o["gap_pct"].abs()).sort_values(["date", "ag"], ascending=[True, False]).groupby("date").head(2)
    eq = equity_from_daily(picks, oos_cal, "ret_open", alloc=0.5, start_eq=25_000)
    spy = mk.adj_close["SPY"].reindex(oos_cal).ffill()
    ps, sp = perf_stats(eq), perf_stats(spy / spy.iloc[0] * 25_000)
    corr = np.corrcoef(eq.pct_change().fillna(0), spy.pct_change().fillna(0))[0, 1]
    md.append(f"\nTop 2 a day from those buckets, 50% of equity, 2019 onward: CAGR {ps['cagr_%']:.2f}%, max DD "
              f"{ps['max_dd_%']:.1f}%, Sharpe {ps['sharpe']:.2f}, correlation with SPY {corr:.2f}. "
              f"SPY: CAGR {sp['cagr_%']:.2f}%, max DD {sp['max_dd_%']:.1f}%, Sharpe {sp['sharpe']:.2f}.\n")
    nonews = cand[(cand["gap_pct"] > 0) & ~cand["earnings"]
                  & ~cand[[k for k in cand.columns if k.startswith("sec_")]].any(axis=1)]
    dose = nonews.groupby(pd.cut(nonews["run5_pct"], [-100, 0, 5, 10, 20, 1000]), observed=True)["ret_o2c_short"].apply(
        lambda r: pd.Series(ret_stats(r))).unstack()
    dose.index = dose.index.astype(str)
    dose.index.name = "gap up with no news: short at open, by run in the 5 days before"
    md.append("\n## 6. Dose-response: the bigger the run before a no-news gap up, the better the short\n")
    md.append(md_table(dose))
    fade = cand[cand["bucket"] == "UP on air after a run -> short"]
    by_year = fade.groupby(fade["date"].dt.year)["ret_open"].agg(["size", "mean"]).T
    by_year.index = ["trades", "avg_%"]
    md.append("\n### 'UP on air after a run -> short' by year\n")
    md.append(md_table(by_year))
    vix = fade.groupby(np.where(fade["vix_prev"] >= 25, "VIX >= 25", "VIX < 25"))["ret_open"].apply(
        lambda r: pd.Series(ret_stats(r))).unstack()
    md.append("\n### 'UP on air after a run -> short' by VIX\n")
    md.append(md_table(vix))
    return md


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(ROOT / "research" / "premarket_tables.md"))
    args = ap.parse_args()
    t0 = time.time()
    syms = load_sp500()
    extra = ["SPY", "^VIX"] + sorted(set(SECTOR_ETF.values()))
    daily = load_daily_history(syms + extra)
    syms = [s for s in syms if s in daily]
    panel = build_panel(daily, syms)
    feats = compute_features(panel, reaction_days(load_earnings(syms), panel.dates))
    added = load_sp500_date_added()
    members = pd.DataFrame({s: panel.dates >= added[s] if s in added.index else False for s in syms}, index=panel.dates)
    sec = sec_catalysts(load_filings(syms), panel.dates)
    mk = build_panel(daily, [e for e in extra if e in daily])
    spy = mk.close["SPY"]
    market = {
        "spy_gap_pct": (mk.open["SPY"] / spy.shift(1) - 1) * 100,
        "spy_above_sma20": (spy > spy.rolling(20).mean()).shift(1),
        "spy_above_sma200": (spy > spy.rolling(200).mean()).shift(1),
        "vix_prev": mk.close["^VIX"].shift(1) if "^VIX" in mk.close else pd.Series(np.nan, index=mk.dates),
    }
    etf_gap = (mk.open / mk.close.shift(1) - 1) * 100
    sectors = load_sp500_sectors()
    sector_gap = pd.DataFrame({s: etf_gap[SECTOR_ETF[sectors[s]]] if s in sectors.index and SECTOR_ETF.get(sectors[s]) in etf_gap
                               else market["spy_gap_pct"] for s in syms}, index=panel.dates)
    cand = classify(build_candidates(panel, feats, members, None, sec, market, sector_gap))
    print(f"{len(cand)} gap candidates, {cand['date'].nunique()} days, SEC rows {len(sec)} in {time.time() - t0:.0f}s", flush=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    cand.to_csv(RESULTS / "candidates.csv", index=False)

    md = ["# Premarket selection backtest - auto-generated tables\n",
          f"S&P 500 members at the time (Wikipedia 'Date added'), 2010-01 to {panel.dates[-1].date()}, every open gap >= 3% "
          "with price >= $5 and >= $20M a day traded. Returns are per trade after 0.2% round-trip costs. "
          "'avg_%' = enter at the open, exit at the close. 'wait' = enter only after a half-ADR pullback (longs) or bounce "
          "(shorts) from the open, exit at the close. Generated by `python -m daytrader.premarket.run_premarket`.\n"]
    # baselines
    up, dn = cand[cand["gap_pct"] > 0], cand[cand["gap_pct"] < 0]
    base = pd.DataFrame({
        "every gap up, long": ret_stats(up["ret_o2c_long"]), "every gap up, short": ret_stats(up["ret_o2c_short"]),
        "every gap down, long": ret_stats(dn["ret_o2c_long"]), "every gap down, short": ret_stats(dn["ret_o2c_short"]),
    }).T
    base.index.name = "no selection (baseline)"
    md.append("\n## 1. Baseline: trading every gap without her selection rules\n")
    md.append(md_table(base))
    md.append("\n## 2. Her premarket rules: each bucket\n")
    md.append(md_table(bucket_table(cand)))

    # regimes
    traded = cand[cand["side"] != 0].copy()
    traded["regime"] = np.where(traded["vix_prev"] >= 25, "VIX >= 25", "VIX < 25")
    reg = traded.groupby(["side", "regime"])["ret_open"].apply(lambda r: pd.Series(ret_stats(r))).unstack()
    reg.index = reg.index.set_levels([["short" if s == -1 else "long" for s in reg.index.levels[0]], reg.index.levels[1]])
    md.append("\n## 3. Longs vs shorts by market fear (VIX)\n")
    md.append(md_table(reg))

    # watchlists
    cal = panel.dates[panel.dates >= pd.Timestamp("2010-01-01")]
    spy_eq = (mk.adj_close["SPY"].reindex(cal) / mk.adj_close["SPY"].reindex(cal).iloc[0]) * 25_000
    rows, curves = {}, {"buy&hold SPY": spy_eq}
    for top_n in (1, 2, 3):
        for min_score in (0, 4):
            for ret_col in ("ret_open", "ret_wait"):
                w = daily_watchlist(cand, top_n=top_n, min_score=min_score, ret_col=ret_col)
                name = f"top {top_n}, score>={min_score}, {'open entry' if ret_col == 'ret_open' else 'wait for pullback/bounce'}"
                eq = equity_from_daily(w, cal, ret_col, alloc=1.0, start_eq=25_000)
                ps, ins, oos = perf_stats(eq), perf_stats(eq.loc[:IS_END]), perf_stats(eq.loc["2019-01-01":])
                st = ret_stats(w[ret_col])
                rows[name] = {"trades": st["n"], "avg_%": st.get("avg_%"), "win_%": st.get("win_%"), "PF": st.get("PF"),
                              "long share_%": (w["side"] == 1).mean() * 100, "CAGR_%": ps.get("cagr_%"),
                              "max_DD_%": ps.get("max_dd_%"), "sharpe": ps.get("sharpe"),
                              "CAGR 2010-18_%": ins.get("cagr_%"), "CAGR 2019-_%": oos.get("cagr_%")}
                curves[name] = eq
    wl = pd.DataFrame(rows).T
    wl.index.name = "daily watchlist (100% of equity split across the picks, flat every night)"
    spy_ps = perf_stats(spy_eq)
    md.append("\n## 4. Trading only the daily watchlist (her 'focus on 1-2 names')\n")
    md.append(md_table(wl))
    md.append(f"\nBuy and hold SPY over the same period: CAGR {spy_ps['cagr_%']:.2f}%, max DD {spy_ps['max_dd_%']:.1f}%, "
              f"Sharpe {spy_ps['sharpe']:.2f}.\n")
    best = max(rows, key=lambda k: rows[k]["sharpe"] if pd.notna(rows[k]["sharpe"]) else -9)
    yr = pd.DataFrame({best: yearly_returns(curves[best]), "buy&hold SPY": yearly_returns(spy_eq)})
    md.append(f"\n### Returns by year (%): best watchlist by Sharpe ({best}) vs SPY\n")
    md.append(md_table(yr.round(1), nd=1))
    md += robustness_sections(cand, mk, cal)
    pd.DataFrame(curves).to_csv(RESULTS / "watchlist_equity.csv")
    Path(args.out).write_text("\n".join(md) + "\n")
    print(f"wrote {args.out} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
