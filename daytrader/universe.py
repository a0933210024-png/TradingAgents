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


SP500_DATES_FILE = UNIVERSE_DIR / "sp500_date_added.csv"


def load_sp500_date_added(refresh: bool = False) -> pd.Series:
    """Date each *current* S&P 500 member joined the index (Wikipedia 'Date added').

    Lets a backtest use a stock only after it was actually in the index, which removes
    the look-ahead of trading future index additions. Members that were later removed
    are still missing (Wikipedia no longer lists them), so some survivorship bias remains.
    """
    if SP500_DATES_FILE.exists() and not refresh:
        df = pd.read_csv(SP500_DATES_FILE, comment="#")
    else:
        html = requests.get(WIKI_SP500_URL, headers={"User-Agent": "Mozilla/5.0 (research script)"}, timeout=30).text
        t = pd.read_html(StringIO(html), flavor="lxml")[0]
        df = pd.DataFrame({"symbol": t["Symbol"].astype(str).map(to_yahoo),
                           "date_added": pd.to_datetime(t["Date added"], errors="coerce").dt.date})
        UNIVERSE_DIR.mkdir(parents=True, exist_ok=True)
        stamp = pd.Timestamp.now(tz="America/New_York").strftime("%Y-%m-%d")
        with open(SP500_DATES_FILE, "w") as fh:
            fh.write(f"# S&P 500 members and the date they were added (Wikipedia, fetched {stamp})\n")
            df.to_csv(fh, index=False)
    return pd.Series(pd.to_datetime(df["date_added"]).values, index=df["symbol"])


SP500_SECTOR_FILE = UNIVERSE_DIR / "sp500_sectors.csv"
SECTOR_ETF = {
    "Information Technology": "XLK", "Financials": "XLF", "Energy": "XLE", "Health Care": "XLV",
    "Consumer Discretionary": "XLY", "Consumer Staples": "XLP", "Industrials": "XLI", "Utilities": "XLU",
    "Materials": "XLB", "Real Estate": "XLRE", "Communication Services": "XLC",
}


def load_sp500_sectors(refresh: bool = False) -> pd.Series:
    """GICS sector of each current S&P 500 member (today's classification)."""
    if SP500_SECTOR_FILE.exists() and not refresh:
        df = pd.read_csv(SP500_SECTOR_FILE, comment="#")
    else:
        html = requests.get(WIKI_SP500_URL, headers={"User-Agent": "Mozilla/5.0 (research script)"}, timeout=30).text
        t = pd.read_html(StringIO(html), flavor="lxml")[0]
        df = pd.DataFrame({"symbol": t["Symbol"].astype(str).map(to_yahoo), "sector": t["GICS Sector"]})
        df.to_csv(SP500_SECTOR_FILE, index=False)
    return pd.Series(df["sector"].values, index=df["symbol"])


NDX_FILE = UNIVERSE_DIR / "nasdaq100.txt"
WIKI_NDX_URL = "https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies"


def load_nasdaq100(refresh: bool = False) -> list[str]:
    """Current Nasdaq-100 members (cached in universes/nasdaq100.txt)."""
    if NDX_FILE.exists() and not refresh:
        lines = NDX_FILE.read_text().splitlines()
        return [ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")]
    html = requests.get(WIKI_NDX_URL, headers={"User-Agent": "Mozilla/5.0 (research script)"}, timeout=30).text
    table = next(t for t in pd.read_html(StringIO(html), flavor="lxml") if "Ticker" in t.columns)
    symbols = sorted({to_yahoo(s) for s in table["Ticker"].astype(str)})
    stamp = pd.Timestamp.now(tz="America/New_York").strftime("%Y-%m-%d")
    NDX_FILE.write_text(f"# Nasdaq-100 members from Wikipedia, fetched {stamp} ({len(symbols)} symbols)\n" + "\n".join(symbols) + "\n")
    return symbols


def load_universe(name: str, refresh: bool = False) -> list[str]:
    name = name.lower()
    if name == "sp500":
        return load_sp500(refresh=refresh)
    if name in ("ht40", "ht_momentum40"):
        return list(HT_MOMENTUM_40)
    if name in ("ndx", "nasdaq100"):
        return load_nasdaq100(refresh=refresh)
    if name == "swing":  # S&P 500 + Nasdaq-100 + her momentum list
        return sorted(set(load_sp500(refresh)) | set(load_nasdaq100(refresh)) | set(HT_MOMENTUM_40))
    raise ValueError(f"unknown universe: {name}")
