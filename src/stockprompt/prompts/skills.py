"""prompts/templates/*.md.j2 → .claude/skills/sp-<name>/SKILL.md 자동 동기화.

Claude Code의 skill 시스템에 우리 프롬프트들을 자연어로 호출 가능하게 등록.
사용자(또는 친구)는 "삼성전자 한 줄 평가해줘" 같이 자연어로 요청하면 Claude Code가
해당 sp-* skill을 활성화 → 내부적으로 `sp prompt <name> <ticker>` 실행 → 받은
프롬프트를 자기 자신이 해석해 응답.

Public API:
    sync_all(template_dir, skills_dir, force=False) -> SyncReport
    clean_orphans(skills_dir, valid_names) -> list[Path]
    list_managed(skills_dir) -> list[Path]
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from stockprompt.prompts import registry


SP_PREFIX = "sp-"
PROJECT_SKILLS_DIR = Path(__file__).parent.parent.parent.parent / ".claude" / "skills"


SKILL_TEMPLATE = """---
name: {skill_name}
description: {description}
---

# {title}

이 skill은 stockprompt가 자동 생성한 프롬프트 기반 워크플로입니다.
원본 템플릿이 갱신되면 `sp skill sync`로 이 파일도 다시 만들어집니다.

## 워크플로

사용자가 한국 종목 6자리 코드와 함께 요청하면:

1. Bash로 실행:

   ```bash
   sp prompt {prompt_name} <ticker>{example_opts}
   ```

2. stdout으로 받은 프롬프트 텍스트를 분석 입력으로 사용합니다.
   - 데이터 캐시가 없으면 stockprompt가 자동으로 KRX/DART에서 받아옵니다 (1-2분, stderr에 진행 메시지).
   - 한 번 캐시되면 이후 같은 종목은 즉시 실행됩니다.
3. 프롬프트의 "## 요청" 또는 "# 분석 요청" 섹션의 지시에 따라 한국어 Markdown으로 응답을 작성합니다.

{trigger_block}## 옵션

{options_block}

## 원본 템플릿

`src/stockprompt/prompts/templates/{prompt_name}.md.j2` — 본문(분석 요청 톤·구조)을 손보고 싶으면 그 파일을 수정 후 `sp skill sync`.
"""


@dataclass
class SyncReport:
    created: list[str] = field(default_factory=list)   # 새로 만들어진 sp-* 이름
    updated: list[str] = field(default_factory=list)   # mtime 변화로 갱신된
    unchanged: list[str] = field(default_factory=list) # mtime 동일이라 skip
    removed: list[str] = field(default_factory=list)   # 고아 정리됨


def _render_options_block(options: dict) -> str:
    if not options:
        return "(옵션 없음)"
    lines = []
    for opt_name, spec in options.items():
        if not isinstance(spec, dict):
            continue
        help_text = spec.get("help") or ""
        default = spec.get("default")
        choices = spec.get("choices")
        bits = []
        if default is not None:
            bits.append(f"기본 {default}")
        if choices:
            bits.append(f"선택지 {'/'.join(map(str, choices))}")
        meta = f" ({', '.join(bits)})" if bits else ""
        sep = " — " if help_text else ""
        lines.append(f"- `--{opt_name}`{meta}{sep}{help_text}")
    return "\n".join(lines)


def _example_opts(options: dict) -> str:
    """대표 옵션 1-2개를 호출 예시에 붙여줌. choices 있는 것 우선."""
    if not options:
        return ""
    for opt_name, spec in options.items():
        if isinstance(spec, dict) and spec.get("choices"):
            return f" [--{opt_name} {spec['choices'][0]}]"
    # 첫 옵션
    first = next(iter(options))
    return f" [--{first} ...]"


def render_skill_md(spec: registry.PromptSpec) -> str:
    """PromptSpec → SKILL.md 본문 문자열."""
    skill_name = f"{SP_PREFIX}{spec.name}"

    desc = spec.description or f"stockprompt 프롬프트 '{spec.name}'"
    if spec.triggers:
        trigger_list = ", ".join(f'"{t}"' for t in spec.triggers)
        desc = f"{desc} 트리거 예: {trigger_list}."

    trigger_block = ""
    if spec.triggers:
        trigger_lines = "\n".join(f'> "{t}"' for t in spec.triggers)
        trigger_block = f"## 사용 예시 (자연어)\n\n{trigger_lines}\n\n"

    return SKILL_TEMPLATE.format(
        skill_name=skill_name,
        description=desc,
        title=spec.description or skill_name,
        prompt_name=spec.name,
        example_opts=_example_opts(spec.options),
        trigger_block=trigger_block,
        options_block=_render_options_block(spec.options),
    )


def _skill_path(skills_dir: Path, name: str) -> Path:
    """sp-<name>/SKILL.md 경로."""
    return skills_dir / f"{SP_PREFIX}{name}" / "SKILL.md"


def sync_one(spec: registry.PromptSpec, skills_dir: Path, *, force: bool = False) -> str:
    """단일 spec → SKILL.md. 반환: 'created' / 'updated' / 'unchanged'."""
    target = _skill_path(skills_dir, spec.name)
    new_body = render_skill_md(spec)

    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(new_body, encoding="utf-8")
        return "created"

    existing = target.read_text(encoding="utf-8")
    if not force and existing == new_body:
        return "unchanged"

    target.write_text(new_body, encoding="utf-8")
    return "updated"


def list_managed(skills_dir: Path) -> list[Path]:
    """sp-* prefix 가진 스킬 폴더 목록 (자동 생성된 것들만)."""
    if not skills_dir.exists():
        return []
    return sorted(
        p for p in skills_dir.iterdir()
        if p.is_dir() and p.name.startswith(SP_PREFIX)
    )


def clean_orphans(skills_dir: Path, valid_names: set[str]) -> list[str]:
    """더 이상 템플릿이 존재하지 않는 sp-* 스킬 폴더 삭제. 삭제된 이름 리스트 반환."""
    import shutil

    removed = []
    for folder in list_managed(skills_dir):
        name = folder.name.removeprefix(SP_PREFIX)
        if name not in valid_names:
            shutil.rmtree(folder)
            removed.append(folder.name)
    return removed


def sync_all(
    template_dir: Path | None = None,
    skills_dir: Path | None = None,
    *,
    force: bool = False,
    clean: bool = True,
) -> SyncReport:
    """모든 PromptSpec → SKILL.md.

    Args:
        template_dir: 기본은 registry.TEMPLATE_DIR
        skills_dir: 기본은 프로젝트의 .claude/skills/
        force: mtime 무시하고 전부 다시 씀
        clean: True면 고아 sp-* 폴더 삭제
    """
    template_dir = template_dir or registry.TEMPLATE_DIR
    skills_dir = skills_dir or PROJECT_SKILLS_DIR

    specs = registry.discover(template_dir)

    report = SyncReport()
    for spec in specs:
        action = sync_one(spec, skills_dir, force=force)
        getattr(report, action).append(spec.name)

    if clean:
        valid = {s.name for s in specs}
        report.removed = clean_orphans(skills_dir, valid)

    return report
