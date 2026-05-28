"""Parquet cache for time-series data (prices, market cap)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from stockprompt.config import settings


def _path_for(kind: str, ticker: str) -> Path:
    if kind == "prices":
        return settings.prices_cache_dir / f"{ticker}.parquet"
    if kind == "marketcap":
        return settings.marketcap_cache_dir / f"{ticker}.parquet"
    raise ValueError(f"unknown cache kind: {kind}")


def load(kind: str, ticker: str) -> pd.DataFrame | None:
    """Return cached DataFrame indexed by date, or None if no cache."""
    path = _path_for(kind, ticker)
    if not path.exists():
        return None
    df = pd.read_parquet(path)
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"])
        df = df.set_index("date").sort_index()
    return df


def save(kind: str, ticker: str, df: pd.DataFrame) -> int:
    """Merge df with existing cache (dedupe on date index) and persist. Returns row count."""
    if df.empty:
        return 0
    incoming = df.copy()
    if incoming.index.name != "date":
        if "date" in incoming.columns:
            incoming["date"] = pd.to_datetime(incoming["date"])
            incoming = incoming.set_index("date")
        else:
            raise ValueError("DataFrame must have a 'date' column or index")
    incoming = incoming.sort_index()

    existing = load(kind, ticker)
    if existing is not None:
        merged = pd.concat([existing, incoming])
        merged = merged[~merged.index.duplicated(keep="last")].sort_index()
    else:
        merged = incoming

    path = _path_for(kind, ticker)
    merged.reset_index().to_parquet(path, index=False)
    return len(merged)


def last_date(kind: str, ticker: str) -> pd.Timestamp | None:
    df = load(kind, ticker)
    if df is None or df.empty:
        return None
    return df.index.max()
