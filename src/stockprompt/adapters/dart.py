"""DART adapter — thin wrapper over OpenDartReader."""

from __future__ import annotations

from datetime import date
from functools import cache

import pandas as pd
from opendartreader import OpenDartReader

from stockprompt.config import settings

# DART 보고서 코드
REPRT_CODES = {
    "Q1": "11013",   # 1분기보고서
    "H1": "11012",   # 반기보고서
    "Q3": "11014",   # 3분기보고서
    "FY": "11011",   # 사업보고서
}

REPRT_LABEL = {v: k for k, v in REPRT_CODES.items()}


class DartAdapterError(RuntimeError):
    pass


@cache
def _client() -> OpenDartReader:
    if not settings.dart_api_key:
        raise DartAdapterError(
            "DART_API_KEY not set. Get one from https://opendart.fss.or.kr/ and add to .env"
        )
    return OpenDartReader(settings.dart_api_key)


def corp_code(ticker: str) -> str | None:
    """Resolve KRX ticker to DART 8-digit corp code."""
    return _client().find_corp_code(ticker)


def company(ticker: str) -> dict:
    """Company profile from DART."""
    info = _client().company(ticker)
    if isinstance(info, pd.Series):
        return info.to_dict()
    return dict(info) if info else {}


def list_filings(
    ticker: str,
    start: str | date,
    end: str | date | None = None,
    kind: str = "A",
    final: bool = True,
) -> pd.DataFrame:
    """List filings for a ticker.

    kind: A=정기공시 (사업/반기/분기), B=주요사항, C=발행, D=지분, etc.
    final: True only returns the latest (재공시 제외)
    """
    end = end or date.today()
    df = _client().list(ticker, start=str(start), end=str(end), kind=kind, final=final)
    if df is None or (isinstance(df, pd.DataFrame) and df.empty):
        return pd.DataFrame()
    return df


def financial_statement(
    ticker: str,
    bsns_year: int,
    reprt: str = "FY",
    fs_div: str = "CFS",
) -> pd.DataFrame:
    """Full financial statement (전체 재무제표) for a single period.

    reprt: Q1 / H1 / Q3 / FY
    fs_div: CFS(연결) / OFS(별도)
    """
    code = REPRT_CODES.get(reprt.upper())
    if not code:
        raise ValueError(f"unknown reprt: {reprt!r}, expected one of {list(REPRT_CODES)}")
    df = _client().finstate_all(ticker, bsns_year, reprt_code=code, fs_div=fs_div)
    if df is None or (isinstance(df, pd.DataFrame) and df.empty):
        return pd.DataFrame()
    return df


def shares_total(ticker: str, bsns_year: int, reprt: str = "FY") -> pd.DataFrame:
    """주식의 총수 (issued/treasury/distributed shares) for a single period.

    Columns include: se (주식종류), isu_stock_totqy, tesstk_co, distb_stock_co, stlm_dt
    """
    code = REPRT_CODES.get(reprt.upper())
    if not code:
        raise ValueError(f"unknown reprt: {reprt!r}")
    df = _client().report(ticker, "주식총수", bsns_year, reprt_code=code)
    if df is None or (isinstance(df, pd.DataFrame) and df.empty):
        return pd.DataFrame()
    return df


def financial_statement_summary(
    ticker: str,
    bsns_year: int,
    reprt: str = "FY",
) -> pd.DataFrame:
    """주요 재무제표 (요약). Returns both CFS and OFS if available."""
    code = REPRT_CODES.get(reprt.upper())
    if not code:
        raise ValueError(f"unknown reprt: {reprt!r}")
    df = _client().finstate(ticker, bsns_year, reprt_code=code)
    if df is None or (isinstance(df, pd.DataFrame) and df.empty):
        return pd.DataFrame()
    return df
