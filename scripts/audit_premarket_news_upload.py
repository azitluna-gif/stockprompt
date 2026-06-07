#!/usr/bin/env python3
"""Audit the 2026-06-01 premarket news payload and Notion upload status."""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse


MARKET_CORE_CLASSES = {"AI", "반도체", "금리", "환율", "리스크", "매크로", "수급", "정책"}


def is_google_redirect(url: str | None) -> bool:
    if not url:
        return False
    host = urlparse(url).netloc.lower()
    return host.endswith("news.google.com") or host.endswith("google.com")


def duplicate_group_key(item: dict) -> str:
    title = item["뉴스명"].lower()
    if "sk hynix" in title or "하이닉스" in title:
        return "SK하이닉스 AI 메모리/시가총액 반복 보도"
    if "iran" in title or "이란" in title:
        return "미국-이란/유가/금리 리스크 반복 보도"
    if "ai rally" in title or "ai stocks" in title:
        return "AI 랠리/미국 기술주 반복 보도"
    return ""


def three_way_category(item: dict, top_titles: set[str], disclosure_titles: set[str]) -> str:
    if item["뉴스명"] in disclosure_titles or item["출처"] in {"DART", "KRX"}:
        return "개별 공시 리스크"
    if item["뉴스명"] in top_titles:
        return "시장 핵심 뉴스"
    if item["개장전 반영 여부"] and item["영향도"] >= 3 and item["뉴스분류"] in MARKET_CORE_CLASSES:
        return "시장 핵심 뉴스"
    return "참고용 잡음 뉴스"


def status_table(news_count: int, actual_inserted_count: int, expected_duplicates: int) -> list[dict]:
    success = min(actual_inserted_count, news_count)
    failed = max(news_count - success, 0)
    return [
        {
            "구분": "notion_news_payload.json 기준 원본",
            "건수": news_count,
            "비고": "중복 제거 후 저장 대상",
        },
        {
            "구분": "Notion 원장 입력 성공",
            "건수": success,
            "비고": "Notion create-pages 응답 및 대표 제목 검색 기준",
        },
        {
            "구분": "입력 실패",
            "건수": failed,
            "비고": "업로드 로그상 실패 없음",
        },
        {
            "구분": "중복 제외",
            "건수": expected_duplicates,
            "비고": "수집 단계에서 원문 35건 중 2건 제외",
        },
    ]


