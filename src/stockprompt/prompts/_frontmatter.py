"""YAML frontmatter parser for *.md.j2 prompt files.

A prompt file looks like:

    ---
    description: ...
    needs: [snapshot, ratios]
    options:
      wacc: { default: 0.09, type: float }
    ---
    당신은 한국 주식 ...

`split(text)` returns (meta_dict, body_str). If the file has no `---` block,
returns ({}, original_text) — meaning "no frontmatter, this is a partial or
draft".
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


class FrontmatterError(ValueError):
    """Raised when frontmatter exists but is malformed."""


def split(text: str, *, source: str | Path = "<string>") -> tuple[dict[str, Any], str]:
    """Split a text into (frontmatter_dict, body).

    Recognized form: file starts with `---\\n`, has a closing `---\\n` line later.
    Whitespace before the opening `---` is tolerated.

    If no opening `---` is found, returns ({}, text) — caller decides whether
    that means "skip" or "ok".
    """
    stripped = text.lstrip()
    if not stripped.startswith("---"):
        return {}, text

    # Use the *stripped* version's line structure to find the closing marker.
    lines = stripped.splitlines(keepends=True)
    # lines[0] is the opening "---\n"
    closing_idx = None
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            closing_idx = i
            break
    if closing_idx is None:
        raise FrontmatterError(
            f"{source}: opening '---' found but no closing '---' before EOF"
        )

    yaml_block = "".join(lines[1:closing_idx])
    body = "".join(lines[closing_idx + 1 :])
    try:
        meta = yaml.safe_load(yaml_block) or {}
    except yaml.YAMLError as e:
        raise FrontmatterError(f"{source}: invalid YAML in frontmatter — {e}") from e
    if not isinstance(meta, dict):
        raise FrontmatterError(
            f"{source}: frontmatter must be a YAML mapping, got {type(meta).__name__}"
        )
    return meta, body


def read_file(path: Path) -> tuple[dict[str, Any], str]:
    """Convenience: read a file and split it."""
    text = path.read_text(encoding="utf-8")
    return split(text, source=path.name)
