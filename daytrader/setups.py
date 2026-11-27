"""Long and short setups: an entry signal and an initial stop for every 5m bar.

Every setup is decided on a bar's close using only information known then.
All setups share the same exit plan as her IBKR bot (mirrored for shorts):
take 1/3 at 0.75R, stop to breakeven at 1R, then trail behind 5-minute swing
points, flat at 15:51.

Setups (see config/playbook_ls_v1.json):
* tjl            - L1 Trend Join Long: her rules.json, unchanged
* tjs            - S1 Trend Join Short: the exact mirror (gap down, breaks PDL/PML/LOD)
* vwap_long      - L2: gap-up stock pulls back into VWAP and closes back above it
* vwap_short     - S2: gap-down stock bounces into VWAP and closes back below it
* gap_fade_short - S3: failed gap-up, loses the premarket low and VWAP
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
import pandas as pd

from .features import RVOL_COLUMNS, entry_signals
from .params import CONFIG_DIR, Params, _deep_merge


@dataclass(frozen=True)
class SetupConfig:
    id: str
    type: str
    side: int  # +1 long, -1 short
    min_gap_pct: float = 3.0
    trend_filter: str = "none"
    rvol_min: float | None = None
    window: tuple[str, str] = ("10:05", "15:30")
    stop_buffer_pct: float = 1.0
    block_on_ssr: bool = False
    require_gap_hold: bool = False
    min_price: float = 3.0
    description: str = field(default="", compare=False)


def _minutes(hhmm: str) -> int:
    hh, mm = hhmm.split(":")
    return int(hh) * 60 + int(mm)


def _trend_mask(f: pd.DataFrame, rule: str) -> pd.Series:
    if rule == "none":
        return pd.Series(True, index=f.index)
    direction, ma = rule.split("_", 1)  # e.g. above_sma200
    if direction == "above":
        return f["prev_close"] > f[ma]
    if direction == "below":
        return f["prev_close"] < f[ma]
    raise ValueError(f"unknown trend filter {rule}")


def setup_arrays(f: pd.DataFrame, cfg: SetupConfig, p: Params) -> tuple[pd.Series, pd.Series]:
    """Return (signal, initial_stop) Series aligned with the feature frame."""
    if f.empty:
        return pd.Series(dtype=bool), pd.Series(dtype=float)
    o, h, l, c = f["Open"], f["High"], f["Low"], f["Close"]
    if cfg.type == "tjl":
        sig = entry_signals(f, p)
        if p.stop_rule == "lod_minus_1pct":
            stop = f["lod"] * 0.99
        else:  # report version: lower of PMH-1% and LOD
            stop = np.fmin(f["pmh"] * 0.99, f["lod"])
    else:
        lo, hi = (_minutes(t) for t in cfg.window)
        base = f["complete_day"] & (f["end_min"] >= lo) & (f["end_min"] <= hi) & (c >= cfg.min_price)
        base &= _trend_mask(f, cfg.trend_filter)
        gap_pct = f["gap_open"] * 100.0
        buf = cfg.stop_buffer_pct / 100.0
        if cfg.type == "tjs":
            sig = base & (gap_pct <= -cfg.min_gap_pct) & (c < f["pdl"]) & (c < f["pml"]) & (c < f["lod_prev"])
            if cfg.rvol_min is not None:
                sig &= f[RVOL_COLUMNS[p.rvol_mode]] >= cfg.rvol_min
            stop = f["hod"] * (1 + buf)
        elif cfg.type == "vwap_long":
            sig = base & (gap_pct >= cfg.min_gap_pct) & (l <= f["vwap"]) & (c > f["vwap"]) & (c > o)
            if cfg.require_gap_hold:
                sig &= f["lod"] > f["prev_close"]
            prev_low = f.groupby("date", sort=False)["Low"].shift(1)
            stop = np.fmin(l, prev_low) * (1 - buf)
        elif cfg.type == "vwap_short":
            sig = base & (gap_pct <= -cfg.min_gap_pct) & (h >= f["vwap"]) & (c < f["vwap"]) & (c < o)
            if cfg.require_gap_hold:
                sig &= f["hod"] < f["prev_close"]
            prev_high = f.groupby("date", sort=False)["High"].shift(1)
            stop = np.fmax(h, prev_high) * (1 + buf)
        elif cfg.type == "gap_fade_short":
            sig = base & (gap_pct >= cfg.min_gap_pct) & (c < f["pml"]) & (c < f["vwap"]) & (c < f["lod_prev"])
            stop = f["hod"] * (1 + buf)
        else:
            raise ValueError(f"unknown setup type {cfg.type}")
    if cfg.side == -1 and cfg.block_on_ssr:
        sig &= ~f["ssr_active"].fillna(False).astype(bool)
    valid = (stop < c) if cfg.side == 1 else (stop > c)
    sig = (sig & valid).fillna(False).astype(bool)
    return sig, stop.astype(float)


@dataclass
class Playbook:
    name: str
    setups: list[SetupConfig]
    regime: str = "none"
    description: str = ""


def _setup_from_dict(d: dict) -> SetupConfig:
    side = {"long": 1, "short": -1}[d["side"]]
    kwargs = {k: v for k, v in d.items() if k in SetupConfig.__dataclass_fields__ and k not in ("side",)}
    if "window" in kwargs:
        kwargs["window"] = tuple(kwargs["window"])
    return SetupConfig(side=side, **kwargs)


def load_playbook(
    path: str | Path = CONFIG_DIR / "playbook_ls_v1.json",
    portfolio: str = "all",
    variant: str | None = None,
) -> Playbook:
    """Load the setups of one portfolio (e.g. 'all', 'long_only') with an optional variant."""
    cfg = json.loads(Path(path).read_text())
    setups = {s["id"]: copy.deepcopy(s) for s in cfg["setups"]}
    regime = cfg.get("regime", "none")
    name = f"{portfolio}"
    if variant:
        v = cfg["variants"][variant]
        for sid, ov in v.get("setups", {}).items():
            setups[sid] = _deep_merge(setups[sid], ov)
        regime = v.get("regime", regime)
        name = f"{portfolio}+{variant}"
    ids = cfg["portfolios"][portfolio]
    return Playbook(
        name=name,
        setups=[_setup_from_dict(setups[i]) for i in ids],
        regime=regime,
        description=cfg.get("description", ""),
    )


def market_regime_up(spy_daily: pd.DataFrame, ma: int = 20) -> pd.Series:
    """True on day d if SPY's close on d-1 was above its MA (known before the open)."""
    close = spy_daily["Close"].sort_index()
    up = close > close.rolling(ma, min_periods=ma).mean()
    up = up.where(close.rolling(ma, min_periods=ma).mean().notna())
    return up.shift(1)
