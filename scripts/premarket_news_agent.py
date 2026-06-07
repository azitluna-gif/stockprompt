#!/usr/bin/env python3
"""Collect and classify pre-market news for the Korean stock market."""

from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import hashlib
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


KST = dt.timezone(dt.timedelta(hours=9), name="Asia/Seoul")
GOOGLE_NEWS_RSS = "https://news.google.com/rss/search?q={query}&hl={hl}&gl={gl}&ceid={ceid}"
DART_LIST_URL = "https://opendart.fss.or.kr/api/list.json"

SOURCE_PRIORITY = {
    "Reuters": 100,
    "DART": 98,
    "KRX": 96,
    "Bloomberg": 94,
    "연합뉴스": 90,
    "CNBC": 86,
    "MarketWatch": 82,
    "한국경제": 78,
    "매일경제": 76,
    "전자신문": 74,
    "정부부처": 72,
    "기타": 40,
}

NOTION_SOURCE_OPTIONS = {
    "Reuters",
    "Bloomberg",
    "CNBC",
    "WSJ",
    "MarketWatch",
    "Investing",
    "연합뉴스",
    "한국경제",
    "매일경제",
    "전자신문",
    "DART",
    "KRX",
    "기타",
}

SOURCE_ALIASES = {
    "reuters": "Reuters",
    "bloomberg": "Bloomberg",
    "cnbc": "CNBC",
    "marketwatch": "MarketWatch",
    "yonhap": "연합뉴스",
    "yna": "연합뉴스",
    "연합뉴스": "연합뉴스",
    "hankyung": "한국경제",
    "한국경제": "한국경제",
    "매일경제": "매일경제",
    "mk.co.kr": "매일경제",
    "etnews": "전자신문",
    "전자신문": "전자신문",
    "dart": "DART",
    "kind": "KRX",
    "krx": "KRX",
}

CLASS_KEYWORDS = [
    ("반도체", ["semiconductor", "chip", "chips", "hbm", "dram", "memory", "tsmc", "nvidia", "sk hynix", "samsung electronics", "반도체", "hbm", "메모리", "엔비디아", "삼성전자", "하이닉스"]),
    ("AI", ["ai", "artificial intelligence", "data center", "datacenter", "openai", "gpu", "인공지능", "데이터센터", "gpu", "ai"]),
    ("조선", ["shipbuilding", "lng carrier", "vessel", "조선", "선박", "lng선"]),
    ("방산", ["defense", "missile", "arms", "방산", "국방", "미사일"]),
    ("바이오", ["biotech", "pharma", "drug", "바이오", "제약", "임상"]),
    ("자동차", ["auto", "ev", "hyundai", "kia", "tesla", "자동차", "현대차", "기아", "전기차"]),
    ("2차전지", ["battery", "lithium", "cathode", "배터리", "2차전지", "리튬", "양극재"]),
    ("정책", ["policy", "tariff", "subsidy", "government", "ministry", "regulation", "정책", "정부", "관세", "보조금", "규제", "산업부", "기재부"]),
    ("실적", ["earnings", "guidance", "profit", "revenue", "실적", "가이던스", "영업이익", "매출"]),
    ("수주", ["contract", "order", "deal", "backlog", "수주", "계약", "공급계약"]),
    ("환율", ["currency", "dollar", "won", "forex", "exchange rate", "환율", "원달러", "달러", "외환"]),
    ("금리", ["yield", "treasury", "rate", "fed", "금리", "국채", "연준", "fomc"]),
    ("리스크", ["risk", "war", "geopolitical", "sanction", "oil jumps", "지정학", "전쟁", "제재", "리스크", "유가 급등"]),
    ("수급", ["flows", "fund flows", "foreign buying", "수급", "외국인", "기관", "순매수"]),
    ("매크로", ["macro", "inflation", "gdp", "jobs", "pce", "cpi", "pmi", "경기", "물가", "고용", "pce", "cpi", "pmi"]),
]

SECTOR_MAP = {
    "반도체": ["반도체", "반도체 소부장"],
    "AI": ["AI 인프라", "반도체"],
    "조선": ["조선"],
    "방산": ["방산"],
    "바이오": ["바이오"],
    "자동차": ["자동차"],
    "2차전지": ["2차전지"],
    "환율": ["금융"],
    "금리": ["금융"],
    "리스크": ["에너지"],
}