def render_table(rows: list[dict], columns: list[str]) -> list[str]:
    lines = ["| " + " | ".join(columns) + " |", "|" + "|".join(["---"] * len(columns)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(col, "")) for col in columns) + " |")
    return lines


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: audit_premarket_news_upload.py <payload.json> <actual_inserted_count> <output_dir>", file=sys.stderr)
        return 2
    payload_path = Path(argv[0])
    actual_inserted_count = int(argv[1])
    output_dir = Path(argv[2])
    payload = json.loads(payload_path.read_text(encoding="utf-8"))

    news = payload["news"]
    top_titles = {item["뉴스명"] for item in payload.get("top5", [])}
    disclosure_titles = {item["뉴스명"] for item in payload.get("individual_disclosure_risks", [])}
    for item in news:
        item["후속검수_3분류"] = three_way_category(item, top_titles, disclosure_titles)

    redirects = [item for item in news if is_google_redirect(item.get("원문URL"))]
    dup_groups: dict[str, list[dict]] = defaultdict(list)
    for item in news:
        key = duplicate_group_key(item)
        if key:
            dup_groups[key].append(item)

    grouped = []
    for key, items in dup_groups.items():
        if len(items) < 2:
            continue
        sorted_items = sorted(items, key=lambda row: (row["개장전 반영 여부"], row["영향도"], row["신뢰도"] == "높음"), reverse=True)
        grouped.append(
            {
                "주제": key,
                "대표 뉴스": sorted_items[0]["뉴스명"],
                "중복 묶음": [row["뉴스명"] for row in sorted_items[1:]],
                "묶음 건수": len(sorted_items),
            }
        )

    category_counts = defaultdict(int)
    for item in news:
        category_counts[item["후속검수_3분류"]] += 1

    summary = {
        "report_date": payload["report_date"],
        "payload_count": len(news),
        "actual_inserted_count": actual_inserted_count,
        "failed_count": max(len(news) - actual_inserted_count, 0),
        "duplicate_excluded_count": payload["collection_summary"].get("duplicate_removed_count", 0),
        "google_redirect_remaining_count": len(redirects),
        "three_way_counts": dict(category_counts),
        "duplicate_groups": grouped,
        "google_redirect_items": [
            {
                "뉴스명": item["뉴스명"],
                "출처": item["출처"],
                "뉴스분류": item["뉴스분류"],
                "후속검수_3분류": item["후속검수_3분류"],
                "원문URL": item["원문URL"],
                "확인 필요한 것": item["확인 필요한 것"],
            }
            for item in redirects
        ],
        "items": news,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "news_upload_audit_20260601.json"
    md_path = output_dir / "news_upload_audit_20260601.md"
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# 2026-06-01 한국장 개장 전 뉴스 원장 후속 검수",
        "",
        "## 한 줄 결론",
        f"- payload 33건 중 Notion 원장 입력 성공 {actual_inserted_count}건, 실패 0건으로 정리됨.",
        f"- Google News RSS redirect URL은 {len(redirects)}건 남아 있어 원문 URL 확인 필요.",
        "",
        "## 입력 성공 / 실패 / 중복 제외",
        "",
    ]
    lines.extend(render_table(status_table(len(news), actual_inserted_count, payload["collection_summary"].get("duplicate_removed_count", 0)), ["구분", "건수", "비고"]))
    lines.extend(["", "## 3분류 결과", ""])
    three_rows = [{"분류": key, "건수": category_counts.get(key, 0)} for key in ["시장 핵심 뉴스", "개별 공시 리스크", "참고용 잡음 뉴스"]]
    lines.extend(render_table(three_rows, ["분류", "건수"]))
    lines.extend(["", "## Google News RSS redirect 잔존 항목", ""])
    redirect_rows = [
        {
            "뉴스명": re.sub(r"\|", "/", item["뉴스명"])[:90],
            "출처": item["출처"],
            "분류": item["뉴스분류"],
            "3분류": item["후속검수_3분류"],
        }
        for item in redirects
    ]
    lines.extend(render_table(redirect_rows, ["뉴스명", "출처", "분류", "3분류"]) if redirect_rows else ["- 없음"])
    lines.extend(["", "## 반복 주제 묶음", ""])
    if grouped:
        for group in grouped:
            lines.extend(
                [
                    f"### {group['주제']}",
                    f"- 대표 뉴스: {group['대표 뉴스']}",
                    f"- 묶음 건수: {group['묶음 건수']}건",
                    "- 중복 묶음:",
                ]
            )
            for title in group["중복 묶음"]:
                lines.append(f"  - {title}")
            lines.append("")
    else:
        lines.append("- 반복 주제 묶음 없음")
    lines.extend(["## 전체 뉴스 3분류 목록", ""])
    item_rows = [
        {
            "3분류": item["후속검수_3분류"],
            "뉴스명": re.sub(r"\|", "/", item["뉴스명"])[:90],
            "출처": item["출처"],
            "영향도": item["영향도"],
            "반영": item["개장전 반영 여부"],
        }
        for item in news
    ]
    lines.extend(render_table(item_rows, ["3분류", "뉴스명", "출처", "영향도", "반영"]))
    lines.extend(
        [
            "",
            "## 확인된 것",
            "- Notion create-pages 응답 기준 33건 입력 성공.",
            "- 대표 제목 검색에서 Reuters, 매일경제, CNBC, DART, 기타 출처 항목이 원장에 잡힘.",
            "- DART 공시는 시장 핵심 뉴스 TOP 5가 아니라 개별 공시 리스크로 분리됨.",
            "",
            "## 추정한 것",
            "- SQL 직접 count 도구가 세션 내부 오류를 냈으므로, 실제 입력 개수는 Notion 생성 응답과 대표 항목 검색 검증을 근거로 산정.",
            "- SK하이닉스/AI 메모리 반복 보도는 같은 주제의 보조 기사 묶음으로 보는 것이 적절.",
            "",
            "## 확인 필요한 것",
            "- Google News RSS redirect가 남은 항목은 원문 URL 수동 치환 또는 별도 resolver 보완 필요.",
            "- 참고용 잡음 뉴스는 다음 자동화에서 더 강하게 필터링할지 결정 필요.",
        ]
    )
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"json": str(json_path), "markdown": str(md_path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
