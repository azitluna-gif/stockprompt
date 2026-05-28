"""KRX adapter — thin wrapper over pykrx, normalizes to English snake_case."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pandas as pd
from pykrx import stock

DATE_FMT = "%Y%m%d"


def _fmt(d: str | date | datetime) -> str:
    if isinstance(d, str):
        # accept YYYY-MM-DD or YYYYMMDD
        d2 = d.replace("-", "")
        if len(d2) != 8:
            raise ValueError(f"invalid date string: {d}")
        return d2
    return d.strftime(DATE_FMT)


def list_tickers(market: str = "ALL", as_of: str | date | None = None) -> pd.DataFrame:
    """Return DataFrame of all listed tickers with names.

    market: KOSPI / KOSDAQ / KONEX / ALL
    """
    as_of_str = _fmt(as_of) if as_of else _fmt(date.today())
    market = market.upper()
    if market == "ALL":
        codes = []
        for m in ("KOSPI", "KOSDAQ", "KONEX"):
            for code in stock.get_market_ticker_list(as_of_str, market=m):
                codes.append((code, m))
    else:
        codes = [(c, market) for c in stock.get_market_ticker_list(as_of_str, market=market)]

    rows = [
        {"ticker": c, "name": stock.get_market_ticker_name(c), "market": m}
        for c, m in codes
    ]
    return pd.DataFrame(rows)


def ticker_name(ticker: str) -> str:
    return stock.get_market_ticker_name(ticker)


def get_ohlcv(
    ticker: str,
    start: str | date,
    end: str | date | None = None,
    adjusted: bool = True,
) -> pd.DataFrame:
    """Daily OHLCV. Columns: open, high, low, close, volume, value, change."""
    end = end or date.today()
    df = stock.get_market_ohlcv(_fmt(start), _fmt(end), ticker, adjusted=adjusted)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.rename(
        columns={
            "시가": "open",
            "고가": "high",
            "저가": "low",
            "종가": "close",
            "거래량": "volume",
            "거래대금": "value",
            "등락률": "change",
        }
    )
    df.index.name = "date"
    return df


def get_market_cap(
    ticker: str,
    start: str | date,
    end: str | date | None = None,
) -> pd.DataFrame:
    """Daily market cap. Columns: market_cap, volume, value, listed_shares."""
    end = end or date.today()
    df = stock.get_market_cap(_fmt(start), _fmt(end), ticker)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.rename(
        columns={
            "시가총액": "market_cap",
            "거래량": "volume",
            "거래대금": "value",
            "상장주식수": "listed_shares",
        }
    )
    df.index.name = "date"
    return df


def get_fundamental(
    ticker: str,
    start: str | date,
    end: str | date | None = None,
) -> pd.DataFrame:
    """Daily fundamentals from KRX. Columns: bps, per, pbr, eps, div, dps."""
    end = end or date.today()
    df = stock.get_market_fundamental(_fmt(start), _fmt(end), ticker)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.rename(
        columns={
            "BPS": "bps",
            "PER": "per",
            "PBR": "pbr",
            "EPS": "eps",
            "DIV": "div",
            "DPS": "dps",
        }
    )
    df.index.name = "date"
    return df


def get_investor_flow(
    ticker: str,
    start: str | date,
    end: str | date | None = None,
) -> pd.DataFrame:
    """일별 투자자별 순매수 금액 (원). Columns: institutions, other_corp, individual, foreign, total."""
    end = end or date.today()
    df = stock.get_market_trading_value_by_date(_fmt(start), _fmt(end), ticker)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.rename(
        columns={
            "기관합계": "institutions",
            "기타법인": "other_corp",
            "개인": "individual",
            "외국인합계": "foreign",
            "전체": "total",
        }
    )
    df.index.name = "date"
    return df


def default_start_for(years_back: int = 5) -> str:
    return (date.today() - timedelta(days=365 * years_back)).strftime("%Y-%m-%d")
