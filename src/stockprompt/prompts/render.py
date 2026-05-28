"""Jinja2 environment + template loader for stockprompt prompts.

Two public entry points:
- `render_prompt(kind, **ctx)` — loads `<kind>.md.j2`, strips frontmatter,
  renders body. Convenience wrapper.
- `render_body(body, **ctx)` — renders a raw Jinja2 string. Used by the
  registry after it has already parsed the frontmatter.

Both share the same Jinja2 Environment, so `{% import '_macros.j2' as m %}`
and other partials work from either path.
"""

from __future__ import annotations

from functools import lru_cache

import pandas as pd
from jinja2 import Environment, PackageLoader, StrictUndefined


def fmt_num(v) -> str:
    """억/조 단위 한국식 큰 수 포맷. 1조 이상 '조', 1억 이상 '억', 나머지 콤마."""
    if v is None:
        return "-"
    try:
        if pd.isna(v):
            return "-"
    except (TypeError, ValueError):
        pass
    v = float(v)
    if abs(v) >= 1e12:
        return f"{v/1e12:.2f}조"
    if abs(v) >= 1e8:
        return f"{v/1e8:.1f}억"
    return f"{v:,.0f}"


def fmt_pct(v) -> str:
    """소수 비율(0.123)을 '12.30%'로. None/NaN은 '-'."""
    if v is None:
        return "-"
    try:
        if pd.isna(v):
            return "-"
    except (TypeError, ValueError):
        pass
    return f"{float(v)*100:.2f}%"


def fmt_price(v) -> str:
    """원 단위 가격 — 정수 + 콤마."""
    if v is None:
        return "-"
    try:
        if pd.isna(v):
            return "-"
    except (TypeError, ValueError):
        pass
    return f"{int(round(float(v))):,}원"


def fmt_mult(v) -> str:
    """멀티플 배수 — '14.50x' 또는 '-'. PER/PBR/PSR 표시에 사용."""
    if v is None:
        return "-"
    try:
        if pd.isna(v):
            return "-"
    except (TypeError, ValueError):
        pass
    return f"{float(v):.2f}x"


@lru_cache(maxsize=1)
def _env() -> Environment:
    env = Environment(
        loader=PackageLoader("stockprompt", "prompts/templates"),
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
        undefined=StrictUndefined,
    )
    env.filters["fmt_num"] = fmt_num
    env.filters["fmt_pct"] = fmt_pct
    env.filters["fmt_price"] = fmt_price
    env.filters["fmt_mult"] = fmt_mult
    return env


def render_body(body: str, **ctx) -> str:
    """Jinja2 본문 문자열을 직접 렌더링 (frontmatter는 이미 분리됐다고 가정)."""
    return _env().from_string(body).render(**ctx)


def render_prompt(kind: str, **ctx) -> str:
    """Render `<kind>.md.j2` — frontmatter가 있으면 떼어내고 본문만 렌더.

    호환성용 진입점. 새 코드는 registry 경유가 정석.
    """
    from stockprompt.prompts import _frontmatter

    template_source = _env().loader.get_source(_env(), f"{kind}.md.j2")[0]
    _meta, body = _frontmatter.split(template_source, source=f"{kind}.md.j2")
    return render_body(body, **ctx)
