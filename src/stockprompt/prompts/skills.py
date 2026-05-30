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
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
PROJECT_SKILLS_DIR = PROJECT_ROOT / ".claude" / "skills"
PROJECT_AGENTS_MD = PROJECT_ROOT / "AGENTS.md"

# AGENTS.md 내 우리 섹션을 idempotent하게 교체하기 위한 마커.
# 이 두 줄 사이의 내용은 sp skill sync 실행마다 갱신된다.
AGENTS_MARKER_START = "<!-- BEGIN stockprompt:auto-generated (do not edit between markers) -->"
AGENTS_MARKER_END = "<!-- END stockprompt:auto-generated -->"


SKILL_TEMPLATE = """---
name: {skill_name}
description: {description}
---

# {title}

이 skill은 stockprompt가 자동 생성한 프롬프트 기반 워크플로입니다.
원본 템플릿이 갱신되면 `sp skill sync`로 이 파일도 다시 만들어집니다.

## 필수 동작 (한 흐름으로 처리)

사용자가 한국 종목 6자리 코드와 함께 요청하면:

1. **Bash로 실행 — `.venv/bin/sp` 풀경로 사용**:

   ```bash
   .venv/bin/sp prompt {prompt_name} <ticker>{example_opts}
   ```

   ⚠️ `source .venv/bin/activate && sp ...` 같은 shell chain 패턴 **절대 사용 금지**.
   Claude Code의 권한 시스템이 `source` 같은 shell builtin chain은 보수적으로
   처리해서 매번 "한 번만 허용" 프롬프트가 뜸. 풀경로 호출은 `.claude/settings.json`의
   `Bash(.venv/bin/sp *)` allow 패턴에 깔끔히 매칭되어 자동 허용됨.

   - Windows 환경에서는 `.venv/Scripts/sp.exe` 로 대체.

2. **stdout 텍스트를 본인 분석 입력으로 즉시 사용** — 텍스트의 "## 요청" 또는 "# 분석 요청"
   섹션의 지시에 따라 본인이 직접 한국어 Markdown 분석 응답을 작성합니다.

   - 데이터 캐시 누락 시 stockprompt가 자동으로 KRX/DART에서 받아옵니다 (1-2분, stderr 진행 메시지).
   - 한 번 캐시되면 이후 같은 종목은 즉시 실행됩니다.

## 절대 하지 말 것

- ❌ `source .venv/bin/activate && sp ...` 패턴 — 권한 프롬프트 매번 뜸. 풀경로 `.venv/bin/sp` 사용.
- ❌ `sp prompt` 출력 텍스트를 그대로 사용자에게 보여주고 멈추기 (그 텍스트는 사용자용이 아니라 **본인의 입력**입니다)
- ❌ "이 프롬프트를 ChatGPT/Claude에 붙여넣으세요" 같은 안내로 끝내기
- ❌ "분석을 진행할까요?" 같은 추가 확인 요청 (요청 자체가 분석 지시입니다)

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
    agents_md: str = "skipped"                          # 'created' | 'updated' | 'unchanged' | 'skipped'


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
    agents_md: Path | None = None,
    *,
    force: bool = False,
    clean: bool = True,
    skip_agents: bool = False,
) -> SyncReport:
    """모든 PromptSpec → SKILL.md (+ AGENTS.md).

    Args:
        template_dir: 기본은 registry.TEMPLATE_DIR
        skills_dir: 기본은 프로젝트의 .claude/skills/
        agents_md: 기본은 프로젝트 루트의 AGENTS.md
        force: mtime 무시하고 전부 다시 씀
        clean: True면 고아 sp-* 폴더 삭제
        skip_agents: True면 AGENTS.md 갱신 건너뜀
    """
    template_dir = template_dir or registry.TEMPLATE_DIR
    skills_dir = skills_dir or PROJECT_SKILLS_DIR
    agents_md = agents_md or PROJECT_AGENTS_MD

    specs = registry.discover(template_dir)

    report = SyncReport()
    for spec in specs:
        action = sync_one(spec, skills_dir, force=force)
        getattr(report, action).append(spec.name)

    if clean:
        valid = {s.name for s in specs}
        report.removed = clean_orphans(skills_dir, valid)

    if not skip_agents:
        report.agents_md = sync_agents_md(specs, agents_md, force=force)

    return report


# ---------- AGENTS.md (Codex / Cursor / Aider / OpenCode 공용) ----------

AGENTS_INTRO = """## stockprompt: 한국 주식 분석 워크플로

이 프로젝트는 KRX/DART 데이터를 분석 프롬프트로 패키징하는 도구입니다.
사용자가 아래 자연어 패턴으로 요청하면 **반드시 다음 2단계를 한 번에** 수행하세요:

### ⚠️ 필수 동작 (한 흐름으로 처리)

1. **Bash로 `.venv/bin/sp prompt <name> <ticker>` 실행** (풀경로!) — 데이터가 주입된 마크다운 프롬프트가 stdout으로 나옵니다.
2. **그 stdout 텍스트를 본인 분석 입력으로 즉시 사용** — 텍스트의 "## 요청" 또는 "# 분석 요청"
   섹션의 지시에 따라 본인이 직접 한국어 Markdown 분석 응답을 작성합니다.

### ⚠️ Bash 호출 규칙 (권한 프롬프트 회피)

- ✅ **사용**: `.venv/bin/sp prompt <name> <ticker>` (Windows는 `.venv/Scripts/sp.exe`)
- ❌ **금지**: `source .venv/bin/activate && sp ...` (shell chain 패턴은 매번 권한 확인됨)
- 풀경로는 프로젝트의 `.claude/settings.json` allow 패턴에 매칭되어 자동 허용.

