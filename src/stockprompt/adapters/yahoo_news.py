"""Yahoo Finance (yfinance) 뉴스 어댑터 — 해외/글로벌 영어 뉴스.

키 불필요. yfinance가 이미 의존성에 포함. 한국 티커(005930.KS / .KQ)에도
관련 글로벌·peer 뉴스를 반환해 "해외 시각 크로스체크"에 사용.
"""

from __future__ import annotations

import yfinance as yf


class YahooNewsAdapterError(RuntimeError):
    pass


# 해외 매크로 스캔 기본 심볼 — 지수·반도체·금리·유가·달러
MACRO_SYMBOLS: tuple[str, ...] = (
    "^GSPC",   # S&P 500
    "^IXIC",   # Nasdaq Composite
    "^DJI",    # Dow Jones
    "^SOX",    # 필라델피아 반도체 (한국과 직결)
    "NVDA",    # AI 반도체 대장
    "^TNX",    # 미 10년물 금리
    "CL=F",    # WTI 유가
)


def ticker_news(symbol: str) -> list[dict]:
    """yfinance 원본 뉴스 items 반환 (보통 ~10건). 각 item은 {id, content}."""
    try:
        items = yf.Ticker(symbol).news
    except Exception as e:  # noqa: BLE001
        raise YahooNewsAdapterError(f"yfinance 뉴스 실패 ({symbol}): {e}") from e
    return items or []


def kr_symbol(ticker: str, market: str | None) -> str:
    """KRX 6자리 코드 → yfinance 심볼. KOSDAQ=.KQ, 그 외=.KS."""
    suffix = ".KQ" if (market or "").upper().startswith("KOSDAQ") else ".KS"
    return f"{ticker}{suffix}"