REGION_KEYWORDS = [
    ("한국", ["korea", "south korea", "kospi", "samsung", "hyundai", "sk hynix", "한국", "국내", "코스피", "삼성", "현대", "하이닉스"]),
    ("미국", ["u.s.", "us ", "united states", "wall street", "nasdaq", "s&p", "fed", "treasury", "미국", "뉴욕증시", "연준"]),
    ("중국", ["china", "beijing", "중국", "베이징"]),
    ("일본", ["japan", "tokyo", "일본", "도쿄"]),
    ("유럽", ["europe", "eu ", "ecb", "유럽", "독일", "프랑스"]),
]

COMPANY_HINTS = {
    "삼성전자": ["samsung electronics", "samsung", "삼성전자"],
    "SK하이닉스": ["sk hynix", "hynix", "하이닉스"],
    "현대차": ["hyundai motor", "hyundai", "현대차"],
    "기아": ["kia", "기아"],
    "LG에너지솔루션": ["lg energy", "lg에너지솔루션"],
    "한화오션": ["hanwha ocean", "한화오션"],
    "HD현대중공업": ["hd hyundai", "현대중공업"],
    "셀트리온": ["celltrion", "셀트리온"],
}

QUERIES = [
    {"bucket": "global_macro", "query": "(Reuters OR Bloomberg OR CNBC OR MarketWatch) global macro markets bonds dollar oil when:4d", "hl": "en-US", "gl": "US", "ceid": "US:en"},
    {"bucket": "us_sector", "query": "(Reuters OR CNBC OR MarketWatch) US stocks sectors technology financials energy when:4d", "hl": "en-US", "gl": "US", "ceid": "US:en"},
    {"bucket": "semiconductor_ai", "query": "(Reuters OR Bloomberg OR CNBC) semiconductor AI data center Nvidia Samsung SK Hynix when:4d", "hl": "en-US", "gl": "US", "ceid": "US:en"},
    {"bucket": "korea_policy", "query": "한국 정책 증시 산업부 기재부 금융위 보도자료 when:4d", "hl": "ko", "gl": "KR", "ceid": "KR:ko"},
    {"bucket": "korea_company", "query": "한국 기업 공시 수주 실적 반도체 조선 방산 when:4d", "hl": "ko", "gl": "KR", "ceid": "KR:ko"},
    {"bucket": "risk_rates_fx_oil", "query": "(Reuters OR Bloomberg OR CNBC) dollar yen won treasury yield oil geopolitical risk when:4d", "hl": "en-US", "gl": "US", "ceid": "US:en"},
]


def now_kst() -> dt.datetime:
    return dt.datetime.now(tz=KST)


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def normalize_title(title: str) -> str:
    text = title.lower()
    text = re.sub(r"\s+-\s+[^-]+$", "", text)
    text = re.sub(r"[^0-9a-z가-힣]+", " ", text)
    words = [w for w in text.split() if len(w) > 1]
    return " ".join(words[:18])


def parse_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(KST).isoformat(timespec="seconds")
    except Exception:
        return None


def previous_weekday(date_value: dt.date) -> dt.date:
    cursor = date_value - dt.timedelta(days=1)
    while cursor.weekday() >= 5:
        cursor -= dt.timedelta(days=1)
    return cursor


def parse_item_datetime(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    if re.fullmatch(r"\d{8}", value):
        parsed_date = dt.datetime.strptime(value, "%Y%m%d").date()
        return dt.datetime.combine(parsed_date, dt.time(0, 0), tzinfo=KST)
    try:
        parsed = dt.datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=KST)
        return parsed.astimezone(KST)
    except Exception:
        return None


def fetch_url(url: str, timeout: int = 20) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 premarket-news-agent/1.0",
            "Accept": "application/rss+xml, application/json, text/xml, */*",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def canonical_source(text: str) -> str:
    lower = text.lower()
    for key, source in SOURCE_ALIASES.items():
        if key.lower() in lower:
            return source
    return "기타"


def source_from_google_title(title: str, description: str, link: str) -> str:
    source = canonical_source(" ".join([title, description, link]))
    if source != "기타":
        return source
    if " - " in title:
        return canonical_source(title.rsplit(" - ", 1)[-1])
    return "기타"


def is_google_news_url(url: str | None) -> bool:
    if not url:
        return False
    host = urllib.parse.urlparse(url).netloc.lower()
    return host.endswith("news.google.com") or host.endswith("google.com")


