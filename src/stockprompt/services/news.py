"""News service — normalize / dedupe / relevance-filter Naver news items.

adapters.naver_news 의 원본 응답을 프롬프트에서 바로 쓸 수 있는
깔끔한 dict 리스트로 가공한다.
"""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime, timedelta
from typing import Any

from stockprompt.adapters import naver_news

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _clean(text: str) -> str:
    """HTML 태그 제거 + 엔티티 복원 + 공백 정리."""
    text = _TAG_RE.sub("", text or "")
    text = html.unescape(text)
    return _WS_RE.sub(" ", text).strip()


def _parse_pubdate(raw: str) -> datetime | None:
    # 예: 'Tue, 09 Jun 2026 00:00:00 +0900'
    try:
        return datetime.strptime(raw, "%a, %d %b %Y %H:%M:%S %z")
    except (ValueError, TypeError):
        return None


def _domain(url: str) -> str:
    m = re.match(r"https?://(?:www\.)?([^/]+)", url or "")
    return m.group(1) if m else ""


def normalize(items: list[dict]) -> list[dict]:
    """원본 items → {title, summary, link, source, published, _dt} 리스트."""
    out: list[dict] = []
    for it in items:
        dt = _parse_pubdate(it.get("pubDate", ""))
        link = it.get("originallink") or it.get("link") or ""
        out.append(
            {
                "title": _clean(it.get("title", "")),
                "summary": _clean(it.get("description", "")),
                "link": link,
                "source": _domain(link),
                "published": dt.date().isoformat() if dt else "",
                "_dt": dt,
            }
        )
    return out


def _dedupe(items: list[dict]) -> list[dict]:
    """제목 앞부분 기준 중복 제거 (같은 기사 재배포 컷)."""
    seen: set[str] = set()
    out: list[dict] = []
    for it in items:
        key = it["title"][:40]
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


def _strip_internal(items: list[dict]) -> list[dict]:
    for it in items:
        it.pop("_dt", None)
    return items


# 광고/리딩/펌핑 기사 제목 패턴 — 포함되면 제거 (시황 와이어 '[급등주]' 등은 살림)
_SPAM_TITLE_PATTERNS = (
    "리딩방", "주식리딩", "주식 리딩", "추천주", "무료추천", "무료 추천",
    "급등임박", "급등 임박", "수익인증", "수익률 인증", "단톡방",
    "전문가 추천", "무료체험", "무료 종목", "지금 사야", "묻지마 투자",
    "대박 종목", "급등 예상", "오늘의 추천",
)

# 신뢰도 높은 주요 언론사 도메인 (서브도메인 포함 매칭). tier 태깅용.
_MAJOR_SOURCES = (
    "yna.co.kr", "yonhapnews.co.kr", "hankyung.com", "mk.co.kr",
    "edaily.co.kr", "mt.co.kr", "sedaily.com", "fnnews.com",
    "chosun.com", "joongang.co.kr", "donga.com", "hani.co.kr",
    "khan.co.kr", "hankookilbo.com", "seoul.co.kr", "kmib.co.kr",
    "kbs.co.kr", "sbs.co.kr", "imbc.com", "ytn.co.kr", "jtbc.co.kr",
    "newsis.com", "news1.kr", "newspim.com", "asiae.co.kr",
    "heraldcorp.com", "etnews.com", "zdnet.co.kr", "thebell.co.kr",
    "biz.chosun.com", "dt.co.kr", "inews24.com",
)

# 차단 도메인 (명백한 스팸 아그리게이터). 필요 시 여기에 추가.
_BLOCK_DOMAINS: tuple[str, ...] = ()


def _is_spam(item: dict) -> bool:
    title = item.get("title", "")
    if any(p in title for p in _SPAM_TITLE_PATTERNS):
        return True
    src = item.get("source", "")
    return any(src == d or src.endswith("." + d) for d in _BLOCK_DOMAINS)


def _tier(domain: str) -> str:
    """major = 주요 언론사, other = 그 외."""
    if any(domain == d or domain.endswith("." + d) for d in _MAJOR_SOURCES):
        return "major"
    return "other"


def _filter_quality(items: list[dict]) -> list[dict]:
    """광고/리딩 스팸 제거 + 출처 등급(tier) 태깅."""
    out = []
    for it in items:
        if _is_spam(it):
            continue
        it["tier"] = _tier(it.get("source", ""))
        out.append(it)
    return out


def recent_for(
    name: str,
    *,
    days: int = 30,
    limit: int = 15,
    sort: str = "date",
) -> dict[str, Any]:
    """종목명 기준 최근 뉴스. 제목/요약에 종목명이 든 기사만 남긴다.

    관련도 필터 결과가 비면 원본을 그대로 사용(이름이 약칭일 수 있으므로).
    """
    raw = naver_news.search(name, display=min(limit * 3, 100), sort=sort)
    items = _filter_quality(_dedupe(normalize(raw)))

    relevant = [it for it in items if name in it["title"] or name in it["summary"]]
    items = relevant or items

    if days:
        cutoff = datetime.now(UTC).astimezone() - timedelta(days=days)
        items = [it for it in items if it["_dt"] is None or it["_dt"] >= cutoff]

    items = _strip_internal(items[:limit])
    return {"query": name, "items": items, "count": len(items), "days": days}


def search_query(
    query: str,
    *,
    limit: int = 20,
    sort: str = "date",
) -> dict[str, Any]:
    """자유 검색어 기준 뉴스 (테마·섹터 발굴 등). 관련도 필터 없음."""
    raw = naver_news.search(query, display=min(limit * 2, 100), sort=sort)
    items = _strip_internal(_filter_quality(_dedupe(normalize(raw)))[:limit])
    return {"query": query, "items": items, "count": len(items)}
