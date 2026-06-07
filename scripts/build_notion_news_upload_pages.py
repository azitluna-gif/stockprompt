#!/usr/bin/env python3
"""Build chunked Notion create-pages payloads from the premarket news JSON."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: build_notion_news_upload_pages.py <payload.json> <output_dir>", file=sys.stderr)
        return 2
    payload_path = Path(argv[0])
    output_dir = Path(argv[1])
    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    pages = []
    for item, props in zip(payload["news"], payload["notion_records"]):
        content = "\n".join(
            [
                "## 핵심요약",
                item["핵심요약"],
                "",
                "## 확인된 것",
                item["확인된 것"],
                "",
                "## 추정한 것",
                item["추정한 것"],
                "",
                "## 확인 필요한 것",
                item["확인 필요한 것"],
                "",
                f"원문 URL: {item['원문URL'] or '확인 필요'}",
            ]
        )
        pages.append({"properties": props, "content": content})
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "notion_pages_upload.json").write_text(json.dumps(pages, ensure_ascii=False, indent=2), encoding="utf-8")
    chunk_size = 5
    for idx in range(0, len(pages), chunk_size):
        chunk = pages[idx : idx + chunk_size]
        (output_dir / f"notion_pages_upload_{idx // chunk_size + 1}.json").write_text(
            json.dumps(chunk, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    print(json.dumps({"page_count": len(pages), "chunk_count": (len(pages) + chunk_size - 1) // chunk_size}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
