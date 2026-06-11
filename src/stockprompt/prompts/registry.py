"""Convention-based prompt template registry.

Scans `prompts/templates/*.md.j2`, parses YAML frontmatter, and generates a
Click subcommand for each discovered template. Drop a new file in that folder
→ a new `sp prompt <name>` command appears automatically.

Frontmatter spec:
    ---
    description: 한 줄 설명
    needs: [ticker_meta, snapshot, dcf]
    options:
      wacc: { default: 0.09, type: float, help: "WACC" }
      no-sensitivity: { flag: true }
    ---

Files without a frontmatter block, or with `draft: true`, are skipped (useful
for partials like `_macros.j2` or work-in-progress stubs).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import click

from stockprompt.prompts import _frontmatter
from stockprompt.prompts import builders as builders_mod
from stockprompt.prompts.render import render_body


TEMPLATE_DIR = Path(__file__).parent / "templates"


# 어떤 빌더가 어떤 캐시 종류를 필요로 하는지 — auto-fetch 판단에 사용.
_BUILDER_DATA_NEEDS: dict[str, set[str]] = {
    "ticker_meta":    set(),  # DB 없으면 KRX adapter 폴백 — 강제 fetch 불필요
    "snapshot":       {"prices", "financials", "shares"},
    "ratios":         {"financials", "shares"},
    "growth":         {"financials"},
    "multiples_band": {"financials", "shares", "prices"},
    "dcf":            {"financials", "shares", "prices"},
    "trend_report":   set(),  # KRX live, 캐시 불필요
    "screening_result": set(), # 파일 입력 기반, 캐시 불필요
    "filings":        set(),  # DART live, 캐시 불필요
    "news":           set(),  # 네이버 검색 API live, 캐시 불필요
    "price_move":     {"prices"},  # 최근 수익률 계산 — prices 캐시 필요
    "news_market":    set(),  # 네이버 검색 API live, 캐시 불필요
    "global_macro_news": set(),  # yfinance live, 캐시 불필요
    "stable_uptrend_screening": set(),  # KRX live, 캐시 불필요
    "us_market_pulse": set(),  # yfinance live, 캐시 불필요
    "kr_overnight_signals": set(),  # yfinance live (^KS200, EWY, USD/KRW)
    "stop_loss_check": set(),  # KRX live (종목 + 인덱스 일봉)
    "foreign_flow_top": set(),  # KRX live (투자자별 누적 순매수)
    "us_yield_curve": set(),  # yfinance live (^IRX, ^FVX, ^TNX, ^TYX)
}

# 가격 데이터 freshness 임계치 (일). 0이면 캐시 마지막일이 오늘이 아닐 때마다 갱신 시도.
# 휴일에는 KRX가 새 데이터 없어 캐시 변동 없지만 fetch는 1초 안 걸림.
PRICES_MAX_STALE_DAYS = 0


def _has_cached_data(ticker: str, kind: str) -> bool:
    """캐시에 ticker의 데이터가 충분히 있는지 확인."""
    from stockprompt.storage import cache
    from stockprompt.storage.db import connection

    if kind == "tickers":
        with connection() as conn:
            row = conn.execute(
                "SELECT name FROM tickers WHERE ticker = ?", (ticker,)
            ).fetchone()
        return bool(row and row["name"])
    if kind == "financials":
        with connection() as conn:
            row = conn.execute(
                "SELECT COUNT(DISTINCT bsns_year) AS n FROM financials "
                "WHERE ticker = ? AND reprt_code = '11011'",
                (ticker,),
            ).fetchone()
        return bool(row and row["n"] and row["n"] >= 2)
    if kind == "shares":
        with connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM shares_outstanding WHERE ticker = ?", (ticker,)
            ).fetchone()
        return bool(row and row["n"])
    if kind == "prices":
        df = cache.load("prices", ticker)
        return df is not None and len(df) >= 60
    return True


def _is_prices_stale(ticker: str, max_days: int = PRICES_MAX_STALE_DAYS) -> bool:
    """prices 캐시 마지막 거래일이 max_days 이상 오래됐는지."""
    from datetime import date as _d, timedelta as _td

    from stockprompt.storage import cache
    df = cache.load("prices", ticker)
    if df is None or df.empty:
        return True  # no data → effectively stale, will be filled by missing-check
    latest = df.index[-1].date()
    return (_d.today() - latest).days > max_days


def _refresh_prices(ticker: str) -> None:
    """prices 캐시를 최신화 (DB·KRX 양쪽). stderr에 진행 알림."""
    click.echo(f"ℹ️  {ticker}: 가격 캐시 오래됨 — 최신 시세 페치 중...", err=True)
    try:
        from stockprompt.services import ingest
        n = ingest.ingest_prices(ticker)
        click.echo(f"✓ {ticker} 가격 캐시 갱신 (+{n}행)", err=True)
    except Exception as e:  # noqa: BLE001
        click.echo(
            f"⚠️  {ticker} 가격 갱신 실패 ({type(e).__name__}: {str(e)[:80]}) — "
            "캐시된 데이터로 계속 진행", err=True,
        )


def _auto_fetch_if_missing(ticker: str, needs: list[str]) -> None:
    """프롬프트 실행 직전에 캐시 충분 여부 확인. 부족하면 `sp fetch all` 자동 호출.

    `needs:`에 나열된 각 빌더가 요구하는 캐시 종류를 합집합으로 모은 뒤
    하나라도 누락이면 ingest_all 한 번 호출. 이미 다 있으면 즉시 skip.

    추가로 prices 캐시가 PRICES_MAX_STALE_DAYS 이상 오래됐으면 강제 갱신
    (전체 ingest_all 아니라 가격만 — 빠르게).

    진행 상황은 stderr로 출력 → stdout(프롬프트 텍스트)을 파이프로 쓸 때 깨끗.
    """
    required: set[str] = set()
    for n in needs:
        required.update(_BUILDER_DATA_NEEDS.get(n, set()))

    # 1) 완전 누락된 캐시는 ingest_all 한 번에 처리
    missing = [k for k in required if not _has_cached_data(ticker, k)] if required else []
    if missing:
        click.echo(
            f"ℹ️  {ticker}: 캐시 누락 ({', '.join(missing)}) — 자동으로 받아옵니다 (1-2분 소요)...",
            err=True,
        )
        try:
            from stockprompt.services import ingest

            ingest.ingest_all(ticker, years_back=5)
        except Exception as e:  # noqa: BLE001
            raise click.ClickException(
                f"{ticker} 자동 fetch 실패 — {e}\n"
                f"수동으로 시도: sp fetch all {ticker}"
            ) from None
        click.echo(f"✓ {ticker} 데이터 캐시 완료", err=True)
        return  # ingest_all이 prices도 받았으므로 staleness 체크 불필요

    # 2) 캐시는 있으나 prices가 오래됐으면 가격만 빠르게 갱신
    if "prices" in required and _is_prices_stale(ticker):
        _refresh_prices(ticker)

_TYPE_MAP: dict[str, Any] = {
    "int": int,
    "float": float,
    "str": str,
    None: str,   # default if `type` omitted
}


@dataclass
class PromptSpec:
    """파싱된 프롬프트 메타 + 본문."""
    name: str                                  # 파일 stem (CLI 명령어 이름)
    path: Path
    description: str
    needs: list[str]
    options: dict[str, dict[str, Any]]         # option_name → spec dict
    body: str                                  # frontmatter 제거된 Jinja2 본문
    triggers: list[str] = field(default_factory=list)  # 자연어 트리거 예시 (Skill 매칭용)


# ---------- discovery ----------

def discover(template_dir: Path = TEMPLATE_DIR) -> list[PromptSpec]:
    """템플릿 폴더 스캔. `_`로 시작하는 파일과 frontmatter 없는/draft 파일은 제외."""
    specs: list[PromptSpec] = []
    for path in sorted(template_dir.glob("*.md.j2")):
        if path.name.startswith("_"):
            continue
        meta, body = _frontmatter.read_file(path)
        if not meta:
            # frontmatter 없는 파일은 stub/partial로 간주 — 등록 안 함
            continue
        if meta.get("draft"):
            continue
        name = path.name.removesuffix(".md.j2")
        specs.append(
            PromptSpec(
                name=name,
                path=path,
                description=str(meta.get("description", "")),
                needs=list(meta.get("needs") or []),
                options=dict(meta.get("options") or {}),
                body=body,
                triggers=[str(t) for t in (meta.get("triggers") or [])],
            )
        )
    return specs


# ---------- Click command synthesis ----------

def _make_click_option(opt_name: str, spec: dict[str, Any]) -> click.Option:
    """frontmatter option dict → click.Option.

    opt_name: 'fs-div', 'wacc', 'no-sensitivity', ...
    spec: { default, type, choices, flag, help }
    """
    if not isinstance(spec, dict):
        raise ValueError(
            f"option '{opt_name}': spec은 dict여야 합니다 (예: {{ default: 0.09, type: float }})"
        )
    cli_flag = f"--{opt_name}"

    if spec.get("flag"):
        return click.Option(
            [cli_flag],
            is_flag=True,
            default=bool(spec.get("default", False)),
            help=spec.get("help") or None,
        )

    type_str = spec.get("type")
    click_type: Any
    if "choices" in spec:
        click_type = click.Choice(list(spec["choices"]), case_sensitive=False)
    else:
        if type_str not in _TYPE_MAP:
            raise ValueError(
                f"option '{opt_name}': 알 수 없는 type '{type_str}'. "
                f"int / float / str 중 하나여야 합니다."
            )
        click_type = _TYPE_MAP[type_str]

    return click.Option(
        [cli_flag],
        default=spec.get("default"),
        type=click_type,
        show_default=spec.get("default") is not None,
        help=spec.get("help") or None,
    )


def _make_callback(spec: PromptSpec):
    """동적으로 생성되는 Click command의 콜백.

    클로저로 spec을 캡처. ticker는 첫 인자, --save는 옵션, 나머지는 frontmatter
    options에서 정의된 것들. 모두 **kwargs로 들어옴.
    """
    needs_ticker = any(n in builders_mod.BUILDERS_NEEDING_TICKER for n in spec.needs)

    def callback(**kwargs: Any) -> None:
        save_path: Path | None = kwargs.pop("save", None)
        ticker = kwargs.pop("ticker", None) if needs_ticker else None
        opts = kwargs

        if ticker is not None:
            _auto_fetch_if_missing(ticker, spec.needs)

        try:
            ctx = builders_mod.run(spec.needs, ticker=ticker, opts=opts)
        except ValueError as e:
            raise click.ClickException(str(e)) from e

        # 사용자 옵션도 템플릿에서 직접 참조 가능하게 노출. 빌더가 만든 키와
        # 겹치면 빌더 결과를 우선 (보통 빌더가 가공된 값을 만들기 때문).
        merged = {**opts}
        if ticker is not None:
            merged.setdefault("ticker", ticker)
        merged.update(ctx)

        text = render_body(spec.body, **merged)
        click.echo(text)
        if save_path:
            save_path.parent.mkdir(parents=True, exist_ok=True)
            save_path.write_text(text, encoding="utf-8")
            click.echo(f"\n✓ 저장: {save_path}", err=True)

    return callback, needs_ticker


def _build_command(spec: PromptSpec) -> click.Command:
    """PromptSpec → click.Command."""
    callback, needs_ticker = _make_callback(spec)
    params: list[click.Parameter] = []
    if needs_ticker:
        params.append(click.Argument(["ticker"]))
    for opt_name, opt_spec in spec.options.items():
        try:
            params.append(_make_click_option(opt_name, opt_spec))
        except ValueError as e:
            raise click.ClickException(f"{spec.path.name}: {e}") from e
    params.append(
        click.Option(
            ["--save"],
            type=click.Path(path_type=Path),
            default=None,
            help="결과를 파일로도 저장",
        )
    )
    return click.Command(
        name=spec.name,
        params=params,
        callback=callback,
        help=spec.description or None,
        short_help=spec.description or None,
    )


def register_all(group: click.Group, template_dir: Path = TEMPLATE_DIR) -> list[PromptSpec]:
    """`sp prompt` 그룹에 발견된 모든 프롬프트를 등록.

    Frontmatter 파싱 에러는 친절하게 출력하고 그 파일만 스킵 — 다른 프롬프트는
    계속 동작하도록.

    Returns 등록된 spec 리스트 (`sp prompt list`가 사용).
    """
    registered: list[PromptSpec] = []
    try:
        specs = discover(template_dir)
    except _frontmatter.FrontmatterError as e:
        click.echo(f"[프롬프트 등록 경고] {e}", err=True)
        return registered

    for spec in specs:
        try:
            group.add_command(_build_command(spec))
            registered.append(spec)
        except click.ClickException as e:
            click.echo(f"[프롬프트 등록 경고] {spec.path.name} 스킵 — {e.message}", err=True)
    return registered


def listing(template_dir: Path = TEMPLATE_DIR) -> list[PromptSpec]:
    """`sp prompt list` 출력용 — 발견된 모든 spec 반환."""
    try:
        return discover(template_dir)
    except _frontmatter.FrontmatterError as e:
        click.echo(f"[프롬프트 목록 경고] {e}", err=True)
        return []
