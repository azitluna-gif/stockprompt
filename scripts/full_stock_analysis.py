#!/usr/bin/env python3
"""
Generate an evidence-first full analysis memo for a Korean stock.

Principles:
- Not investment advice; no BUY/SELL language.
- Never fabricate missing data; mark gaps explicitly.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import pandas as pd
import requests


KST = dt.timezone(dt.timedelta(hours=9), name="Asia/Seoul")

NAVER_DAILY_CHART = "https://fchart.stock.naver.com/sise.nhn?symbol={code}&timeframe=day&count={count}&requestType=0"

DART_BASE = "https://opendart.fss.or.kr/api"
DART_LIST_URL = f"{DART_BASE}/list.json"
DART_COMPANY_URL = f"{DART_BASE}/company.json"
DART_CORPCODE_URL = f"{DART_BASE}/corpCode.xml"
DART_FNLTT_ALL_URL = f"{DART_BASE}/fnlttSinglAcntAll.json"


STATUS_DATA_READY = "DATA_READY"
STATUS_CHECK_NEEDED = "CHECK_NEEDED"
STATUS_API_FAILED = "API_FAILED"
STATUS_DATA_MISSING = "DATA_MISSING"


@dataclass
class SourceStatus:
    source: str
    status: str
    note: str | None = None
    url: str | None = None


def now_kst_date() -> dt.date:
    return dt.datetime.now(tz=KST).date()


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def safe_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    text = re.sub(r"[,%\s]", "", text)
    try:
        return float(text)
    except Exception:
        return None


def format_int(value: float | int | None) -> str:
    if value is None:
        return "N/A"
    return f"{int(round(float(value))):,}"


def format_float(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "N/A"
    return f"{value:.{digits}f}"


def pct(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "N/A"
    return f"{value * 100:.{digits}f}%"


def load_dart_api_key() -> str | None:
    if os.environ.get("DART_API_KEY"):
        return os.environ["DART_API_KEY"]
    env_path = Path(".env")
    if not env_path.exists():
        return None
    for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() == "DART_API_KEY":
            return value.strip().strip('"').strip("'")
    return None


def fetch_naver_daily_ohlcv(code: str, count: int = 1500) -> tuple[pd.DataFrame | None, SourceStatus]:
    url = NAVER_DAILY_CHART.format(code=code, count=count)
    status = SourceStatus(source="NAVER_FCHART", status=STATUS_API_FAILED, url=url)
    try:
        resp = requests.get(url, timeout=20)
        resp.raise_for_status()
        xml_text = resp.content.decode("euc-kr", errors="replace")
        root = ET.fromstring(xml_text)
        chartdata = root.find(".//chartdata")
        if chartdata is None:
            status.note = "chartdata not found"
            return None, status
        items = chartdata.findall(".//item")
        rows: list[dict[str, Any]] = []
        for item in items:
            data = item.attrib.get("data", "")
            parts = data.split("|")
            if len(parts) < 6:
                continue
            date_str, open_p, high_p, low_p, close_p, volume = parts[:6]
            rows.append(
                {
                    "date": pd.to_datetime(date_str, format="%Y%m%d", errors="coerce"),
                    "open": safe_float(open_p),
                    "high": safe_float(high_p),
                    "low": safe_float(low_p),
                    "close": safe_float(close_p),
                    "volume": safe_float(volume),
                }
            )
        df = pd.DataFrame(rows).dropna(subset=["date"]).sort_values("date")
        if df.empty:
            status.status = STATUS_DATA_MISSING
            status.note = "0 rows returned"
            return None, status
        status.status = STATUS_DATA_READY
        status.note = f"rows={len(df)}; last_date={df['date'].iloc[-1].date().isoformat()}"
        return df.reset_index(drop=True), status
    except Exception as exc:  # noqa: BLE001
        status.note = str(exc)
        return None, status


def compute_price_summary(df: pd.DataFrame) -> dict[str, Any]:
    df = df.copy()
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    df["volume"] = pd.to_numeric(df["volume"], errors="coerce")
    df = df.dropna(subset=["close"])
    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) >= 2 else None
    last_close = float(last["close"])
    prev_close = float(prev["close"]) if prev is not None and pd.notna(prev["close"]) else None
    change = (last_close - prev_close) if prev_close is not None else None
    change_pct = (change / prev_close) if (change is not None and prev_close) else None

    def ret_days(days: int) -> float | None:
        if len(df) < days + 1:
            return None
        base = float(df.iloc[-(days + 1)]["close"])
        if not base:
            return None
        return last_close / base - 1.0

    window_52w = df.tail(260) if len(df) >= 260 else df
    high_52w = float(window_52w["close"].max()) if not window_52w.empty else None
    low_52w = float(window_52w["close"].min()) if not window_52w.empty else None

    def ma(n: int) -> float | None:
        if len(df) < n:
            return None
        return float(df["close"].tail(n).mean())

    summary = {
        "last_date": last["date"].date().isoformat(),
        "last_close": last_close,
        "prev_close": prev_close,
        "change": change,
        "change_pct": change_pct,
        "ret_5d": ret_days(5),
        "ret_20d": ret_days(20),
        "ret_60d": ret_days(60),
        "ret_120d": ret_days(120),
        "ret_240d": ret_days(240),
        "high_52w": high_52w,
        "low_52w": low_52w,
        "ma5": ma(5),
        "ma20": ma(20),
        "ma60": ma(60),
        "ma120": ma(120),
        "avg_vol_20": float(df["volume"].tail(20).mean()) if len(df) >= 20 and df["volume"].notna().any() else None,
        "last_vol": float(last["volume"]) if pd.notna(last.get("volume")) else None,
    }
    return summary


def download_dart_corpcodes(cache_dir: Path, api_key: str) -> tuple[Path | None, SourceStatus]:
    ensure_dir(cache_dir)
    out_zip = cache_dir / "corpCode.zip"
    out_xml = cache_dir / "CORPCODE.xml"
    status = SourceStatus(source="DART_CORPCODE", status=STATUS_API_FAILED, url=DART_CORPCODE_URL)
    try:
        if out_xml.exists() and out_zip.exists():
            status.status = STATUS_DATA_READY
            status.note = "cache_hit"
            return out_xml, status
        resp = requests.get(DART_CORPCODE_URL, params={"crtfc_key": api_key}, timeout=30)
        resp.raise_for_status()
        out_zip.write_bytes(resp.content)
        with zipfile.ZipFile(out_zip) as zf:
            candidates = [n for n in zf.namelist() if n.lower().endswith(".xml")]
            if not candidates:
                status.note = "zip has no xml"
                status.status = STATUS_API_FAILED
                return None, status
            name = candidates[0]
            zf.extract(name, path=cache_dir)
            extracted = cache_dir / name
            extracted.replace(out_xml)
        status.status = STATUS_DATA_READY
        status.note = "downloaded"
        return out_xml, status
    except Exception as exc:  # noqa: BLE001
        status.note = str(exc)
        return None, status


def find_corp_code_from_xml(corp_xml: Path, stock_code: str) -> str | None:
    root = ET.fromstring(corp_xml.read_text(encoding="utf-8", errors="ignore"))
    for item in root.findall(".//list"):
        sc = (item.findtext("stock_code") or "").strip()
        if sc == stock_code:
            return (item.findtext("corp_code") or "").strip() or None
    return None


def dart_get_company(api_key: str, corp_code: str) -> tuple[dict[str, Any] | None, SourceStatus]:
    status = SourceStatus(source="DART_COMPANY", status=STATUS_API_FAILED, url=DART_COMPANY_URL)
    try:
        resp = requests.get(DART_COMPANY_URL, params={"crtfc_key": api_key, "corp_code": corp_code}, timeout=20)
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("status") != "000":
            status.status = STATUS_API_FAILED
            status.note = f"{payload.get('status')}: {payload.get('message')}"
            return None, status
        status.status = STATUS_DATA_READY
        return payload, status
    except Exception as exc:  # noqa: BLE001
        status.note = str(exc)
        return None, status


def dart_list_disclosures(api_key: str, corp_code: str, begin: str, end: str, page_count: int = 100) -> tuple[list[dict[str, Any]] | None, SourceStatus]:
    status = SourceStatus(source="DART_LIST", status=STATUS_API_FAILED, url=DART_LIST_URL)
    try:
        resp = requests.get(
            DART_LIST_URL,
            params={
                "crtfc_key": api_key,
                "corp_code": corp_code,
                "bgn_de": begin,
                "end_de": end,
                "page_count": str(page_count),
                "page_no": "1",
            },
            timeout=30,
        )
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("status") != "000":
            status.status = STATUS_API_FAILED
            status.note = f"{payload.get('status')}: {payload.get('message')}"
            return None, status
        rows = payload.get("list") or []
        status.status = STATUS_DATA_READY
        status.note = f"rows={len(rows)}"
        return rows, status
    except Exception as exc:  # noqa: BLE001
        status.note = str(exc)
        return None, status


def dart_get_fnltt(api_key: str, corp_code: str, bsns_year: int, reprt_code: str) -> tuple[pd.DataFrame | None, SourceStatus]:
    status = SourceStatus(source="DART_FNLTT_ALL", status=STATUS_API_FAILED, url=DART_FNLTT_ALL_URL)
    try:
        resp = requests.get(
            DART_FNLTT_ALL_URL,
            params={
                "crtfc_key": api_key,
                "corp_code": corp_code,
                "bsns_year": str(bsns_year),
                "reprt_code": reprt_code,
                "fs_div": "CFS",
            },
            timeout=30,
        )
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("status") != "000":
            status.status = STATUS_API_FAILED
            status.note = f"{payload.get('status')}: {payload.get('message')}"
            return None, status
        rows = payload.get("list") or []
        if not rows:
            status.status = STATUS_DATA_MISSING
            status.note = "0 rows"
            return None, status
        df = pd.DataFrame(rows)
        status.status = STATUS_DATA_READY
        status.note = f"rows={len(df)}"
        return df, status
    except Exception as exc:  # noqa: BLE001
        status.note = str(exc)
        return None, status


def pick_pl_items(df: pd.DataFrame) -> dict[str, float | None]:
    """
    Try to extract sales/op income/net income (consolidated) from DART rows.
    This is heuristic: names vary by company and statement.
    """
    if df is None or df.empty:
        return {"sales": None, "op_income": None, "net_income": None}
    df = df.copy()
    for col in ["thstrm_amount", "frmtrm_amount"]:
        if col in df.columns:
            df[col] = df[col].apply(safe_float)

    def first_amount(name_candidates: list[str]) -> float | None:
        for cand in name_candidates:
            hit = df[df.get("account_nm", "").astype(str).str.strip() == cand]
            if not hit.empty:
                val = hit.iloc[0].get("thstrm_amount")
                return float(val) if val is not None else None
        # fallback: contains match
        for cand in name_candidates:
            hit = df[df.get("account_nm", "").astype(str).str.contains(re.escape(cand), na=False)]
            if not hit.empty:
                val = hit.iloc[0].get("thstrm_amount")
                return float(val) if val is not None else None
        return None

    sales = first_amount(["매출액", "영업수익", "수익", "매출"])
    op_income = first_amount(["영업이익", "영업이익(손실)", "영업이익(손실)"])
    net_income = first_amount(["당기순이익", "당기순이익(손실)", "분기순이익", "반기순이익"])
    return {"sales": sales, "op_income": op_income, "net_income": net_income}


def pick_bs_items(df: pd.DataFrame) -> dict[str, float | None]:
    if df is None or df.empty:
        return {"assets": None, "liabilities": None, "equity": None, "cash": None, "debt": None}
    df = df.copy()
    if "thstrm_amount" in df.columns:
        df["thstrm_amount"] = df["thstrm_amount"].apply(safe_float)

    def first_amount(name_candidates: list[str]) -> float | None:
        for cand in name_candidates:
            hit = df[df.get("account_nm", "").astype(str).str.strip() == cand]
            if not hit.empty:
                val = hit.iloc[0].get("thstrm_amount")
                return float(val) if val is not None else None
        for cand in name_candidates:
            hit = df[df.get("account_nm", "").astype(str).str.contains(re.escape(cand), na=False)]
            if not hit.empty:
                val = hit.iloc[0].get("thstrm_amount")
                return float(val) if val is not None else None
        return None

    assets = first_amount(["자산총계", "자산 합계"])
    liabilities = first_amount(["부채총계", "부채 합계"])
    equity = first_amount(["자본총계", "자본 합계", "자본총액"])
    cash = first_amount(["현금및현금성자산", "현금 및 현금성자산"])
    debt = first_amount(["차입금", "단기차입금", "장기차입금", "사채"])
    return {"assets": assets, "liabilities": liabilities, "equity": equity, "cash": cash, "debt": debt}


def reprt_name(code: str) -> str:
    return {"11011": "사업보고서(연간)", "11013": "1분기보고서", "11012": "반기보고서", "11014": "3분기보고서"}.get(code, code)


def build_report(
    *,
    corp_name: str,
    stock_code: str,
    analysis_date: dt.date,
    price_df: pd.DataFrame | None,
    price_status: SourceStatus,
    dart_company: dict[str, Any] | None,
    dart_company_status: SourceStatus,
    disclosures: list[dict[str, Any]] | None,
    disclosures_status: SourceStatus,
    fnltt_items: list[tuple[int, str, pd.DataFrame | None, SourceStatus]],
    output_path: Path,
) -> None:
    created = analysis_date.isoformat()

    lines: list[str] = []
    lines.append(f"# {corp_name}({stock_code}) 전체 분석 메모")
    lines.append("")
    lines.append(f"생성일: {created}  ")
    lines.append("분석 상태: DATA_READY/CHECK_NEEDED 혼합 (상세는 표 참조)  ")
    lines.append("주의: 이 문서는 투자 판단이 아니라 확인된 원천자료 기반의 분석 재료 정리입니다.")
    lines.append("")
    lines.append("## 1. 한 줄 요약")
    lines.append("")
    lines.append("- 사업/재무/주가 데이터의 **확인 가능한 범위**를 한 문서에 모아둔 메모입니다. (결론/추천 없음)")
    lines.append("")
    lines.append("## 2. 기본 정보")
    lines.append("")
    market = dart_company.get("corp_cls") if dart_company else None
    market_map = {"Y": "유가증권(KOSPI)", "K": "코스닥(KOSDAQ)", "N": "코넥스(KONEX)", "E": "기타"}
    dart_corp_code = dart_company.get("corp_code") if dart_company else None
    settlement_month = dart_company.get("acc_mt") if dart_company else None
    ceo = dart_company.get("ceo_nm") if dart_company else None
    address = dart_company.get("adres") if dart_company else None
    lines.append("| 항목 | 내용 |")
    lines.append("|---|---:|")
    lines.append(f"| 종목명 | {corp_name} |")
    lines.append(f"| 종목코드 | {stock_code} |")
    lines.append(f"| 시장(DART) | {market_map.get(market, market or 'N/A')} |")
    lines.append(f"| DART 고유번호 | {dart_corp_code or 'N/A'} |")
    lines.append(f"| 결산월 | {settlement_month or 'N/A'} |")
    lines.append(f"| 대표자 | {ceo or 'N/A'} |")
    lines.append(f"| 본점주소 | {address or 'N/A'} |")
    lines.append("")
    lines.append("## 3. 최신 확인 자료(소스 상태)")
    lines.append("")
    lines.append("| 구분 | 기준 | 상태 | 비고 |")
    lines.append("|---|---:|---|---|")
    lines.append(f"| NAVER 일봉(가격/거래량) | {price_df['date'].iloc[-1].date().isoformat() if price_df is not None else 'N/A'} | {price_status.status} | {price_status.note or ''} |")
    lines.append(f"| DART 기업개요 | - | {dart_company_status.status} | {dart_company_status.note or ''} |")
    lines.append(f"| DART 공시목록 | {disclosures[0].get('rcept_dt') if disclosures else 'N/A'} | {disclosures_status.status} | {disclosures_status.note or ''} |")
    for year, rcode, _df, st in fnltt_items:
        lines.append(f"| DART 재무제표(CFS) | {year} / {reprt_name(rcode)} | {st.status} | {st.note or ''} |")
    lines.append("")
    lines.append("## 4. 주가/거래량 요약 (NAVER 일봉)")
    lines.append("")
    if price_df is None:
        lines.append(f"- 상태: {price_status.status} ({price_status.note or 'no detail'})")
    else:
        s = compute_price_summary(price_df)
        lines.append("| 항목 | 값 |")
        lines.append("|---|---:|")
        lines.append(f"| 기준일(마지막 데이터) | {s['last_date']} |")
        lines.append(f"| 종가 | {format_int(s['last_close'])} |")
        lines.append(f"| 전일대비 | {format_int(s['change'])} / {pct(s['change_pct'])} |")
        lines.append(f"| 5일 수익률(단순) | {pct(s['ret_5d'])} |")
        lines.append(f"| 20일 수익률(단순) | {pct(s['ret_20d'])} |")
        lines.append(f"| 60일 수익률(단순) | {pct(s['ret_60d'])} |")
        lines.append(f"| 120일 수익률(단순) | {pct(s['ret_120d'])} |")
        lines.append(f"| 240일 수익률(단순) | {pct(s['ret_240d'])} |")
        lines.append(f"| 52주 고가/저가(근사) | {format_int(s['high_52w'])} / {format_int(s['low_52w'])} |")
        lines.append(f"| MA5/20/60/120 | {format_int(s['ma5'])} / {format_int(s['ma20'])} / {format_int(s['ma60'])} / {format_int(s['ma120'])} |")
        lines.append(f"| 거래량(당일/20일평균) | {format_int(s['last_vol'])} / {format_int(s['avg_vol_20'])} |")
        lines.append("")
        lines.append("해석(판단 아님):")
        lines.append("- NAVER 일봉 기반 요약이며, **KRX 원천과 기준일/보정 차이**가 있을 수 있습니다.")
        lines.append("- 급등/급락 국면 여부는 거래량/이평선 이탈 등 추가 확인이 필요합니다.")
    lines.append("")
    lines.append("## 5. 최근 DART 공시(목록)")
    lines.append("")
    if disclosures is None:
        lines.append(f"- 상태: {disclosures_status.status} ({disclosures_status.note or 'no detail'})")
    else:
        lines.append("| 접수일 | 공시명 | URL |")
        lines.append("|---|---|---|")
        for row in disclosures[:15]:
            rdt = row.get("rcept_dt") or ""
            title = (row.get("report_nm") or "").strip()
            rcept_no = (row.get("rcept_no") or "").strip()
            url = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}" if rcept_no else "https://dart.fss.or.kr/"
            lines.append(f"| {rdt} | {row.get('corp_name','').strip()} / {title} | {url} |")
    lines.append("")
    lines.append("## 6. 재무(요약) - DART 재무제표(CFS)")
    lines.append("")
    lines.append("단위: DART 원문 표기(금액 문자열) 기반 → 숫자 변환(원) / 항목명 매칭은 일부 휴리스틱입니다.")
    lines.append("")
    lines.append("| 구분 | 매출액 | 영업이익 | 당기순이익 | 상태 |")
    lines.append("|---|---:|---:|---:|---|")
    for year, rcode, df, st in fnltt_items:
        if df is None:
            lines.append(f"| {year} / {reprt_name(rcode)} | N/A | N/A | N/A | {st.status} |")
            continue
        picked = pick_pl_items(df)
        lines.append(
            f"| {year} / {reprt_name(rcode)} | {format_int(picked['sales'])} | {format_int(picked['op_income'])} | {format_int(picked['net_income'])} | {st.status} |"
        )
    lines.append("")
    lines.append("### 6-1. 재무상태표(요약) - DART 재무제표(CFS)")
    lines.append("")
    lines.append("| 구분 | 자산총계 | 부채총계 | 자본총계 | 현금및현금성자산 | 차입금(근사) | 상태 |")
    lines.append("|---|---:|---:|---:|---:|---:|---|")
    for year, rcode, df, st in fnltt_items:
        if df is None:
            lines.append(f"| {year} / {reprt_name(rcode)} | N/A | N/A | N/A | N/A | N/A | {st.status} |")
            continue
        picked = pick_bs_items(df)
        lines.append(
            f"| {year} / {reprt_name(rcode)} | {format_int(picked['assets'])} | {format_int(picked['liabilities'])} | {format_int(picked['equity'])} | {format_int(picked['cash'])} | {format_int(picked['debt'])} | {st.status} |"
        )
    lines.append("")
    lines.append("## 7. 핵심 문서(원문 확인 대상)")
    lines.append("")
    lines.append("아래 문서는 **제목만 수집**했습니다. 조건/수치/전제는 반드시 원문에서 확인하세요.")
    lines.append("")
    if disclosures:
        keywords = [
            "사업보고서",
            "분기보고서",
            "반기보고서",
            "현금ㆍ현물배당결정",
            "기업가치제고계획",
            "매출액또는손익구조",
            "주요사항보고서",
            "자기주식",
            "전환사채",
            "단일판매ㆍ공급계약",
        ]
        picked: list[dict[str, Any]] = []
        for row in disclosures:
            report_nm = (row.get("report_nm") or "").strip()
            if any(k in report_nm for k in keywords):
                picked.append(row)
        if not picked:
            lines.append(f"- (해당 키워드 매칭 문서 없음) 상태: {disclosures_status.status}")
        else:
            for row in picked[:10]:
                rdt = row.get("rcept_dt") or ""
                report_nm = (row.get("report_nm") or "").strip()
                rcept_no = (row.get("rcept_no") or "").strip()
                url = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}" if rcept_no else "https://dart.fss.or.kr/"
                lines.append(f"- {rdt} {report_nm} ({url})")
    else:
        lines.append(f"- 상태: {disclosures_status.status} ({disclosures_status.note or 'no detail'})")
    lines.append("")
    lines.append("## 8. 희망 투자 분석툴용 상태 분류")
    lines.append("")
    lines.append("| 항목 | 상태 |")
    lines.append("|---|---|")
    lines.append(f"| 가격/거래량 데이터 | {price_status.status} |")
    lines.append(f"| 공시 데이터 | {disclosures_status.status} |")
    lines.append(f"| 재무 데이터(DART) | {'DATA_READY' if any(st.status==STATUS_DATA_READY for _,_,_,st in fnltt_items) else STATUS_CHECK_NEEDED} |")
    lines.append("| 투자 판단 | USER_DECISION_REQUIRED |")
    lines.append("")
    lines.append("## 9. 출처")
    lines.append("")
    lines.append(f"- NAVER fchart: {price_status.url}")
    lines.append(f"- DART company.json: {dart_company_status.url}")
    lines.append(f"- DART list.json: {disclosures_status.url}")
    lines.append(f"- DART corpCode.xml: {DART_CORPCODE_URL}")
    lines.append(f"- DART fnlttSinglAcntAll.json: {DART_FNLTT_ALL_URL}")
    lines.append("")

    output_path.write_text("\n".join(lines), encoding="utf-8")


def write_missing_data_report(*, output_path: Path, target_report_name: str, statuses: dict[str, SourceStatus]) -> None:
    lines: list[str] = []
    lines.append("# 누락/확인필요 리포트")
    lines.append("")
    lines.append(f"대상: {target_report_name}")
    lines.append("")
    lines.append("| 영역 | 상태 | 비고 | 액션 |")
    lines.append("|---|---|---|---|")

    price = statuses["price"]
    if price.status != STATUS_DATA_READY:
        lines.append(f"| 가격/거래량(NAVER) | {price.status} | {price.note or ''} | 재시도 또는 다른 소스(KRX/증권사)로 교차검증 |")
    else:
        lines.append(f"| 가격/거래량(NAVER) | {price.status} | {price.note or ''} | KRX 원천(또는 HTS)로 기준일/수정주가 여부 교차검증 권장 |")

    dart_company = statuses["dart_company"]
    lines.append(f"| DART 기업개요 | {dart_company.status} | {dart_company.note or ''} | {'' if dart_company.status==STATUS_DATA_READY else 'DART_API_KEY/네트워크 확인 후 재시도'} |")

    dart_list = statuses["dart_list"]
    lines.append(f"| DART 공시목록 | {dart_list.status} | {dart_list.note or ''} | {'' if dart_list.status==STATUS_DATA_READY else 'corp_code/기간 재확인 후 재시도'} |")

    dart_fnltt = statuses["dart_fnltt"]
    lines.append(f"| DART 재무제표(CFS) | {dart_fnltt.status} | {dart_fnltt.note or ''} | 최신 분기/연간 보고서 발표 여부 및 fs_div(CFS/OFS) 확인 |")

    lines.append("")
    lines.append("메모:")
    lines.append("- 반기/3분기/당해 연간이 아직 '조회된 데이타 없음(013)'인 경우는 **공시가 아직 없어서 정상**일 수 있습니다.")
    lines.append("- 투자판단 관련(배당, 기업가치제고계획 등) 공시는 제목만 수집했으므로, 본문 조건은 원문 확인이 필요합니다.")
    lines.append("")

    output_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", required=True, help="KRX stock code (e.g., 001820)")
    parser.add_argument("--name", required=True, help="Company name (Korean)")
    parser.add_argument("--asof", default=None, help="Analysis date YYYY-MM-DD (default: today KST)")
    parser.add_argument("--outdir", default=str(Path("reports").resolve()), help="Output directory (default: ./reports)")
    args = parser.parse_args()

    stock_code = args.code.strip()
    corp_name = args.name.strip()
    analysis_date = dt.date.fromisoformat(args.asof) if args.asof else now_kst_date()

    outdir = Path(args.outdir)
    ensure_dir(outdir)
    cache_dir = outdir / "_cache"
    ensure_dir(cache_dir)

    price_df, price_status = fetch_naver_daily_ohlcv(stock_code)

    api_key = load_dart_api_key()
    dart_company = None
    dart_company_status = SourceStatus(source="DART_COMPANY", status=STATUS_CHECK_NEEDED, note="DART_API_KEY missing", url=DART_COMPANY_URL)
    disclosures = None
    disclosures_status = SourceStatus(source="DART_LIST", status=STATUS_CHECK_NEEDED, note="DART_API_KEY missing", url=DART_LIST_URL)
    fnltt_items: list[tuple[int, str, pd.DataFrame | None, SourceStatus]] = []

    corp_code: str | None = None
    if api_key:
        corp_xml, corp_xml_status = download_dart_corpcodes(cache_dir, api_key)
        if corp_xml is None:
            dart_company_status = SourceStatus(source="DART_COMPANY", status=corp_xml_status.status, note=corp_xml_status.note, url=DART_COMPANY_URL)
            disclosures_status = SourceStatus(source="DART_LIST", status=corp_xml_status.status, note=corp_xml_status.note, url=DART_LIST_URL)
        else:
            corp_code = find_corp_code_from_xml(corp_xml, stock_code)
            if not corp_code:
                note = "corp_code not found for stock_code (ETF/ETN 등 비상장 법인/펀드일 수 있음)"
                dart_company_status = SourceStatus(source="DART_COMPANY", status=STATUS_DATA_MISSING, note=note, url=DART_COMPANY_URL)
                disclosures_status = SourceStatus(source="DART_LIST", status=STATUS_DATA_MISSING, note=note, url=DART_LIST_URL)
            else:
                dart_company, dart_company_status = dart_get_company(api_key, corp_code)

                end = analysis_date.strftime("%Y%m%d")
                begin = (analysis_date - dt.timedelta(days=120)).strftime("%Y%m%d")
                disclosures, disclosures_status = dart_list_disclosures(api_key, corp_code, begin, end)

                # Prefer: latest quarter + latest annuals (evidence-first; no guessing if missing).
                preferred = [
                    (analysis_date.year, "11013"),  # latest Q1
                    (analysis_date.year, "11012"),
                    (analysis_date.year, "11014"),
                    (analysis_date.year, "11011"),
                    (analysis_date.year - 1, "11011"),
                    (analysis_date.year - 2, "11011"),
                ]
                seen: set[tuple[int, str]] = set()
                for year, rcode in preferred:
                    key = (year, rcode)
                    if key in seen:
                        continue
                    seen.add(key)
                    df, st = dart_get_fnltt(api_key, corp_code, year, rcode)
                    fnltt_items.append((year, rcode, df, st))
    if not fnltt_items:
        fnltt_note = "DART_API_KEY missing or corp_code unresolved"
        if api_key and not corp_code:
            fnltt_note = "corp_code unresolved (ETF/ETN 등일 수 있음)"
        fnltt_items = [(analysis_date.year, "11013", None, SourceStatus(source="DART_FNLTT_ALL", status=STATUS_CHECK_NEEDED, note=fnltt_note, url=DART_FNLTT_ALL_URL))]

    file_safe = re.sub(r"[^0-9a-zA-Z가-힣]+", "_", corp_name).strip("_").lower()
    output_path = outdir / f"{file_safe}_{stock_code}_full_analysis_{analysis_date.isoformat()}.md"

    build_report(
        corp_name=corp_name,
        stock_code=stock_code,
        analysis_date=analysis_date,
        price_df=price_df,
        price_status=price_status,
        dart_company=dart_company,
        dart_company_status=dart_company_status,
        disclosures=disclosures,
        disclosures_status=disclosures_status,
        fnltt_items=fnltt_items,
        output_path=output_path,
    )

    manifest = {
        "corp_name": corp_name,
        "stock_code": stock_code,
        "analysis_date": analysis_date.isoformat(),
        "output_path": str(output_path),
        "sources": {
            "price": price_status.__dict__,
            "dart_company": dart_company_status.__dict__,
            "dart_list": disclosures_status.__dict__,
            "dart_fnltt": [st.__dict__ for _, _, _, st in fnltt_items],
        },
    }
    (output_path.with_suffix(".manifest.json")).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    write_missing_data_report(
        output_path=output_path.with_name(output_path.stem + "_missing_data_report.md"),
        target_report_name=output_path.name,
        statuses={
            "price": price_status,
            "dart_company": dart_company_status,
            "dart_list": disclosures_status,
            "dart_fnltt": next((st for _, _, _, st in fnltt_items if st.status != STATUS_DATA_READY), fnltt_items[0][3]),
        },
    )
    print(str(output_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
