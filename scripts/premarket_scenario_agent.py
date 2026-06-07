#!/usr/bin/env python3
"""Build Korea pre-market scenario materials from global lead indicators.

The script intentionally separates a prior-US-close base view from the Korean
open final refresh. It never labels a Sunday/Monday early base run as final.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


KST = dt.timezone(dt.timedelta(hours=9), name="Asia/Seoul")
NY = ZoneInfo("America/New_York")
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=10d&interval=1d"
PCT_TOLERANCE_POINT = 0.02

INDICATORS = [
    {"key": "sp500", "label": "S&P500", "symbol": "^GSPC", "kind": "equity_pct", "weight": 8, "cap": 2.0, "description": "미국 대형주 전반"},
    {"key": "nasdaq", "label": "Nasdaq", "symbol": "^IXIC", "kind": "equity_pct", "weight": 18, "cap": 2.5, "description": "성장주/기술주 선행 분위기"},
    {"key": "sox", "label": "필라델피아 반도체지수 SOX", "symbol": "^SOX", "kind": "equity_pct", "weight": 20, "cap": 2.5, "description": "한국 반도체 체인 핵심 선행지표"},
    {"key": "vix", "label": "VIX", "symbol": "^VIX", "kind": "inverse_pct", "weight": 6, "cap": 7.0, "description": "위험회피 강도"},
    {"key": "us10y", "label": "미국 10년물 금리", "symbol": "^TNX", "kind": "inverse_bp", "weight": 14, "cap": 10.0, "description": "할인율/성장주 부담"},
    {"key": "usdkrw_proxy", "label": "원달러 선행환율_KRWX", "symbol": "KRW=X", "kind": "inverse_pct", "weight": 14, "cap": 0.7, "description": "NDF 직접값 미확보 시 사용하는 USD/KRW 대체 지표"},
    {"key": "ewy", "label": "EWY", "symbol": "EWY", "kind": "equity_pct", "weight": 16, "cap": 2.5, "description": "한국 대표 ETF"},
    {"key": "koru", "label": "KORU", "symbol": "KORU", "kind": "equity_pct", "weight": 2, "cap": 5.0, "description": "한국 레버리지 ETF"},
    {"key": "flkr", "label": "FLKR", "symbol": "FLKR", "kind": "equity_pct", "weight": 2, "cap": 2.5, "description": "한국 대체 ETF"},
]

FINAL_REFRESH_INDICATORS = [
    {"key": "us_sp500_futures", "label": "미국 S&P500 선물", "symbol": "ES=F"},
    {"key": "us_nasdaq_futures", "label": "미국 Nasdaq 선물", "symbol": "NQ=F"},
    {"key": "dxy", "label": "DXY", "symbol": "DX-Y.NYB"},
    {"key": "wti", "label": "WTI", "symbol": "CL=F"},
    {"key": "brent", "label": "Brent", "symbol": "BZ=F"},
    {"key": "japan_nikkei", "label": "일본 Nikkei 225", "symbol": "^N225"},
    {"key": "taiwan_weighted", "label": "대만 가권지수", "symbol": "^TWII"},
    {"key": "hongkong_hsi", "label": "홍콩 HSI", "symbol": "^HSI"},
    {"key": "usdkrw_latest_proxy", "label": "USD/KRW 최신 proxy", "symbol": "KRW=X"},
]

FX_METADATA = {
    "fx_source": "Yahoo Finance KRW=X",
    "fx_is_ndf": False,
    "fx_proxy_reason": "NDF 직접값 미확보로 KRW=X를 대체 지표로 사용",
}


def now_kst() -> dt.datetime:
    return dt.datetime.now(tz=KST)


def clip(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def fetch_chart(symbol: str, timeout: int = 20) -> dict[str, Any]:
    encoded = urllib.parse.quote(symbol, safe="")
    url = YAHOO_CHART_URL.format(symbol=encoded)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 premarket-scenario-agent/2.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def parse_recent_closes(payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    result = payload.get("chart", {}).get("result") or []
    if not result:
        raise ValueError(f"Yahoo chart returned no result: {payload.get('chart', {}).get('error')}")
    chart = result[0]
    timestamps = chart.get("timestamp") or []
    quote = (chart.get("indicators", {}).get("quote") or [{}])[0]
    closes = quote.get("close") or []
    rows: list[dict[str, Any]] = []
    for ts, close in zip(timestamps, closes):
        if close is None:
            continue
        rows.append(
            {
                "date": dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).astimezone(KST).date().isoformat(),
                "close": float(close),
            }
        )
    if len(rows) < 2:
        raise ValueError(f"Not enough daily close rows: {len(rows)}")
    return rows[-1], rows[-2]


def calc_pct_change(close: float, previous_close: float) -> float:
    return (close / previous_close - 1.0) * 100.0


def build_validation(latest_close: float | None, previous_close: float | None, stored_pct: float | None) -> dict[str, Any]:
    if latest_close is None or previous_close is None or stored_pct is None:
        return {"status": "CHECK_NEEDED", "calc_pct_change": None, "difference_pct_point": None, "message": "검산 입력값 부족"}
    calculated = calc_pct_change(latest_close, previous_close)
    diff = abs(calculated - stored_pct)
    status = "OK" if diff <= PCT_TOLERANCE_POINT else "ERROR"
    return {
        "status": status,
        "calc_pct_change": round(calculated, 6),
        "difference_pct_point": round(diff, 6),
        "message": "등락률 산식 검산 통과" if status == "OK" else "등락률 산식 검산 차이 허용범위 초과",
    }


def score_signal(indicator: dict[str, Any], pct_change: float | None, bp_change: float | None) -> tuple[float | None, str]:
    cap = float(indicator["cap"])
    if indicator["kind"] == "equity_pct" and pct_change is not None:
        signal = clip(pct_change / cap, -1.0, 1.0)
        return signal, f"{indicator['label']} 등락률 {pct_change:.2f}%를 +/-{cap:.1f}% 기준으로 정규화"
    if indicator["kind"] == "inverse_pct" and pct_change is not None:
        signal = clip(-pct_change / cap, -1.0, 1.0)
        return signal, f"{indicator['label']} 등락률 {pct_change:.2f}%를 역방향 +/-{cap:.1f}% 기준으로 정규화"
    if indicator["kind"] == "inverse_bp" and bp_change is not None:
        signal = clip(-bp_change / cap, -1.0, 1.0)
        return signal, f"{indicator['label']} 변화 {bp_change:.1f}bp를 역방향 +/-{cap:.1f}bp 기준으로 정규화"
    return None, "계산에 필요한 값 없음"


def collect_indicator(indicator: dict[str, Any], collected_at: str) -> dict[str, Any]:
    base = {
        "key": indicator["key"],
        "label": indicator["label"],
        "symbol": indicator["symbol"],
        "source": "Yahoo Finance chart API",
        "data_collected_at_kst": collected_at,
        "status": "CHECK_NEEDED",
        "description": indicator["description"],
        "weight": indicator["weight"],
        "latest_date": None,
        "previous_date": None,
        "latest_close": None,
        "previous_close": None,
        "change": None,
        "change_pct": None,
        "us10y_prev_pct": None,
        "us10y_close_pct": None,
        "us10y_change_pct_point": None,
        "us10y_change_bp": None,
        "signal": None,
        "score_contribution": 0.0,
        "score_reason": "DATA_MISSING",
        "validation": {"status": "CHECK_NEEDED", "message": "수집 전"},
        "error": None,
    }
    try:
        latest, previous = parse_recent_closes(fetch_chart(indicator["symbol"]))
        latest_close = latest["close"]
        previous_close = previous["close"]
        change = latest_close - previous_close
        pct_change = calc_pct_change(latest_close, previous_close)
        base.update(
            {
                "status": "CONFIRMED",
                "latest_date": latest["date"],
                "previous_date": previous["date"],
                "latest_close": round(latest_close, 6),
                "previous_close": round(previous_close, 6),
                "change": round(change, 6),
                "change_pct": round(pct_change, 4),
            }
        )
        bp_change = None
        if indicator["key"] == "us10y":
            pct_point = change
            bp_change = pct_point * 100.0
            base.update(
                {
                    "us10y_prev_pct": round(previous_close, 6),
                    "us10y_close_pct": round(latest_close, 6),
                    "us10y_change_pct_point": round(pct_point, 6),
                    "us10y_change_bp": round(bp_change, 2),
                }
            )
        signal, reason = score_signal(indicator, pct_change, bp_change)
        contribution = None if signal is None else round(float(indicator["weight"]) * signal * 0.5, 2)
        base.update(
            {
                "signal": None if signal is None else round(signal, 4),
                "score_contribution": contribution or 0.0,
                "score_reason": reason,
                "validation": build_validation(latest_close, previous_close, pct_change),
            }
        )
    except Exception as exc:  # noqa: BLE001
        base.update({"status": "API_FAILED", "error": str(exc), "score_reason": "API_FAILED; score contribution set to 0"})
    return base


def previous_weekday(date_value: dt.date) -> dt.date:
    cursor = date_value - dt.timedelta(days=1)
    while cursor.weekday() >= 5:
        cursor -= dt.timedelta(days=1)
    return cursor


def expected_us_session_date(report_date: str) -> dt.date:
    return previous_weekday(dt.datetime.strptime(report_date, "%Y%m%d").date())


def parse_hhmm(value: str) -> dt.time:
    hour, minute = value.split(":", 1)
    return dt.time(int(hour), int(minute), tzinfo=KST)


def build_run_times(
    report_date: str,
    scheduled_run_time_kst: str,
    actual_run_started_at: dt.datetime,
    data_collected_at: dt.datetime,
    notion_uploaded_at_kst: str | None,
) -> dict[str, Any]:
    report_day = dt.datetime.strptime(report_date, "%Y%m%d").date()
    scheduled = dt.datetime.combine(report_day, parse_hhmm(scheduled_run_time_kst), tzinfo=KST)
    return {
        "scheduled_run_time_kst": scheduled.isoformat(timespec="seconds"),
        "actual_run_started_at_kst": actual_run_started_at.isoformat(timespec="seconds"),
        "data_collected_at_kst": data_collected_at.isoformat(timespec="seconds"),
        "notion_uploaded_at_kst": notion_uploaded_at_kst,
    }


def is_final_refresh_window(report_date: str, actual: dt.datetime) -> bool:
    report_day = dt.datetime.strptime(report_date, "%Y%m%d").date()
    start = dt.datetime.combine(report_day, dt.time(8, 20), tzinfo=KST)
    end = dt.datetime.combine(report_day, dt.time(8, 40), tzinfo=KST)
    return start <= actual <= end


def collect_final_refresh_data(data_collected_at: str, enabled: bool) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    if not enabled:
        return {
            "status": "NOT_RUN",
            "reason": "한국장 당일 08:20~08:40 KST final refresh window가 아니거나 --phase final 미지정",
            "items": items,
            "required_sources": [
                "미국 선물",
                "USD/KRW 최신 흐름",
                "DXY",
                "WTI 또는 Brent",
                "KOSPI200 선물 또는 야간선물 가능 데이터",
                "일본/대만/홍콩 주요 선행지표",
                "삼성전자/SK하이닉스 장전 참고 데이터 가능 시",
            ],
        }
    for spec in FINAL_REFRESH_INDICATORS:
        row = {"key": spec["key"], "label": spec["label"], "symbol": spec["symbol"], "status": "CHECK_NEEDED", "data_collected_at_kst": data_collected_at}
        try:
            latest, previous = parse_recent_closes(fetch_chart(spec["symbol"]))
            pct_change = calc_pct_change(latest["close"], previous["close"])
            row.update(
                {
                    "status": "CONFIRMED",
                    "latest_date": latest["date"],
                    "previous_date": previous["date"],
                    "latest_close": round(latest["close"], 6),
                    "previous_close": round(previous["close"], 6),
                    "change_pct": round(pct_change, 4),
                }
            )
        except Exception as exc:  # noqa: BLE001
            row.update({"status": "API_FAILED", "error": str(exc)})
        items.append(row)
    unavailable = [
        "KOSPI200 선물 또는 야간선물: 현재 스크립트에 안정적인 무료 원천 미연결",
        "삼성전자/SK하이닉스 장전 참고 데이터: 현재 스크립트에 안정적인 무료 장전 원천 미연결",
    ]
    status = "FINAL_REFRESH_PARTIAL" if any(row["status"] != "CONFIRMED" for row in items) or unavailable else "FINAL_REFRESH_READY"
    return {"status": status, "reason": "final refresh window 실행", "items": items, "unavailable_sources": unavailable}


def build_timing_assessment(
    report_date: str,
    run_times: dict[str, Any],
    indicators: list[dict[str, Any]],
    phase: str,
    final_refresh: dict[str, Any],
) -> dict[str, Any]:
    expected_session = expected_us_session_date(report_date)
    regular_close_kst = dt.datetime.combine(expected_session, dt.time(16, 0), tzinfo=NY).astimezone(KST)
    after_hours_end_kst = dt.datetime.combine(expected_session, dt.time(20, 0), tzinfo=NY).astimezone(KST)
    minimum_safe_time = regular_close_kst + dt.timedelta(minutes=60)
    report_day = dt.datetime.strptime(report_date, "%Y%m%d").date()
    krx_open = dt.datetime.combine(report_day, dt.time(9, 0), tzinfo=KST)
    actual = dt.datetime.fromisoformat(run_times["actual_run_started_at_kst"])
    hours_until_open = (krx_open - actual).total_seconds() / 3600

    stale_items = []
    for row in indicators:
        if row["key"] == "usdkrw_proxy" or row["status"] != "CONFIRMED":
            continue
        if row["latest_date"] != expected_session.isoformat():
            stale_items.append({"label": row["label"], "expected_date": expected_session.isoformat(), "actual_date": row["latest_date"]})

    warnings: list[str] = []
    if actual < minimum_safe_time:
        warnings.append("미국 정규장 마감 후 60분 안정화 구간 전에 실행됨")
    if actual >= krx_open:
        warnings.append("한국장 개장 이후 실행됨")
    if stale_items:
        warnings.append("일부 미국장/ETF 데이터의 기준일이 기대 미국 세션과 다름")
    if report_day.weekday() == 0 and final_refresh["status"] == "NOT_RUN":
        warnings.append("월요일 대상 보고서는 한국장 당일 08:20~08:40 KST final refresh 전에는 최종판이 아님")

    timing_status = "TIMING_OK" if not warnings else "CHECK_NEEDED"
    return {
        "status": timing_status,
        "phase": phase,
        "report_date_kst": report_date,
        "expected_us_session_date": expected_session.isoformat(),
        "us_regular_close_kst": regular_close_kst.isoformat(timespec="seconds"),
        "minimum_safe_run_time_kst": minimum_safe_time.isoformat(timespec="seconds"),
        "after_hours_end_kst": after_hours_end_kst.isoformat(timespec="seconds"),
        "krx_open_kst": krx_open.isoformat(timespec="seconds"),
        "hours_until_krx_open_at_run": round(hours_until_open, 2),
        "final_refresh_window_kst": f"{report_day.isoformat()}T08:20:00+09:00 ~ {report_day.isoformat()}T08:40:00+09:00",
        "after_hours_note": "현재 기본 산식은 미국 정규장 종가 기준이며 after-hours 전체 확정값은 한국장 개장 전후까지 이어질 수 있어 기본 점수에 넣지 않음",
        "warnings": warnings,
        "stale_or_mismatched_items": stale_items,
    }


def build_score(indicators: list[dict[str, Any]], validation_status: str) -> dict[str, Any]:
    confirmed = [row for row in indicators if row["status"] == "CONFIRMED"]
    contribution = sum(float(row.get("score_contribution") or 0) for row in indicators)
    score = round(clip(50 + contribution, 0, 100), 1)
    confirmed_weight = sum(float(row["weight"]) for row in confirmed)
    total_weight = sum(float(row["weight"]) for row in indicators)
    if confirmed_weight < total_weight or validation_status == "ERROR":
        base_status = "DATA_INCOMPLETE"
    else:
        base_status = "BASE_READY"
    if score >= 65:
        band = "우호적"
    elif score >= 55:
        band = "중립 이상"
    elif score >= 45:
        band = "중립"
    elif score >= 35:
        band = "주의"
    else:
        band = "경계"
    return {
        "score": score,
        "band": band,
        "status": base_status,
        "confirmed_weight": confirmed_weight,
        "total_weight": total_weight,
        "base_score": 50,
        "contribution_sum": round(contribution, 2),
    }


def final_status(score: dict[str, Any], timing: dict[str, Any], final_refresh: dict[str, Any], actual: dt.datetime) -> str:
    if score["status"] == "DATA_INCOMPLETE" or timing["status"] == "CHECK_NEEDED" and timing["stale_or_mismatched_items"]:
        return "DATA_INCOMPLETE"
    if final_refresh["status"] in {"FINAL_REFRESH_READY", "FINAL_REFRESH_PARTIAL"} and is_final_refresh_window(timing["report_date_kst"], actual):
        return "FINAL_READY" if final_refresh["status"] == "FINAL_REFRESH_READY" else "FINAL_READY_CHECK_NEEDED"
    if timing["hours_until_krx_open_at_run"] >= 12:
        return "BASE_READY_NOT_FINAL"
    return "BASE_READY"


def by_key(indicators: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {row["key"]: row for row in indicators}


def pct(row: dict[str, Any]) -> float | None:
    return row.get("change_pct")


def classify_market_tone(indicators: list[dict[str, Any]]) -> str:
    data = by_key(indicators)
    sp500 = pct(data["sp500"])
    nasdaq = pct(data["nasdaq"])
    ewy = pct(data["ewy"])
    koru = pct(data["koru"])
    flkr = pct(data["flkr"])
    usdkrw = pct(data["usdkrw_proxy"])
    vix = pct(data["vix"])

    us_up = (sp500 is not None and sp500 > 0) and (nasdaq is not None and nasdaq > 0)
    korea_etf_down = all(value is not None and value < 0 for value in [ewy, koru, flkr])
    won_weak = usdkrw is not None and usdkrw > 0
    if us_up and korea_etf_down and won_weak:
        return "약보합/방어적 약세, 장초반 수급 확인형"
    if vix is not None and vix > 8 and korea_etf_down:
        return "급락위험"
    if us_up and not korea_etf_down and not won_weak:
        return "강세"
    if us_up:
        return "약강세"
    if korea_etf_down and won_weak:
        return "약세"
    return "중립"


def classify_sections(indicators: list[dict[str, Any]], score: dict[str, Any], market_tone: str) -> dict[str, Any]:
    data = by_key(indicators)
    favorable: list[str] = []
    cautious: list[str] = []
    contradictions: list[str] = []
    sox = pct(data["sox"])
    nasdaq = pct(data["nasdaq"])
    sp500 = pct(data["sp500"])
    ewy = pct(data["ewy"])
    koru = pct(data["koru"])
    flkr = pct(data["flkr"])
    usdkrw = pct(data["usdkrw_proxy"])
    vix = pct(data["vix"])
    us10y_bp = data["us10y"].get("us10y_change_bp")

    if sox is not None and sox > 0.7:
        favorable.append("반도체/AI 하드웨어: SOX 강세 확인")
    elif sox is not None and sox < -0.7:
        cautious.append("반도체/AI 하드웨어: SOX 약세 확인")
    if nasdaq is not None and nasdaq > 0.5 and (us10y_bp is None or us10y_bp <= 0):
        favorable.append("성장주/소프트웨어: 나스닥 강세와 금리 부담 완화 조합")
    if ewy is not None and ewy < -0.5:
        cautious.append("한국 대표 대형주: EWY 약세 확인")
    if usdkrw is not None and usdkrw > 0.4:
        cautious.append("외국인 수급 민감 업종: 원화 약세 proxy 부담 확인")
    if us10y_bp is not None and us10y_bp > 5:
        cautious.append("장기 성장주: 미국 10년물 금리 상승 부담 확인")
    if not favorable:
        favorable.append("확정 우위 섹터 없음; 장 초반 수급 확인 필요")
    if not cautious:
        cautious.append("특정 경계 섹터 없음; 장중 변동성 확인 필요")

    if (sp500 is not None and sp500 > 0) and (nasdaq is not None and nasdaq > 0) and all(v is not None and v < 0 for v in [ewy, koru, flkr]):
        contradictions.append("미국 S&P500/Nasdaq은 상승했지만 한국 관련 ETF는 하락")
    if vix is not None and vix < 0 and usdkrw is not None and usdkrw > 0:
        contradictions.append("VIX는 하락했지만 원화 약세 proxy는 부담")
    if sox is not None and abs(sox) < 0.1:
        contradictions.append("SOX는 보합인데 한국 반도체 체감 강도는 삼성전자/SK하이닉스 수급에 따라 달라질 수 있음")
    contradictions.append("국내장은 NPS/정책/AI 반도체 구조적 수급이 있어 해외 ETF 약세만으로 단정하면 안 됨")

    scenarios = [
        f"확정: 현재 장세판단은 {market_tone}. 단, 장 시작 후 국내 수급 확인 전까지 WATCH_ONLY.",
        "추정: SOX/Nasdaq/EWY 방향이 갈리면 국내 대형 기술주 체감 강도도 장초반 수급에 크게 좌우될 수 있음.",
        "확인필요: 한국장 개장 후 외국인 선물/현물 수급, USD/KRW 장중 방향, 프로그램 매매.",
    ]
    return {
        "favorable_sectors": favorable,
        "cautious_sectors": cautious,
        "must_watch_contradictions": contradictions,
        "check_after_open": [
            "KOSPI/KOSDAQ 시초가 갭이 EWY 방향과 일치하는지 확인",
            "삼성전자/SK하이닉스 초반 체결강도와 외국인 순매수 방향 확인",
            "USD/KRW 장중 방향이 KRW=X proxy와 이어지는지 확인",
        ],
        "response_scenarios": scenarios,
    }


def validation_summary(indicators: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    status = "OK"
    for row in indicators:
        if row["key"] == "us10y":
            continue
        check = row.get("validation") or {}
        rows.append({"key": row["key"], "label": row["label"], **check})
        if check.get("status") == "ERROR":
            status = "ERROR"
        elif check.get("status") != "OK" and status != "ERROR":
            status = "CHECK_NEEDED"
    return {"status": status, "tolerance_pct_point": PCT_TOLERANCE_POINT, "items": rows}


def format_value(row: dict[str, Any]) -> str:
    if row["status"] != "CONFIRMED":
        return f"확인 필요 ({row['status']}: {row.get('error') or 'DATA_MISSING'})"
    if row["key"] == "us10y":
        return f"{row['us10y_change_bp']:+.1f}bp ({row['us10y_prev_pct']:.3f}% -> {row['us10y_close_pct']:.3f}%)"
    return f"{row['change_pct']:+.2f}% ({row['previous_close']:.2f} -> {row['latest_close']:.2f})"


def confirmed_estimated_needed(indicators: list[dict[str, Any]], final_refresh: dict[str, Any]) -> dict[str, list[str]]:
    confirmed = []
    needed = []
    for row in indicators:
        if row["status"] == "CONFIRMED":
            confirmed.append(f"{row['label']}: {format_value(row)}, 기준일 {row['latest_date']}, 출처 {row['source']}, 수집 {row['data_collected_at_kst']}")
        else:
            needed.append(f"{row['label']}: {row['status']} - {row.get('error') or 'DATA_MISSING'}")
    estimated = [
        "NDF 직접값은 미확보; Yahoo Finance KRW=X를 USD/KRW proxy로 사용",
        "섹터 유불리는 해외 선행지표 기반 추정이며 한국장 수급 확인 전 확정 아님",
    ]
    if final_refresh["status"] == "NOT_RUN":
        needed.append("한국장 당일 08:20~08:40 KST final refresh 미실행")
    needed.extend(final_refresh.get("unavailable_sources", []))
    return {"confirmed": confirmed, "estimated": estimated, "needed": needed or ["추가 확인 필요 항목 없음"]}


def notion_properties(payload: dict[str, Any]) -> dict[str, Any]:
    data = payload["indicator_map"]
    us10y = data["us10y"]
    fx = data["usdkrw_proxy"]
    quality = "검증필요" if payload["calculation_validation"]["status"] != "OK" else "양호"
    if payload["global_lead_score"]["status"] == "DATA_INCOMPLETE":
        quality = "불완전"
    notion_tone = payload["market_tone"]
    if notion_tone.startswith("약보합/방어적 약세"):
        notion_tone = "약보합/방어적 약세"
    return {
        "시나리오명": payload["notion"]["suggested_title"],
        "date:날짜:start": f"{payload['report_date'][:4]}-{payload['report_date'][4:6]}-{payload['report_date'][6:]}",
        "date:날짜:is_datetime": 0,
        "보고서상태": payload["global_lead_score"]["status"],
        "글로벌 점수": payload["global_lead_score"]["score"],
        "데이터 품질": quality,
        "예측 적중": "미검증",
        "장세판단": notion_tone,
        "S&P500 %": data["sp500"].get("change_pct"),
        "나스닥 %": data["nasdaq"].get("change_pct"),
        "SOX %": data["sox"].get("change_pct"),
        "VIX %": data["vix"].get("change_pct"),
        "USDKRW_PROXY": fx.get("latest_close"),
        "원달러 대체지표": fx.get("latest_close"),
        "fx_source": FX_METADATA["fx_source"],
        "fx_is_ndf": "__NO__",
        "fx_proxy_reason": FX_METADATA["fx_proxy_reason"],
        "us10y_prev_pct": us10y.get("us10y_prev_pct"),
        "us10y_close_pct": us10y.get("us10y_close_pct"),
        "us10y_change_pct_point": us10y.get("us10y_change_pct_point"),
        "us10y_change_bp": us10y.get("us10y_change_bp"),
        "EWY %": data["ewy"].get("change_pct"),
        "KORU %": data["koru"].get("change_pct"),
        "FLKR %": data["flkr"].get("change_pct"),
        "date:scheduled_run_time_kst:start": payload["run_times"]["scheduled_run_time_kst"],
        "date:scheduled_run_time_kst:is_datetime": 1,
        "date:actual_run_started_at_kst:start": payload["run_times"]["actual_run_started_at_kst"],
        "date:actual_run_started_at_kst:is_datetime": 1,
        "date:data_collected_at_kst:start": payload["run_times"]["data_collected_at_kst"],
        "date:data_collected_at_kst:is_datetime": 1,
        "date:notion_uploaded_at_kst:start": payload["run_times"]["notion_uploaded_at_kst"],
        "date:notion_uploaded_at_kst:is_datetime": 1 if payload["run_times"]["notion_uploaded_at_kst"] else 0,
    }


def render_markdown(payload: dict[str, Any]) -> str:
    score = payload["global_lead_score"]
    timing = payload["timing_assessment"]
    run_times = payload["run_times"]
    sections = payload["sections"]
    evidence = payload["evidence_split"]
    lines = [
        f"# 한국장 개장 전 시나리오 보고서 {payload['report_date']}",
        "",
        f"- 보고서 상태: {score['status']}",
        f"- 장세판단: {payload['market_tone']}",
        f"- scheduled_run_time_kst: {run_times['scheduled_run_time_kst']}",
        f"- actual_run_started_at_kst: {run_times['actual_run_started_at_kst']}",
        f"- data_collected_at_kst: {run_times['data_collected_at_kst']}",
        f"- notion_uploaded_at_kst: {run_times['notion_uploaded_at_kst'] or '미업로드'}",
        "",
        "## 한 줄 요약",
        payload["one_line_summary"],
        "",
        "## 개장 전 점수",
        f"- 글로벌 선행지표 점수: **{score['score']} / 100 ({score['band']})**",
        f"- 확인 가중치: {score['confirmed_weight']:.0f} / {score['total_weight']:.0f}",
        f"- 산식: 기준점 {score['base_score']} + 항목별 가중 기여 {score['contribution_sum']:+.2f}",
        "",
        "### 점수 산출 근거",
    ]
    for row in payload["indicators"]:
        lines.append(f"- {row['label']} [{row['status']}]: 기여 {row.get('score_contribution'):+.2f}, {row['score_reason']}")
    lines.extend(
        [
            "",
            "### 실행 시간 점검",
            f"- 상태: {timing['status']}",
            f"- 기대 미국 세션: {timing['expected_us_session_date']}",
            f"- 미국 정규장 마감(KST): {timing['us_regular_close_kst']}",
            f"- 안정 실행 가능 시각(KST): {timing['minimum_safe_run_time_kst']}",
            f"- 한국장 개장(KST): {timing['krx_open_kst']}",
            f"- final refresh window(KST): {timing['final_refresh_window_kst']}",
            f"- 개장까지 남은 시간(실행시점 기준): {timing['hours_until_krx_open_at_run']}시간",
            f"- 주의: {timing['after_hours_note']}",
        ]
    )
    if timing["warnings"]:
        lines.extend(f"- 확인 필요: {item}" for item in timing["warnings"])
    lines.extend(["", "## 미국장 핵심"])
    for key in ["sp500", "nasdaq", "sox", "vix", "us10y", "usdkrw_proxy"]:
        row = payload["indicator_map"][key]
        lines.append(f"- {row['label']}: {format_value(row)} / 출처: {row['source']} / 수집: {row['data_collected_at_kst']}")
    lines.extend(["", "## 한국 관련 미국 상품"])
    for key in ["ewy", "koru", "flkr"]:
        row = payload["indicator_map"][key]
        lines.append(f"- {row['label']}: {format_value(row)} / 출처: {row['source']} / 수집: {row['data_collected_at_kst']}")
    lines.extend(["", "## FX Proxy 메타데이터", f"- fx_source: {FX_METADATA['fx_source']}", "- fx_is_ndf: false", f"- fx_proxy_reason: {FX_METADATA['fx_proxy_reason']}"])
    lines.extend(["", "## 반드시 봐야 할 모순점"])
    lines.extend(f"- {item}" for item in sections["must_watch_contradictions"])
    lines.extend(["", "## 오늘 유리한 섹터"])
    lines.extend(f"- {item}" for item in sections["favorable_sectors"])
    lines.extend(["", "## 오늘 조심할 섹터"])
    lines.extend(f"- {item}" for item in sections["cautious_sectors"])
    lines.extend(["", "## 장 시작 후 확인할 것"])
    lines.extend(f"- {item}" for item in sections["check_after_open"])
    lines.extend(["", "## 대응 시나리오"])
    lines.extend(f"- {item}" for item in sections["response_scenarios"])
    lines.extend(["", "## 월요일 Final Refresh 상태"])
    lines.append(f"- 상태: {payload['final_refresh']['status']}")
    lines.append(f"- 사유: {payload['final_refresh']['reason']}")
    for item in payload["final_refresh"].get("unavailable_sources", []):
        lines.append(f"- 확인 필요: {item}")
    lines.extend(["", "## 확인된 것"])
    lines.extend(f"- {item}" for item in evidence["confirmed"])
    lines.extend(["", "## 추정한 것"])
    lines.extend(f"- {item}" for item in evidence["estimated"])
    lines.extend(["", "## 확인 필요한 것"])
    lines.extend(f"- {item}" for item in evidence["needed"])
    lines.extend(["", "## 금지/주의", "- 매수·매도 지시 없음", "- 데이터가 없는 항목은 임의 보정하지 않음", "- BASE_READY_NOT_FINAL은 개장 전 최종판이 아님"])
    return "\n".join(lines) + "\n"


def render_quality_log(payload: dict[str, Any]) -> str:
    lines = [
        f"# 데이터 품질 로그 {payload['report_date']}",
        "",
        f"- 전체 상태: {payload['global_lead_score']['status']}",
        f"- 검산 상태: {payload['calculation_validation']['status']}",
        "",
        "| 항목 | 상태 | 기준일 | 전일 | 최신값 | 변화 | 검산값 | 검산차이 | 검산상태 | 출처 | 오류 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|---|---|",
    ]
    for row in payload["indicators"]:
        if row["key"] == "us10y":
            change = f"{row['us10y_change_bp']:+.1f}bp" if row.get("us10y_change_bp") is not None else "확인 필요"
        else:
            change = f"{row['change_pct']:+.2f}%" if row.get("change_pct") is not None else "확인 필요"
        validation = row.get("validation") or {}
        lines.append(
            "| {label} | {status} | {latest_date} | {previous_close} | {latest_close} | {change} | {calc} | {diff} | {vstatus} | {source} | {error} |".format(
                label=row["label"],
                status=row["status"],
                latest_date=row.get("latest_date") or "확인 필요",
                previous_close=row.get("previous_close") if row.get("previous_close") is not None else "확인 필요",
                latest_close=row.get("latest_close") if row.get("latest_close") is not None else "확인 필요",
                change=change,
                calc=validation.get("calc_pct_change") if validation.get("calc_pct_change") is not None else "해당없음",
                diff=validation.get("difference_pct_point") if validation.get("difference_pct_point") is not None else "해당없음",
                vstatus=validation.get("status") or "CHECK_NEEDED",
                source=row["source"],
                error=row.get("error") or "",
            )
        )
    lines.extend(
        [
            "",
            "## 10년물 단위 검증",
            f"- us10y_prev_pct: {payload['indicator_map']['us10y'].get('us10y_prev_pct')}",
            f"- us10y_close_pct: {payload['indicator_map']['us10y'].get('us10y_close_pct')}",
            f"- us10y_change_pct_point: {payload['indicator_map']['us10y'].get('us10y_change_pct_point')}",
            f"- us10y_change_bp: {payload['indicator_map']['us10y'].get('us10y_change_bp')}",
            "",
            "## 실행 시간 필드",
            f"- scheduled_run_time_kst: {payload['run_times']['scheduled_run_time_kst']}",
            f"- actual_run_started_at_kst: {payload['run_times']['actual_run_started_at_kst']}",
            f"- data_collected_at_kst: {payload['run_times']['data_collected_at_kst']}",
            f"- notion_uploaded_at_kst: {payload['run_times']['notion_uploaded_at_kst'] or '미업로드'}",
            "",
            "## 저장 구조",
            f"- 비교 키: {payload['comparison_key']}",
            "- 추후 한국장 결과 비교 필드: `korea_market_result`에 KOSPI/KOSDAQ/주도섹터/외국인수급을 추가 가능",
        ]
    )
    return "\n".join(lines) + "\n"


def build_payload(
    report_date: str,
    scheduled_run_time_kst: str,
    phase: str,
    notion_uploaded_at_kst: str | None,
    actual_run_started_at: dt.datetime | None = None,
) -> dict[str, Any]:
    actual = actual_run_started_at or now_kst()
    indicators: list[dict[str, Any]] = []
    for indicator in INDICATORS:
        indicators.append(collect_indicator(indicator, now_kst().isoformat(timespec="seconds")))
    data_collected_at = now_kst()
    run_times = build_run_times(report_date, scheduled_run_time_kst, actual, data_collected_at, notion_uploaded_at_kst)
    validation = validation_summary(indicators)
    score = build_score(indicators, validation["status"])
    final_refresh_enabled = phase == "final" or is_final_refresh_window(report_date, actual)
    final_refresh = collect_final_refresh_data(data_collected_at.isoformat(timespec="seconds"), final_refresh_enabled)
    timing = build_timing_assessment(report_date, run_times, indicators, phase, final_refresh)
    status = final_status(score, timing, final_refresh, actual)
    score["status"] = status
    market_tone = classify_market_tone(indicators)
    sections = classify_sections(indicators, score, market_tone)
    evidence = confirmed_estimated_needed(indicators, final_refresh)
    indicator_map = by_key(indicators)
    one_line = f"글로벌 선행지표 {score['score']}/100({score['band']}), 상태 {status}; 장세판단 {market_tone}. 국내 수급 확인 전까지 WATCH_ONLY."
    payload = {
        "schema_version": "premarket_scenario_v2",
        "report_date": report_date,
        "comparison_key": f"premarket_{report_date}",
        "one_line_summary": one_line,
        "run_times": run_times,
        "global_lead_score": score,
        "market_tone": market_tone,
        "timing_assessment": timing,
        "calculation_validation": validation,
        "fx_metadata": FX_METADATA,
        "indicators": indicators,
        "indicator_map": indicator_map,
        "sections": sections,
        "final_refresh": final_refresh,
        "evidence_split": evidence,
        "korea_market_result": {"status": "PENDING", "kospi_change_pct": None, "kosdaq_change_pct": None, "lead_sectors": [], "foreign_flow": None, "notes": "한국장 마감 후 비교용으로 채우는 영역"},
        "notion": {"suggested_title": f"{report_date} 한국장 개장 전 시나리오", "status": status, "score": score["score"], "band": score["band"], "tags": ["premarket", "global_lead", "korea_market", status]},
        "rules": {"no_direct_trade_instruction": True, "missing_data_policy": "데이터가 없으면 확인 필요로 남김", "judgment_split": ["확정", "추정", "확인필요"]},
    }
    payload["notion_db_properties"] = notion_properties(payload)
    return payload


def write_outputs(payload: dict[str, Any], output_dir: Path) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    report_date = payload["report_date"]
    files = {
        "notion_payload": output_dir / "notion_payload.json",
        "markdown_report": output_dir / f"premarket_report_{report_date}.md",
        "quality_log": output_dir / f"data_quality_log_{report_date}.md",
    }
    json_payload = dict(payload)
    json_payload.pop("indicator_map", None)
    files["notion_payload"].write_text(json.dumps(json_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    files["markdown_report"].write_text(render_markdown(payload), encoding="utf-8")
    files["quality_log"].write_text(render_quality_log(payload), encoding="utf-8")
    return {key: str(path) for key, path in files.items()}


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build Korea pre-market scenario report.")
    parser.add_argument("--date", default=now_kst().strftime("%Y%m%d"), help="Report date in YYYYMMDD.")
    parser.add_argument("--output-root", default="reports/premarket", help="Output root directory.")
    parser.add_argument("--scheduled-run-time-kst", default="08:10", help="Intended automation time, HH:MM KST.")
    parser.add_argument("--phase", choices=["auto", "base", "final"], default="auto", help="Use final only for 08:20-08:40 KST refresh runs.")
    parser.add_argument("--notion-uploaded-at-kst", default=None, help="Set after Notion upload, ISO KST datetime.")
    parser.add_argument("--dry-run", action="store_true", help="Generate files without upload side effects. This script has no direct Notion side effect.")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    if len(args.date) != 8 or not args.date.isdigit():
        print("--date must be YYYYMMDD", file=sys.stderr)
        return 2
    payload = build_payload(args.date, args.scheduled_run_time_kst, args.phase, args.notion_uploaded_at_kst)
    paths = write_outputs(payload, Path(args.output_root) / args.date)
    print(
        json.dumps(
            {
                "status": payload["global_lead_score"]["status"],
                "score": payload["global_lead_score"]["score"],
                "market_tone": payload["market_tone"],
                "validation_status": payload["calculation_validation"]["status"],
                "dry_run": args.dry_run,
                "paths": paths,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
