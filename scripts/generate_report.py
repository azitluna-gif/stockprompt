# -*- coding: utf-8 -*-
r"""범용 밸류에이션 분석 보고서 생성기.

Usage:
    python generate_report.py 000660
    python generate_report.py 005930 --output C:\Users\Desktop\report.md
"""

from __future__ import annotations

import argparse
import sys
import os
from datetime import date, timedelta
from pathlib import Path

# UTF-8 출력 강제
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import pandas as pd

from stockprompt.adapters import krx
from stockprompt.domain import financials as fin
from stockprompt.services import analysis
from stockprompt.services.valuation import dcf as dcf_mod, multiples as mult_mod
from stockprompt.storage import cache
from stockprompt.storage.db import connection


# ─────────────────────────────────────────────────────────
# 헬퍼 함수
# ─────────────────────────────────────────────────────────

def _fmt_won(v: float | None, unit: str = "조") -> str:
    """숫자를 읽기 좋은 원화 문자열로 변환."""
    if v is None:
        return "N/A"
    if unit == "조":
        return f"{v / 1e12:.1f}조"
    if unit == "억":
        return f"{v / 1e8:,.0f}억"
    return f"{v:,.0f}원"


def _fmt_pct(v: float | None) -> str:
    if v is None:
        return "N/A"
    return f"{v:.1%}"


def _fmt_multiple(v: float | None) -> str:
    if v is None:
        return "N/A"
    try:
        import math
        if math.isnan(v) or math.isinf(v):
            return "N/A"
    except (TypeError, ValueError):
        return "N/A"
    return f"{v:.1f}x"


def _safe_div(a, b):
    if a is None or b is None or b == 0:
        return None
    return a / b


def _determine_years(ticker: str) -> list[int]:
    """DB에 실제 존재하는 연도 목록 반환 (최근 5년)."""
    with connection() as conn:
        rows = conn.execute(
            "SELECT DISTINCT bsns_year FROM financials WHERE ticker = ? AND reprt_code = '11011' ORDER BY bsns_year",
            (ticker,),
        ).fetchall()
    all_years = [r["bsns_year"] for r in rows]
    return all_years[-5:] if len(all_years) > 5 else all_years


def _get_name(ticker: str) -> str:
    """종목명 조회."""
    with connection() as conn:
        row = conn.execute("SELECT name FROM tickers WHERE ticker = ?", (ticker,)).fetchone()
    if row and row["name"]:
        return row["name"]
    try:
        return krx.ticker_name(ticker)
    except Exception:
        return ticker


def _get_meta(ticker: str) -> dict:
    with connection() as conn:
        row = conn.execute(
            "SELECT name, market, corp_code FROM tickers WHERE ticker = ?", (ticker,)
        ).fetchone()
    return dict(row) if row else {"name": ticker, "market": "N/A", "corp_code": "N/A"}


# ─────────────────────────────────────────────────────────
# 보고서 섹션 생성
# ─────────────────────────────────────────────────────────

def _section_header(name: str, ticker: str, meta: dict) -> str:
    today = date.today().strftime("%Y-%m-%d")
    return f"""# 📊 {name} ({ticker}) 밸류에이션 분석 보고서

> **기준일**: {today} &nbsp;|&nbsp; **재무 기준**: 연결재무제표 (K-IFRS)
> **생성**: stockprompt 자동 보고서

---

## 1. 기업 개요

| 항목 | 내용 |
|---|---|
| **종목코드** | {ticker} ({meta.get('market') or 'N/A'}) |
| **기업명** | {name} |
| **DART 고유번호** | {meta.get('corp_code') or 'N/A'} |
"""


