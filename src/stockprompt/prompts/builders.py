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
from typing import Any, Callable

import pandas as pd

from stockprompt.adapters import krx as krx_mod
from stockprompt.services import analysis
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


# ---------- catalog ----------

BUILDERS: dict[str, Callable[..., dict[str, Any]]] = {
    "ticker_meta": build_ticker_meta,
    "snapshot": build_snapshot,
    "ratios": build_ratios,
    "growth": build_growth,
    "multiples_band": build_multiples_band,
    "dcf": build_dcf,
    "trend_report": build_trend_report,
}


# 모든 빌더가 ticker를 첫 인자로 받는다 (현재 카탈로그 기준).
# 미래에 ticker가 필요 없는 빌더(시장 전체 스크리닝 등)가 추가되면 이 set으로 분기.
BUILDERS_NEEDING_TICKER: set[str] = set(BUILDERS.keys())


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
