"""Registry + frontmatter + dynamic Click command tests.

Discovery and command synthesis use a temp template dir so we don't depend on
the actual valuation/trend templates (which would require DB cache).
"""

from __future__ import annotations

from pathlib import Path

import click
import pytest
from click.testing import CliRunner

from stockprompt.prompts import _frontmatter, registry


# ---------- frontmatter ----------

class TestFrontmatter:
    def test_split_basic(self):
        text = """---
description: hello
needs: [a, b]
---
본문 시작
"""
        meta, body = _frontmatter.split(text)
        assert meta == {"description": "hello", "needs": ["a", "b"]}
        assert body == "본문 시작\n"

    def test_no_frontmatter(self):
        meta, body = _frontmatter.split("그냥 본문")
        assert meta == {}
        assert body == "그냥 본문"

    def test_missing_closing(self):
        with pytest.raises(_frontmatter.FrontmatterError, match="closing"):
            _frontmatter.split("---\ndescription: oops\n본문")

    def test_non_dict_yaml(self):
        with pytest.raises(_frontmatter.FrontmatterError, match="mapping"):
            _frontmatter.split("---\n- 리스트는 안됨\n---\n본문")

    def test_invalid_yaml(self):
        with pytest.raises(_frontmatter.FrontmatterError, match="invalid YAML"):
            _frontmatter.split("---\nkey: [unclosed\n---\n본문")


# ---------- discovery ----------

def _write_template(dir_: Path, name: str, content: str) -> Path:
    p = dir_ / name
    p.write_text(content, encoding="utf-8")
    return p


def test_discover_skips_partials_and_drafts(tmp_path: Path):
    _write_template(tmp_path, "_macros.md.j2", "{# partial #}")
    _write_template(tmp_path, "no_frontmatter.md.j2", "그냥 본문")
    _write_template(tmp_path, "draft_only.md.j2",
                    "---\ndescription: WIP\ndraft: true\n---\n본문")
    _write_template(
        tmp_path, "good.md.j2",
        "---\ndescription: 정상\nneeds: []\n---\n안녕 {{ name }}"
    )
    specs = registry.discover(tmp_path)
    assert [s.name for s in specs] == ["good"]
    assert specs[0].description == "정상"


def test_discover_with_options(tmp_path: Path):
    _write_template(
        tmp_path, "myprompt.md.j2",
        "---\n"
        "description: 테스트\n"
        "needs: []\n"
        "options:\n"
        "  count: { default: 5, type: int }\n"
        "  verbose: { flag: true }\n"
        "  mode: { default: A, choices: [A, B] }\n"
        "---\n"
        "n={{ count }} v={{ verbose }} mode={{ mode }}\n"
    )
    specs = registry.discover(tmp_path)
    assert len(specs) == 1
    assert specs[0].options == {
        "count": {"default": 5, "type": "int"},
        "verbose": {"flag": True},
        "mode": {"default": "A", "choices": ["A", "B"]},
    }


# ---------- dynamic Click commands ----------

def test_register_all_creates_command(tmp_path: Path):
    """No-ticker template (needs is empty) → no positional ticker arg."""
    _write_template(
        tmp_path, "hello.md.j2",
        "---\n"
        "description: 인사\n"
        "needs: []\n"
        "options:\n"
        "  count: { default: 3, type: int }\n"
        "---\n"
        "안녕 (n={{ count }})\n"
    )

    @click.group()
    def root():
        pass

    @root.group()
    def prompt():
        pass

    registry.register_all(prompt, template_dir=tmp_path)

    runner = CliRunner()
    res = runner.invoke(root, ["prompt", "hello", "--count", "7"])
    assert res.exit_code == 0, res.output
    assert "안녕 (n=7)" in res.output