def _section_price(ticker: str, name: str, years: list[int]) -> str:
    prices_df = cache.load("prices", ticker)
    if prices_df is None or prices_df.empty:
        return "\n## 2. 주가 현황\n\n> 주가 데이터가 없습니다.\n"

    latest = prices_df.tail(1)
    latest_date = latest.index[0].strftime("%Y-%m-%d")
    latest_close = int(latest["close"].iloc[0])
    latest_vol = int(latest["volume"].iloc[0])

    one_year_ago = prices_df.index.max() - pd.Timedelta(days=365)
    recent_1y = prices_df.loc[one_year_ago:]
    high_52 = int(recent_1y["high"].max()) if not recent_1y.empty else "N/A"
    low_52 = int(recent_1y["low"].min()) if not recent_1y.empty else "N/A"

    shares = fin.latest_shares(ticker, "보통주") or fin.latest_shares(ticker, "합계") or 0
    mcap = latest_close * shares if shares else 0

    lines = [f"""
---

## 2. 최근 주가 현황

| 항목 | 수치 |
|---|---|
| **현재가 ({latest_date})** | **{latest_close:,}원** |
| **52주 최고** | {high_52:,}원 |
| **52주 최저** | {low_52:,}원 |
| **시가총액** | 약 **{_fmt_won(mcap)}** |
| **발행주식수 (보통주)** | {int(shares):,}주 |
| **거래량** | {latest_vol:,}주 |

### 연도별 주가 추이

| 연도 | 시초가 | 종가 | 최고가 | 최저가 | YTD |
|:---:|---:|---:|---:|---:|:---:|"""]

    for y in years:
        yp = prices_df.loc[f"{y}-01-01":f"{y}-12-31"]
        if yp.empty:
            continue
        open_p = int(yp["close"].iloc[0])
        close_p = int(yp["close"].iloc[-1])
        high_p = int(yp["high"].max())
        low_p = int(yp["low"].min())
        ytd = (yp["close"].iloc[-1] / yp["close"].iloc[0] - 1)
        ytd_str = f"+{ytd:.1%}" if ytd >= 0 else f"{ytd:.1%}"
        bold = "**" if abs(ytd) > 0.3 else ""
        lines.append(f"| {y} | {open_p:,}원 | {close_p:,}원 | {high_p:,}원 | {low_p:,}원 | {bold}{ytd_str}{bold} |")

    # 올해 (진행 중)
    current_year = date.today().year
    yp_cur = prices_df.loc[f"{current_year}-01-01":]
    if not yp_cur.empty and current_year not in years:
        open_p = int(yp_cur["close"].iloc[0])
        close_p = int(yp_cur["close"].iloc[-1])
        ytd = (close_p / open_p - 1)
        ytd_str = f"+{ytd:.1%}" if ytd >= 0 else f"{ytd:.1%}"
        lines.append(f"| {current_year}(YTD) | {open_p:,}원 | {close_p:,}원 | {int(yp_cur['high'].max()):,}원 | {int(yp_cur['low'].min()):,}원 | **{ytd_str}** |")

    return "\n".join(lines) + "\n"


def _section_financials(ticker: str, years: list[int]) -> str:
    lines = ["""
---

## 3. 핵심 재무제표 (연결 기준)

### 3-1. 손익계산서

| 항목 |"""]

    lines[0] += " | ".join(f" FY{y}" for y in years) + " |"
    lines.append("|---|" + "|".join(["---:" for _ in years]) + "|")

    metrics_is = [
        ("**매출액**", "revenue"),
        ("**영업이익**", "operating_income"),
        ("**순이익**", "net_income"),
    ]
    for label, key in metrics_is:
        row = f"| {label} |"
        for y in years:
            f = fin.load(ticker, y, "FY", "CFS")
            v = f.get(key) if key in ["revenue", "operating_income", "net_income"] else getattr(f, key, None)
            row += f" {_fmt_won(v)} |"
        lines.append(row)

    # 영업이익률, 순이익률
    for label, num_key, den_key in [("**영업이익률**", "operating_income", "revenue"), ("**순이익률**", "net_income", "revenue")]:
        row = f"| {label} |"
        for y in years:
            f = fin.load(ticker, y, "FY", "CFS")
            n = f.get(num_key)
            d = f.get(den_key)
            row += f" {_fmt_pct(_safe_div(n, d))} |"
        lines.append(row)

    # 재무상태표
    lines.append(f"""
### 3-2. 재무상태표

| 항목 |""" + " | ".join(f" FY{y}" for y in years) + " |")
    lines.append("|---|" + "|".join(["---:" for _ in years]) + "|")

    for label, key in [("**자산총계**", "total_assets"), ("**부채총계**", "total_liabilities"), ("**자본총계**", "equity")]:
        row = f"| {label} |"
        for y in years:
            f = fin.load(ticker, y, "FY", "CFS")
            row += f" {_fmt_won(getattr(f, key, None))} |"
        lines.append(row)

    # 현금흐름표
    lines.append(f"""
### 3-3. 현금흐름표

| 항목 |""" + " | ".join(f" FY{y}" for y in years) + " |")
    lines.append("|---|" + "|".join(["---:" for _ in years]) + "|")

    for label, key in [("**CFO**", "cfo"), ("**CFI**", "cfi"), ("**CFF**", "cff")]:
        row = f"| {label} |"
        for y in years:
            f = fin.load(ticker, y, "FY", "CFS")
            row += f" {_fmt_won(getattr(f, key, None))} |"
        lines.append(row)

    # FCF
    row = "| **FCF (CFO+CFI)** |"
    for y in years:
        f = fin.load(ticker, y, "FY", "CFS")
        cfo = f.cfo
        cfi = f.cfi
        fcf = (cfo or 0) + (cfi or 0) if cfo is not None else None
        row += f" {_fmt_won(fcf)} |"
    lines.append(row)

    # 현금
    row = "| **현금 보유** |"
    for y in years:
        f = fin.load(ticker, y, "FY", "CFS")
        row += f" {_fmt_won(f.cash)} |"
    lines.append(row)

    return "\n".join(lines) + "\n"


