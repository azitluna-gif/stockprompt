"""Data builders — granular catalog of "what data can a prompt template request".

Each builder produces one slice of the rendering context (a dict merged into
the accumulating ctx). Prompt templates declare which builders they need in
their YAML frontmatter:

    needs: [ticker_meta, snapshot, dcf]

Registry calls listed builders in order, passing the accumulating ctx and all
user-provided CLI options. Each builder takes what it needs from **opts and
ignores the rest.

To expose a new piece of data to non-developers: add a builder here, register
it in BUILDERS, and they can immediately reference it from any new template.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Callable

import pandas as pd

from stockprompt.adapters import krx as krx_mod
from stockprompt.services import analysis
from stockprompt.services import screening as screening_mod
from stockprompt.services import trend as trend_mod
from stockprompt.services.valuation import dcf as dcf_mod
from stockprompt.services.valuation import multiples as mult_mod
from stockprompt.storage.db import connection


# ---------- shared helpers ----------

def _financial_years(ticker: str, limit: int) -> list[int]:
    with connection() as conn:
        rows = conn.execute(
            "SELECT DISTINCT bsns_year FROM financials "
            "WHERE ticker = ? AND reprt_code = '11011' "
            "ORDER BY bsns_year DESC LIMIT ?",
            (ticker, limit),
        ).fetchall()
    return sorted(r["bsns_year"] for r in rows)


def _df_rows(df: pd.DataFrame, index_label: str = "key") -> list[dict[str, Any]]:
    """DataFrame → list[dict] (Jinja2 친화적). 인덱스를 index_label 컬럼으로 통일."""
    if df is None or df.empty:
        return []
    original = df.index.name
    reset = df.reset_index()
    if original and original != index_label:
        reset = reset.rename(columns={original: index_label})
    elif original is None and "index" in reset.columns:
        reset = reset.rename(columns={"index": index_label})
    return reset.to_dict(orient="records")


def _sensitivity_to_table(df: pd.DataFrame | None) -> dict[str, Any] | None:
    if df is None or df.empty:
        return None
    return {
        "col_headers": list(df.columns),
        "rows": [
            {"row_label": idx, "cells": list(row.values)}
            for idx, row in df.iterrows()
        ],
    }


# ---------- builders ----------

def build_ticker_meta(ticker: str, ctx: dict, **_opts) -> dict[str, Any]:
    """종목명/시장/오늘 날짜. ctx에 name·market·as_of 추가."""
    with connection() as conn:
        row = conn.execute(
            "SELECT name, market FROM tickers WHERE ticker = ?", (ticker,)
        ).fetchone()
    if row and row["name"]:
        name, market = row["name"], row["market"] or "-"
    else:
        try:
            name, market = krx_mod.ticker_name(ticker), "-"
        except Exception:  # noqa: BLE001
            name, market = ticker, "-"
    return {
        "ticker": ticker,
        "name": name,
        "market": market,
        "as_of": date.today().isoformat(),
    }


def build_snapshot(
    ticker: str, ctx: dict, *,
    year: int | None = None, fs_div: str = "CFS",
    **_opts,
) -> dict[str, Any]:
    """현재가·시총·기준연도 멀티플 스냅샷."""
    snap = mult_mod.snapshot(ticker, bsns_year=year, fs_div=fs_div.upper())
    return {"snapshot": snap}


def build_ratios(
    ticker: str, ctx: dict, *,
    year: int | None = None, fs_div: str = "CFS",
    **_opts,
) -> dict[str, Any]:
    """GM·OPM·ROE·EPS·BPS 등. year 미지정시 가장 최근 사업연도."""
    if year is None:
        yrs = _financial_years(ticker, 1)
        if not yrs:
            raise ValueError(
                f"{ticker}: 재무 데이터 없음 — `sp fetch all {ticker}` 먼저 실행하세요."
            )
        year = yrs[-1]
    r = analysis.ratios(ticker, year, fs_div=fs_div.upper())
    return {"ratios": r}


def build_growth(
    ticker: str, ctx: dict, *,
    history_years: int = 5, fs_div: str = "CFS",
    **_opts,
) -> dict[str, Any]:
    """N년 매출/영업이익/순이익 + YoY + CAGR."""
    yrs = _financial_years(ticker, history_years)
    if len(yrs) < 2:
        raise ValueError(
            f"{ticker}: 재무 데이터 2년 미만 (got {len(yrs)}). "
            f"`sp fetch all {ticker}` 먼저 실행하세요."
        )
    df = analysis.growth(ticker, yrs, fs_div=fs_div.upper())
    return {"growth_rows": _df_rows(df, index_label="year")}


def build_multiples_band(
    ticker: str, ctx: dict, *,
    history_years: int = 5, fs_div: str = "CFS",
    **_opts,
) -> dict[str, Any]:
    """연말 멀티플 밴드 (PER/PBR/PSR) — N년."""
    yrs = _financial_years(ticker, history_years)
    if not yrs:
        return {"hist_multiples_rows": []}
    band = mult_mod.historical_band(ticker, yrs, fs_div=fs_div.upper())
    return {"hist_multiples_rows": _df_rows(band, index_label="year")}


def build_dcf(
    ticker: str, ctx: dict, *,
    wacc: float = 0.09,
    g: float = 0.02,
    projection_growth: float | None = None,
    projection_years: int = 5,
    history_years: int = 5,
    fs_div: str = "CFS",
    no_sensitivity: bool = False,
    **_opts,
) -> dict[str, Any]:
    """2-stage FCF DCF + (선택) WACC×g 민감도."""
    yrs = _financial_years(ticker, history_years)
    if len(yrs) < 2:
        raise ValueError(
            f"{ticker}: 재무 데이터 2년 미만 — DCF 산출 불가."
        )
    inputs = dcf_mod.DcfInputs(
        wacc=wacc,
        terminal_growth=g,
        projection_growth=projection_growth,
        projection_years=projection_years,
    )
    res = dcf_mod.value(ticker, yrs, inputs=inputs, fs_div=fs_div.upper())

    sens = None
    if not no_sensitivity:
        try:
            sens = dcf_mod.sensitivity(
                ticker, yrs, base_inputs=inputs, fs_div=fs_div.upper()
            )
        except Exception:  # noqa: BLE001
            sens = None

    return {
        "dcf": res,
        "terminal_pv_share": (
            res.terminal_pv / res.enterprise_value if res.enterprise_value else None
        ),
        "sensitivity": _sensitivity_to_table(sens),
    }


def build_trend_report(
    ticker: str, ctx: dict, *,
    days: int = 300,
    hold: bool = False,
    entry: float | None = None,
    entry_date: str | None = None,
    stop: float | None = None,
    **_opts,
) -> dict[str, Any]:
    """일봉 OHLCV 페치 + trend.analyze() 실행. 보유자 모드는 hold/entry/entry-date 필요."""
    position = None
    if hold:
        if not (entry and entry_date):
            raise ValueError("--hold 모드는 --entry 와 --entry-date 필수")
        position = trend_mod.Position(
            entry_price=float(entry),
            entry_date=date.fromisoformat(entry_date),
            current_stop=float(stop) if stop else None,
        )

    end = date.today()
    start = end - pd.Timedelta(days=int(days * 1.5))
    daily = krx_mod.get_ohlcv(
        ticker, start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")
    )
    if daily.empty or len(daily) < 60:
        raise ValueError(
            f"{ticker}: 일봉 데이터 부족 (got {len(daily)}). 최소 60거래일 필요."
        )
    name = ctx.get("name", ticker)
    report = trend_mod.analyze(ticker, daily, name=name, position=position)
    return {
        "report": report,
        # report.as_of는 마지막 거래일이므로 ticker_meta가 채운 as_of(오늘)보다 정확
        "as_of": report.as_of.strftime("%Y-%m-%d"),
    }


_INDEX_MAP: dict[str, str] = {
    "1001": "코스피",
    "1002": "코스피 대형주",
    "1003": "코스피 중형주",
    "1004": "코스피 소형주",
    "2001": "코스닥",
    "2002": "코스닥 대형주",
    "2003": "코스닥 중형주",
    "2004": "코스닥 소형주",
    "2181": "코스닥 우량기업부",
    "2182": "코스닥 벤처기업부",
    "2183": "코스닥 중견기업부",
    "2184": "코스닥 기술성장기업부",
}


def _fetch_kospi200_futures(latest_dt: str) -> dict[str, Any] | None:
    """코스피200 선물 근월물 종가·등락·등락률·베이시스 반환. 실패 시 None."""
    from pykrx import stock as krx_stock

    # 최근 3 영업일을 역순으로 시도 (당일 데이터 미확정 대비)
    from datetime import datetime, timedelta

    FUTURES_PROD = "KRDRVFUK2I"

    def _prev_days(from_dt: str, n: int) -> list[str]:
        dates = []
        d = datetime.strptime(from_dt, "%Y%m%d")
        while len(dates) < n:
            d -= timedelta(days=1)
            if d.weekday() < 5:
                dates.append(d.strftime("%Y%m%d"))
        return dates

    candidates = [latest_dt] + _prev_days(latest_dt, 3)
    for dt in candidates:
        try:
            df = krx_stock.get_future_ohlcv_by_ticker(dt, FUTURES_PROD)
            if df is None or df.empty:
                continue
            # 근월물 = 거래량 기준 최대 행 (A01로 시작하는 정규물만)
            regular = df[df.index.str.startswith("A0")]
            if regular.empty:
                continue
            vol_col = regular.columns[7]   # 거래량
            near = regular.loc[regular[vol_col].idxmax()]
            close_col, chg_col = regular.columns[1], regular.columns[2]
            close = float(near[close_col])
            change = float(near[chg_col])
            change_pct = round(change / (close - change) * 100, 2) if (close - change) else None
            name = str(near.iloc[0])
            return {"as_of": dt, "name": name, "close": close, "change": change, "change_pct": change_pct}
        except Exception:  # noqa: BLE001
            continue
    return None


def build_market_indices(
    ticker: str | None,
    ctx: dict,
    **_opts,
) -> dict[str, Any]:
    """KOSPI/KOSDAQ 주요 12개 지수 종가·등락·등락률 + 코스피200 선물 근월물·베이시스.

    전일 종가 → 당일 종가 기준 등락 계산 (API에 등락률 컬럼 없음).
    """
    from datetime import datetime, timedelta

    from dotenv import load_dotenv

    from pykrx import stock as krx_stock

    load_dotenv()

    def _last_two_trading_days() -> tuple[str, str]:
        dates: list[str] = []
        d = datetime.today()
        while len(dates) < 2:
            d -= timedelta(days=1)
            if d.weekday() < 5:
                dates.append(d.strftime("%Y%m%d"))
        return dates[1], dates[0]  # prev, latest

    prev_dt, latest_dt = _last_two_trading_days()

    rows: list[dict[str, Any]] = []
    kospi200_close: float | None = None
    for tid, name in _INDEX_MAP.items():
        try:
            df = krx_stock.get_index_ohlcv_by_date(prev_dt, latest_dt, tid)
            if len(df) >= 2:
                prev_close = float(df.iloc[-2].iloc[3])
                close = float(df.iloc[-1].iloc[3])
                change = round(close - prev_close, 2)
                change_pct = round(change / prev_close * 100, 2) if prev_close else None
            elif len(df) == 1:
                close = float(df.iloc[-1].iloc[3])
                change = None
                change_pct = None
            else:
                continue
        except Exception:  # noqa: BLE001
            continue

        if tid == "1028":  # 코스피200 현물 — 베이시스 계산용
            kospi200_close = close

        rows.append({
            "id": tid,
            "name": name,
            "market": "KOSPI" if tid.startswith("1") else "KOSDAQ",
            "close": close,
            "change": change,
            "change_pct": change_pct,
        })

    # 코스피200 현물이 _INDEX_MAP에 없으므로 별도 조회
    if kospi200_close is None:
        try:
            df200 = krx_stock.get_index_ohlcv_by_date(prev_dt, latest_dt, "1028")
            if len(df200) >= 1:
                kospi200_close = float(df200.iloc[-1].iloc[3])
        except Exception:  # noqa: BLE001
            pass

    # 선물 근월물
    futures = _fetch_kospi200_futures(latest_dt)
    if futures and kospi200_close:
        basis = round(futures["close"] - kospi200_close, 2)
        basis_pct = round(basis / kospi200_close * 100, 2) if kospi200_close else None
        futures["basis"] = basis
        futures["basis_pct"] = basis_pct
        futures["kospi200_spot"] = kospi200_close

    return {
        "indices": {
            "as_of": latest_dt,
            "rows": rows,
            "kospi_rows": [r for r in rows if r["market"] == "KOSPI"],
            "kosdaq_rows": [r for r in rows if r["market"] == "KOSDAQ"],
            "futures": futures,
        }
    }


def build_market_adr(
    ticker: str | None,
    ctx: dict,
    *,
    adr_window: int = 20,
    adr_market: str = "ALL",
    **_opts,
) -> dict[str, Any]:
    """KOSPI / KOSDAQ 전 종목 20거래일 상승·하락 누계 ADR 산출.

    ADR = (상승 누계 / 하락 누계) × 100
    과열: 120%+  /  바닥권: 75%-  /  중립: 75~120%
    """
    from datetime import datetime, timedelta

    from dotenv import load_dotenv

    from pykrx import stock as krx_stock

    load_dotenv()

    def _trading_dates(n: int) -> list[str]:
        dates: list[str] = []
        d = datetime.today()
        while len(dates) < n:
            d -= timedelta(days=1)
            if d.weekday() < 5:
                dates.append(d.strftime("%Y%m%d"))
        return list(reversed(dates))

    def _daily_ad(dates: list[str], market: str) -> list[tuple[int, int]]:
        result = []
        for dt in dates:
            try:
                df = krx_stock.get_market_ohlcv_by_ticker(dt, market=market)
                change_col = df.columns[6]
                adv = int((df[change_col] > 0).sum())
                dec = int((df[change_col] < 0).sum())
                if adv + dec > 10:
                    result.append((adv, dec))
            except Exception:  # noqa: BLE001
                pass
        return result

    dates = _trading_dates(adr_window + 2)[-adr_window:]
    markets = (
        ["KOSPI", "KOSDAQ"] if adr_market.upper() == "ALL"
        else [adr_market.upper()]
    )

    per_market: dict[str, list[tuple[int, int]]] = {}
    for mkt in markets:
        per_market[mkt] = _daily_ad(dates, mkt)

    def _adr(pairs: list[tuple[int, int]]) -> float | None:
        ta = sum(a for a, _ in pairs)
        td = sum(d for _, d in pairs)
        return round(ta / td * 100, 2) if td > 0 else None

    def _judge(v: float | None) -> str:
        if v is None:
            return "-"
        if v >= 120:
            return "과열 (120% 이상)"
        if v <= 75:
            return "바닥권 (75% 이하)"
        return "중립 (75~120%)"

    kospi_pairs = per_market.get("KOSPI", [])
    kosdaq_pairs = per_market.get("KOSDAQ", [])
    combined_pairs = [
        (ka + qa, kd + qd)
        for (ka, kd), (qa, qd) in zip(kospi_pairs, kosdaq_pairs)
    ] if kospi_pairs and kosdaq_pairs else kospi_pairs or kosdaq_pairs

    kospi_adr = _adr(kospi_pairs)
    kosdaq_adr = _adr(kosdaq_pairs)
    combined_adr = _adr(combined_pairs)

    daily_rows = []
    for i, (adv, dec) in enumerate(kospi_pairs):
        row: dict[str, Any] = {
            "date": dates[i] if i < len(dates) else "-",
            "kospi_adv": adv,
            "kospi_dec": dec,
            "kospi_ratio": round(adv / dec * 100, 1) if dec else None,
        }
        if i < len(kosdaq_pairs):
            qa, qd = kosdaq_pairs[i]
            row["kosdaq_adv"] = qa
            row["kosdaq_dec"] = qd
            row["kosdaq_ratio"] = round(qa / qd * 100, 1) if qd else None
        daily_rows.append(row)

    return {
        "adr": {
            "window": adr_window,
            "as_of": datetime.today().strftime("%Y-%m-%d"),
            "kospi_adr": kospi_adr,
            "kosdaq_adr": kosdaq_adr,
            "combined_adr": combined_adr,
            "kospi_advances": sum(a for a, _ in kospi_pairs),
            "kospi_declines": sum(d for _, d in kospi_pairs),
            "kosdaq_advances": sum(a for a, _ in kosdaq_pairs),
            "kosdaq_declines": sum(d for _, d in kosdaq_pairs),
            "kospi_judgment": _judge(kospi_adr),
            "kosdaq_judgment": _judge(kosdaq_adr),
            "combined_judgment": _judge(combined_adr),
            "daily_rows": daily_rows,
        }
    }


def build_screening_result(
    ticker: str | None,
    ctx: dict,
    *,
    screen_file: str | None = None,
    screen_date: str | None = None,
    source_command: str | None = None,
    auto_screen: bool = False,
    screen_weeks: int = 4,
    screen_top: int = 20,
    screen_end: str | None = None,
    mcap_min: float = 500.0,
    vol_min: float = 10.0,
    cum_mult: float = 1.5,
    outlier_pct: float = 40.0,
    save_dir: str = "reports",
    **_opts,
) -> dict[str, Any]:
    """Screening result text for market-level prompt templates.

    A screening prompt does not need a ticker. It can embed a saved screen file,
    auto-generate one from KRX weekly data, or render a clear missing-data
    placeholder for smoke checks and docs.
    """
    content = ""
    resolved_path = None
    missing_reason = None
    generated = False
    generated_source = None

    if screen_file:
        path = Path(screen_file)
        resolved_path = str(path)
        if not path.exists():
            missing_reason = f"screen_file not found: {screen_file}"
        else:
            content = path.read_text(encoding="utf-8")
    elif auto_screen:
        end_date = date.fromisoformat(screen_end) if screen_end else date.today()
        wide = screening_mod.fetch_krx_weekly(weeks=screen_weeks, end=end_date)
        result = screening_mod.screen(
            wide,
            weeks=screen_weeks,
            mcap_min=mcap_min * 1e8,
            vol_min=vol_min * 1e8,
            cum_mult=cum_mult,
            outlier_pct=outlier_pct,
            top=screen_top,
        )
        md = screening_mod.to_markdown(result, weeks=screen_weeks)
        generated_source = (
            f"KRX live weekly screen "
            f"(weeks={screen_weeks}, end={end_date}, top={screen_top}, "
            f"mcap_min={mcap_min:.0f}억, vol_min={vol_min:.0f}억, "
            f"cum_mult={cum_mult}, outlier_pct={outlier_pct})"
        )
        content = (
            "# 자동 생성 주간 스크리닝 결과\n\n"
            f"- 소스: {generated_source}\n\n"
            f"{md}\n"
        )
        out_dir = Path(save_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / (
            f"auto_screen_weekly_{end_date.isoformat()}_"
            f"w{screen_weeks}_top{screen_top}.md"
        )
        out_path.write_text(content, encoding="utf-8")
        resolved_path = str(out_path)
        generated = True
    else:
        missing_reason = (
            "screen_file not provided. Run `sp screen weekly --save <path>` "
            "or add `--auto-screen` so stockprompt can fetch KRX weekly "
            "screening data automatically."
        )

    return {
        "screening": {
            "screen_date": screen_date or date.today().isoformat(),
            "screen_file": resolved_path or "-",
            "source_command": source_command or generated_source or "-",
            "content": content,
            "missing_reason": missing_reason,
            "auto_generated": generated,
        }
    }


# ---------- filings ----------

# DART 카테고리 코드 → 한국어 라벨
_FILINGS_CATEGORIES: dict[str, str] = {
    "A": "정기",
    "B": "주요사항",
    "C": "발행",
    "D": "지분",
    "E": "기타",
    "I": "거래소",
}

# 모멘텀·이벤트 관련 핵심 키워드 (report_nm에 포함되면 'highlight' 표시)
_FILINGS_HIGHLIGHTS = [
    "단일판매", "공급계약", "영업(잠정)실적", "잠정실적", "결산실적",
    "유상증자", "무상증자", "현금배당", "주식배당", "자기주식취득", "자사주",
    "분할", "합병", "사업의양수", "사업의양도", "공시정정",
    "기업가치제고", "주요경영사항", "감사보고서제출",
    "매출액또는손익구조30%",
]


def build_filings(
    ticker: str, ctx: dict, *,
    filings_months: int = 6,
    **_opts,
) -> dict[str, Any]:
    """최근 N개월 공시를 DART 모든 카테고리에서 라이브 페치.

    valuation·이벤트 분석에 필요한 거래소·주요사항·지분 공시까지 포함.
    DB 캐시는 정기공시만 있을 수 있어서 항상 라이브로 받음 (응답 빠름).
    """
    from datetime import date as _d, timedelta as _td

    from stockprompt.adapters import dart as dart_mod

    end = _d.today()
    start = end - _td(days=filings_months * 31)
    start_s = start.strftime("%Y%m%d")
    end_s = end.strftime("%Y%m%d")

    rows: list[dict] = []
    for kind, label in _FILINGS_CATEGORIES.items():
        try:
            df = dart_mod.list_filings(ticker, start=start_s, end=end_s, kind=kind)
        except Exception:  # noqa: BLE001
            continue
        if df is None or df.empty:
            continue
        for _, r in df.iterrows():
            nm = str(r.get("report_nm", "")).strip()
            rcept_dt = str(r.get("rcept_dt", "")).strip()
            # YYYY-MM-DD 표준화
            if len(rcept_dt) == 8 and rcept_dt.isdigit():
                rcept_dt = f"{rcept_dt[:4]}-{rcept_dt[4:6]}-{rcept_dt[6:8]}"
            highlight = any(kw in nm for kw in _FILINGS_HIGHLIGHTS)
            rows.append({
                "rcept_dt": rcept_dt,
                "category": label,
                "report_nm": nm,
                "flr_nm": str(r.get("flr_nm", "")).strip(),
                "highlight": highlight,
            })

    # 일자 desc + highlight 우선
    rows.sort(key=lambda x: (x["rcept_dt"], x["highlight"]), reverse=True)

    return {
        "filings_rows": rows,
        "filings_highlights": [r for r in rows if r["highlight"]],
        "filings_period": {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "months": filings_months,
        },
    }


# ---------- news ----------

def build_news(
    ticker: str, ctx: dict, *,
    news_days: int = 30,
    news_limit: int = 15,
    news_sort: str = "date",
    news_global: bool = True,
    news_global_limit: int = 6,
    **_opts,
) -> dict[str, Any]:
    """국내(네이버) + 해외(yfinance) 종목 뉴스를 함께 라이브 페치.

    - 국내: 종목명(ctx.name 우선)으로 네이버 검색 + 관련도 필터. NAVER 키 필요.
    - 해외: yfinance 심볼(005930.KS/.KQ)로 글로벌·peer 영어 뉴스 → 크로스체크용.
    각 소스는 독립적으로 graceful fallback (한쪽 실패해도 다른쪽은 표시).
    """
    from stockprompt.services import news as news_mod

    name = ctx.get("name")
    if not name:
        try:
            name = krx_mod.ticker_name(ticker)
        except Exception:  # noqa: BLE001
            name = ticker

    # 국내 (네이버)
    try:
        kr = news_mod.recent_for(name, days=news_days, limit=news_limit, sort=news_sort)
        kr_items, kr_error = kr["items"], None
    except Exception as e:  # noqa: BLE001
        kr_items, kr_error = [], f"{type(e).__name__}: {str(e)[:120]}"

    # 해외 (yfinance) — 크로스체크
    global_items: list[dict] = []
    global_error = None
    global_symbol = None
    if news_global:
        from stockprompt.adapters import yahoo_news
        global_symbol = yahoo_news.kr_symbol(ticker, ctx.get("market"))
        g = news_mod.global_for_ticker(global_symbol, limit=news_global_limit)
        global_items, global_error = g["items"], g["error"]

    return {
        "news_items": kr_items,
        "news_period": {"days": news_days, "query": name},
        "news_error": kr_error,
        "global_news_items": global_items,
        "global_news_error": global_error,
        "global_news_symbol": global_symbol,
    }


def build_global_macro_news(
    ticker: str | None, ctx: dict, *,
    macro_symbols: str | None = None,
    macro_limit: int = 30,
    **_opts,
) -> dict[str, Any]:
    """해외 매크로 뉴스 스캔 — 지수·반도체·금리·유가 다중 심볼 (ticker 불필요).

    macro_symbols(쉼표구분) 주면 그 심볼로, 없으면 기본 매크로 심볼 세트.
    """
    from stockprompt.services import news as news_mod

    syms = None
    if macro_symbols:
        syms = [s.strip() for s in macro_symbols.split(",") if s.strip()]
    res = news_mod.global_macro(syms, limit=macro_limit)
    return {
        "macro_news_items": res["items"],
        "macro_news_symbols": res["symbols"],
        "macro_news_errors": res["errors"],
    }


def build_price_move(
    ticker: str, ctx: dict,
    **_opts,
) -> dict[str, Any]:
    """최근 가격 변동 요약 — 1d/5d/20d 수익률 + 거래량 배수 + 20일 고저.

    prices 캐시(registry auto-fetch) 사용. 급등/급락 사유 진단용.
    """
    from stockprompt.storage import cache as _cache

    df = _cache.load("prices", ticker)
    if df is None or df.empty:
        return {"price_move": None}
    df = df.sort_index()
    closes = df["close"]
    last = float(closes.iloc[-1])

    def _ret(n: int) -> float | None:
        if len(closes) <= n:
            return None
        prev = float(closes.iloc[-1 - n])
        return round((last / prev - 1) * 100, 2) if prev else None

    vol = df["volume"]
    avg20 = float(vol.iloc[-21:-1].mean()) if len(vol) > 21 else float(vol.mean())
    last_vol = float(vol.iloc[-1])
    win = closes.iloc[-20:] if len(closes) >= 20 else closes

    return {
        "price_move": {
            "as_of": df.index[-1].strftime("%Y-%m-%d"),
            "close": int(last),
            "ret_1d": round(float(df["change"].iloc[-1]), 2),
            "ret_5d": _ret(5),
            "ret_20d": _ret(20),
            "vol": int(last_vol),
            "vol_vs_avg20": round(last_vol / avg20, 2) if avg20 else None,
            "hi_20d": int(win.max()),
            "lo_20d": int(win.min()),
        }
    }


# 테마 스캐너 기본 검색어 — 한국 증권가가 데일리 무버/테마에 쓰는 표현
_THEME_SCAN_QUERIES = ["특징주", "급등주", "테마주", "수혜주", "신고가", "수주 계약"]


def build_news_market(
    ticker: str | None, ctx: dict, *,
    theme_keywords: str | None = None,
    news_days: int = 3,
    per_query: int = 15,
    **_opts,
) -> dict[str, Any]:
    """시장 전체 뉴스 다중검색 — 테마/섹터 발굴용 (ticker 불필요).

    여러 검색어로 최근 뉴스를 모아 버킷별로 반환. 종목 간 중복 기사 제거.
    theme_keywords(쉼표구분) 주면 그 키워드로, 없으면 기본 무버/테마 검색어.
    """
    from stockprompt.services import news as news_mod

    if theme_keywords:
        queries = [q.strip() for q in theme_keywords.split(",") if q.strip()]
    else:
        queries = _THEME_SCAN_QUERIES

    buckets: list[dict] = []
    seen: set[str] = set()
    errors: list[str] = []
    for q in queries:
        try:
            res = news_mod.search_query(q, limit=per_query, sort="date")
        except Exception as e:  # noqa: BLE001
            errors.append(f"{q}: {type(e).__name__}")
            continue
        items = []
        for it in res["items"]:
            key = it["title"][:40]
            if key in seen:
                continue
            seen.add(key)
            items.append(it)
        buckets.append({"query": q, "articles": items})

    return {
        "news_market_buckets": buckets,
        "news_market_period": {"days": news_days, "queries": queries},
        "news_market_errors": errors or None,
    }


# ---------- 안정 상승 스크리닝 (두 달 연속 + 가속 + 표준편차 컷) ----------

def _month_range(months_back: int) -> list[tuple[str, str, str]]:
    """오늘부터 N개월 뒤로 가서 각 월별 (label, start_YYYYMMDD, end_YYYYMMDD).

    예: months_back=2 + 오늘 6월 7일 → [
        ('2026-04', '20260401', '20260430'),
        ('2026-05', '20260501', '20260531'),
    ]
    가장 최근 N개월. 진행 중인 이번 달은 데이터가 미완이라 직전 N개월부터 거꾸로.
    """
    from datetime import date as _d
    from calendar import monthrange

    today = _d.today()
    # 직전 월부터 N개 (예: 6/7이면 5월부터 거꾸로)
    out = []
    y, m = today.year, today.month - 1
    if m == 0:
        y -= 1
        m = 12
    for _ in range(months_back):
        last_day = monthrange(y, m)[1]
        start = f"{y:04d}{m:02d}01"
        end = f"{y:04d}{m:02d}{last_day:02d}"
        label = f"{y:04d}-{m:02d}"
        out.append((label, start, end))
        m -= 1
        if m == 0:
            y -= 1
            m = 12
    out.reverse()  # 오래된 → 최신 순
    return out


def build_stable_uptrend_screening(
    ticker: str, ctx: dict, *,
    months_back: int = 2,
    top_n: int = 7,
    min_change_pct: float = 10.0,
    markets: str = "KOSPI,KOSDAQ",
    filings_months: int = 3,
    filings_per_ticker: int = 8,
    skip_filings: bool = False,
    **_opts,
) -> dict[str, Any]:
    """안정 상승 종목 선정 + 종목별 DART 공시 자동 fetch.

    데이터 소스: KRX `get_market_price_change_by_ticker` (KRX_ID/PW 필요),
    DART `list_filings` (DART_API_KEY 필요).

    필터:
      1. 두(N) 달 모두 등락률 >= min_change_pct (기본 0%)
      2. 최근 달 등락률 > 직전 달 등락률 (가속)
      3. 표준편차 ascending (안정적 상승 우선)

    공시: 선정 종목별로 `filings_months`개월 공시를 받아 highlight 우선
    `filings_per_ticker`건까지 추림. DART 실패 시 해당 종목만 빈 리스트로 fallback.
    """
    import numpy as np
    from pykrx import stock

    months = _month_range(months_back)
    market_list = [m.strip().upper() for m in markets.split(",") if m.strip()]

    # 1) 월별 등락률 dataframe — index=ticker
    month_dfs: list[pd.DataFrame] = []
    for label, start_s, end_s in months:
        merged: pd.DataFrame | None = None
        for mkt in market_list:
            try:
                df = stock.get_market_price_change_by_ticker(start_s, end_s, market=mkt)
            except Exception:  # noqa: BLE001
                continue
            if df is None or df.empty:
                continue
            df = df[["종목명", "등락률"]].copy()
            df["시장"] = mkt
            merged = pd.concat([merged, df]) if merged is not None else df
        if merged is None or merged.empty:
            raise ValueError(
                f"{label} KRX 등락률 데이터 없음 (KRX_ID/PW 확인). 시장: {market_list}"
            )
        merged = merged.rename(columns={"등락률": f"chg_{label}"})
        month_dfs.append(merged)

    # 2) 월별 데이터 join (티커 기준)
    base = month_dfs[0][["종목명", "시장", f"chg_{months[0][0]}"]].copy()
    for df_, (label, _, _) in zip(month_dfs[1:], months[1:], strict=True):
        base = base.join(df_[[f"chg_{label}"]], how="inner")

    # 3) 필터: 모든 달 양수, 최근 달이 직전 달보다 가속
    cols = [f"chg_{lbl}" for lbl, _, _ in months]
    cond_positive = (base[cols] >= min_change_pct).all(axis=1)
    cond_accel = base[cols[-1]] > base[cols[-2]]  # 최근 달 가속
    filtered = base[cond_positive & cond_accel].copy()

    # 4) 표준편차 + 차이 계산
    filtered["차이"] = filtered[cols[-1]] - filtered[cols[-2]]
    filtered["표준편차"] = filtered[cols].std(axis=1, ddof=0).round(2)
    filtered = filtered.sort_values(["표준편차", "차이"], ascending=[True, True])

    # 5) 상위 N
    top = filtered.head(top_n).reset_index().rename(columns={"index": "ticker", "티커": "ticker"})

    # ticker 컬럼 정규화
    if "ticker" not in top.columns:
        # 인덱스가 티커였을 수 있음
        top = filtered.head(top_n).copy()
        top.index.name = "ticker"
        top = top.reset_index()

    # ctx용 dict 리스트
    rows = []
    for _, r in top.iterrows():
        row = {
            "ticker": str(r["ticker"]),
            "name": str(r.get("종목명", "")),
            "market": str(r.get("시장", "")),
            "표준편차": float(r["표준편차"]),
            "차이": round(float(r["차이"]), 2),
        }
        for lbl, _, _ in months:
            row[lbl] = round(float(r[f"chg_{lbl}"]), 2)
        rows.append(row)

    # 6) 선정 종목별 DART 공시 자동 fetch (highlight 우선 N건)
    filings_by_ticker: dict[str, list[dict[str, Any]]] = {}
    filings_errors: dict[str, str] = {}
    if not skip_filings and rows:
        from datetime import date as _d, timedelta as _td

        from stockprompt.adapters import dart as dart_mod

        end_dt = _d.today()
        start_dt = end_dt - _td(days=filings_months * 31)
        start_s = start_dt.strftime("%Y%m%d")
        end_s = end_dt.strftime("%Y%m%d")

        for row in rows:
            tkr = row["ticker"]
            tkr_rows: list[dict[str, Any]] = []
            try:
                for kind, label in _FILINGS_CATEGORIES.items():
                    try:
                        df_f = dart_mod.list_filings(tkr, start=start_s, end=end_s, kind=kind)
                    except Exception:  # noqa: BLE001
                        continue
                    if df_f is None or df_f.empty:
                        continue
                    for _, fr in df_f.iterrows():
                        nm = str(fr.get("report_nm", "")).strip()
                        rcept = str(fr.get("rcept_dt", "")).strip()
                        if len(rcept) == 8 and rcept.isdigit():
                            rcept = f"{rcept[:4]}-{rcept[4:6]}-{rcept[6:8]}"
                        tkr_rows.append({
                            "rcept_dt": rcept,
                            "category": label,
                            "report_nm": nm,
                            "highlight": any(kw in nm for kw in _FILINGS_HIGHLIGHTS),
                        })
            except Exception as e:  # noqa: BLE001
                filings_errors[tkr] = f"{type(e).__name__}: {str(e)[:80]}"
                filings_by_ticker[tkr] = []
                continue

            # highlight 우선 + 최신 우선, 상위 N건
            tkr_rows.sort(key=lambda x: (x["highlight"], x["rcept_dt"]), reverse=True)
            filings_by_ticker[tkr] = tkr_rows[:filings_per_ticker]

    return {
        "stable_uptrend_rows": rows,
        "stable_uptrend_period": {
            "months": [lbl for lbl, _, _ in months],
            "start": months[0][1],
            "end": months[-1][2],
            "months_count": months_back,
            "top_n": top_n,
            "min_change_pct": min_change_pct,
            "markets": market_list,
            "filings_months": filings_months,
        },
        "stable_uptrend_filings": filings_by_ticker,
        "stable_uptrend_filings_errors": filings_errors,
    }


# ---------- 미국장 일간 스캔 (S&P 500 + NASDAQ-100) ----------

def build_us_market_pulse(
    ticker: str | None, ctx: dict, *,
    target_date: str | None = None,
    top_movers: int = 15,
    top_industries: int = 15,
    **_opts,
) -> dict[str, Any]:
    """미국장 일간 스캔: 거래대금 상위, 등락률 상하위, 섹터·산업 요약.

    데이터 소스: yfinance (auth 없음) + Wikipedia GICS. 옵션:
      target_date: "YYYY-MM-DD" — 미지정 시 가장 최근 거래일
      top_movers: 거래대금/등락률 상하위 N개
      top_industries: 산업(Sub-Industry) 평균 등락률 상위 N개
    """
    # 사전 의존성 체크 — 신규 의존성이라 옛 환경 친구가 update만 받고
    # pip install 안 한 경우 친절 안내.
    _missing = []
    try:
        import yfinance  # noqa: F401
    except ImportError:
        _missing.append("yfinance")
    try:
        import lxml  # noqa: F401
    except ImportError:
        _missing.append("lxml")
    if _missing:
        raise ValueError(
            f"이 프롬프트는 추가 라이브러리가 필요합니다: {', '.join(_missing)}\n\n"
            f"가장 쉬운 해결:\n"
            f"  자연어로 \"업데이트해줘\" 한 번 더 호출 → 자동 설치됩니다.\n\n"
            f"또는 터미널에서 직접:\n"
            f"  .venv/bin/pip install -e \".[dev,viz]\"   (macOS/Linux)\n"
            f"  .venv\\Scripts\\pip.exe install -e \".[dev,viz]\"   (Windows)"
        )

    from stockprompt.services import us_market as us_mod

    tickers, sector_map, industry_map, company_map = us_mod.get_universe()
    if len(tickers) < 50:
        raise ValueError(
            "미국장 유니버스 로드 실패 (Wikipedia/폴백 모두 빈 결과). 네트워크 확인."
        )

    data, dates = us_mod.download_daily(tickers, target_date=target_date)
    if data is None:
        raise ValueError(
            "yfinance 일간 데이터 로드 실패 (휴장일 또는 네트워크 오류). "
            "다른 날짜로 시도하거나 잠시 후 다시."
        )

    df = us_mod.calc_changes(data, dates, tickers, sector_map, industry_map, company_map)
    if df.empty:
        raise ValueError("등락률 계산 결과 비어있음. 거래일/유니버스 확인.")

    today, yesterday = dates
    sectors = us_mod.sector_summary(df)
    industries = us_mod.industry_summary(df, top_n=top_industries)
    movers = us_mod.top_movers(df, n=top_movers)

    # 시장 광폭 (advance/decline) 지표
    n_total = len(df)
    n_up = int((df["Change(%)"] > 0).sum())
    n_down = int((df["Change(%)"] < 0).sum())
    n_flat = n_total - n_up - n_down
    avg_change_all = round(float(df["Change(%)"].mean()), 2)

    return {
        "us_pulse_period": {
            "today": today.strftime("%Y-%m-%d"),
            "yesterday": yesterday.strftime("%Y-%m-%d"),
            "universe_size": n_total,
        },
        "us_pulse_breadth": {
            "up": n_up, "down": n_down, "flat": n_flat,
            "avg_change_all": avg_change_all,
        },
        "us_pulse_sectors": sectors,
        "us_pulse_industries": industries,
        "us_pulse_movers": movers,
    }


# ---------- 한국 오버나잇 신호 (EWY/환율/^KS200) ----------

def build_kr_overnight_signals(
    ticker: str | None, ctx: dict, *,
    target_date: str | None = None,
    **_opts,
) -> dict[str, Any]:
    """미국장 마감 시점 한국 베타 신호: ^KS200 정규 + EWY (NYSE Korea ETF) + USD/KRW.

    EWY는 미국 거래시간 동안 한국 베타를 실시간 반영해서 KRX 야간선물의
    실용적 대용물. EWY -8% 이상 하락이면 다음날 한국장 갭다운 비관 확정.
    USD/KRW +1% 이상 변동이면 외국인 매매 압력 변화.

    KRX 야간선물 직접 fetch는 세션 처리가 필요해 future-work.
    """
    try:
        import yfinance  # noqa: F401
    except ImportError:
        raise ValueError(
            "yfinance 필요. '업데이트해줘' 자연어 호출 또는\n"
            "  .venv/bin/pip install -e \".[dev,viz]\""
        )

    import yfinance as yf

    if target_date:
        end_dt = pd.Timestamp(target_date) + pd.Timedelta(days=2)
        start_dt = pd.Timestamp(target_date) - pd.Timedelta(days=7)
    else:
        end_dt = pd.Timestamp.now()
        start_dt = end_dt - pd.Timedelta(days=7)

    tickers = ["^KS200", "EWY", "KRW=X"]
    data = yf.download(
        tickers,
        start=start_dt.strftime("%Y-%m-%d"),
        end=end_dt.strftime("%Y-%m-%d"),
        group_by="ticker",
        progress=False,
        auto_adjust=False,
        threads=True,
    )

    def _latest_two(t: str) -> tuple[float | None, float | None, str | None]:
        try:
            df_t = data[t][["Close"]].dropna()
            if len(df_t) < 2:
                return None, None, None
            latest = df_t.index[-1]
            prev = df_t.index[-2]
            return (
                round(float(df_t.loc[latest, "Close"]), 2),
                round(float(df_t.loc[prev, "Close"]), 2),
                latest.strftime("%Y-%m-%d"),
            )
        except Exception:  # noqa: BLE001
            return None, None, None

    def _pct(t: float | None, y: float | None) -> float | None:
        if t is None or y is None or y == 0:
            return None
        return round((t - y) / y * 100, 2)

    ks200_t, ks200_y, ks200_d = _latest_two("^KS200")
    ewy_t, ewy_y, ewy_d = _latest_two("EWY")
    krw_t, krw_y, krw_d = _latest_two("KRW=X")
    ewy_chg = _pct(ewy_t, ewy_y)
    krw_chg = _pct(krw_t, krw_y)
    ks200_chg = _pct(ks200_t, ks200_y)

    # 시그널 해석 가이드 (LLM이 시나리오 가중치 잡을 때 사용)
    interpretation: list[str] = []
    if ewy_chg is not None:
        if ewy_chg <= -8:
            interpretation.append(
                f"⚠️🔴 EWY {ewy_chg}% — 야간선물 하한가급 비관 신호. "
                f"다음 한국 거래일 갭다운 매우 유력 (시나리오 가중치 80%+)"
            )
        elif ewy_chg <= -3:
            interpretation.append(
                f"🔴 EWY {ewy_chg}% — 비관 시나리오 가중치 우세 (50-70%)"
            )
        elif ewy_chg >= 3:
            interpretation.append(f"🟢 EWY +{ewy_chg}% — 낙관 시나리오 가능 (30-50%)")
        else:
            interpretation.append(f"🟡 EWY {ewy_chg}% — 중립")
    if krw_chg is not None:
        if krw_chg >= 1.0:
            interpretation.append(
                f"⚠️ USD/KRW +{krw_chg}% — 원화 약세 가속, 외국인 추가 매도 압력"
            )
        elif krw_chg <= -1.0:
            interpretation.append(
                f"💡 USD/KRW {krw_chg}% — 원화 강세, 외국인 매수 전환 가능 신호"
            )

    return {
        "kr_overnight": {
            "ks200_close": ks200_t,
            "ks200_change_pct": ks200_chg,
            "ks200_date": ks200_d,
            "ewy_close": ewy_t,
            "ewy_change_pct": ewy_chg,
            "ewy_date": ewy_d,
            "usdkrw_close": krw_t,
            "usdkrw_change_pct": krw_chg,
            "usdkrw_date": krw_d,
            "interpretation": interpretation,
        }
    }


# ---------- 미국 국채 수익률 곡선 (장단기 금리차) ----------

def build_us_yield_curve(
    _ticker: str | None, ctx: dict, *,
    target_date: str | None = None,
    **_opts,
) -> dict[str, Any]:
    """미국 국채 수익률 곡선 — 3M / 2Y / 5Y / 10Y / 30Y 및 장단기 스프레드.

    yfinance 심볼:
      ^IRX  13주(3개월)물  ÷ 100 = %
      ^FVX  5년물
      ^TNX  10년물
      ^TYX  30년물
    2년물(^IRX 대신 실제 2Y)은 yfinance에서 직접 제공하지 않아
    "^TwoYearTreasury" 또는 BIL/SHY ETF yield로 추정하는 대신
    CBOE 공개 심볼 없는 관계로 3M으로 단기를 대표한다.
    """
    try:
        import yfinance as yf
    except ImportError:
        raise ValueError("yfinance 필요. '업데이트해줘' 자연어 호출")

    if target_date:
        end_dt = pd.Timestamp(target_date) + pd.Timedelta(days=2)
        start_dt = pd.Timestamp(target_date) - pd.Timedelta(days=10)
    else:
        end_dt = pd.Timestamp.now()
        start_dt = end_dt - pd.Timedelta(days=10)

    symbols = {"3M": "^IRX", "5Y": "^FVX", "10Y": "^TNX", "30Y": "^TYX"}
    raw = yf.download(
        list(symbols.values()),
        start=start_dt.strftime("%Y-%m-%d"),
        end=end_dt.strftime("%Y-%m-%d"),
        group_by="ticker",
        progress=False,
        auto_adjust=False,
        threads=True,
    )

    def _latest(sym: str) -> tuple[float | None, float | None, str | None]:
        try:
            df = raw[sym][["Close"]].dropna()
            if len(df) < 2:
                return None, None, None
            t = float(df["Close"].iloc[-1])
            y = float(df["Close"].iloc[-2])
            d = df.index[-1].strftime("%Y-%m-%d")
            return round(t, 3), round(y, 3), d
        except Exception:  # noqa: BLE001
            return None, None, None

    rates: dict[str, Any] = {}
    as_of = None
    for label, sym in symbols.items():
        val, prev, date = _latest(sym)
        rates[label] = {"value": val, "prev": prev, "change": round(val - prev, 3) if val and prev else None}
        if date and as_of is None:
            as_of = date

    # 핵심 스프레드
    r3m  = rates["3M"]["value"]
    r5y  = rates["5Y"]["value"]
    r10y = rates["10Y"]["value"]
    r30y = rates["30Y"]["value"]

    spreads: dict[str, float | None] = {
        "10Y_3M": round(r10y - r3m, 3) if r10y and r3m else None,   # 경기침체 선행 지표
        "10Y_5Y": round(r10y - r5y, 3) if r10y and r5y else None,
        "30Y_10Y": round(r30y - r10y, 3) if r30y and r10y else None,
    }

    # 역전 여부 판정
    def _inversion(spread: float | None) -> str:
        if spread is None:
            return "N/A"
        if spread < 0:
            return f"역전 ({spread:+.3f}%p)"
        return f"정상 ({spread:+.3f}%p)"

    return {
        "yield_curve": {
            "as_of": as_of,
            "rates": rates,
            "spreads": spreads,
            "inversion_10y_3m": _inversion(spreads["10Y_3M"]),
            "inversion_10y_5y": _inversion(spreads["10Y_5Y"]),
        }
    }


# ---------- 외국인/기관 누적 순매수 상위 종목 ----------

def build_foreign_flow_top(
    ticker: str | None, ctx: dict, *,
    days: int = 5,
    top_n: int = 15,
    markets: str = "KOSPI,KOSDAQ",
    min_value_mil: float = 1000.0,
    **_opts,
) -> dict[str, Any]:
    """최근 N거래일 외국인 + 기관 누적 순매수 거래대금 상위 종목.

    - 외국인 top N / 기관 top N / 양쪽 다 양수 (쌍끌이) top N 세 가지 뷰
    - 같은 기간 종목 등락률 + 거래대금 동반 표시
    - min_value_mil: 최소 누적 순매수 (백만원). 노이즈 컷
    """
    from datetime import date as _d, timedelta as _td
    from pykrx import stock as _stock

    today = _d.today()
    # N거래일 = 영업일 기준 — KRX get_business_days 또는 단순히 N*1.6일 확보
    start_dt = today - _td(days=max(days * 2, 14))
    start_s = start_dt.strftime("%Y%m%d")
    end_s = today.strftime("%Y%m%d")

    market_list = [m.strip().upper() for m in markets.split(",") if m.strip()]
    investors = ["외국인", "기관합계"]
    inv_label = {"외국인": "foreign", "기관합계": "institution"}

    # 1) 각 (시장, 투자자) 누적 순매수 fetch
    # pykrx는 거래일 기준이 아니라 캘린더일 기준 — start~end 사이 모든 영업일 누적
    # 실제 거래일 수가 days에 맞으려면 start_s를 영업일 days개 거꾸로
    bdays = _stock.get_previous_business_days(year=today.year, month=today.month) if False else []
    # 단순화: start = today - days * 1.6 (안전 마진), pykrx가 알아서 영업일만 처리
    start_dt = today - _td(days=int(days * 1.6) + 3)
    start_s = start_dt.strftime("%Y%m%d")

    flows: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for inv in investors:
        flows[inv_label[inv]] = {}
        for mkt in market_list:
            try:
                df = _stock.get_market_net_purchases_of_equities(start_s, end_s, mkt, inv)
            except Exception:  # noqa: BLE001
                continue
            if df is None or df.empty:
                continue
            df = df.reset_index().rename(columns={"티커": "ticker"})
            df["market"] = mkt
            # 순매수거래대금이 메인 정렬 기준 (KRW)
            df["net_value_mil"] = (df["순매수거래대금"] / 1_000_000).round(0)
            df = df[df["net_value_mil"].abs() >= min_value_mil]
            flows[inv_label[inv]][mkt] = df

    # 2) 양쪽 시장 합치고 외국인/기관 각각 정렬
    def _combine_and_top(inv_key: str) -> list[dict[str, Any]]:
        frames = list(flows.get(inv_key, {}).values())
        if not frames:
            return []
        combined = pd.concat(frames, ignore_index=True)
        combined = combined.sort_values("net_value_mil", ascending=False).head(top_n)
        return [
            {
                "ticker": str(r["ticker"]),
                "name": str(r["종목명"]),
                "market": str(r["market"]),
                "net_value_mil": float(r["net_value_mil"]),
            }
            for _, r in combined.iterrows()
        ]

    foreign_top = _combine_and_top("foreign")
    inst_top = _combine_and_top("institution")

    # 3) 쌍끌이 (외국인 + 기관 모두 양수) — 두 집합 교집합 후 합산 정렬
    def _ticker_to_dict(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        return {r["ticker"]: r for r in rows}

    # 더 넓은 풀에서 쌍끌이 찾기 — 상위 N*3 정도
    def _combine_full(inv_key: str) -> pd.DataFrame:
        frames = list(flows.get(inv_key, {}).values())
        if not frames:
            return pd.DataFrame()
        return pd.concat(frames, ignore_index=True)

    foreign_full = _combine_full("foreign")
    inst_full = _combine_full("institution")

    dual_top: list[dict[str, Any]] = []
    if not foreign_full.empty and not inst_full.empty:
        f_pos = foreign_full[foreign_full["net_value_mil"] > 0][
            ["ticker", "종목명", "market", "net_value_mil"]
        ].rename(columns={"net_value_mil": "foreign_mil", "종목명": "name"})
        i_pos = inst_full[inst_full["net_value_mil"] > 0][
            ["ticker", "net_value_mil"]
        ].rename(columns={"net_value_mil": "institution_mil"})
        merged = f_pos.merge(i_pos, on="ticker", how="inner")
        merged["combined_mil"] = merged["foreign_mil"] + merged["institution_mil"]
        merged = merged.sort_values("combined_mil", ascending=False).head(top_n)
        dual_top = [
            {
                "ticker": str(r["ticker"]),
                "name": str(r["name"]),
                "market": str(r["market"]),
                "foreign_mil": float(r["foreign_mil"]),
                "institution_mil": float(r["institution_mil"]),
                "combined_mil": float(r["combined_mil"]),
            }
            for _, r in merged.iterrows()
        ]

    # 4) 매도 상위 — 외국인 + 기관 각각 (음수 쪽)
    def _bottom(inv_key: str) -> list[dict[str, Any]]:
        df = _combine_full(inv_key)
        if df.empty:
            return []
        df = df.sort_values("net_value_mil", ascending=True).head(top_n)
        return [
            {
                "ticker": str(r["ticker"]),
                "name": str(r["종목명"]),
                "market": str(r["market"]),
                "net_value_mil": float(r["net_value_mil"]),
            }
            for _, r in df.iterrows()
        ]

    foreign_bottom = _bottom("foreign")
    inst_bottom = _bottom("institution")

    return {
        "foreign_flow": {
            "period_start": start_dt.strftime("%Y-%m-%d"),
            "period_end": today.strftime("%Y-%m-%d"),
            "days": days,
            "markets": market_list,
            "min_value_mil": min_value_mil,
            "foreign_top": foreign_top,
            "institution_top": inst_top,
            "dual_top": dual_top,
            "foreign_bottom": foreign_bottom,
            "institution_bottom": inst_bottom,
        }
    }


# ---------- 손절 체크 (평단 + 지수 대비 상대 수익률) ----------

_INDEX_NAME_MAP: dict[str, str] = {
    "1001": "코스피",
    "2001": "코스닥",
    "1028": "코스피200",
    "2203": "코스닥150",
}


def build_stop_loss_check(
    ticker: str, ctx: dict, *,
    entry: float | None = None,
    entry_date: str | None = None,
    index_code: str = "1001",
    threshold_pct: float = 10.0,
    **_opts,
) -> dict[str, Any]:
    """평단가 + 진입일 + 지수 대비 상대 수익률로 손절/트레일링 트리거 판정.

    규칙:
    - 손실 구간 (현재가 < 평단): `평단 -threshold%` OR `진입후 (종목-지수) 상대 -threshold%`
      중 어느 하나라도 발동 시 손절 검토
    - 이익 구간 (현재가 ≥ 평단): 진입 후 최고가 시점부터 `(종목-지수) 상대 -threshold%`
      트레일링 청산 검토
    """
    if entry is None or not entry_date:
        raise ValueError(
            "--entry (평단가) 와 --entry-date (YYYY-MM-DD) 둘 다 필수"
        )

    from datetime import date as _d, timedelta as _td
    from pykrx import stock as _stock

    entry_dt = _d.fromisoformat(entry_date)
    today = _d.today()
    if entry_dt >= today:
        raise ValueError(f"진입일({entry_date})이 오늘 이전이어야 합니다.")

    # 1) 종목 일봉
    start_s = (entry_dt - _td(days=5)).strftime("%Y-%m-%d")
    end_s = today.strftime("%Y-%m-%d")
    daily = krx_mod.get_ohlcv(ticker, start_s, end_s)
    if daily is None or daily.empty:
        raise ValueError(f"{ticker}: 일봉 데이터 없음")
    # 진입일 이상 데이터만
    daily = daily[daily.index >= pd.Timestamp(entry_dt)]
    if daily.empty:
        raise ValueError(f"{ticker}: 진입일({entry_date}) 이후 일봉 없음")

    # 2) 지수 일봉
    idx_df = _stock.get_index_ohlcv_by_date(
        (entry_dt - _td(days=5)).strftime("%Y%m%d"),
        today.strftime("%Y%m%d"),
        index_code,
    )
    if idx_df is None or idx_df.empty:
        raise ValueError(f"인덱스 {index_code} 데이터 없음")
    idx_df = idx_df[idx_df.index >= pd.Timestamp(entry_dt)]
    if idx_df.empty:
        raise ValueError(f"인덱스 {index_code} 진입일 이후 데이터 없음")

    # 3) 기준값 — 진입일 첫 거래일 종가
    entry_actual_date = daily.index[0].strftime("%Y-%m-%d")
    entry_idx_close = float(idx_df.iloc[0]["종가"])

    # 4) 현재값
    current_price = float(daily.iloc[-1]["close"])
    current_idx_close = float(idx_df.iloc[-1]["종가"])
    current_date = daily.index[-1].strftime("%Y-%m-%d")

    # 5) 진입 기준 수익률
    stock_return = (current_price - float(entry)) / float(entry) * 100
    index_return = (current_idx_close - entry_idx_close) / entry_idx_close * 100
    entry_relative = stock_return - index_return

    # 6) 진입 후 최고가 (종가 기준) + 그날 지수
    peak_idx_pos = daily["close"].idxmax()
    peak_price = float(daily.loc[peak_idx_pos, "close"])
    peak_date = peak_idx_pos.strftime("%Y-%m-%d")
    if peak_idx_pos in idx_df.index:
        peak_idx_close = float(idx_df.loc[peak_idx_pos, "종가"])
    else:
        # 가장 가까운 이전 영업일
        prior = idx_df[idx_df.index <= peak_idx_pos]
        peak_idx_close = float(prior.iloc[-1]["종가"]) if not prior.empty else entry_idx_close

    # 7) 트레일링 (최고가 기준 종목 변동 vs 지수 변동)
    peak_stock_pct = (current_price - peak_price) / peak_price * 100
    peak_index_pct = (current_idx_close - peak_idx_close) / peak_idx_close * 100
    peak_relative = peak_stock_pct - peak_index_pct

    # 8) 트리거 판정
    in_profit = current_price >= float(entry)
    had_profit_phase = peak_price >= float(entry)  # 한 번이라도 이익 본 적 있음
    triggers: list[str] = []
    if in_profit:
        # 현재 이익 구간: 트레일링만 활성 룰
        if peak_relative <= -threshold_pct:
            triggers.append(
                f"트레일링: 최고점({peak_date}, {peak_price:,.0f}) 대비 "
                f"상대 수익률 {peak_relative:+.2f}% (임계 -{threshold_pct}%)"
            )
        state = "profit"
    else:
        # 현재 손실 구간: 평단 절대 -threshold% 또는 진입 상대 -threshold%
        if stock_return <= -threshold_pct:
            triggers.append(
                f"평단 손절: 평단 {entry:,.0f} → 현재 {current_price:,.0f} "
                f"({stock_return:+.2f}%, 임계 -{threshold_pct}%)"
            )
        if entry_relative <= -threshold_pct:
            triggers.append(
                f"진입 상대 손절: 종목 {stock_return:+.2f}% vs 지수 {index_return:+.2f}% "
                f"= 상대 {entry_relative:+.2f}% (임계 -{threshold_pct}%)"
            )
        # 추가: 한 번 이익 봤다가 다시 손실로 빠진 케이스 — 트레일링 임계 도달 여부도 표시
        if had_profit_phase and peak_relative <= -threshold_pct:
            triggers.append(
                f"트레일링 임계 (참고): 이익 본 적 있음 (peak {peak_price:,.0f} > 평단 "
                f"{entry:,.0f}) → 최고점 대비 상대 {peak_relative:+.2f}% — "
                f"이익 구간 동안 이미 청산했어야 할 시그널"
            )
        state = "loss"

    if triggers:
        recommendation = "🔴 손절/청산 검토" if state == "loss" else "🟡 트레일링 청산 검토"
    else:
        recommendation = "🟢 보유 유지 — 트리거 없음"

    return {
        "stop_loss": {
            "ticker": ticker,
            "name": ctx.get("name", ticker),
            "entry_price": float(entry),
            "entry_date_input": entry_date,
            "entry_date_actual": entry_actual_date,
            "current_price": round(current_price, 2),
            "current_date": current_date,
            "stock_return_pct": round(stock_return, 2),
            "index_code": index_code,
            "index_name": _INDEX_NAME_MAP.get(index_code, index_code),
            "index_entry": round(entry_idx_close, 2),
            "index_current": round(current_idx_close, 2),
            "index_return_pct": round(index_return, 2),
            "entry_relative_pct": round(entry_relative, 2),
            "peak_price": round(peak_price, 2),
            "peak_date": peak_date,
            "peak_index": round(peak_idx_close, 2),
            "peak_to_now_stock_pct": round(peak_stock_pct, 2),
            "peak_to_now_index_pct": round(peak_index_pct, 2),
            "peak_relative_pct": round(peak_relative, 2),
            "state": state,
            "threshold_pct": threshold_pct,
            "triggers": triggers,
            "recommendation": recommendation,
        }
    }


# ---------- catalog ----------

def build_nps_holdings(_ticker: str | None, ctx: dict, **opts) -> dict[str, Any]:
    """저장된 NPS CSV 파일을 읽어 템플릿에 주입.

    --since / --until 옵션으로 파일을 찾고, 없으면 data/ 디렉토리에서
    가장 최신 nps_holdings_*.csv 를 자동 선택.
    """
    from datetime import date
    from stockprompt.config import settings as _s
    from stockprompt.services.ingest import nps_holdings_path

    since: str = opts.get("since", "")
    until: str | None = opts.get("until") or None

    csv_path = None
    if since:
        candidate = nps_holdings_path(since, until)
        if candidate.exists():
            csv_path = candidate

    if csv_path is None:
        # 최신 파일 자동 선택
        candidates = sorted(_s.data_dir.glob("nps_holdings_*.csv"), reverse=True)
        if candidates:
            csv_path = candidates[0]

    if csv_path is None or not csv_path.exists():
        return {
            "nps_rows": [],
            "nps_csv": "",
            "nps_count": 0,
            "nps_file": None,
            "nps_period_since": since,
            "nps_period_until": until or "",
            "as_of": date.today().isoformat(),
        }

    df = pd.read_csv(csv_path, dtype=str).fillna("")
    csv_text = df.to_csv(index=False)

    return {
        "nps_rows": df.to_dict(orient="records"),
        "nps_csv": csv_text,
        "nps_count": len(df),
        "nps_file": str(csv_path.name),
        "nps_period_since": since or df["공시접수일"].min() if len(df) else "",
        "nps_period_until": until or df["공시접수일"].max() if len(df) else "",
        "as_of": date.today().isoformat(),
    }


BUILDERS: dict[str, Callable[..., dict[str, Any]]] = {
    "ticker_meta": build_ticker_meta,
    "snapshot": build_snapshot,
    "ratios": build_ratios,
    "growth": build_growth,
    "multiples_band": build_multiples_band,
    "dcf": build_dcf,
    "trend_report": build_trend_report,
    "screening_result": build_screening_result,
    "filings": build_filings,
    "news": build_news,
    "price_move": build_price_move,
    "news_market": build_news_market,
    "global_macro_news": build_global_macro_news,
    "stable_uptrend_screening": build_stable_uptrend_screening,
    "us_market_pulse": build_us_market_pulse,
    "market_adr": build_market_adr,
    "market_indices": build_market_indices,
    "kr_overnight_signals": build_kr_overnight_signals,
    "stop_loss_check": build_stop_loss_check,
    "foreign_flow_top": build_foreign_flow_top,
    "nps_holdings": build_nps_holdings,
    "us_yield_curve": build_us_yield_curve,
}


# ticker 인자가 필요 없는 빌더 (시장 전체 스캔 등). 나머지는 첫 인자가 ticker.
BUILDERS_NEEDING_TICKER: set[str] = set(BUILDERS.keys()) - {
    "screening_result", "stable_uptrend_screening",
    "us_market_pulse", "market_adr", "market_indices",
    "kr_overnight_signals", "foreign_flow_top", "news_market",
    "global_macro_news", "nps_holdings", "us_yield_curve",
}


def run(needs: list[str], ticker: str | None, opts: dict[str, Any]) -> dict[str, Any]:
    """주어진 needs를 순서대로 실행해 누적 ctx를 반환.

    Unknown builder 이름은 친절한 에러로 안내.
    """
    unknown = [n for n in needs if n not in BUILDERS]
    if unknown:
        available = ", ".join(sorted(BUILDERS.keys()))
        raise ValueError(
            f"알 수 없는 builder: {unknown}. 사용 가능한 빌더: {available}"
        )
    ctx: dict[str, Any] = {}
    for name in needs:
        builder = BUILDERS[name]
        if name in BUILDERS_NEEDING_TICKER and not ticker:
            raise ValueError(f"builder '{name}'은 ticker 인자가 필요합니다.")
        slice_dict = builder(ticker, ctx, **opts)
        ctx.update(slice_dict)
    return ctx
