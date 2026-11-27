"""Portfolio-level, bar-by-bar simulator for long and short day trades.

Execution model (mirrors her IBKR bot, which wakes up every 5 minutes):
* Entry rules are checked when a 5-minute bar closes; the order fills at the
  next bar's open plus slippage (buys pay up, short sales get less).
* The protective stop is a real broker stop order, so it can trigger inside
  any bar. If a bar opens through the stop, the fill is that (worse) open.
* Partial exits, the breakeven move and trailing-stop moves are decided on bar
  closes (like her cycle.py) and executed at the next bar's open.
* Everything left is closed at the close of the 15:50 bar (her bot force-closes
  in the 15:51-16:00 window).
* If one bar touches both the stop and a profit target, the stop is assumed
  to have hit first (pessimistic).
* Shorts are the exact mirror of longs (stop above, trail behind swing highs).
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .features import BAR_MIN, N_REG_BARS, REG_START_MIN, RVOL_COLUMNS
from .params import Params


def _first_idx_ending_at_or_after(hh: int, mm: int) -> int:
    target = hh * 60 + mm
    for i in range(N_REG_BARS):
        if REG_START_MIN + i * BAR_MIN + BAR_MIN >= target:
            return i
    return N_REG_BARS - 1


def _last_idx_ending_at_or_before(hh: int, mm: int) -> int:
    target = hh * 60 + mm
    last = -1
    for i in range(N_REG_BARS):
        if REG_START_MIN + i * BAR_MIN + BAR_MIN <= target:
            last = i
    return last


@dataclass
class SetupDay:
    rank: int
    setup_id: str
    side: int
    signal: np.ndarray
    stop: np.ndarray


@dataclass
class DayBars:
    """One symbol's regular session (78 five-minute bars) on one day."""

    times: list
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    ema21: np.ndarray
    gap_open: float
    chg: np.ndarray
    rvol: np.ndarray
    setups: list[SetupDay]

    @classmethod
    def from_frame(cls, g: pd.DataFrame, setups: list[tuple], rvol_col: str) -> "DayBars":
        """setups: list of (rank, setup_id, side, signal_array, stop_array) aligned with g."""
        g_sorted = g.sort_values("bar_idx")
        order = np.argsort(g["bar_idx"].to_numpy(), kind="stable")
        idx = g_sorted["bar_idx"].to_numpy()

        def place(values: np.ndarray, fill, dtype) -> np.ndarray:
            out = np.full(N_REG_BARS, fill, dtype=dtype)
            out[idx] = np.asarray(values)[order]
            return out

        def col(name: str) -> np.ndarray:
            return place(g[name].to_numpy(dtype=float), np.nan, float)

        times = [None] * N_REG_BARS
        for k, ts in zip(idx, g_sorted.index):
            times[k] = ts
        return cls(
            times=times,
            open=col("Open"),
            high=col("High"),
            low=col("Low"),
            close=col("Close"),
            ema21=col("ema21"),
            gap_open=float(g_sorted["gap_open"].iloc[0]),
            chg=col("chg"),
            rvol=col(rvol_col),
            setups=[
                SetupDay(rank, sid, side, place(sig, False, bool), place(stop, np.nan, float))
                for rank, sid, side, sig, stop in setups
            ],
        )


@dataclass
class Position:
    symbol: str
    setup_id: str
    side: int
    date: pd.Timestamp
    decision_idx: int
    decision_time: pd.Timestamp
    decision_price: float
    qty: int
    initial_stop: float
    r_plan: float
    gap_open: float
    chg_at_signal: float
    rvol_at_signal: float
    stop: float = 0.0
    entry: float = float("nan")
    fill_time: pd.Timestamp | None = None
    open_qty: int = 0
    state: str = "pre_be"
    pending_qty: int = 0
    pending_reason: str = ""
    targets_done: int = 0
    max_high: float = -math.inf
    min_low: float = math.inf
    commissions: float = 0.0
    legs: list = field(default_factory=list)


