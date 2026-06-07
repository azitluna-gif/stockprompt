"""skills.py 단위 테스트 — SKILL.md 생성/갱신/고아 정리.

임시 디렉토리에서 동작하므로 실제 .claude/skills/ 는 건드리지 않음.
"""

from __future__ import annotations

from pathlib import Path

from stockprompt.prompts import registry, skills


def _write_template(dir_: Path, name: str, content: str) -> Path:
    p = dir_ / name
    p.write_text(content, encoding="utf-8")
    return p


def _basic_template(triggers: list[str] | None = None) -> str:
    trigger_lines = ""
    if triggers is not None:
        trigger_lines = "triggers:\n" + "\n".join(f'  - "{t}"' for t in triggers) + "\n"
    return (
        "---\n"
        "description: 테스트 프롬프트\n"
        f"{trigger_lines}"
        "needs: [ticker_meta]\n"
        "options:\n"
        "  fs-div: { default: CFS, choices: [CFS, OFS] }\n"
        "---\n"
        "본문 {{ ticker }}\n"
    )


class TestRenderSkillMd:
    def test_minimal(self, tmp_path: Path):
        _write_template(tmp_path, "alpha.md.j2", _basic_template())
        specs = registry.discover(tmp_path)
        assert len(specs) == 1
        md = skills.render_skill_md(specs[0])
        assert "name: sp-alpha" in md
        assert "테스트 프롬프트" in md
        assert "sp prompt alpha <ticker>" in md
        assert "--fs-div" in md
        assert "기본 CFS" in md

    def test_with_triggers(self, tmp_path: Path):
        _write_template(tmp_path, "beta.md.j2",
                        _basic_template(triggers=["삼성전자 분석", "<티커> 평가"]))
        spec = registry.discover(tmp_path)[0]
        md = skills.render_skill_md(spec)
        # description에 트리거 합쳐짐
        assert "트리거 예:" in md
        assert "삼성전자 분석" in md
        # 사용 예시 섹션
        assert "사용 예시 (자연어)" in md

    def test_no_options(self, tmp_path: Path):
        _write_template(tmp_path, "gamma.md.j2",
                        "---\n"
                        "description: 옵션 없는 프롬프트\n"
                        "needs: [ticker_meta]\n"
                        "---\n"
                        "본문\n")
        spec = registry.discover(tmp_path)[0]
        md = skills.render_skill_md(spec)
        assert "(옵션 없음)" in md


