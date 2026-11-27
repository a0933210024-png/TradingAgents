"""Turn her rules.json (+ backtest settings + a variant) into one parameter object."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from datetime import time
from pathlib import Path

CONFIG_DIR = Path(__file__).resolve().parent / "config"


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def _hhmm(text: str) -> time:
    hh, mm = text.split(":")
    return time(int(hh), int(mm))


@dataclass(frozen=True)
class Params:
    name: str = "base_bot"
    # universe / entry filters
    min_price: float = 3.0
    d1_above_pdh: bool = True
    d2_prev_close_above_sma200: bool = True
    d3_min_gap_pct: float | None = 3.0
    i1_above_pmh: bool = True
    i2_above_hod: bool = True
    i3_rvol_min: float | None = 2.0
    rvol_lookback_days: int = 14
    # time gates (ET, compared with the 5-minute bar's END time)
    earliest_entry: time = time(10, 5)
    latest_entry: time = time(15, 30)
    force_close: time = time(15, 51)
    # exits
    exit_model: str = "bot"  # "bot" = rules.json as coded in her IBKR bot, "report" = June 2026 plan
    stop_rule: str = "lod_minus_1pct"
    partial_trigger_r: float = 0.75
    partial_fraction: float = 0.3333
    breakeven_trigger_r: float = 1.0
    trail: str = "swing_low_5m_2_2"
    report_targets_r: tuple[float, ...] = (1.0, 2.0)
    # risk / account
    risk_pct: float = 1.0
    max_position_pct: float = 10.0
    max_concurrent: int = 5
    max_trades_per_day: int = 5
    portfolio_value: float = 25_000.0
    max_trade_size_usd: float | None = 2_500.0
    # execution / costs
    slippage_bps: float = 5.0
    commission_per_share: float = 0.005
    commission_min: float = 0.35
    # interpretation of ambiguous rules
    gap_mode: str = "open"  # "open": today's open vs prior close; "live": current price vs prior close
    rvol_mode: str = "time_of_day"  # or "full_day"
    allow_reentry_same_day: bool = True
    candidate_priority: str = "gap_desc"
    description: str = ""
    extra: dict = field(default_factory=dict, compare=False)


def load_params(variant: str = "base_bot", overrides: dict | None = None) -> Params:
    rules = json.loads((CONFIG_DIR / "tjl_rules.json").read_text())
    settings = json.loads((CONFIG_DIR / "backtest_settings.json").read_text())
    variants = json.loads((CONFIG_DIR / "variants.json").read_text())
    if variant not in variants:
        raise KeyError(f"unknown variant {variant!r}; choose from {sorted(variants)}")
    merged = _deep_merge(rules, settings)
    merged = _deep_merge(merged, variants[variant].get("overrides", {}))
    if overrides:
        merged = _deep_merge(merged, overrides)

    daily = merged["daily_filters"]
    intra = merged["intraday_filters"]
    tf = merged["time_filter"]
    ex = merged["exit"]
    risk = merged["risk"]
    acct = merged["account"]
    exe = merged["execution"]
    interp = merged["interpretation"]

    exit_model = interp.get("exit_model", "bot")
    return Params(
        name=variant,
        min_price=float(merged["universe_filters"]["min_price_usd"]),
        d1_above_pdh=bool(daily["D1_above_prior_day_high"]),
        d2_prev_close_above_sma200=bool(daily["D2_prior_close_above_sma200"]),
        d3_min_gap_pct=daily["D3_min_gap_pct_from_prior_close"],
        i1_above_pmh=bool(intra["I1_above_premarket_high"]),
        i2_above_hod=bool(intra["I2_above_today_hod"]),
        i3_rvol_min=intra["I3_rvol_min"],
        rvol_lookback_days=int(intra["I3_rvol_lookback_days"]),
        earliest_entry=_hhmm(tf["earliest_entry_et"]),
        latest_entry=_hhmm(tf["latest_entry_et"]),
        force_close=_hhmm(tf["force_close_et"]),
        exit_model=exit_model,
        stop_rule="min_pmh_minus_1pct_lod" if exit_model == "report" else ex["initial_stop_rule"],
        partial_trigger_r=float(ex["partial_profit_trigger_R"]),
        partial_fraction=float(ex["partial_profit_fraction"]),
        breakeven_trigger_r=float(ex["breakeven_trigger_R"]),
        trail="ema21_close" if exit_model == "report" else ex["post_breakeven_trail"],
        risk_pct=float(risk["max_risk_per_trade_pct"]),
        max_position_pct=float(risk["max_position_size_pct_of_portfolio"]),
        max_concurrent=int(risk["max_concurrent_positions"]),
        max_trades_per_day=int(acct["max_trades_per_day"]),
        portfolio_value=float(acct["portfolio_value_usd"]),
        max_trade_size_usd=acct.get("max_trade_size_usd"),
        slippage_bps=float(exe["slippage_bps"]),
        commission_per_share=float(exe["commission_per_share"]),
        commission_min=float(exe["commission_min_per_order"]),
        gap_mode=interp["gap_mode"],
        rvol_mode=interp["rvol_mode"],
        allow_reentry_same_day=bool(interp["allow_reentry_same_day"]),
        candidate_priority=interp["candidate_priority"],
        description=variants[variant].get("description", ""),
    )


def list_variants() -> list[str]:
    return list(json.loads((CONFIG_DIR / "variants.json").read_text()))