class Simulator:
    def __init__(self, p: Params):
        self.p = p
        self.slip = p.slippage_bps / 1e4
        self.fc_idx = _first_idx_ending_at_or_after(p.force_close.hour, p.force_close.minute)
        self.win_lo = _first_idx_ending_at_or_after(p.earliest_entry.hour, p.earliest_entry.minute)
        self.win_hi = _last_idx_ending_at_or_before(p.latest_entry.hour, p.latest_entry.minute)
        self.trades: list[dict] = []
        self.legs: list[dict] = []

    # ---- helpers -------------------------------------------------------
    def commission(self, qty: int) -> float:
        if qty <= 0:
            return 0.0
        return max(self.p.commission_min, self.p.commission_per_share * qty)

    def size(self, price: float, r: float) -> int:
        p = self.p
        risk_usd = p.portfolio_value * p.risk_pct / 100.0
        cap_usd = p.portfolio_value * p.max_position_pct / 100.0
        if p.max_trade_size_usd:
            cap_usd = min(cap_usd, float(p.max_trade_size_usd))
        return int(min(math.floor(risk_usd / r), math.floor(cap_usd / price)))

    @staticmethod
    def newest_swing_low(lows: np.ndarray, i: int) -> float | None:
        """Newest 5m swing low confirmed by bar i (2 higher lows on each side)."""
        for j in range(i - 2, 1, -1):
            nb = lows[j - 2 : j + 3]
            if not np.all(np.isfinite(nb)):
                continue
            lj = nb[2]
            if lj < nb[0] and lj < nb[1] and lj < nb[3] and lj < nb[4]:
                return float(lj)
        return None

    @staticmethod
    def newest_swing_high(highs: np.ndarray, i: int) -> float | None:
        """Newest 5m swing high confirmed by bar i (2 lower highs on each side)."""
        for j in range(i - 2, 1, -1):
            nb = highs[j - 2 : j + 3]
            if not np.all(np.isfinite(nb)):
                continue
            hj = nb[2]
            if hj > nb[0] and hj > nb[1] and hj > nb[3] and hj > nb[4]:
                return float(hj)
        return None

    def _px(self, pos: Position, price: float, market: bool = True) -> float:
        """Exit fill price incl. slippage (sells get less, buy-to-cover pays more)."""
        return price * (1 - pos.side * self.slip) if market else price

    @staticmethod
    def _tighten(pos: Position, new_stop: float) -> None:
        pos.stop = max(pos.stop, new_stop) if pos.side == 1 else min(pos.stop, new_stop)

    def _exit(self, pos: Position, qty: int, price: float, ts, reason: str) -> None:
        qty = min(qty, pos.open_qty)
        if qty <= 0:
            return
        fee = self.commission(qty)
        pos.commissions += fee
        pos.open_qty -= qty
        pos.legs.append(
            {
                "symbol": pos.symbol,
                "setup": pos.setup_id,
                "side": pos.side,
                "date": pos.date,
                "time": ts,
                "qty": qty,
                "price": price,
                "reason": reason,
                "pnl_gross": (price - pos.entry) * qty * pos.side,
                "commission": fee,
            }
        )

    def _stop_reason(self, pos: Position) -> str:
        locked = (pos.stop - pos.entry) * pos.side  # >0: stop is on the profit side of entry
        if locked > 0:
            return "trail_stop"
        if pos.state != "pre_be":
            return "be_stop" if locked >= 0 else "stop_after_partial"
        return "stop"

    def _stop_hit(self, pos: Position, o: float, h: float, l: float) -> float | None:
        """Raw stop fill price if the stop traded in this bar, else None."""
        if pos.side == 1:
            if o <= pos.stop:
                return o
            if l <= pos.stop:
                return pos.stop
        else:
            if o >= pos.stop:
                return o
            if h >= pos.stop:
                return pos.stop
        return None

    # ---- per-bar position management ----------------------------------
    def _process_bot(self, pos: Position, b: DayBars, i: int) -> bool:
        p = self.p
        o, h, l, c = b.open[i], b.high[i], b.low[i], b.close[i]
        ts = b.times[i]
        if pos.pending_qty > 0:
            self._exit(pos, pos.pending_qty, self._px(pos, o), ts, pos.pending_reason)
            pos.pending_qty = 0
            if pos.open_qty == 0:
                return True
        pos.max_high = max(pos.max_high, h)
        pos.min_low = min(pos.min_low, l)
        hit = self._stop_hit(pos, o, h, l)
        if hit is not None:
            self._exit(pos, pos.open_qty, self._px(pos, hit), ts, self._stop_reason(pos))
            return True
        if i >= self.fc_idx:
            self._exit(pos, pos.open_qty, self._px(pos, c), ts, "eod")
            return True
        # decisions on the bar close (her cycle.py, every 5 minutes)
        move = (c - pos.entry) * pos.side
        if pos.state == "pre_be":
            if move >= p.breakeven_trigger_r * pos.r_plan:
                self._tighten(pos, pos.entry)
                pos.state = "post_be_no_partial"
            elif move >= p.partial_trigger_r * pos.r_plan:
                pos.pending_qty = max(1, math.ceil(pos.open_qty * p.partial_fraction - 1e-9))
                pos.pending_reason = "partial_0.75R"
                self._tighten(pos, pos.entry * (1 - pos.side * 0.01))
                pos.state = "post_be_partial_done"
        else:
            if pos.side == 1:
                sl = self.newest_swing_low(b.low, i)
                if sl is not None and sl > pos.stop:
                    self._tighten(pos, sl - 0.01)
            else:
                sh = self.newest_swing_high(b.high, i)
                if sh is not None and sh < pos.stop:
                    self._tighten(pos, sh + 0.01)
        return False

    def _process_report(self, pos: Position, b: DayBars, i: int) -> bool:
        if pos.side != 1:
            raise ValueError("the 'report' exit model is defined for longs only")
        p = self.p
        o, h, l, c = b.open[i], b.high[i], b.low[i], b.close[i]
        ts = b.times[i]
        if pos.pending_qty > 0:
            self._exit(pos, pos.pending_qty, self._px(pos, o), ts, pos.pending_reason)
            pos.pending_qty = 0
            if pos.open_qty == 0:
                return True
        pos.max_high = max(pos.max_high, h)
        pos.min_low = min(pos.min_low, l)
        targets = [pos.entry + r * pos.r_plan for r in p.report_targets_r]
        part_qty = max(1, math.ceil(pos.qty * p.partial_fraction - 1e-9))
        if o <= pos.stop:
            self._exit(pos, pos.open_qty, self._px(pos, o), ts, "stop")
            return True
        while pos.targets_done < len(targets) and o >= targets[pos.targets_done]:
            self._exit(pos, part_qty, o, ts, f"target_{p.report_targets_r[pos.targets_done]:g}R")
            pos.targets_done += 1
            if pos.open_qty == 0:
                return True
        if l <= pos.stop:
            self._exit(pos, pos.open_qty, self._px(pos, pos.stop), ts, "stop")
            return True
        while pos.targets_done < len(targets) and h >= targets[pos.targets_done]:
            self._exit(pos, part_qty, targets[pos.targets_done], ts, f"target_{p.report_targets_r[pos.targets_done]:g}R")
            pos.targets_done += 1
            if pos.open_qty == 0:
                return True
        if i >= self.fc_idx:
            self._exit(pos, pos.open_qty, self._px(pos, c), ts, "eod")
            return True
        if pos.targets_done == len(targets) and np.isfinite(b.ema21[i]) and c < b.ema21[i]:
            pos.pending_qty = pos.open_qty
            pos.pending_reason = "ema21_trail"
        return False

    def process_bar(self, pos: Position, b: DayBars, i: int) -> bool:
        if not np.isfinite(b.open[i]):
            return False  # missing bar: nothing traded
        if self.p.exit_model == "report":
            return self._process_report(pos, b, i)
        return self._process_bot(pos, b, i)

    # ---- bookkeeping -----------------------------------------------------
    def _finalize(self, pos: Position) -> None:
        self.legs.extend(pos.legs)
        gross = sum(leg["pnl_gross"] for leg in pos.legs)
        net = gross - pos.commissions
        per_share_risk = abs(pos.entry - pos.initial_stop)
        risk_usd = per_share_risk * pos.qty
        last = pos.legs[-1]
        fav = (pos.max_high - pos.entry) if pos.side == 1 else (pos.entry - pos.min_low)
        adv = (pos.entry - pos.min_low) if pos.side == 1 else (pos.max_high - pos.entry)
        self.trades.append(
            {
                "variant": self.p.name,
                "setup": pos.setup_id,
                "side": "long" if pos.side == 1 else "short",
                "symbol": pos.symbol,
                "date": pos.date,
                "decision_time": pos.decision_time,
                "fill_time": pos.fill_time,
                "exit_time": last["time"],
                "entry": pos.entry,
                "initial_stop": pos.initial_stop,
                "qty": pos.qty,
                "position_usd": pos.entry * pos.qty,
                "risk_usd": risk_usd,
                "pnl_gross": gross,
                "commissions": pos.commissions,
                "pnl_net": net,
                "r_mult": net / risk_usd if risk_usd > 0 else np.nan,
                "exit_reason": last["reason"],
                "n_exits": len(pos.legs),
                "gap_open_pct": pos.gap_open * 100,
                "chg_at_signal_pct": pos.chg_at_signal * 100,
                "rvol_at_signal": pos.rvol_at_signal,
                "stop_dist_pct": per_share_risk / pos.entry * 100,
                "mfe_r": fav / per_share_risk if per_share_risk > 0 else np.nan,
                "mae_r": adv / per_share_risk if per_share_risk > 0 else np.nan,
                "hold_min": (last["time"] - pos.fill_time).total_seconds() / 60 + BAR_MIN,
            }
        )

    # ---- one trading day across all symbols -----------------------------
    def run_day(self, day: pd.Timestamp, bars: dict[str, DayBars]) -> None:
        p = self.p
        open_pos: dict[str, Position] = {}
        pending: dict[str, Position] = {}
        traded: set[str] = set()
        trades_today = 0
        symbols = sorted(bars)
        for i in range(N_REG_BARS):
            # 1) fills for orders decided at the previous bar's close
            for sym, pos in list(pending.items()):
                b = bars[sym]
                o = b.open[i]
                if not np.isfinite(o):
                    trades_today -= 1
                    continue
                pos.entry = o * (1 + pos.side * self.slip)
                pos.fill_time = b.times[i]
                pos.open_qty = pos.qty
                pos.commissions += self.commission(pos.qty)
                open_pos[sym] = pos
            pending.clear()
            # 2) manage open positions through bar i
            for sym, pos in list(open_pos.items()):
                if self.process_bar(pos, bars[sym], i):
                    self._finalize(pos)
                    del open_pos[sym]
            # 3) new entries decided on bar i's close
            if not (self.win_lo <= i <= self.win_hi and i < N_REG_BARS - 1):
                continue
            cands = []
            for s in symbols:
                if s in open_pos or s in pending or (not p.allow_reentry_same_day and s in traded):
                    continue
                for st in bars[s].setups:  # setups are in priority order
                    if st.signal[i]:
                        cands.append((s, st))
                        break
            if not cands:
                continue
            if p.candidate_priority == "gap_desc":
                if p.gap_mode == "open":
                    cands.sort(key=lambda x: bars[x[0]].gap_open * x[1].side, reverse=True)
                else:
                    cands.sort(key=lambda x: bars[x[0]].chg[i] * x[1].side, reverse=True)
            for sym, st in cands:
                if len(open_pos) + len(pending) >= p.max_concurrent:
                    break
                if trades_today >= p.max_trades_per_day:
                    break
                b = bars[sym]
                price = b.close[i]
                stop = st.stop[i]
                r = (price - stop) * st.side
                if not np.isfinite(r) or r <= 0:
                    continue
                qty = self.size(price, r)
                if qty < 1:
                    continue
                pending[sym] = Position(
                    symbol=sym,
                    setup_id=st.setup_id,
                    side=st.side,
                    date=day,
                    decision_idx=i,
                    decision_time=b.times[i] + pd.Timedelta(minutes=BAR_MIN),
                    decision_price=price,
                    qty=qty,
                    initial_stop=stop,
                    stop=stop,
                    r_plan=r,
                    gap_open=b.gap_open,
                    chg_at_signal=b.chg[i],
                    rvol_at_signal=b.rvol[i],
                )
                trades_today += 1
                traded.add(sym)
        # safety net: anything still open (e.g. missing last bars) closes at its last price
        for sym, pos in open_pos.items():
            b = bars[sym]
            valid = np.where(np.isfinite(b.close))[0]
            k = int(valid[-1])
            self._exit(pos, pos.open_qty, self._px(pos, b.close[k]), b.times[k], "eod_missing_data")
            self._finalize(pos)


