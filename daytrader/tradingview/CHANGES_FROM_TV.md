# Changes made after compiling in TradingView

Fixes needed to get `ht_long_short_v1.pine` to compile in TradingView Desktop (Pine Script v6). Only syntax and type fixes are allowed here; the trading rules are unchanged.

| # | Line | TradingView error | Fix | Effect on rules |
|---|---|---|---|---|
| 1 | 18 | `Undeclared identifier "strategy.commission.cash_per_share"` | Use `strategy.commission.cash_per_contract` | None. For stocks one contract is one share, so the commission is still $0.005 per share. |