class TestSyncOne:
    def test_creates_then_unchanged(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        skills_dir = tmp_path / "skills"
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        spec = registry.discover(template_dir)[0]

        assert skills.sync_one(spec, skills_dir) == "created"
        assert (skills_dir / "sp-alpha" / "SKILL.md").exists()

        # 두 번째 호출은 unchanged
        assert skills.sync_one(spec, skills_dir) == "unchanged"

    def test_updates_when_content_differs(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        skills_dir = tmp_path / "skills"
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        spec = registry.discover(template_dir)[0]
        skills.sync_one(spec, skills_dir)

        # SKILL.md를 임의로 손상 → 다시 sync하면 updated
        (skills_dir / "sp-alpha" / "SKILL.md").write_text("manual edit\n")
        assert skills.sync_one(spec, skills_dir) == "updated"
        assert "name: sp-alpha" in (skills_dir / "sp-alpha" / "SKILL.md").read_text()

    def test_force_rewrites_even_when_same(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        skills_dir = tmp_path / "skills"
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        spec = registry.discover(template_dir)[0]
        skills.sync_one(spec, skills_dir)

        assert skills.sync_one(spec, skills_dir, force=True) == "updated"


class TestSyncAll:
    def test_creates_skip_clean(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        skills_dir = tmp_path / "skills"
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        _write_template(template_dir, "beta.md.j2", _basic_template())

        # skip_agents=True: 실제 프로젝트의 AGENTS.md 건드리지 않게 격리
        rep = skills.sync_all(template_dir, skills_dir, skip_agents=True, skip_catalog=True)
        assert sorted(rep.created) == ["alpha", "beta"]
        assert (skills_dir / "sp-alpha" / "SKILL.md").exists()
        assert (skills_dir / "sp-beta" / "SKILL.md").exists()

    def test_orphan_cleanup(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        skills_dir = tmp_path / "skills"
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        _write_template(template_dir, "beta.md.j2", _basic_template())
        skills.sync_all(template_dir, skills_dir, skip_agents=True, skip_catalog=True)

        # alpha 템플릿 제거 → 다음 sync 때 sp-alpha 폴더가 고아로 정리되어야
        (template_dir / "alpha.md.j2").unlink()
        rep = skills.sync_all(template_dir, skills_dir, clean=True, skip_agents=True, skip_catalog=True)
        assert "sp-alpha" in rep.removed
        assert not (skills_dir / "sp-alpha").exists()
        assert (skills_dir / "sp-beta").exists()

    def test_preserves_non_sp_skills(self, tmp_path: Path):
        """sp- prefix 없는 기존 skill 폴더는 절대 손대지 않아야."""
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        skills_dir = tmp_path / "skills"
        (skills_dir / "weekly-screening").mkdir(parents=True)
        (skills_dir / "weekly-screening" / "SKILL.md").write_text("legacy\n")

        _write_template(template_dir, "alpha.md.j2", _basic_template())
        skills.sync_all(template_dir, skills_dir, clean=True, skip_agents=True, skip_catalog=True)

        # 기존 skill 그대로
        assert (skills_dir / "weekly-screening" / "SKILL.md").read_text() == "legacy\n"

    def test_clean_orphans_only_sp_prefix(self, tmp_path: Path):
        skills_dir = tmp_path / "skills"
        (skills_dir / "sp-foo").mkdir(parents=True)
        (skills_dir / "legacy-bar").mkdir(parents=True)

        removed = skills.clean_orphans(skills_dir, valid_names=set())
        assert removed == ["sp-foo"]
        assert not (skills_dir / "sp-foo").exists()
        assert (skills_dir / "legacy-bar").exists()


class TestListManaged:
    def test_filters_by_prefix(self, tmp_path: Path):
        (tmp_path / "sp-foo").mkdir()
        (tmp_path / "sp-bar").mkdir()
        (tmp_path / "other").mkdir()
        names = [p.name for p in skills.list_managed(tmp_path)]
        assert names == ["sp-bar", "sp-foo"]


class TestAgentsMd:
    def test_creates_new_file(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        agents_path = tmp_path / "AGENTS.md"
        _write_template(template_dir, "alpha.md.j2",
                        _basic_template(triggers=["<티커> 알파"]))
        specs = registry.discover(template_dir)

        result = skills.sync_agents_md(specs, agents_path)
        assert result == "created"
        body = agents_path.read_text()
        assert skills.AGENTS_MARKER_START in body
        assert skills.AGENTS_MARKER_END in body
        assert "sp prompt alpha <ticker>" in body
        assert "<티커> 알파" in body

    def test_replaces_between_markers(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        agents_path = tmp_path / "AGENTS.md"
        # 기존 AGENTS.md에 사람이 쓴 내용 + 우리 섹션
        agents_path.write_text(
            "# My project notes\n\n사람이 쓴 내용\n\n"
            + skills.AGENTS_MARKER_START + "\n"
            + "OLD AUTO CONTENT\n"
            + skills.AGENTS_MARKER_END + "\n"
            + "\n## 그 외 사람이 쓴 섹션\n"
        )
        _write_template(template_dir, "alpha.md.j2",
                        _basic_template(triggers=["<티커> 알파"]))
        specs = registry.discover(template_dir)
        result = skills.sync_agents_md(specs, agents_path)
        assert result == "updated"
        body = agents_path.read_text()
        # 사람이 쓴 부분 보존
        assert "사람이 쓴 내용" in body
        assert "그 외 사람이 쓴 섹션" in body
        # 우리 섹션 교체
        assert "OLD AUTO CONTENT" not in body
        assert "sp prompt alpha <ticker>" in body

    def test_appends_when_no_markers(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        agents_path = tmp_path / "AGENTS.md"
        agents_path.write_text("# Existing project AGENTS\n\n프로젝트 노트\n")
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        specs = registry.discover(template_dir)
        result = skills.sync_agents_md(specs, agents_path)
        assert result == "updated"
        body = agents_path.read_text()
        assert "프로젝트 노트" in body  # 기존 내용 보존
        assert skills.AGENTS_MARKER_START in body  # 우리 섹션 append

    def test_unchanged_when_identical(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        agents_path = tmp_path / "AGENTS.md"
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        specs = registry.discover(template_dir)
        skills.sync_agents_md(specs, agents_path)
        # 두 번째 호출은 unchanged
        assert skills.sync_agents_md(specs, agents_path) == "unchanged"

    def test_sync_all_handles_agents_md(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        skills_dir = tmp_path / "skills"
        agents_path = tmp_path / "AGENTS.md"
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        # skip_catalog=True: 실제 프로젝트의 PROMPTS.md 건드리지 않게 격리
        rep = skills.sync_all(template_dir, skills_dir, agents_path,
                              skip_catalog=True)
        assert rep.agents_md == "created"
        assert agents_path.exists()

    def test_skip_agents_flag(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        skills_dir = tmp_path / "skills"
        agents_path = tmp_path / "AGENTS.md"
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        rep = skills.sync_all(template_dir, skills_dir, agents_path,
                              skip_agents=True, skip_catalog=True)
        assert rep.agents_md == "skipped"
        assert not agents_path.exists()


class TestPromptsMd:
    """PROMPTS.md (사람용 카탈로그) 자동 생성."""

    def test_render_basic(self, tmp_path: Path):
        _write_template(tmp_path, "alpha.md.j2",
                        _basic_template(triggers=["<티커> 알파 분석"]))
        specs = registry.discover(tmp_path)
        md = skills.render_prompts_md(specs)
        assert "stockprompt 프롬프트 카탈로그" in md
        assert "**현재 등록된 프롬프트**: 1개" in md
        assert "한눈에 보기" in md
        assert "`alpha`" in md
        assert "<티커> 알파 분석" in md
        assert "sp prompt alpha" in md
        # 마커 포함
        assert skills.PROMPTS_MD_MARKER_START in md
        assert skills.PROMPTS_MD_MARKER_END in md

    def test_creates_new_file(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        prompts_path = tmp_path / "PROMPTS.md"
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        specs = registry.discover(template_dir)
        result = skills.sync_prompts_md(specs, prompts_path)
        assert result == "created"
        body = prompts_path.read_text()
        assert "`alpha`" in body

    def test_replaces_between_markers(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        prompts_path = tmp_path / "PROMPTS.md"
        # 사람이 위에 추가 메모 적은 경우
        prompts_path.write_text(
            "# 우리 팀 메모\n\n중요한 내용\n\n"
            + skills.PROMPTS_MD_MARKER_START + "\n"
            + "OLD CATALOG\n"
            + skills.PROMPTS_MD_MARKER_END + "\n"
        )
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        specs = registry.discover(template_dir)
        result = skills.sync_prompts_md(specs, prompts_path)
        assert result == "updated"
        body = prompts_path.read_text()
        # 사람이 쓴 부분 보존
        assert "우리 팀 메모" in body
        assert "중요한 내용" in body
        # 카탈로그 교체
        assert "OLD CATALOG" not in body
        assert "`alpha`" in body

    def test_unchanged_when_identical(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        prompts_path = tmp_path / "PROMPTS.md"
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        specs = registry.discover(template_dir)
        skills.sync_prompts_md(specs, prompts_path)
        # 두 번째 호출은 unchanged
        assert skills.sync_prompts_md(specs, prompts_path) == "unchanged"

    def test_sync_all_handles_prompts_md(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        skills_dir = tmp_path / "skills"
        agents_path = tmp_path / "AGENTS.md"
        prompts_path = tmp_path / "PROMPTS.md"
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        rep = skills.sync_all(template_dir, skills_dir, agents_path, prompts_path)
        assert rep.prompts_md == "created"
        assert prompts_path.exists()

    def test_skip_catalog_flag(self, tmp_path: Path):
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        skills_dir = tmp_path / "skills"
        agents_path = tmp_path / "AGENTS.md"
        prompts_path = tmp_path / "PROMPTS.md"
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        rep = skills.sync_all(template_dir, skills_dir, agents_path, prompts_path,
                              skip_agents=True, skip_catalog=True)
        assert rep.prompts_md == "skipped"
        assert not prompts_path.exists()


class TestHandwrittenSkillsDiscovery:
    """손글씨 skill 카탈로그 자동 발견 (AGENTS.md용)."""

    def _make_handwritten(self, skills_dir: Path, name: str, desc: str) -> Path:
        folder = skills_dir / name
        folder.mkdir(parents=True)
        skill_md = folder / "SKILL.md"
        skill_md.write_text(
            f"---\nname: {name}\ndescription: {desc}\n---\n\n# {name}\n본문.\n",
            encoding="utf-8",
        )
        return skill_md

    def test_skips_sp_prefix(self, tmp_path: Path):
        self._make_handwritten(tmp_path, "sp-auto-generated", "test desc")
        self._make_handwritten(tmp_path, "my-skill", "내 skill 트리거 예: \"테스트\"")
        items = skills.discover_handwritten_skills(tmp_path)
        assert [s.name for s in items] == ["my-skill"]

    def test_extracts_triggers_from_trigger_pattern(self, tmp_path: Path):
        self._make_handwritten(
            tmp_path, "alpha-skill",
            'alpha skill 설명. 트리거 예: "트리거1", "트리거2", "트리거3".',
        )
        items = skills.discover_handwritten_skills(tmp_path)
        assert items[0].triggers == ["트리거1", "트리거2", "트리거3"]

    def test_extracts_triggers_from_natural_language_pattern(self, tmp_path: Path):
        # share-prompt 스타일
        self._make_handwritten(
            tmp_path, "share-x",
            '공유한다. 자연어 "공유해줘", "푸시해" 한 줄로 처리.',
        )
        items = skills.discover_handwritten_skills(tmp_path)
        assert "공유해줘" in items[0].triggers

    def test_yaml_parse_safe(self, tmp_path: Path):
        """description 안에 ': \"' 패턴이 있어도 (YAML 파싱 실패해도) 추출 OK."""
        # 실제 케이스 — 한 줄 description 안에 콜론과 따옴표 섞임
        self._make_handwritten(
            tmp_path, "bad-yaml",
            '복잡한 설명. 트리거 예: "삼성전자: 분석", "다른: 패턴".',
        )
        items = skills.discover_handwritten_skills(tmp_path)
        assert len(items) == 1
        assert items[0].name == "bad-yaml"

    def test_agents_md_includes_handwritten(self, tmp_path: Path):
        """sync_agents_md가 손글씨 skill도 포함."""
        template_dir = tmp_path / "templates"
        template_dir.mkdir()
        skills_dir = tmp_path / "skills"
        agents_path = tmp_path / "AGENTS.md"
        _write_template(template_dir, "alpha.md.j2", _basic_template())
        self._make_handwritten(
            skills_dir, "my-skill",
            "내 skill. 트리거 예: \"내 트리거\".",
        )
        specs = registry.discover(template_dir)
        skills.sync_agents_md(specs, agents_path, skills_dir=skills_dir)
        body = agents_path.read_text()
        # 자동 생성 sp prompt 섹션
        assert "sp prompt alpha" in body
        # 손글씨 skill 섹션
        assert "추가 자연어 워크플로" in body
        assert "my-skill" in body
        assert "내 트리거" in body