@dataclass
class BacktestResult:
    params: Params
    trades: pd.DataFrame
    legs: pd.DataFrame
    trading_days: pd.DatetimeIndex
    n_signal_symbol_days: int
    playbook: str = "L1_only"


def run_backtest(
    features: dict[str, pd.DataFrame],
    p: Params,
    setups: list | None = None,
    regime: str = "none",
    market_up: pd.Series | None = None,
    playbook_name: str = "L1_only",
) -> BacktestResult:
    """Run one parameter set over pre-built feature frames (symbol -> frame).

    setups: list of SetupConfig (default: her Trend Join Long only).
    regime: "none" or "spy_sma20_switch" (longs only when SPY closed above its
            20-day average the day before, shorts only when below).
    """
    from .setups import SetupConfig, setup_arrays  # local import avoids a cycle

    if setups is None:
        setups = [SetupConfig(id="L1_trend_join_long", type="tjl", side=1)]
    rvol_col = RVOL_COLUMNS[p.rvol_mode]
    per_day: dict[pd.Timestamp, dict[str, DayBars]] = defaultdict(dict)
    all_days: set[pd.Timestamp] = set()
    for sym, f in features.items():
        if f.empty:
            continue
        all_days.update(f.loc[f["complete_day"], "date"].unique())
        arrays = []
        any_sig = pd.Series(False, index=f.index)
        if regime != "none" and market_up is not None:
            m = f["date"].map(market_up)
            long_ok = (m == True).to_numpy()  # noqa: E712 (NaN -> no trade)
            short_ok = (m == False).to_numpy()  # noqa: E712
        for rank, cfg in enumerate(setups):
            sig, stop = setup_arrays(f, cfg, p)
            if regime != "none" and market_up is not None:
                sig = sig & (long_ok if cfg.side == 1 else short_ok)
            arrays.append((rank, cfg, sig, stop))
            any_sig |= sig
        if not any_sig.any():
            continue
        days_with = f.loc[any_sig, "date"].unique()
        sub_mask = f["date"].isin(days_with) & f["complete_day"]
        sub = f[sub_mask]
        for day, g in sub.groupby("date"):
            loc = g.index
            day_setups = [
                (rank, cfg.id, cfg.side, sig.loc[loc].to_numpy(), stop.loc[loc].to_numpy())
                for rank, cfg, sig, stop in arrays
            ]
            per_day[day][sym] = DayBars.from_frame(g, day_setups, rvol_col)
    sim = Simulator(p)
    for day in sorted(per_day):
        sim.run_day(day, per_day[day])
    return BacktestResult(
        params=p,
        trades=pd.DataFrame(sim.trades),
        legs=pd.DataFrame(sim.legs),
        trading_days=pd.DatetimeIndex(sorted(all_days)),
        n_signal_symbol_days=sum(len(v) for v in per_day.values()),
        playbook=playbook_name,
    )