def test_register_all_with_ticker_builder(tmp_path: Path):
    """needs에 ticker_meta가 있으면 positional ticker가 자동 추가됨."""
    _write_template(
        tmp_path, "echo.md.j2",
        "---\n"
        "description: 종목 에코\n"
        "needs: [ticker_meta]\n"
        "---\n"
        "ticker={{ ticker }} name={{ name }}\n"
    )

    @click.group()
    def root():
        pass

    @root.group()
    def prompt():
        pass

    registry.register_all(prompt, template_dir=tmp_path)

    runner = CliRunner()
    # ticker 없으면 Click이 거부해야
    res = runner.invoke(root, ["prompt", "echo"])
    assert res.exit_code != 0
    assert "Missing argument" in res.output or "Usage" in res.output

    # ticker 주면 동작 (ticker_meta는 DB 없어도 폴백 동작 — 가짜 종목코드라도)
    # 실제 KRX 호출이 일어날 수 있어 'ZZZ999'로 외부 폴백 거치게 둠
    # 폴백 실패해도 ticker 자체는 ctx에 들어가니 출력에 보임
    res = runner.invoke(root, ["prompt", "echo", "TESTTICKER"])
    # 외부 호출 실패해도 except로 흡수되어 ticker는 출력됨
    assert "ticker=TESTTICKER" in res.output


def test_register_all_invalid_option_spec_skips_only_that_file(tmp_path: Path):
    """한 파일이 깨졌어도 다른 파일은 정상 등록되어야."""
    _write_template(
        tmp_path, "broken.md.j2",
        "---\nneeds: []\noptions:\n  bad: '문자열은 dict 아님'\n---\n본문\n"
    )
    _write_template(
        tmp_path, "ok.md.j2",
        "---\ndescription: 정상\nneeds: []\n---\n정상 본문\n"
    )

    @click.group()
    def root():
        pass

    @root.group()
    def prompt():
        pass

    registered = registry.register_all(prompt, template_dir=tmp_path)
    assert [s.name for s in registered] == ["ok"]


def test_listing(tmp_path: Path):
    _write_template(
        tmp_path, "a.md.j2",
        "---\ndescription: 첫번째\nneeds: []\n---\nA\n"
    )
    _write_template(
        tmp_path, "b.md.j2",
        "---\ndescription: 두번째\nneeds: [ticker_meta]\n---\nB\n"
    )
    specs = registry.listing(tmp_path)
    assert sorted(s.name for s in specs) == ["a", "b"]
    descs = {s.name: s.description for s in specs}
    assert descs["a"] == "첫번째"
    assert descs["b"] == "두번째"


# ---------- builders catalog ----------

def test_builders_catalog_has_expected_names():
    from stockprompt.prompts import builders

    assert set(builders.BUILDERS.keys()) == {
        "ticker_meta", "snapshot", "ratios", "growth",
        "multiples_band", "dcf", "trend_report", "screening_result", "filings",
        "stable_uptrend_screening", "us_market_pulse", "market_adr",
        "market_indices", "kr_overnight_signals", "stop_loss_check",
        "foreign_flow_top",
    }


def test_screening_result_builder_reads_file(tmp_path: Path):
    from stockprompt.prompts import builders

    screen = tmp_path / "weekly.md"
    screen.write_text("# weekly\n\n| 종목 | 값 |\n|---|---|\n| 테스트 | 1 |\n", encoding="utf-8")

    ctx = builders.run(
        ["screening_result"],
        ticker=None,
        opts={
            "screen_file": str(screen),
            "screen_date": "2026-05-29",
            "source_command": "sp screen weekly --save weekly.md",
        },
    )

    assert ctx["screening"]["screen_date"] == "2026-05-29"
    assert "테스트" in ctx["screening"]["content"]
    assert ctx["screening"]["missing_reason"] is None


def test_builders_run_rejects_unknown():
    from stockprompt.prompts import builders

    with pytest.raises(ValueError, match="알 수 없는 builder"):
        builders.run(["totally_made_up"], ticker="005930", opts={})
