"""LLM 프롬프트 생성 레이어.

- **비개발자**: `prompts/templates/` 폴더에 `.md.j2` 파일 하나 만들면
  자동으로 `sp prompt <파일이름>` 명령이 생깁니다. 파일 상단의 YAML
  frontmatter에서 어떤 데이터(`needs:`)와 옵션(`options:`)을 받을지 선언.

- **개발자**: 새 데이터 슬라이스가 필요하면 `builders.py`에 빌더 추가하고
  `BUILDERS` dict에 등록.

Public API:
    render_prompt(kind, **ctx)   — 호환용 (frontmatter 자동 strip)
    render_body(body_str, **ctx) — 본문 문자열을 직접 렌더
    builders.BUILDERS            — 사용 가능한 데이터 빌더 카탈로그
    registry.discover()          — 등록된 프롬프트 spec 목록
    registry.register_all(group) — Click 그룹에 모든 프롬프트 동적 등록
"""

from stockprompt.prompts import builders, registry
from stockprompt.prompts.render import (
    fmt_mult,
    fmt_num,
    fmt_pct,
    fmt_price,
    render_body,
    render_prompt,
)

__all__ = [
    "render_prompt",
    "render_body",
    "fmt_num",
    "fmt_pct",
    "fmt_price",
    "fmt_mult",
    "builders",
    "registry",
]
