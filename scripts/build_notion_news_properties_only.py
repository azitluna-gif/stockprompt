#!/usr/bin/env python3
"""Build compact Notion create-pages chunks with database properties only."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: build_notion_news_properties_only.py <payload.json> <output_dir>", file=sys.stderr)
        return 2
    payload = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    pages = [{"properties": props} for props in payload["notion_records"]]
    output_dir = Path(argv[1])
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "notion_pages_properties_only.json").write_text(
        json.dumps(pages, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    chunk_size = 10
    for idx in range(0, len(pages), chunk_size):
        (output_dir / f"notion_pages_properties_only_{idx // chunk_size + 1}.json").write_text(
            json.dumps(pages[idx : idx + chunk_size], ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
    print(json.dumps({"page_count": len(pages), "chunk_count": (len(pages) + chunk_size - 1) // chunk_size}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