def resolve_google_news_link(link: str) -> tuple[str, str]:
    if not is_google_news_url(link):
        return link, "ORIGINAL"
    try:
        request = urllib.request.Request(
            link,
            headers={
                "User-Agent": "Mozilla/5.0 premarket-news-agent/1.0",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            final_url = response.geturl()
        if final_url and not is_google_news_url(final_url):
            return final_url, "RESOLVED"
    except Exception:
        pass
    return link, "GOOGLE_REDIRECT_UNRESOLVED"


def collect_google_news(query_spec: dict[str, str], collected_at: str, max_items: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    query = urllib.parse.quote(query_spec["query"])
    url = GOOGLE_NEWS_RSS.format(query=query, hl=query_spec["hl"], gl=query_spec["gl"], ceid=query_spec["ceid"])
    quality = {"bucket": query_spec["bucket"], "status": "OK", "source_url": url, "error": None, "rows": 0}
    items: list[dict[str, Any]] = []
    try:
        xml_data = fetch_url(url)
        root = ET.fromstring(xml_data)
        for node in root.findall(".//item")[:max_items]:
            title = clean_text(node.findtext("title"))
            description = clean_text(node.findtext("description"))
            link = clean_text(node.findtext("link"))
            published = parse_date(node.findtext("pubDate"))
            source = source_from_google_title(title, description, link)
            resolved_url, url_resolution_status = resolve_google_news_link(link)
            item = {
                "raw_bucket": query_spec["bucket"],
                "title": title,
                "published_at": published,
                "collected_at": collected_at,
                "source": source,
                "url": resolved_url,
                "original_url": link,
                "url_resolution_status": url_resolution_status,
                "raw_summary": description,
                "raw_query": query_spec["query"],
                "source_priority": SOURCE_PRIORITY.get(source, 40),
            }
            items.append(item)
        quality["rows"] = len(items)
    except Exception as exc:  # noqa: BLE001
        quality["status"] = "API_FAILED"
        quality["error"] = str(exc)
    return items, quality


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def collect_dart(report_date: str, collected_at: str, max_items: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    env_values = {**load_env(Path(".env")), **os.environ}
    api_key = env_values.get("DART_API_KEY")
    quality = {"bucket": "dart_disclosures", "status": "SKIPPED", "source_url": DART_LIST_URL, "error": None, "rows": 0}
    if not api_key:
        quality["error"] = "DART_API_KEY not found"
        return [], quality
    report_day = dt.datetime.strptime(report_date, "%Y%m%d").date()
    begin_day = previous_weekday(report_day).strftime("%Y%m%d")
    params = urllib.parse.urlencode(
        {
            "crtfc_key": api_key,
            "bgn_de": begin_day,
            "end_de": report_date,
            "page_count": str(max_items),
            "page_no": "1",
        }
    )
    try:
        payload = json.loads(fetch_url(f"{DART_LIST_URL}?{params}").decode("utf-8"))
        status = payload.get("status")
        if status != "000":
            quality["status"] = "API_FAILED"
            quality["error"] = f"{status}: {payload.get('message')}"
            return [], quality
        rows = payload.get("list") or []
        quality["status"] = "OK"
        quality["rows"] = len(rows)
        items = []
        for row in rows[:max_items]:
            title = f"{row.get('corp_name', '')} {row.get('report_nm', '')}".strip()
            rcept_no = row.get("rcept_no", "")
            url = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}" if rcept_no else "https://dart.fss.or.kr/"
            items.append(
                {
                    "raw_bucket": "dart_disclosures",
                    "title": title,
                    "published_at": row.get("rcept_dt"),
                    "collected_at": collected_at,
                    "source": "DART",
                    "url": url,
                    "raw_summary": f"DART 공시: {row.get('corp_name', '')} / {row.get('report_nm', '')}",
                    "raw_query": "DART disclosure list",
                    "source_priority": SOURCE_PRIORITY["DART"],
                    "corp_name": row.get("corp_name", ""),
                    "stock_code": row.get("stock_code", ""),
                }
            )
        return items, quality
    except Exception as exc:  # noqa: BLE001
        quality["status"] = "API_FAILED"
        quality["error"] = str(exc)
        return [], quality


def classify(text: str) -> str:
    lower = text.lower()
    for label, keywords in CLASS_KEYWORDS:
        if any(keyword.lower() in lower for keyword in keywords):
            return label
    return "매크로"


def region(text: str) -> str:
    lower = text.lower()
    for label, keywords in REGION_KEYWORDS:
        if any(keyword.lower() in lower for keyword in keywords):
            return label
    return "글로벌"


def related_sectors(news_class: str, text: str) -> list[str]:
    sectors = set(SECTOR_MAP.get(news_class, []))
    lower = text.lower()
    for class_name, sector_list in SECTOR_MAP.items():
        keywords = next((keywords for label, keywords in CLASS_KEYWORDS if label == class_name), [])
        if any(keyword.lower() in lower for keyword in keywords):
            sectors.update(sector_list)
    return sorted(sectors)


def related_companies(text: str, raw: dict[str, Any]) -> list[str]:
    companies = set()
    if raw.get("corp_name"):
        companies.add(str(raw["corp_name"]))
    lower = text.lower()
    for company, keywords in COMPANY_HINTS.items():
        if any(keyword.lower() in lower for keyword in keywords):
            companies.add(company)
    return sorted(companies)


def is_rupee_reference(text: str) -> bool:
    lower = text.lower()
    return "rupee" in lower and "dollar" in lower


def is_market_top_candidate(item: dict[str, Any]) -> bool:
    if item["출처"] in {"DART", "KRX"}:
        return False
    if is_rupee_reference(item["뉴스명"] + " " + item["핵심요약"]):
        return False
    if not item["개장전 반영 여부"]:
        return False
    if item["영향도"] < 3:
        return False
    return item["뉴스분류"] in {"매크로", "금리", "환율", "반도체", "AI", "정책", "리스크", "수급"}


def reliability(source: str, title: str) -> str:
    if re.search(r"rumor|unconfirmed|소문|루머|확인되지", title, re.I):
        return "낮음"
    if source in {"Reuters", "DART", "KRX", "Bloomberg", "연합뉴스", "정부부처"}:
        return "높음"
    if source in {"CNBC", "MarketWatch", "한국경제", "매일경제", "전자신문"}:
        return "중간"
    return "낮음"


def estimate_impact(news_class: str, text: str, source: str, rel: str) -> tuple[str, int]:
    lower = text.lower()
    impact = 2
    direction = "중립"
    positive_terms = ["surge", "rise", "gain", "record", "contract", "order", "beats", "boost", "호재", "상승", "수주", "계약", "실적 개선", "지원", "완화"]
    negative_terms = ["fall", "drop", "slump", "risk", "war", "tariff", "sanction", "miss", "악재", "하락", "급락", "리스크", "전쟁", "관세", "제재", "부진"]
    if any(term in lower for term in positive_terms):
        direction = "호재"
        impact += 1
    if any(term in lower for term in negative_terms):
        direction = "악재"
        impact += 1
    if news_class in {"반도체", "AI", "환율", "금리", "리스크", "정책", "수주", "실적"}:
        impact += 1
    if source in {"Reuters", "DART", "KRX", "Bloomberg", "연합뉴스"}:
        impact += 1
    if rel == "낮음":
        direction = "확인 필요"
        impact = min(impact, 2)
    impact = max(0, min(5, impact))
    if impact >= 5 and direction == "호재":
        direction = "강한 호재"
    if impact >= 5 and direction == "악재":
        direction = "강한 악재"
    return direction, impact


def short_summary(title: str, description: str) -> str:
    if description and description.lower() != title.lower():
        merged = f"{title} - {description}"
    else:
        merged = title
    merged = re.sub(r"\s+-\s+[^-]{2,30}$", "", merged)
    return merged[:220]


def classify_item(raw: dict[str, Any], duplicate: bool, collected_date: str) -> dict[str, Any]:
    text = " ".join([raw.get("title", ""), raw.get("raw_summary", ""), raw.get("raw_bucket", "")])
    news_class = classify(text)
    if is_rupee_reference(text):
        news_class = "환율"
    rel = reliability(raw["source"], raw.get("title", ""))
    korea_impact, impact_score = estimate_impact(news_class, text, raw["source"], rel)
    sectors = related_sectors(news_class, text)
    if is_rupee_reference(text):
        sectors = ["금융"]
        korea_impact = "중립"
        impact_score = min(impact_score, 2)
    companies = related_companies(text, raw)
    published = raw.get("published_at")
    if published and re.fullmatch(r"\d{8}", published):
        published_out = f"{published[:4]}-{published[4:6]}-{published[6:]}"
    else:
        published_out = published
    published_missing = not bool(published_out)
    if published_missing and raw["source"] not in {"DART", "KRX"}:
        rel = "중간" if rel == "높음" else rel
    premarket_reflect = (
        (not duplicate)
        and (not published_missing)
        and rel != "낮음"
        and impact_score >= 3
        and korea_impact != "확인 필요"
    )
    if is_rupee_reference(text):
        premarket_reflect = False
    confirmed = f"출처 {raw['source']}에서 제목과 URL을 수집함" + ("" if published_missing else ", 발행시각 또는 공시일 확인")
    estimated = "분류, 관련섹터, 한국장 영향은 제목/요약 키워드 기반 1차 분류"
    needs_check = (
        "발행일 확인 필요; 개장전 반영 제외"
        if published_missing
        else ("기업 이벤트는 DART/KRX 원문 교차 확인 필요" if raw["source"] not in {"DART", "KRX"} and news_class in {"실적", "수주"} else "장 시작 후 가격/수급 반영 여부 확인 필요")
    )
    if raw["source"] == "DART":
        estimated = "시장 전체 TOP5가 아닌 개별 공시 리스크로 별도 분리"
        needs_check = "공시 본문 세부 조건과 해당 종목 장중 가격/수급 반응 확인 필요"
    if is_rupee_reference(text):
        estimated = "인도 루피/달러 뉴스이므로 원화 직접 신호가 아닌 신흥국 통화 참고용으로 분류"
        needs_check = "원달러, DXY, 아시아 통화 흐름과 별도 교차 확인 필요"
    if raw.get("url_resolution_status") == "GOOGLE_REDIRECT_UNRESOLVED":
        needs_check += "; Google News RSS redirect 원문 URL 치환 확인 필요"
    return {
        "뉴스명": raw.get("title") or "제목 확인 필요",
        "발행일": published_out,
        "수집일": collected_date,
        "출처": raw["source"],
        "원문URL": raw.get("url"),
        "권역": "한국" if raw["source"] in {"DART", "KRX"} else region(text),
        "뉴스분류": news_class,
        "관련섹터": sectors,
        "관련종목": ", ".join(companies),
        "핵심요약": short_summary(raw.get("title", ""), raw.get("raw_summary", "")),
        "한국장 영향": korea_impact,
        "영향도": impact_score,
        "신뢰도": rel,
        "개장전 반영 여부": premarket_reflect,
        "중복 여부": duplicate,
        "확인된 것": confirmed,
        "추정한 것": estimated,
        "확인 필요한 것": needs_check,
        "raw_bucket": raw.get("raw_bucket"),
        "dedup_key": normalize_title(raw.get("title", "")),
        "source_priority": raw.get("source_priority", 40),
        "original_url": raw.get("original_url"),
        "url_resolution_status": raw.get("url_resolution_status", "ORIGINAL"),
    }


def deduplicate(raw_items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for item in raw_items:
        key = normalize_title(item.get("title", ""))
        if not key:
            key = hashlib.sha1((item.get("url") or "").encode("utf-8")).hexdigest()
        groups.setdefault(key, []).append(item)
    kept = []
    duplicates = []
    for key, items in groups.items():
        items.sort(key=lambda row: (row.get("source_priority", 40), row.get("published_at") or ""), reverse=True)
        kept.append(items[0])
        duplicates.extend(items[1:])
    return kept, duplicates


def apply_freshness_filter(raw_items: list[dict[str, Any]], report_date: str, lookback_days: int) -> tuple[list[dict[str, Any]], int]:
    report_day = dt.datetime.strptime(report_date, "%Y%m%d").date()
    cutoff = dt.datetime.combine(report_day - dt.timedelta(days=lookback_days), dt.time(0, 0), tzinfo=KST)
    fresh: list[dict[str, Any]] = []
    stale_count = 0
    for item in raw_items:
        published = parse_item_datetime(item.get("published_at"))
        if published is None:
            fresh.append(item)
        elif published >= cutoff:
            fresh.append(item)
        else:
            stale_count += 1
    return fresh, stale_count


def notion_properties(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "뉴스명": item["뉴스명"],
        "date:발행일:start": item["발행일"],
        "date:발행일:is_datetime": 1 if item["발행일"] and "T" in item["발행일"] else 0,
        "date:수집일:start": item["수집일"],
        "date:수집일:is_datetime": 1,
        "출처": item["출처"] if item["출처"] in NOTION_SOURCE_OPTIONS else "기타",
        "원문URL": item["원문URL"],
        "권역": item["권역"],
        "뉴스분류": item["뉴스분류"],
        "관련섹터": json.dumps(item["관련섹터"], ensure_ascii=False),
        "관련종목": item["관련종목"],
        "핵심요약": item["핵심요약"],
        "한국장 영향": item["한국장 영향"],
        "영향도": item["영향도"],
        "신뢰도": item["신뢰도"],
        "개장전 반영": "__YES__" if item["개장전 반영 여부"] else "__NO__",
        "중복여부": "__YES__" if item["중복 여부"] else "__NO__",
        "확인된 것": item["확인된 것"],
        "추정한 것": item["추정한 것"],
        "확인 필요한 것": item["확인 필요한 것"],
    }


def build_payload(report_date: str, max_items_per_query: int, top_n: int, lookback_days: int) -> dict[str, Any]:
    collected_at = now_kst().isoformat(timespec="seconds")
    collected_date = collected_at
    raw_items: list[dict[str, Any]] = []
    quality_logs: list[dict[str, Any]] = []
    for query in QUERIES:
        items, quality = collect_google_news(query, collected_at, max_items_per_query)
        raw_items.extend(items)
        quality_logs.append(quality)
    dart_items, dart_quality = collect_dart(report_date, collected_at, max_items_per_query)
    raw_items.extend(dart_items)
    quality_logs.append(dart_quality)

    fresh_items, stale_removed_count = apply_freshness_filter(raw_items, report_date, lookback_days)
    kept_raw, duplicate_raw = deduplicate(fresh_items)
    items = [classify_item(raw, False, collected_date) for raw in kept_raw]
    items.sort(key=lambda row: (row["개장전 반영 여부"], row["영향도"], SOURCE_PRIORITY.get(row["출처"], 40)), reverse=True)
    top5 = [row for row in items if is_market_top_candidate(row)][:top_n]
    if len(top5) < top_n:
        top5 = [row for row in items if row["출처"] not in {"DART", "KRX"} and not is_rupee_reference(row["뉴스명"] + " " + row["핵심요약"])][:top_n]
    disclosure_risks = [row for row in items if row["출처"] in {"DART", "KRX"}]

    return {
        "schema_version": "premarket_news_v1",
        "report_date": report_date,
        "collected_at_kst": collected_at,
        "notion_database": {
            "name": "한국장 개장 전 뉴스 원장",
            "data_source_id": "8fc66ee1-f3c0-4069-ac00-5cb4fbfdc2b6",
        },
        "collection_summary": {
            "raw_count": len(raw_items),
            "fresh_count": len(fresh_items),
            "deduped_count": len(items),
            "duplicate_removed_count": len(duplicate_raw),
            "stale_removed_count": stale_removed_count,
            "top_count": len(top5),
            "individual_disclosure_risk_count": len(disclosure_risks),
            "data_status": "DATA_READY" if items else "DATA_INCOMPLETE",
            "lookback_days": lookback_days,
        },
        "top5": top5,
        "individual_disclosure_risks": disclosure_risks,
        "news": items,
        "notion_records": [notion_properties(item) for item in items],
        "quality_logs": quality_logs,
        "rules": {
            "no_full_article_storage": True,
            "dedup_policy": "원출처 또는 신뢰도 높은 출처 우선",
            "rumor_policy": "루머성 뉴스는 신뢰도 낮음 및 개장전 반영 false",
            "no_trade_instruction": True,
        },
    }


def render_top5(payload: dict[str, Any]) -> str:
    lines = [
        f"# 오늘 개장 전 핵심 뉴스 TOP 5 {payload['report_date']}",
        "",
        f"- 수집시각(KST): {payload['collected_at_kst']}",
        f"- 데이터 상태: {payload['collection_summary']['data_status']}",
        f"- 원자료 {payload['collection_summary']['raw_count']}건 -> 오래된 기사 {payload['collection_summary']['stale_removed_count']}건 제외 -> 중복 제거 후 {payload['collection_summary']['deduped_count']}건",
        "",
    ]
    for idx, item in enumerate(payload["top5"], start=1):
        lines.extend(
            [
                f"## {idx}. {item['뉴스명']}",
                f"- 출처/발행: {item['출처']} / {item['발행일'] or '확인 필요'}",
                f"- 분류: {item['권역']} / {item['뉴스분류']} / {', '.join(item['관련섹터']) or '관련섹터 확인 필요'}",
                f"- 한국장 영향: {item['한국장 영향']} / 영향도 {item['영향도']}/5 / 신뢰도 {item['신뢰도']}",
                f"- 개장전 반영: {item['개장전 반영 여부']}",
                f"- 요약: {item['핵심요약']}",
                f"- 확인된 것: {item['확인된 것']}",
                f"- 추정한 것: {item['추정한 것']}",
                f"- 확인 필요한 것: {item['확인 필요한 것']}",
                f"- URL: {item['원문URL']}",
                "",
            ]
        )
    disclosure_risks = payload.get("individual_disclosure_risks", [])
    lines.extend(["# 개별 공시 리스크", ""])
    if disclosure_risks:
        for item in disclosure_risks[:10]:
            lines.extend(
                [
                    f"- {item['뉴스명']} ({item['출처']} / {item['발행일'] or '확인 필요'})",
                    f"  - 관련종목: {item['관련종목'] or '확인 필요'}",
                    f"  - 확인 필요한 것: {item['확인 필요한 것']}",
                ]
            )
    else:
        lines.append("- 해당 없음")
    lines.extend(["", "# 확인 필요한 것", "- 기업 이벤트는 가능하면 DART/KRX 원문과 교차 확인", "- 장 시작 후 실제 가격/수급 반영 여부 기록"])
    return "\n".join(lines) + "\n"


def render_quality(payload: dict[str, Any]) -> str:
    lines = [
        f"# 개장 전 뉴스 수집 품질 로그 {payload['report_date']}",
        "",
        f"- 수집시각(KST): {payload['collected_at_kst']}",
        f"- 상태: {payload['collection_summary']['data_status']}",
        "",
        "| 수집묶음 | 상태 | 건수 | 오류 |",
        "|---|---:|---:|---|",
    ]
    for log in payload["quality_logs"]:
        lines.append(f"| {log['bucket']} | {log['status']} | {log['rows']} | {log.get('error') or ''} |")
    unresolved = [item for item in payload["news"] if item.get("url_resolution_status") == "GOOGLE_REDIRECT_UNRESOLVED"]
    lines.extend(
        [
            "",
            f"- Google News RSS 원문 URL 미치환: {len(unresolved)}건",
            f"- 개별 공시 리스크 분리: {payload['collection_summary'].get('individual_disclosure_risk_count', 0)}건",
            "- 뉴스 TOP 5에서는 DART/KRX 공시와 신흥국 통화 참고용 뉴스를 제외",
        ]
    )
    return "\n".join(lines) + "\n"


def write_outputs(payload: dict[str, Any], output_dir: Path) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    report_date = payload["report_date"]
    paths = {
        "notion_news_payload": output_dir / "notion_news_payload.json",
        "top5_report": output_dir / f"premarket_news_top5_{report_date}.md",
        "quality_log": output_dir / f"news_quality_log_{report_date}.md",
    }
    paths["notion_news_payload"].write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    paths["top5_report"].write_text(render_top5(payload), encoding="utf-8")
    paths["quality_log"].write_text(render_quality(payload), encoding="utf-8")
    return {key: str(value) for key, value in paths.items()}


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect pre-market news for Korea market.")
    parser.add_argument("--date", default=now_kst().strftime("%Y%m%d"), help="Report date in YYYYMMDD.")
    parser.add_argument("--output-root", default="reports/premarket_news", help="Output root directory.")
    parser.add_argument("--max-items-per-query", type=int, default=8)
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--lookback-days", type=int, default=4)
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    if len(args.date) != 8 or not args.date.isdigit():
        print("--date must be YYYYMMDD", file=sys.stderr)
        return 2
    payload = build_payload(args.date, args.max_items_per_query, args.top, args.lookback_days)
    paths = write_outputs(payload, Path(args.output_root) / args.date)
    print(
        json.dumps(
            {
                "status": payload["collection_summary"]["data_status"],
                "raw_count": payload["collection_summary"]["raw_count"],
                "fresh_count": payload["collection_summary"]["fresh_count"],
                "deduped_count": payload["collection_summary"]["deduped_count"],
                "stale_removed_count": payload["collection_summary"]["stale_removed_count"],
                "top_count": payload["collection_summary"]["top_count"],
                "paths": paths,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if payload["collection_summary"]["data_status"] in {"DATA_READY", "DATA_INCOMPLETE"} else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
