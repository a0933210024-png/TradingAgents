"""Stock universes for the day-trading backtests."""

from __future__ import annotations

from io import StringIO
from pathlib import Path

import pandas as pd
import requests

UNIVERSE_DIR = Path(__file__).resolve().parent / "universes"
SP500_FILE = UNIVERSE_DIR / "sp500.txt"
WIKI_SP500_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"

# The static fallback universe Humbled Trader lists in her June 2026 premarket
# analyst post ("large and active tickers"). Used as a proxy for the curated
# momentum watchlist she backtested on (her exact 32 names are not public).
HT_MOMENTUM_40 = [
    "NVDA", "AMD", "AVGO", "SMCI", "MRVL", "TSLA", "AAPL", "MSFT", "META", "AMZN",
    "GOOGL", "NFLX", "DELL", "SNOW", "PLTR", "COIN", "MSTR", "SOFI", "RIVN", "NIO",
    "MARA", "RIOT", "BA", "DIS", "JPM", "BAC", "XOM", "CVX", "HOOD", "UBER",
    "CRWD", "PANW", "CELH", "LULU", "NKE", "CAVA", "DKNG", "ARM", "INTC", "MU",
]


def to_yahoo(symbol: str) -> str:
    """Class shares use a dash on Yahoo (BRK.B -> BRK-B)."""
    return symbol.strip().upper().replace(".", "-").replace(" ", "-")


def fetch_sp500_from_wikipedia() -> list[str]:
    html = requests.get(
        WIKI_SP500_URL,
        headers={"User-Agent": "Mozilla/5.0 (research script)"},
        timeout=30,
    ).text
    table = pd.read_html(StringIO(html))[0]
    return sorted({to_yahoo(s) for s in table["Symbol"].astype(str)})


def load_sp500(refresh: bool = False) -> list[str]:
    """Current S&P 500 members (cached in universes/sp500.txt).

    Note: using today's members for past dates adds a little survivorship bias.
    """
    if SP500_FILE.exists() and not refresh:
        lines = SP500_FILE.read_text().splitlines()
        return [ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")]
    symbols = fetch_sp500_from_wikipedia()
    UNIVERSE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = pd.Timestamp.now(tz="America/New_York").strftime("%Y-%m-%d")
    SP500_FILE.write_text(
        f"# S&P 500 members from Wikipedia, fetched {stamp} ({len(symbols)} symbols)\n"
        + "\n".join(symbols)
        + "\n"
    )
    return symbols


def load_universe(name: str, refresh: bool = False) -> list[str]:
    name = name.lower()
    if name == "sp500":
        return load_sp500(refresh=refresh)
    if name in ("ht40", "ht_momentum40"):
        return list(HT_MOMENTUM_40)
    raise ValueError(f"unknown universe: {name}")