def _section_ratios(ticker: str, years: list[int]) -> str:
    lines = [f"""
---

## 4. 수익성 · 재무 건전성 비율

| 지표 |""" + " | ".join(f" FY{y}" for y in years) + " |"]
    lines.append("|---|" + "|".join([":---:" for _ in years]) + "|")

    try:
        ratio_data = {}
        for y in years:
            r = analysis.ratios(ticker, y, "FY", "CFS")
            ratio_data[y] = r

        ratio_items = [
            ("**매출총이익률**", "gross_margin"),
            ("**영업이익률**", "operating_margin"),
            ("**순이익률**", "net_margin"),
            ("**ROA**", "roa"),
            ("**ROE**", "roe"),
            ("**부채비율**", "debt_ratio"),
            ("**유동비율**", "current_ratio"),
            ("**CFO/NI**", "cfo_to_ni"),
        ]
        for label, key in ratio_items:
            row = f"| {label} |"
            for y in years:
                v = getattr(ratio_data[y], key, None)
                if key in ("debt_ratio", "current_ratio") and v is not None:
                    row += f" {v:.1%} |"
                elif key == "cfo_to_ni" and v is not None:
                    row += f" {v:.2f}x |"
                else:
                    row += f" {_fmt_pct(v)} |"
            lines.append(row)

        # EPS, BPS
        for label, key in [("**EPS**", "eps"), ("**BPS**", "bps")]:
            row = f"| {label} |"
            for y in years:
                v = getattr(ratio_data[y], key, None)
                row += f" {v:,.0f}원 |" if v is not None else " N/A |"
            lines.append(row)

    except Exception as e:
        lines.append(f"\n> 재무비율 계산 에러: {e}\n")

    return "\n".join(lines) + "\n"


def _section_growth(ticker: str, years: list[int]) -> str:
    lines = [f"""
---

## 5. 성장성 분석

| 지표 |""" + " | ".join(f" FY{y}" for y in years[1:]) + " | **CAGR** |"]
    lines.append("|---|" + "|".join([":---:" for _ in years[1:]]) + "|:---:|")

    try:
        growth_df = analysis.growth(ticker, years, fs_div="CFS")

        for label, key in [("**매출 YoY**", "revenue_yoy"), ("**영업이익 YoY**", "op_yoy"), ("**순이익 YoY**", "ni_yoy")]:
            row = f"| {label} |"
            for y in years[1:]:
                v = growth_df.loc[y, key] if y in growth_df.index else None
                if v is None or pd.isna(v):
                    # 전년 대비 적자전환/흑자전환 체크
                    row += " N/A |"
                else:
                    s = f"+{v:.1%}" if v >= 0 else f"{v:.1%}"
                    row += f" {s} |"
            # CAGR
            if "CAGR" in growth_df.index:
                c = growth_df.loc["CAGR", key]
                row += f" **{c:.1%}** |" if c is not None and not pd.isna(c) else " N/A |"
            else:
                row += " N/A |"
            lines.append(row)
    except Exception as e:
        lines.append(f"\n> 성장률 계산 에러: {e}\n")

    return "\n".join(lines) + "\n"