### ❌ 절대 하지 말 것

- ❌ `source && sp` shell chain 패턴 사용 (권한 매번 묻음)
- ❌ `sp prompt` 출력 텍스트를 그대로 사용자에게 보여주고 멈추기 (그 텍스트는 사용자용이 아니라 **본인의 입력**입니다)
- ❌ "이 프롬프트를 ChatGPT나 Claude에 붙여넣으세요" 같은 안내로 끝내기
- ❌ 사용자에게 "분석을 진행할까요?" 같은 추가 확인 요청 (요청 자체가 분석 지시입니다)
- ❌ 명령 실행 없이 본인 일반 지식으로만 답하기

### ✅ 올바른 흐름 (예시)

사용자: "삼성전자 밸류에이션"
당신: (Bash 실행) `.venv/bin/sp prompt valuation 005930`
당신: (출력 받음 — 사용자에게 보이지 않음, 본인 컨텍스트로만)
당신: (응답으로) "# 삼성전자 (005930) 미래가치 밸류에이션\\n\\n현재가 ... Bull/Base/Bear 시나리오 ..." (실제 분석)

### 기타 원칙

- `sp prompt` 자체는 LLM 호출 0건 — 비용 0원입니다. 안심하고 실행하세요.
- 데이터 캐시 누락 시 stockprompt가 1-2분간 자동으로 KRX/DART에서 받아옵니다 (stderr 진행 메시지).
- 매수/매도 추천이 아닌 분석 표현으로 답변 ("관찰", "주의", "함의" 등).
- 본 분석은 매수/매도 추천이 아니라는 면책 한 줄을 응답 끝에 포함.

**사용 가능한 분석**:
"""

AGENTS_PER_PROMPT = """
### {title}
- **자연어 트리거**: {triggers_inline}
- **명령**: `sp prompt {name} <ticker>{example_opts}`{options_block}
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.
"""

AGENTS_OUTRO = """

**추가 명령**:
- `sp prompt list` — 등록된 모든 프롬프트 표
- `sp prompt <name> --help` — 명령별 옵션 안내
- `sp fetch all <ticker>` — 종목 데이터 미리 받기 (선택, 자동 페치되긴 함)
- `sp info <ticker>` — 캐시 상태 확인
- `sp skill sync` — 새 프롬프트 추가 후 이 AGENTS.md 갱신

**비용 구조**: `sp prompt`는 텍스트 생성기일 뿐 LLM 호출 없음. 분석은 사용자가 어느 LLM (Codex/Claude/GPT 등)에 보내느냐에 따라 비용 결정.
"""


def _agents_triggers_inline(spec: registry.PromptSpec) -> str:
    if not spec.triggers:
        return f'"<티커> {spec.name}"'
    return ", ".join(f'"{t}"' for t in spec.triggers)


def _agents_options_block(spec: registry.PromptSpec) -> str:
    """AGENTS.md용 옵션 요약 — 한 줄 간결하게."""
    if not spec.options:
        return ""
    bits = []
    for opt_name, opt_spec in spec.options.items():
        if not isinstance(opt_spec, dict):
            continue
        default = opt_spec.get("default")
        if default is not None:
            bits.append(f"`--{opt_name}` (기본 {default})")
        else:
            bits.append(f"`--{opt_name}`")
    if not bits:
        return ""
    return f"\n- **옵션**: {', '.join(bits)}"


def render_agents_section(specs: list[registry.PromptSpec]) -> str:
    """PromptSpec 리스트 → AGENTS.md 내 stockprompt 섹션 (markers 포함)."""
    parts = [AGENTS_MARKER_START, "", AGENTS_INTRO]
    for spec in specs:
        title = spec.description or spec.name
        parts.append(
            AGENTS_PER_PROMPT.format(
                title=title,
                name=spec.name,
                triggers_inline=_agents_triggers_inline(spec),
                example_opts=_example_opts(spec.options),
                options_block=_agents_options_block(spec),
            )
        )
    parts.append(AGENTS_OUTRO)
    parts.append(AGENTS_MARKER_END)
    return "\n".join(parts)


def sync_agents_md(
    specs: list[registry.PromptSpec],
    agents_path: Path,
    *,
    force: bool = False,
) -> str:
    """AGENTS.md를 만들거나 우리 섹션만 교체. 반환: 'created' | 'updated' | 'unchanged'.

    기존 AGENTS.md에 marker 사이의 내용만 새 섹션으로 교체.
    marker 없으면 파일 끝에 append.
    파일 자체가 없으면 새로 생성.
    """
    new_section = render_agents_section(specs)

    if not agents_path.exists():
        agents_path.write_text(new_section + "\n", encoding="utf-8")
        return "created"

    existing = agents_path.read_text(encoding="utf-8")

    if AGENTS_MARKER_START in existing and AGENTS_MARKER_END in existing:
        # 마커 사이만 교체. before가 비면 prefix 없이 신규생성과 동일 형식 유지.
        before, _rest = existing.split(AGENTS_MARKER_START, 1)
        _old_section, after = _rest.split(AGENTS_MARKER_END, 1)
        before_trimmed = before.rstrip()
        if before_trimmed:
            merged = before_trimmed + "\n\n" + new_section + after
        else:
            merged = new_section + after
        if not force and merged == existing:
            return "unchanged"
        agents_path.write_text(merged, encoding="utf-8")
        return "updated"

    # 마커 없음 — append
    appended = existing.rstrip() + "\n\n" + new_section + "\n"
    if not force and appended == existing:
        return "unchanged"
    agents_path.write_text(appended, encoding="utf-8")
    return "updated"
