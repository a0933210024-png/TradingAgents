"""Daily portfolio simulator for swing / overnight strategies.

Order of events each trading day:
1. At the open: sell positions flagged the evening before (trailing exit or
   overnight hold); a stop that the open gaps through fills at the open.
2. New 'open' entries (signals that only need today's open), with the stop
   checked against the rest of the day.
3. During the day: stops hit by the low fill at the stop price.
4. At the close: time exits, 'next_close' exits, trailing-exit flags
   (close below the EMA -> sell at the next open), then new 'close' entries.
5. Mark to market at the close.

Sizing: 1% of current equity at risk per trade (entry minus stop), capped at
20% of equity per position and by the cash available (no margin). Overnight
trades have no stop and use a fixed share of equity.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .rules import Features, Panel, StrategySignals


@dataclass
class SwingConfig:
    start_equity: float = 25_000.0
    risk_pct: float = 1.0
    max_position_pct: float = 20.0
    overnight_position_pct: float = 10.0
    slippage_bps: float = 10.0
    commission_per_share: float = 0.005
    commission_min: float = 1.0
    unconstrained: bool = False  # take every signal with a fixed notional (to measure the raw edge)
    fixed_notional: float = 10_000.0
    market_filter: pd.Series | None = None  # date -> bool, new entries only when True


@dataclass
class _Pos:
    strat: int
    j: int
    k_entry: int
    entry: float
    shares: int
    stop: float
    risk_ps: float
    tag: str
    pending: str = ""
    commissions: float = 0.0


@dataclass
class SwingResult:
    trades: pd.DataFrame
    equity: pd.Series
    exposure: pd.Series
    config: SwingConfig
    strategies: list[str] = field(default_factory=list)


def simulate(p: Panel, f: Features, strategies: list[StrategySignals], cfg: SwingConfig,
             start: str, end: str | None = None) -> SwingResult:
    dates = p.dates
    k0 = int(dates.searchsorted(pd.Timestamp(start)))
    k1 = len(dates) - 1 if end is None else int(dates.searchsorted(pd.Timestamp(end), side="right")) - 1
    O, H, L, C = (x.to_numpy(dtype=float) for x in (p.open, p.high, p.low, p.close))
    ema = {"ema10": f.ema10.to_numpy(dtype=float), "ema21": f.ema21.to_numpy(dtype=float)}
    sym = p.symbols
    S = [(s, s.signal.to_numpy(dtype=bool), s.stop.to_numpy(dtype=float), s.score.to_numpy(dtype=float),
          s.tag.to_numpy() if s.tag is not None else None) for s in strategies]
    allow = None
    if cfg.market_filter is not None:
        allow = cfg.market_filter.reindex(dates).fillna(False).astype(bool).to_numpy()

    slip = cfg.slippage_bps / 1e4
    cash = cfg.start_equity
    positions: list[_Pos] = []
    trades: list[dict] = []
    eq_vals, ex_vals = [], []
    last_close = np.full(len(sym), np.nan)

    def fee(n: int) -> float:
        return max(cfg.commission_min, cfg.commission_per_share * n)

    def equity_now(k: int, use_close: bool) -> float:
        val = cash
        for ps in positions:
            px = C[k, ps.j] if use_close and np.isfinite(C[k, ps.j]) else last_close[ps.j]
            if not np.isfinite(px):
                px = ps.entry
            val += ps.shares * px
        return val

    def close_pos(ps: _Pos, k: int, price: float, reason: str) -> None:
        nonlocal cash
        exit_px = price * (1 - slip)
        c = fee(ps.shares)
        ps.commissions += c
        if not cfg.unconstrained:
            cash += ps.shares * exit_px - c
        gross = (exit_px - ps.entry) * ps.shares
        net = gross - ps.commissions
        st = strategies[ps.strat]
        trades.append({
            "strategy": st.name, "symbol": sym[ps.j], "tag": ps.tag,
            "entry_date": dates[ps.k_entry], "exit_date": dates[k], "hold_days": k - ps.k_entry,
            "entry": ps.entry, "exit": exit_px, "shares": ps.shares, "notional": ps.entry * ps.shares,
            "pnl_gross": gross, "commissions": ps.commissions, "pnl": net,
            "ret_pct": net / (ps.entry * ps.shares) * 100,
            "r_mult": net / (ps.risk_ps * ps.shares) if ps.risk_ps > 0 else np.nan,
            "exit_reason": reason,
        })
        positions.remove(ps)

    def try_enter(si: int, kind: str, k: int) -> None:
        nonlocal cash
        st, sig, stop_a, score_a, tag_a = S[si]
        if allow is not None and not allow[k]:
            return
        cand = np.flatnonzero(sig[k])
        if len(cand) == 0:
            return
        held = {ps.j for ps in positions} if not cfg.unconstrained else {ps.j for ps in positions if ps.strat == si}
        order = sorted(cand, key=lambda j: -np.nan_to_num(score_a[k, j], nan=-1e9))
        for j in order:
            if j in held:
                continue
            raw = O[k, j] if kind == "open" else C[k, j]
            if not np.isfinite(raw) or raw <= 0:
                continue
            px = raw * (1 + slip)
            stop = stop_a[k, j]
            has_stop = np.isfinite(stop)
            if has_stop and stop >= px:
                continue
            if cfg.unconstrained:
                shares = int(cfg.fixed_notional // px)
            else:
                eq = equity_now(k, use_close=(kind == "close"))
                budget = cash - fee(1000)
                if has_stop:
                    shares = min(eq * cfg.risk_pct / 100 / (px - stop), eq * cfg.max_position_pct / 100 / px, budget / px)
                else:
                    shares = min(eq * cfg.overnight_position_pct / 100 / px, budget / px)
                shares = int(math.floor(max(shares, 0)))
            if shares < 1:
                continue
            c = fee(shares)
            if not cfg.unconstrained:
                cash -= shares * px + c
            tag = str(tag_a[k, j]) if tag_a is not None else ""
            ps = _Pos(si, j, k, px, shares, stop if has_stop else np.nan, (px - stop) if has_stop else 0.0, tag,
                      commissions=c)
            if st.exit == "next_open":
                ps.pending = "next_open"
            positions.append(ps)
            held.add(j)
            if kind == "open" and has_stop and L[k, j] <= stop:  # stopped later the same day
                close_pos(ps, k, stop, "stop")

    for k in range(k0, k1 + 1):
        # 1) open: flagged exits and gap-through stops
        for ps in list(positions):
            o = O[k, ps.j]
            if not np.isfinite(o):
                continue
            if ps.pending:
                close_pos(ps, k, o, ps.pending)
            elif np.isfinite(ps.stop) and o <= ps.stop:
                close_pos(ps, k, o, "stop_gap")
        # 2) entries at the open
        for si, (st, *_rest) in enumerate(S):
            if st.entry == "open":
                try_enter(si, "open", k)
        # 3) stops during the day (positions entered before today)
        for ps in list(positions):
            if ps.k_entry < k and np.isfinite(ps.stop) and np.isfinite(L[k, ps.j]) and L[k, ps.j] <= ps.stop:
                close_pos(ps, k, ps.stop, "stop")
        # 4) at the close: exits, flags, then entries
        for ps in list(positions):
            c = C[k, ps.j]
            if not np.isfinite(c):
                continue
            st = strategies[ps.strat]
            if st.exit == "next_close" and k > ps.k_entry:
                close_pos(ps, k, c, "next_close")
                continue
            if st.exit == "trail" and k - ps.k_entry >= st.max_hold_days:
                close_pos(ps, k, c, "time")
                continue
            # 'close' entries are added after this loop, so they are first checked the next day
            if st.exit == "trail" and st.trail in ema:
                e = ema[st.trail][k, ps.j]
                if np.isfinite(e) and c < e:
                    ps.pending = "trail"
        for si, (st, *_rest) in enumerate(S):
            if st.entry == "close":
                try_enter(si, "close", k)
        # 5) mark to market
        row = C[k]
        ok = np.isfinite(row)
        last_close[ok] = row[ok]
        eq = equity_now(k, use_close=True)
        eq_vals.append(eq)
        ex_vals.append(0.0 if eq <= 0 else sum(ps.shares * (last_close[ps.j] if np.isfinite(last_close[ps.j]) else ps.entry) for ps in positions) / eq)
    for ps in list(positions):  # close what is left at the last close
        px = last_close[ps.j] if np.isfinite(last_close[ps.j]) else ps.entry
        close_pos(ps, k1, px, "end")
    idx = dates[k0 : k1 + 1]
    return SwingResult(pd.DataFrame(trades), pd.Series(eq_vals, index=idx), pd.Series(ex_vals, index=idx), cfg,
                       [s.name for s in strategies])
