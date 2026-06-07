#!/usr/bin/env python3
"""
Build an evidence-first Korean stock surge-candidate watchlist.

This scanner does not produce buy/sell recommendations. It ranks candidates for
manual review and keeps missing/unchecked data explicit.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import io
import json
import math
import os
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import FinanceDataReader as fdr
import pandas as pd
import requests


KST = dt.timezone(dt.timedelta(hours=9), name="Asia/Seoul")

DART_CORPCODE_URL = "https://opendart.fss.or.kr/api/corpCode.xml"
DART_LIST_URL = "https://opendart.fss.or.kr/api/list.json"

DATA_READY = "DATA_READY"
DATA_INCOMPLETE = "DATA_INCOMPLETE"
DATA_MISSING = "DATA_MISSING"
API_FAILED = "API_FAILED"
CHECK_NEEDED = "CHECK_NEEDED"

WATCH_ONLY = "WATCH_ONLY"
PULLBACK_WAIT = "PULLBACK_WAIT"
OVERHEATED_AVOID = "OVERHEATED_AVOID"

ROOT_DIR = Path(__file__).resolve().parents[1]

pykrx_stock = None
pykrx_import_error: str | None = None


@dataclass
class Candidate:
    code: str
    name: str
    market: str
    close: float | None
    change_pct: float | None
    amount: float | None
    marcap: float | None
    volume: float | None
    latest_date: str | None
    volume_ratio_20: float | None
    ret_5d: float | None
    ret_20d: float | None
    ret_60d: float | None
    ma20_gap: float | None
    ma60_gap: float | None
    close_position: float | None
    breakout_20d: bool
    screen_score: float
    price_state: str
    role_state: str
    info_state: str
    data_completeness: str
    data_state: str
    evidence: str
    next_check: str
    dart_status: str = CHECK_NEEDED
    dart_recent_count: int | None = None
    dart_recent_titles: list[str] | None = None


def now_kst() -> dt.datetime:
    return dt.datetime.now(tz=KST)


def to_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    try:
        return float(value)
    except Exception:
        return None


def pct(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{value * 100:.2f}%"


def pct_from_percent_value(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"{value:.2f}%"


def num(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "N/A"
    return f"{value:.{digits}f}"


def money_krw(value: float | None) -> str:
    if value is None:
        return "N/A"
    abs_value = abs(value)
    if abs_value >= 1_000_000_000_000:
        return f"{value / 1_000_000_000_000:.2f}조"
    if abs_value >= 100_000_000:
        return f"{value / 100_000_000:.0f}억"
    return f"{value:,.0f}"


def is_special_name(name: str) -> bool:
    upper = name.upper()
    blocked_tokens = [
        "스팩",
        "SPAC",
        "리츠",
        "ETN",
        "KODEX",
        "TIGER",
        "ACE ",
        "KBSTAR",
        "SOL ",
        "HANARO",
        "RISE ",
        "ARIRANG",
        "TIMEFOLIO",
        "PLUS ",
    ]
    if any(token in upper for token in blocked_tokens):
        return True
    return bool(re.search(r"(우|우B|우C|우선주)$", name))


def load_dart_api_key() -> str | None:
    if os.environ.get("DART_API_KEY"):
        return os.environ["DART_API_KEY"]
    env_path = Path(".env")
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not line.strip() or line.strip().startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() == "DART_API_KEY":
                return value.strip().strip('"').strip("'")
    return None


def load_secret_env(keys: set[str]) -> list[str]:
    """Load known local dotenv files without printing secret values."""
    loaded: list[str] = []
    candidates = [
        ROOT_DIR / ".env",
        ROOT_DIR.parent / "stockprompt-github" / ".env",
        ROOT_DIR.parent / "New project" / "stock-research-system" / ".env",
        ROOT_DIR.parent / "New project" / ".env",
    ]
    for env_path in candidates:
        if not env_path.exists():
            continue
        try:
            lines = env_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except Exception:
            continue
        for line in lines:
            text = line.strip()
            if not text or text.startswith("#") or "=" not in text:
                continue
            key, value = text.split("=", 1)
            key = key.strip()
            if key not in keys or os.environ.get(key):
                continue
            os.environ[key] = value.strip().strip('"').strip("'")
            loaded.append(f"{key}@{env_path}")
    return loaded


def fetch_latest_krx_listing() -> tuple[pd.DataFrame | None, str | None, dict[str, Any]]:
    global pykrx_stock, pykrx_import_error
    if pykrx_stock is None and pykrx_import_error is None:
        try:
            muted = io.StringIO()
            with contextlib.redirect_stdout(muted), contextlib.redirect_stderr(muted):
                from pykrx import stock as imported_pykrx_stock
            pykrx_stock = imported_pykrx_stock
        except Exception as exc:  # noqa: BLE001
            pykrx_import_error = str(exc)
    status: dict[str, Any] = {
        "pykrx_available": pykrx_stock is not None,
        "krx_id_present": bool(os.environ.get("KRX_ID")),
        "krx_pw_present": bool(os.environ.get("KRX_PW")),
        "status": CHECK_NEEDED,
        "note": None,
    }
    if pykrx_stock is None:
        status["status"] = API_FAILED
        status["note"] = pykrx_import_error or "pykrx_not_importable"
        return None, None, status
    for offset in range(0, 12):
        date = now_kst().date() - dt.timedelta(days=offset)
        date_yyyymmdd = date.strftime("%Y%m%d")
        try:
            muted = io.StringIO()
            with contextlib.redirect_stdout(muted), contextlib.redirect_stderr(muted):
                df = pykrx_stock.get_market_ohlcv_by_ticker(date_yyyymmdd, market="ALL")
        except Exception as exc:  # noqa: BLE001
            status["status"] = API_FAILED
            status["note"] = str(exc)
            continue
        if df is None or df.empty or "종가" not in df.columns:
            continue
        valid = df[pd.to_numeric(df["종가"], errors="coerce").fillna(0) > 0].copy()
        if valid.empty:
            continue
        valid.index = valid.index.astype(str)
        status["status"] = DATA_READY
        status["note"] = f"rows={len(valid)}"
        status["date"] = date_yyyymmdd
        return valid, date.isoformat(), status
    if status["status"] == CHECK_NEEDED:
        status["status"] = DATA_MISSING
        status["note"] = "no_nonzero_rows_in_recent_dates"
    return None, None, status


def build_listing_frame() -> tuple[pd.DataFrame, str | None, dict[str, Any]]:
    fdr_listing = fdr.StockListing("KRX")
    krx_df, krx_date, krx_status = fetch_latest_krx_listing()
    source_status: dict[str, Any] = {
        "fdr_stocklisting": f"{DATA_READY}:rows={len(fdr_listing)}",
        "pykrx_ohlcv": krx_status,
        "listing_source": "FinanceDataReader",
    }
    if krx_df is None:
        return fdr_listing, latest_trade_date_from_reference(), source_status

    names = fdr_listing[["Code", "Name", "Market", "Dept", "ISU_CD"]].copy()
    names["Code"] = names["Code"].astype(str)
    krx = krx_df.reset_index().rename(columns={"티커": "Code"})
    if "Code" not in krx.columns:
        krx = krx.rename(columns={krx.columns[0]: "Code"})
    krx["Code"] = krx["Code"].astype(str)
    merged = krx.merge(names, on="Code", how="left")
    merged["Close"] = pd.to_numeric(merged["종가"], errors="coerce")
    merged["ChagesRatio"] = pd.to_numeric(merged["등락률"], errors="coerce")
    merged["Amount"] = pd.to_numeric(merged["거래대금"], errors="coerce")
    merged["Marcap"] = pd.to_numeric(merged["시가총액"], errors="coerce")
    merged["Volume"] = pd.to_numeric(merged["거래량"], errors="coerce")
    merged["Open"] = pd.to_numeric(merged["시가"], errors="coerce")
    merged["High"] = pd.to_numeric(merged["고가"], errors="coerce")
    merged["Low"] = pd.to_numeric(merged["저가"], errors="coerce")
    merged = merged.dropna(subset=["Name", "Market"])
    source_status["listing_source"] = "pykrx.get_market_ohlcv_by_ticker + FinanceDataReader names"
    return merged, krx_date, source_status


def ensure_corp_xml(cache_dir: Path, api_key: str | None) -> tuple[Path | None, str]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    xml_path = cache_dir / "CORPCODE.xml"
    zip_path = cache_dir / "corpCode.zip"
    if xml_path.exists():
        return xml_path, "DATA_READY:cache_hit"
    if not api_key:
        return None, "API_FAILED:DART_API_KEY_missing"
    try:
        resp = requests.get(DART_CORPCODE_URL, params={"crtfc_key": api_key}, timeout=30)
        resp.raise_for_status()
        zip_path.write_bytes(resp.content)
        with zipfile.ZipFile(zip_path) as zf:
            names = [name for name in zf.namelist() if name.lower().endswith(".xml")]
            if not names:
                return None, "API_FAILED:corpCode_zip_has_no_xml"
            extracted = Path(zf.extract(names[0], cache_dir))
            extracted.replace(xml_path)
        return xml_path, "DATA_READY:downloaded"
    except Exception as exc:  # noqa: BLE001
        return None, f"API_FAILED:{exc}"


def load_corp_map(xml_path: Path | None) -> dict[str, str]:
    if xml_path is None or not xml_path.exists():
        return {}
    root = ET.fromstring(xml_path.read_text(encoding="utf-8", errors="ignore"))
    mapping: dict[str, str] = {}
    for item in root.findall(".//list"):
        stock_code = (item.findtext("stock_code") or "").strip()
        corp_code = (item.findtext("corp_code") or "").strip()
        if re.fullmatch(r"\d{6}", stock_code) and corp_code:
            mapping[stock_code] = corp_code
    return mapping


def fetch_dart_disclosures(
    api_key: str | None,
    corp_code: str | None,
    begin: str,
    end: str,
) -> tuple[str, int | None, list[str]]:
    if not api_key:
        return "API_FAILED:DART_API_KEY_missing", None, []
    if not corp_code:
        return "DATA_MISSING:corp_code_not_found", None, []
    try:
        resp = requests.get(
            DART_LIST_URL,
            params={
                "crtfc_key": api_key,
                "corp_code": corp_code,
                "bgn_de": begin,
                "end_de": end,
                "page_count": "20",
                "page_no": "1",
            },
            timeout=20,
        )
        resp.raise_for_status()
        payload = resp.json()
        status = payload.get("status")
        if status == "000":
            rows = payload.get("list") or []
            titles = [str(row.get("report_nm", "")).strip() for row in rows[:3]]
            return DATA_READY, len(rows), titles
        if status == "013":
            return DATA_MISSING, 0, []
        return f"API_FAILED:{status}:{payload.get('message')}", None, []
    except Exception as exc:  # noqa: BLE001
        return f"API_FAILED:{exc}", None, []


def latest_trade_date_from_reference() -> str | None:
    start = (now_kst().date() - dt.timedelta(days=120)).strftime("%Y-%m-%d")
    end = (now_kst().date() + dt.timedelta(days=1)).strftime("%Y-%m-%d")
    try:
        df = fdr.DataReader("005930", start, end)
    except Exception:
        return None
    if df.empty:
        return None
    return df.index[-1].date().isoformat()


def candidate_pool(listing: pd.DataFrame, max_pool: int) -> pd.DataFrame:
    df = listing.copy()
    df = df[df["Code"].astype(str).str.fullmatch(r"\d{6}")]
    df = df[df["Market"].isin(["KOSPI", "KOSDAQ"])]
    df = df[~df["Name"].astype(str).apply(is_special_name)]
    for col in ["Close", "ChagesRatio", "Amount", "Marcap", "Volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["Code", "Name", "Close"])

    liquid = df[(df["Amount"] >= 5_000_000_000) & (df["Marcap"] >= 50_000_000_000)]
    top_amount = liquid.sort_values("Amount", ascending=False).head(max_pool // 2)
    top_rise = liquid[
        (liquid["ChagesRatio"] >= -10)
        & (liquid["ChagesRatio"] <= 30)
    ].sort_values("ChagesRatio", ascending=False).head(max_pool // 2)

    watch_codes = {
        "011790",
        "010120",
        "007660",
        "042700",
        "277810",
        "108490",
        "454910",
        "043260",
        "006660",
        "001440",
        "298040",
        "036930",
        "353200",
        "240810",
        "064760",
    }
    prior_watch = df[df["Code"].isin(watch_codes)]

    pool = pd.concat([top_amount, top_rise, prior_watch], ignore_index=True)
    pool = pool.drop_duplicates(subset=["Code"])
    return pool.head(max_pool)


def ret_from_close(close: pd.Series, days: int) -> float | None:
    if len(close) < days + 1:
        return None
    base = to_float(close.iloc[-days - 1])
    last = to_float(close.iloc[-1])
    if base in (None, 0) or last is None:
        return None
    return last / base - 1.0


def compute_candidate(row: pd.Series, start: str, end: str) -> Candidate:
    code = str(row["Code"])
    name = str(row["Name"])
    market = str(row["Market"])
    amount = to_float(row.get("Amount"))
    marcap = to_float(row.get("Marcap"))
    listing_change_pct = to_float(row.get("ChagesRatio"))

    try:
        hist = fdr.DataReader(code, start, end)
    except Exception as exc:  # noqa: BLE001
        return Candidate(
            code=code,
            name=name,
            market=market,
            close=to_float(row.get("Close")),
            change_pct=listing_change_pct,
            amount=amount,
            marcap=marcap,
            volume=to_float(row.get("Volume")),
            latest_date=None,
            volume_ratio_20=None,
            ret_5d=None,
            ret_20d=None,
            ret_60d=None,
            ma20_gap=None,
            ma60_gap=None,
            close_position=None,
            breakout_20d=False,
            screen_score=0.0,
            price_state=CHECK_NEEDED,
            role_state=role_state_for(code, name, marcap),
            info_state=CHECK_NEEDED,
            data_completeness="0/7",
            data_state=DATA_INCOMPLETE,
            evidence=f"history fetch failed: {exc}",
            next_check="가격/거래량 원천 재시도",
        )

    if hist.empty or len(hist) < 25:
        return Candidate(
            code=code,
            name=name,
            market=market,
            close=to_float(row.get("Close")),
            change_pct=listing_change_pct,
            amount=amount,
            marcap=marcap,
            volume=to_float(row.get("Volume")),
            latest_date=None,
            volume_ratio_20=None,
            ret_5d=None,
            ret_20d=None,
            ret_60d=None,
            ma20_gap=None,
            ma60_gap=None,
            close_position=None,
            breakout_20d=False,
            screen_score=0.0,
            price_state=CHECK_NEEDED,
            role_state=role_state_for(code, name, marcap),
            info_state=CHECK_NEEDED,
            data_completeness="1/7",
            data_state=DATA_INCOMPLETE,
            evidence="history rows insufficient",
            next_check="가격/거래량 원천 재시도",
        )

    hist = hist.sort_index().copy()
    close = pd.to_numeric(hist["Close"], errors="coerce")
    volume = pd.to_numeric(hist["Volume"], errors="coerce")
    last = hist.iloc[-1]
    latest_date = hist.index[-1].date().isoformat()
    last_close = to_float(last.get("Close"))
    last_volume = to_float(last.get("Volume"))
    change_pct = to_float(last.get("Change"))
    if change_pct is not None and abs(change_pct) < 1:
        change_pct *= 100.0
    elif change_pct is None:
        change_pct = listing_change_pct

    prior_vol20 = volume.iloc[-21:-1].dropna()
    avg_vol20 = float(prior_vol20.mean()) if not prior_vol20.empty else None
    volume_ratio_20 = (last_volume / avg_vol20) if last_volume is not None and avg_vol20 else None

    ret_5d = ret_from_close(close, 5)
    ret_20d = ret_from_close(close, 20)
    ret_60d = ret_from_close(close, 60)
    ma20 = float(close.tail(20).mean()) if len(close.dropna()) >= 20 else None
    ma60 = float(close.tail(60).mean()) if len(close.dropna()) >= 60 else None
    ma20_gap = (last_close / ma20 - 1.0) if last_close and ma20 else None
    ma60_gap = (last_close / ma60 - 1.0) if last_close and ma60 else None

    high = pd.to_numeric(hist["High"], errors="coerce")
    low = pd.to_numeric(hist["Low"], errors="coerce")
    prev_high20 = high.iloc[-21:-1].max() if len(high) >= 21 else None
    breakout_20d = bool(last_close is not None and prev_high20 is not None and last_close >= prev_high20 * 0.995)
    last_high = to_float(last.get("High"))
    last_low = to_float(last.get("Low"))
    if last_close is not None and last_high is not None and last_low is not None and last_high > last_low:
        close_position = (last_close - last_low) / (last_high - last_low)
    else:
        close_position = None

    if amount is None and last_close is not None and last_volume is not None:
        amount = last_close * last_volume

    score = score_candidate(
        change_pct=change_pct,
        amount=amount,
        volume_ratio_20=volume_ratio_20,
        ret_5d=ret_5d,
        ret_20d=ret_20d,
        ret_60d=ret_60d,
        ma20_gap=ma20_gap,
        ma60_gap=ma60_gap,
        close_position=close_position,
        breakout_20d=breakout_20d,
    )
    price_state = price_state_for(
        change_pct=change_pct,
        volume_ratio_20=volume_ratio_20,
        ret_5d=ret_5d,
        ret_20d=ret_20d,
        ma20_gap=ma20_gap,
        breakout_20d=breakout_20d,
        score=score,
    )
    completeness = completeness_score(
        latest_date=latest_date,
        volume_ratio_20=volume_ratio_20,
        ret_5d=ret_5d,
        ret_20d=ret_20d,
        ret_60d=ret_60d,
        has_ohlc=all(col in hist.columns for col in ["Open", "High", "Low", "Close"]),
        has_listing=True,
        has_dart=False,
        has_valuation=False,
    )
    evidence_parts = [
        f"등락률 {pct_from_percent_value(change_pct)}",
        f"거래대금 {money_krw(amount)}",
        f"거래량/20일평균 {num(volume_ratio_20)}",
        f"5일 {pct(ret_5d)}",
        f"20일 {pct(ret_20d)}",
    ]
    if breakout_20d:
        evidence_parts.append("20일 고점권")
    if ma20_gap is not None:
        evidence_parts.append(f"MA20 대비 {pct(ma20_gap)}")

    return Candidate(
        code=code,
        name=name,
        market=market,
        close=last_close,
        change_pct=change_pct,
        amount=amount,
        marcap=marcap,
        volume=last_volume,
        latest_date=latest_date,
        volume_ratio_20=volume_ratio_20,
        ret_5d=ret_5d,
        ret_20d=ret_20d,
        ret_60d=ret_60d,
        ma20_gap=ma20_gap,
        ma60_gap=ma60_gap,
        close_position=close_position,
        breakout_20d=breakout_20d,
        screen_score=score,
        price_state=price_state,
        role_state=role_state_for(code, name, marcap),
        info_state="DISCLOSURE_MATERIAL_CHECK",
        data_completeness=completeness,
        data_state=DATA_INCOMPLETE,
        evidence="; ".join(evidence_parts),
        next_check=next_check_for(price_state),
    )


def score_candidate(
    *,
    change_pct: float | None,
    amount: float | None,
    volume_ratio_20: float | None,
    ret_5d: float | None,
    ret_20d: float | None,
    ret_60d: float | None,
    ma20_gap: float | None,
    ma60_gap: float | None,
    close_position: float | None,
    breakout_20d: bool,
) -> float:
    score = 0.0
    if volume_ratio_20 is not None:
        score += min(24.0, max(0.0, (volume_ratio_20 - 1.0) * 8.0))
    if amount is not None:
        if amount >= 100_000_000_000:
            score += 15.0
        elif amount >= 50_000_000_000:
            score += 12.0
        elif amount >= 20_000_000_000:
            score += 9.0
        elif amount >= 10_000_000_000:
            score += 6.0
    if change_pct is not None:
        if 1.0 <= change_pct <= 12.0:
            score += 12.0
        elif -5.0 <= change_pct < 1.0:
            score += 6.0
        elif 12.0 < change_pct <= 20.0:
            score += 5.0
        elif change_pct > 24.0:
            score -= 15.0
        elif change_pct < -10.0:
            score -= 8.0
    if ret_5d is not None:
        if 0.02 <= ret_5d <= 0.18:
            score += 10.0
        elif -0.08 <= ret_5d < 0.02:
            score += 4.0
        elif ret_5d < -0.15:
            score -= 12.0
        elif ret_5d > 0.35:
            score -= 8.0
    if ret_20d is not None:
        if -0.05 <= ret_20d <= 0.35:
            score += 10.0
        elif 0.35 < ret_20d <= 0.75:
            score += 3.0
        elif ret_20d > 0.75:
            score -= 10.0
    if ret_60d is not None:
        if -0.10 <= ret_60d <= 0.80:
            score += 5.0
        elif ret_60d > 1.20:
            score -= 6.0
    if ma20_gap is not None:
        if 0.0 <= ma20_gap <= 0.20:
            score += 8.0
        elif ma20_gap > 0.35:
            score -= 5.0
    if ma60_gap is not None and ma60_gap > 0:
        score += 4.0
    if close_position is not None and close_position >= 0.65:
        score += 4.0
    if breakout_20d:
        score += 12.0
    return round(max(0.0, score), 2)


def price_state_for(
    *,
    change_pct: float | None,
    volume_ratio_20: float | None,
    ret_5d: float | None,
    ret_20d: float | None,
    ma20_gap: float | None,
    breakout_20d: bool,
    score: float,
) -> str:
    if change_pct is None or volume_ratio_20 is None:
        return CHECK_NEEDED
    if ret_5d is not None and ret_5d <= -0.15 and (ret_20d is None or ret_20d < 0.10):
        return CHECK_NEEDED
    if change_pct >= 24.0 or (ret_5d is not None and ret_5d >= 0.40) or (ret_20d is not None and ret_20d >= 0.95):
        return OVERHEATED_AVOID
    if change_pct >= 12.0 or (ret_5d is not None and ret_5d >= 0.20) or (breakout_20d and volume_ratio_20 >= 2.5):
        return PULLBACK_WAIT
    if score >= 45.0 and volume_ratio_20 >= 1.25 and (ma20_gap is None or ma20_gap >= -0.05):
        return WATCH_ONLY
    return CHECK_NEEDED


def role_state_for(code: str, name: str, marcap: float | None) -> str:
    overrides = {
        "011790": "THEME_LEADER",
        "010120": "THEME_LEADER",
        "042700": "THEME_LEADER",
        "298040": "THEME_LEADER",
        "001440": "THEME_LEADER",
        "108490": "THEME_LEADER",
        "277810": "THEME_LEADER",
        "454910": "THEME_LEADER",
        "007660": "THEME_FOLLOWER",
        "036930": "THEME_LEADER",
        "353200": "THEME_FOLLOWER",
        "240810": "THEME_FOLLOWER",
    }
    if code in overrides:
        return overrides[code]
    if marcap is not None and marcap >= 30_000_000_000_000:
        return "MARKET_PROXY"
    if any(token in name for token in ["반도체", "로보", "전선", "전력", "AI", "PCB"]):
        return "THEME_FOLLOWER"
    return "IDIOSYNCRATIC"


def next_check_for(price_state: str) -> str:
    if price_state == WATCH_ONLY:
        return "다음 거래일 거래대금 지속성, DART/KIND 재료, 외국인/기관 수급 확인"
    if price_state == PULLBACK_WAIT:
        return "추격 금지, 눌림 구간/거래량 둔화 후 재상승 여부 확인"
    if price_state == OVERHEATED_AVOID:
        return "당일 과열 해소 전까지 관찰만, 갭하락/윗꼬리 위험 확인"
    return "원천데이터와 재료 확인 후 재분류"


def completeness_score(
    *,
    latest_date: str | None,
    volume_ratio_20: float | None,
    ret_5d: float | None,
    ret_20d: float | None,
    ret_60d: float | None,
    has_ohlc: bool,
    has_listing: bool,
    has_dart: bool,
    has_valuation: bool,
) -> str:
    count = 0
    count += 1 if latest_date else 0
    count += 1 if volume_ratio_20 is not None else 0
    count += 1 if all(x is not None for x in [ret_5d, ret_20d, ret_60d]) else 0
    count += 1 if has_ohlc else 0
    count += 1 if has_listing else 0
    count += 1 if has_dart else 0
    count += 1 if has_valuation else 0
    return f"{count}/7"


def update_dart_for_selected(candidates: list[Candidate], latest_date: str | None, out_cache: Path) -> dict[str, Any]:
    api_key = load_dart_api_key()
    xml_path, corp_xml_status = ensure_corp_xml(out_cache, api_key)
    corp_map = load_corp_map(xml_path)
    if latest_date:
        end_date = dt.date.fromisoformat(latest_date)
    else:
        end_date = now_kst().date()
    begin = (end_date - dt.timedelta(days=45)).strftime("%Y%m%d")
    end = end_date.strftime("%Y%m%d")

    for cand in candidates:
        status, count, titles = fetch_dart_disclosures(api_key, corp_map.get(cand.code), begin, end)
        cand.dart_status = status
        cand.dart_recent_count = count
        cand.dart_recent_titles = titles
        has_dart = status in {DATA_READY, DATA_MISSING}
        cand.info_state = "DISCLOSURE_EVENT_FOUND" if count else "DISCLOSURE_NONE" if has_dart else "DISCLOSURE_MATERIAL_CHECK"
        cand.data_completeness = completeness_score(
            latest_date=cand.latest_date,
            volume_ratio_20=cand.volume_ratio_20,
            ret_5d=cand.ret_5d,
            ret_20d=cand.ret_20d,
            ret_60d=cand.ret_60d,
            has_ohlc=True,
            has_listing=True,
            has_dart=has_dart,
            has_valuation=False,
        )
    return {
        "dart_api_key_present": bool(api_key),
        "corp_xml_status": corp_xml_status,
        "dart_begin": begin,
        "dart_end": end,
    }


def rank_candidates(candidates: list[Candidate], top: int) -> list[Candidate]:
    main_labels = {WATCH_ONLY, PULLBACK_WAIT}
    eligible = [cand for cand in candidates if cand.price_state in main_labels]
    if len(eligible) < top:
        eligible.extend([cand for cand in candidates if cand.price_state == CHECK_NEEDED and cand.screen_score >= 38])
    eligible = sorted(
        eligible,
        key=lambda c: (
            c.price_state == WATCH_ONLY,
            c.screen_score,
            c.amount or 0,
        ),
        reverse=True,
    )
    return eligible[:top]


def rows_for_csv(candidates: list[Candidate]) -> list[dict[str, Any]]:
    rows = []
    for rank, cand in enumerate(candidates, start=1):
        rows.append(
            {
                "rank": rank,
                "code": cand.code,
                "name": cand.name,
                "market": cand.market,
                "price_state": cand.price_state,
                "info_state": cand.info_state,
                "role_state": cand.role_state,
                "screen_score": cand.screen_score,
                "latest_date": cand.latest_date,
                "close": cand.close,
                "change_pct": cand.change_pct,
                "amount_krw": cand.amount,
                "marcap_krw": cand.marcap,
                "volume_ratio_20": cand.volume_ratio_20,
                "ret_5d": cand.ret_5d,
                "ret_20d": cand.ret_20d,
                "ret_60d": cand.ret_60d,
                "ma20_gap": cand.ma20_gap,
                "data_completeness": cand.data_completeness,
                "data_state": cand.data_state,
                "dart_status": cand.dart_status,
                "dart_recent_count": cand.dart_recent_count,
                "dart_recent_titles": " / ".join(cand.dart_recent_titles or []),
                "evidence": cand.evidence,
                "next_check": cand.next_check,
            }
        )
    return rows


def write_markdown(
    path: Path,
    *,
    run_dt: dt.datetime,
    latest_trade_date: str | None,
    top_candidates: list[Candidate],
    all_candidates: list[Candidate],
    source_status: dict[str, Any],
) -> None:
    overheated = sorted(
        [cand for cand in all_candidates if cand.price_state == OVERHEATED_AVOID],
        key=lambda c: (c.screen_score, c.amount or 0),
        reverse=True,
    )[:10]
    lines: list[str] = []
    lines.append(f"# 급등 후보 관찰 리스트 {run_dt.strftime('%Y-%m-%d')}")
    lines.append("")
    lines.append("주의: 이 문서는 매수/매도 판단이 아니라 StockPrompt용 관찰 후보와 검증 체크리스트입니다.")
    lines.append("")
    lines.append("## 실행 기준")
    lines.append("")
    lines.append("| 항목 | 값 |")
    lines.append("|---|---|")
    lines.append(f"| run_date | {run_dt.isoformat()} |")
    lines.append(f"| analysis_trade_date | {latest_trade_date or CHECK_NEEDED} |")
    lines.append("| requested_context | 2026-06-07 일요일 KST, 최신 거래일 자동 탐색 |")
    lines.append(f"| KRX login-gated pykrx | {source_status.get('pykrx_ohlcv', CHECK_NEEDED)} |")
    lines.append(f"| price/listing source | {source_status.get('listing_source', CHECK_NEEDED)} |")
    lines.append(f"| DART disclosure window | {source_status.get('dart_begin', CHECK_NEEDED)}~{source_status.get('dart_end', CHECK_NEEDED)} |")
    lines.append(f"| DART corpCode | {source_status.get('corp_xml_status', CHECK_NEEDED)} |")
    lines.append("")
    lines.append("## 10개 관찰 후보")
    lines.append("")
    lines.append("| 순위 | 종목코드 | 종목명 | 시장 | 라벨 | 점수 | 등락률 | 거래대금 | 거래량/20일 | 5일 | 20일 | data | DART | 다음 확인 |")
    lines.append("|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|---|---|---|")
    for rank, cand in enumerate(top_candidates, start=1):
        dart_cell = cand.dart_status
        if cand.dart_recent_count is not None:
            dart_cell = f"{cand.dart_status}({cand.dart_recent_count})"
        lines.append(
            "| "
            + " | ".join(
                [
                    str(rank),
                    cand.code,
                    cand.name,
                    cand.market,
                    cand.price_state,
                    f"{cand.screen_score:.2f}",
                    pct_from_percent_value(cand.change_pct),
                    money_krw(cand.amount),
                    num(cand.volume_ratio_20),
                    pct(cand.ret_5d),
                    pct(cand.ret_20d),
                    cand.data_completeness,
                    dart_cell.replace("|", "/"),
                    cand.next_check.replace("|", "/"),
                ]
            )
            + " |"
        )
    lines.append("")
    lines.append("## 후보별 핵심 근거")
    lines.append("")
    for cand in top_candidates:
        titles = "; ".join(cand.dart_recent_titles or [])
        if not titles:
            titles = "최근 공시 없음 또는 원문 확인 필요"
        lines.append(f"### {cand.name}({cand.code})")
        lines.append(f"- 상태: {cand.price_state} / {cand.info_state} / {cand.role_state}")
        lines.append(f"- 근거: {cand.evidence}")
        lines.append(f"- DART: {cand.dart_status}, count={cand.dart_recent_count}; {titles}")
        lines.append(f"- 다음 확인: {cand.next_check}")
        lines.append("")
    lines.append("## 과열 추격 금지 후보")
    lines.append("")
    lines.append("| 종목코드 | 종목명 | 라벨 | 등락률 | 거래대금 | 5일 | 20일 | 이유 |")
    lines.append("|---|---|---|---:|---:|---:|---:|---|")
    for cand in overheated:
        lines.append(
            "| "
            + " | ".join(
                [
                    cand.code,
                    cand.name,
                    cand.price_state,
                    pct_from_percent_value(cand.change_pct),
                    money_krw(cand.amount),
                    pct(cand.ret_5d),
                    pct(cand.ret_20d),
                    "당일/단기 과열 구간으로 분류",
                ]
            )
            + " |"
        )
    lines.append("")
    lines.append("## 확인 필요한 것")
    lines.append("")
    lines.append("- 외국인/기관 수급은 이번 스캔에 포함되지 않았으므로 CHECK_NEEDED.")
    lines.append("- PER/PBR/ROE 등 밸류에이션은 이번 스캔에 포함되지 않았으므로 CHECK_NEEDED.")
    lines.append("- KRX 로그인 기반 pykrx 가격 원천은 사용했지만, 외국인/기관 수급과 밸류에이션은 아직 CHECK_NEEDED.")
    lines.append("- 월요일 장중 후보로 쓰려면 2026-06-08 08:20~08:40 KST 이후 final refresh 필요.")
    lines.append("")
    lines.append("## 참고 소스")
    lines.append("")
    lines.append("- FinanceDataReader: StockListing('KRX'), DataReader")
    lines.append("- OpenDART list.json: 최근 공시 확인")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Build Korean surge candidate watchlist.")
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--max-pool", type=int, default=420)
    parser.add_argument("--outdir", default="reports")
    parser.add_argument("--history-days", type=int, default=140)
    args = parser.parse_args(argv)

    run_dt = now_kst()
    loaded_secret_locations = load_secret_env({"KRX_ID", "KRX_PW", "DART_API_KEY"})
    listing, latest_trade_date, listing_source_status = build_listing_frame()
    end_date = run_dt.date() + dt.timedelta(days=1)
    start_date = run_dt.date() - dt.timedelta(days=args.history_days)

    pool = candidate_pool(listing, args.max_pool)

    candidates: list[Candidate] = []
    for _, row in pool.iterrows():
        candidates.append(compute_candidate(row, start_date.isoformat(), end_date.isoformat()))

    top_candidates = rank_candidates(candidates, args.top)

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    cache_dir = outdir / "_cache"
    source_status = {
        **listing_source_status,
        "loaded_secret_locations": loaded_secret_locations,
        **update_dart_for_selected(top_candidates, latest_trade_date, cache_dir),
    }

    stamp = run_dt.strftime("%Y%m%d")
    data_stamp = (latest_trade_date or "CHECK_NEEDED").replace("-", "")
    base = outdir / f"surge_candidates_run{stamp}_data{data_stamp}"

    csv_path = base.with_suffix(".csv")
    md_path = base.with_suffix(".md")
    json_path = base.with_suffix(".status.json")

    pd.DataFrame(rows_for_csv(top_candidates)).to_csv(csv_path, index=False, encoding="utf-8-sig")
    write_markdown(
        md_path,
        run_dt=run_dt,
        latest_trade_date=latest_trade_date,
        top_candidates=top_candidates,
        all_candidates=candidates,
        source_status=source_status,
    )
    status = {
        "schema_version": "surge_candidate_scan_v1",
        "run_date_kst": run_dt.isoformat(),
        "analysis_trade_date": latest_trade_date,
        "candidate_pool_size": len(pool),
        "scanned_count": len(candidates),
        "top_count": len(top_candidates),
        "outputs": {
            "csv": str(csv_path),
            "markdown": str(md_path),
            "status_json": str(json_path),
        },
        "source_status": source_status,
        "label_counts": pd.Series([c.price_state for c in candidates]).value_counts().to_dict(),
        "top_codes": [c.code for c in top_candidates],
    }
    json_path.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(status, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
