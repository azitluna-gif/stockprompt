"""Naver Search API (news) adapter — thin wrapper over the news endpoint.

비로그인 오픈 API. Client ID/Secret 만 있으면 동작.
발급: https://developers.naver.com/apps/#/register (무료, 약 25,000회/일)
"""

from __future__ import annotations

import requests

from stockprompt.config import settings

_ENDPOINT = "https://openapi.naver.com/v1/search/news.json"
_MAX_DISPLAY = 100  # Naver 한 번 호출 최대 건수
_TIMEOUT = 10


class NaverNewsAdapterError(RuntimeError):
    pass


def _headers() -> dict[str, str]:
    cid = settings.naver_client_id
    csec = settings.naver_client_secret
    if not cid or not csec:
        raise NaverNewsAdapterError(
            "NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 가 설정되지 않았습니다. "
            "https://developers.naver.com/apps/#/register 에서 발급 후 .env 에 입력하세요."
        )
    return {"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": csec}


def search(
    query: str,
    *,
    display: int = 20,
    start: int = 1,
    sort: str = "date",
) -> list[dict]:
    """네이버 뉴스 검색 원본 결과(items) 반환.

    Args:
        query: 검색어 (종목명·테마 등)
        display: 가져올 건수 (1~100)
        start: 검색 시작 위치 (1~1000)
        sort: 'date'(최신순) | 'sim'(정확도순)

    Returns:
        items 리스트. 각 항목: {title, originallink, link, description, pubDate}
        (title·description 에는 <b> 태그·HTML 엔티티 포함 — services.news 에서 정제)
    """
    display = max(1, min(display, _MAX_DISPLAY))
    start = max(1, min(start, 1000))
    sort = sort if sort in ("date", "sim") else "date"

    params = {"query": query, "display": display, "start": start, "sort": sort}
    try:
        resp = requests.get(
            _ENDPOINT, params=params, headers=_headers(), timeout=_TIMEOUT
        )
        resp.raise_for_status()
    except requests.HTTPError as e:
        code = e.response.status_code if e.response is not None else "?"
        body = e.response.text[:200] if e.response is not None else ""
        raise NaverNewsAdapterError(f"Naver API HTTP {code}: {body}") from e
    except requests.RequestException as e:
        raise NaverNewsAdapterError(f"Naver API 요청 실패: {e}") from e

    return resp.json().get("items", [])