def _section_multiples(ticker: str, years: list[int]) -> str:
    lines = ["""
---

## 6. 멀티플 밸류에이션
"""]

    # 현재 스냅샷
    try:
        snap = mult_mod.snapshot(ticker)
        d = snap.to_dict()
        lines.append(f"""### 6-1. 현재 멀티플 스냅샷 ({d['as_of']} 기준)

| 지표 | 수치 |
|---|:---:|
| **PER (TTM)** | **{_fmt_multiple(d['per'])}** |
| **PBR** | **{_fmt_multiple(d['pbr'])}** |
| **PSR** | **{_fmt_multiple(d['psr'])}** |
| **EV/EBIT** | **{_fmt_multiple(d['ev_ebit'])}** |
""")
    except Exception as e:
        lines.append(f"\n> 멀티플 스냅샷 에러: {e}\n")

    # 히스토리컬 밴드
    try:
        band = mult_mod.historical_band(ticker, years)
        lines.append("""### 6-2. 히스토리컬 멀티플 밴드

| 연도 | 연말 주가 | 시가총액 | PER | PBR | PSR |
|:---:|---:|---:|:---:|:---:|:---:|""")
        for y in band.index:
            r = band.loc[y]
            lines.append(
                f"| {y} | {int(r['price']):,}원 | {_fmt_won(r['market_cap'])} | "
                f"{_fmt_multiple(r.get('per'))} | {_fmt_multiple(r.get('pbr'))} | {_fmt_multiple(r.get('psr'))} |"
            )

        # 현재 추가
        try:
            snap = mult_mod.snapshot(ticker)
            d = snap.to_dict()
            lines.append(
                f"| **현재** | **{int(d['price']):,}원** | **{_fmt_won(d['market_cap'])}** | "
                f"**{_fmt_multiple(d['per'])}** | **{_fmt_multiple(d['pbr'])}** | **{_fmt_multiple(d['psr'])}** |"
            )
        except Exception:
            pass
    except Exception as e:
        lines.append(f"\n> 히스토리컬 밴드 에러: {e}\n")

    return "\n".join(lines) + "\n"


def _section_dcf(ticker: str, years: list[int]) -> str:
    lines = ["""
---

## 7. DCF 밸류에이션
"""]

    try:
        dcf_result = dcf_mod.value(ticker, years)
        s = dcf_result.summary()

        lines.append(f"""### 7-1. DCF 결과

| 항목 | 금액 |
|---|---:|
| **Base FCF** | {_fmt_won(dcf_result.base_fcf, '억')}원 |
| **기업가치 (EV)** | {_fmt_won(s['enterprise_value'], '억')}원 |
| **자기자본 가치** | {_fmt_won(s['equity_value'], '억')}원 |
| **적정주가** | **{s['fair_price']:,.0f}원** |
| **현재주가** | {f"{s['current_price']:,.0f}원" if s['current_price'] else 'N/A'} |
| **상승여력** | {f"{s['upside']:.1%}" if s['upside'] else 'N/A'} |
| **WACC** | {s['wacc']:.1%} |
| **터미널 성장률** | {s['g_terminal']:.1%} |
| **터미널가치 비중** | {f"{s['terminal_pv_share']:.1%}" if s['terminal_pv_share'] else 'N/A'} |
""")
    except Exception as e:
        lines.append(f"\n> DCF 계산 에러: {e}\n")

    # 민감도 분석
    try:
        sens = dcf_mod.sensitivity(ticker, years)
        lines.append("""### 7-2. 민감도 분석 (적정주가, 단위: 원)

| |""" + " | ".join(sens.columns) + " |")
        lines.append("|---|" + "|".join(["---:" for _ in sens.columns]) + "|")
        for idx in sens.index:
            row = f"| **{idx}** |"
            for col in sens.columns:
                v = sens.loc[idx, col]
                row += f" {v:,.0f} |" if not pd.isna(v) else " N/A |"
            lines.append(row)
    except Exception as e:
        lines.append(f"\n> 민감도 분석 에러: {e}\n")

    return "\n".join(lines) + "\n"


def _section_forward(ticker: str, name: str, years: list[int]) -> str:
    """Forward PER 기반 시나리오별 목표주가."""
    lines = ["""
---

## 8. Forward 멀티플 기반 시나리오 목표주가
"""]

    try:
        snap = mult_mod.snapshot(ticker)
        latest_year = years[-1] if years else None
        eps = None
        if latest_year:
            r = analysis.ratios(ticker, latest_year, "FY", "CFS")
            eps = r.eps

        if eps is None or eps <= 0:
            lines.append(f"\n> 최근 EPS가 음수이거나 산출 불가하여 Forward PER 시나리오를 생성할 수 없습니다.\n")
            return "\n".join(lines) + "\n"

        current_price = snap.price
        current_per = snap.per

        # 시나리오 PER 설정 (현재 PER 기반 동적 산출)
        if current_per and current_per > 0:
            base_per = round(current_per * 0.85, 1)   # Base: 현재 대비 약간 할인
            bull_per = round(current_per * 1.2, 1)     # Bull: 프리미엄
            bear_per = round(current_per * 0.55, 1)    # Bear: 상당 할인
        else:
            base_per, bull_per, bear_per = 15.0, 25.0, 8.0

        bull_price = int(eps * bull_per)
        base_price = int(eps * base_per)
        bear_price = int(eps * bear_per)

        def vs(target):
            v = (target / current_price - 1)
            return f"+{v:.1%}" if v >= 0 else f"{v:.1%}"

        lines.append(f"""| 시나리오 | 적용 PER | EPS 기준 | 목표주가 | vs 현재가 |
|:---:|:---:|---|---:|:---:|
| 🐂 **Bull** | {bull_per:.0f}x | FY{latest_year} {eps:,.0f}원 | **{bull_price:,}원** | {vs(bull_price)} |
| 📊 **Base** | {base_per:.0f}x | FY{latest_year} {eps:,.0f}원 | **{base_price:,}원** | {vs(base_price)} |
| 🐻 **Bear** | {bear_per:.0f}x | FY{latest_year} {eps:,.0f}원 | **{bear_price:,}원** | {vs(bear_price)} |
| 📐 **관찰 구간** | — | — | **{base_price:,} ~ {bull_price:,}원** | — |
""")

        lines.append(f"""
```
┌───────────────────────────────────────────────────────────┐
│   Bear          Base              Bull                    │
│   {bear_price:>10,}   {base_price:>10,}       {bull_price:>10,}             │
│   ├──────────────┼────────────────┤                       │
│                       ▲ 현재가 {int(current_price):,}                │
└───────────────────────────────────────────────────────────┘
```
""")

    except Exception as e:
        lines.append(f"\n> Forward 시나리오 에러: {e}\n")

    return "\n".join(lines) + "\n"


def _section_footer(name: str) -> str:
    today = date.today().strftime("%Y-%m-%d")
    return f"""
---

> **면책**: 본 보고서는 DART/KRX 공시 데이터 기반으로 자동 생성된 정보 제공용 자료이며, 투자 권유가 아닙니다. 투자 판단의 책임은 투자자 본인에게 있습니다.

*생성: stockprompt 자동 보고서 · {today}*
"""


# ─────────────────────────────────────────────────────────
# 메인 생성 함수
# ─────────────────────────────────────────────────────────

def generate_report(ticker: str, output_path: str | None = None) -> Path:
    """지정 종목의 밸류에이션 보고서를 생성하고 파일로 저장."""

    print(f"[1/6] 종목 정보 조회 중... ({ticker})")
    name = _get_name(ticker)
    meta = _get_meta(ticker)
    years = _determine_years(ticker)

    if not years:
        print(f"  ⚠ {ticker}에 대한 재무 데이터가 없습니다. 먼저 'sp fetch all {ticker}'을 실행하세요.")
        sys.exit(1)

    print(f"  → {name} | 분석 기간: FY{years[0]}~FY{years[-1]}")

    print("[2/6] 주가 데이터 분석 중...")
    sec_header = _section_header(name, ticker, meta)
    sec_price = _section_price(ticker, name, years)

    print("[3/6] 재무제표 분석 중...")
    sec_financials = _section_financials(ticker, years)
    sec_ratios = _section_ratios(ticker, years)
    sec_growth = _section_growth(ticker, years)

    print("[4/6] 멀티플 밸류에이션 산출 중...")
    sec_multiples = _section_multiples(ticker, years)

    print("[5/6] DCF 밸류에이션 산출 중...")
    sec_dcf = _section_dcf(ticker, years)
    sec_forward = _section_forward(ticker, name, years)

    print("[6/6] 보고서 작성 중...")
    report = (
        sec_header
        + sec_price
        + sec_financials
        + sec_ratios
        + sec_growth
        + sec_multiples
        + sec_dcf
        + sec_forward
        + _section_footer(name)
    )

    # 출력 경로 결정
    if output_path:
        out = Path(output_path)
    else:
        today_str = date.today().strftime("%Y%m%d")
        safe_name = name.replace(" ", "_")
        out = Path.cwd() / "reports" / f"{safe_name}_{ticker}_밸류에이션_{today_str}.md"

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(f"\n✅ 보고서 생성 완료: {out}")
    return out


# ─────────────────────────────────────────────────────────
# CLI 엔트리포인트
# ─────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="종목 밸류에이션 보고서 자동 생성기",
        usage="python generate_report.py TICKER [--output PATH]",
    )
    parser.add_argument("ticker", help="6자리 종목코드 (예: 000660)")
    parser.add_argument("--output", "-o", default=None, help="출력 파일 경로 (기본: reports/<종목명>_밸류에이션_YYYYMMDD.md)")
    args = parser.parse_args()

    generate_report(args.ticker, args.output)


if __name__ == "__main__":
    main()
