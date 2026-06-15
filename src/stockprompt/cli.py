"""sm — stockprompt CLI."""

from __future__ import annotations

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import click
import pandas as pd
from rich.console import Console
from rich.table import Table

from datetime import date as _date
from pathlib import Path as _Path

from stockprompt.services import analysis, ingest
from stockprompt.services import screening as screening_mod
from stockprompt.services import trend as trend_mod
from stockprompt.services.valuation import dcf as dcf_mod
from stockprompt.services.valuation import multiples as mult_mod
from stockprompt.storage import cache
from stockprompt.storage.db import connection, init_db

console = Console(legacy_windows=False)


@click.group()
def cli() -> None:
    """stockprompt — KRX/DART based Korean stock toolkit."""


# ---------- db ----------

@cli.group()
def db() -> None:
    """Database utilities."""


@db.command("init")
def db_init() -> None:
    init_db()
    console.print("[green]✓[/green] SQLite schema initialized")


# ---------- fetch ----------

@cli.group()
def fetch() -> None:
    """Fetch data from KRX / DART into local storage."""


@fetch.command("tickers")
@click.option("--market", default="ALL", help="KOSPI / KOSDAQ / KONEX / ALL")
def fetch_tickers(market: str) -> None:
    n = ingest.ingest_ticker_master(market=market)
    console.print(f"[green]✓[/green] tickers upserted: {n}")


@fetch.command("prices")
@click.argument("ticker")
@click.option("--start", default=None, help="YYYY-MM-DD (default: last cached + 1, or 5y back)")
@click.option("--end", default=None, help="YYYY-MM-DD (default: today)")
@click.option("--years-back", default=5, type=int, show_default=True)
def fetch_prices(ticker: str, start: str | None, end: str | None, years_back: int) -> None:
    n = ingest.ingest_prices(ticker, start=start, end=end, years_back=years_back)
    console.print(f"[green]✓[/green] {ticker} prices cached: {n} rows")


@fetch.command("marketcap")
@click.argument("ticker")
@click.option("--start", default=None)
@click.option("--end", default=None)
@click.option("--years-back", default=5, type=int, show_default=True)
def fetch_marketcap(ticker: str, start: str | None, end: str | None, years_back: int) -> None:
    n = ingest.ingest_marketcap(ticker, start=start, end=end, years_back=years_back)
    console.print(f"[green]✓[/green] {ticker} marketcap+fundamentals cached: {n} rows")


@fetch.command("filings")
@click.argument("ticker")
@click.option("--start", default=None)
@click.option("--end", default=None)
@click.option("--years-back", default=3, type=int, show_default=True)
@click.option("--kind", default="A", help="A=정기공시, B=주요사항, C=발행, D=지분 ...")
def fetch_filings(ticker: str, start: str | None, end: str | None, years_back: int, kind: str) -> None:
    n = ingest.ingest_filings(ticker, start=start, end=end, years_back=years_back, kind=kind)
    console.print(f"[green]✓[/green] {ticker} filings upserted: {n}")


@fetch.command("financials")
@click.argument("ticker")
@click.option("--year", required=True, type=int, help="사업연도 (예: 2024)")
@click.option(
    "--reprt",
    default="FY",
    type=click.Choice(["Q1", "H1", "Q3", "FY"], case_sensitive=False),
    show_default=True,
)
@click.option(
    "--fs-div",
    default="CFS",
    type=click.Choice(["CFS", "OFS"], case_sensitive=False),
    show_default=True,
    help="CFS=연결, OFS=별도",
)
def fetch_financials(ticker: str, year: int, reprt: str, fs_div: str) -> None:
    ingest.ensure_corp_code(ticker)
    n = ingest.ingest_financials(ticker, bsns_year=year, reprt=reprt.upper(), fs_div=fs_div.upper())
    console.print(f"[green]✓[/green] {ticker} {year} {reprt}/{fs_div} line items: {n}")


@fetch.command("shares")
@click.argument("ticker")
@click.option("--year", required=True, type=int)
@click.option("--reprt", default="FY", type=click.Choice(["Q1", "H1", "Q3", "FY"], case_sensitive=False))
def fetch_shares(ticker: str, year: int, reprt: str) -> None:
    ingest.ensure_corp_code(ticker)
    n = ingest.ingest_shares(ticker, bsns_year=year, reprt=reprt.upper())
    console.print(f"[green]✓[/green] {ticker} {year} {reprt} shares rows: {n}")


@fetch.command("nps")
@click.option("--since", required=True, help="조회 시작일 YYYYMMDD (예: 20260401)")
@click.option("--until", default=None, help="조회 종료일 YYYYMMDD (기본: 제한 없음)")
@click.option("--reporter", default="국민연금공단", show_default=True, help="필터할 보고자명")
@click.option("--save", default=None, type=click.Path(path_type=_Path), help="저장 경로 (기본: data/nps_holdings_<since>.csv)")
def fetch_nps(since: str, until: str | None, reporter: str, save: _Path | None) -> None:
    """국민연금 대량보유 지분 변동 공시 수집 (전체 상장사 순회, 20~40분 소요).

    ⚠️  DART 일일 호출 한도(10,000건) 중 약 4,000건을 소모합니다.
    """
    import sys
    import time as _time

    console.print("[yellow]⚠️  주의[/yellow]")
    console.print("  · 전체 상장사(약 4,000개) 순회 — [bold]20~40분[/bold] 소요")
    console.print("  · DART 일일 호출 한도(10,000건) 중 [bold]약 4,000건 소모[/bold]")
    console.print(f"  · 조회 기간: {since} ~ {until or '(종료일 없음)'}")
    console.print()

    start_ts = _time.time()

    def _progress(current: int, total: int, name: str) -> None:
        sys.stdout.write(f"\r🔍 [{current}/{total}] {name[:20].ljust(20)}")
        sys.stdout.flush()

    df = ingest.ingest_nps_holdings(since=since, until=until, reporter=reporter, progress_cb=_progress)
    print()  # 줄바꿈

    elapsed = round((_time.time() - start_ts) / 60, 1)

    if df.empty:
        console.print(f"[yellow]결과 없음[/yellow] — {since}~{until or '현재'} 기간 {reporter} 공시 없음")
        return

    out_path = save or ingest.nps_holdings_path(since, until)
    df.to_csv(out_path, index=False, encoding="utf-8-sig")

    console.print(f"[green]✓[/green] {reporter} 공시 {len(df)}건 수집 · {elapsed}분 소요")
    console.print(f"[green]✓[/green] 저장: {out_path}")

    t = Table(title=f"{reporter} 지분 변동 ({len(df)}건)", show_lines=False)
    t.add_column("공시일", no_wrap=True)
    t.add_column("회사명")
    t.add_column("보유비율", justify="right")
    t.add_column("증감", justify="right")
    for _, row in df.iterrows():
        irds = row["보유비율증감"]
        color = "green" if str(irds).startswith("+") or (str(irds).replace(".", "").lstrip("-").isdigit() and float(irds or 0) > 0) else "red" if str(irds).startswith("-") or (str(irds).replace(".", "").lstrip("-").isdigit() and float(irds or 0) < 0) else "white"
        t.add_row(row["공시접수일"], row["회사명"], f"{row['보유비율']}%", f"[{color}]{irds}[/{color}]")
    console.print(t)


@fetch.command("all")
@click.argument("ticker")
@click.option("--years-back", default=5, type=int, show_default=True)
def fetch_all(ticker: str, years_back: int) -> None:
    res = ingest.ingest_all(ticker, years_back=years_back)
    for k, v in res.items():
        console.print(f"[green]✓[/green] {k}: {v}")


# ---------- news ----------

def _print_news_table(title: str, items: list[dict]) -> None:
    if not items:
        console.print("[yellow]뉴스 결과 없음[/yellow]")
        return
    table = Table(title=title, show_lines=False)
    table.add_column("일자", style="cyan", no_wrap=True)
    table.add_column("출처", style="dim", no_wrap=True)
    table.add_column("제목")
    for it in items:
        table.add_row(it.get("published", "-"), it.get("source", "-"), it.get("title", ""))
    console.print(table)


@cli.group()
def news() -> None:
    """네이버 검색 API 기반 뉴스 조회."""


@news.command("ticker")
@click.argument("ticker")
@click.option("--days", default=30, type=int, show_default=True, help="조회 기간 (일)")
@click.option("--limit", default=15, type=int, show_default=True)
@click.option("--sort", default="date", type=click.Choice(["date", "sim"]), show_default=True)
def news_ticker(ticker: str, days: int, limit: int, sort: str) -> None:
    """종목 최근 뉴스 (종목명으로 검색 + 관련도 필터)."""
    from stockprompt.adapters import krx as krx_mod
    from stockprompt.services import news as news_mod

    try:
        name = krx_mod.ticker_name(ticker)
    except Exception:  # noqa: BLE001
        name = ticker
    res = news_mod.recent_for(name, days=days, limit=limit, sort=sort)
    _print_news_table(f"{name} ({ticker}) 최근 {days}일 뉴스 · {res['count']}건", res["items"])


@news.command("search")
@click.argument("query")
@click.option("--limit", default=20, type=int, show_default=True)
@click.option("--sort", default="date", type=click.Choice(["date", "sim"]), show_default=True)
def news_search(query: str, limit: int, sort: str) -> None:
    """자유 검색어 뉴스 (테마·섹터 발굴 등)."""
    from stockprompt.services import news as news_mod

    res = news_mod.search_query(query, limit=limit, sort=sort)
    _print_news_table(f"'{query}' 뉴스 · {res['count']}건", res["items"])


# ---------- info ----------

@cli.command("info")
@click.argument("ticker")
def info(ticker: str) -> None:
    """Show what's locally cached for a ticker."""
    table = Table(title=f"{ticker} — local cache", show_lines=False)
    table.add_column("kind")
    table.add_column("rows", justify="right")
    table.add_column("range / detail")

    with connection() as conn:
        meta = conn.execute(
            "SELECT name, market, corp_code FROM tickers WHERE ticker = ?",
            (ticker,),
        ).fetchone()
        table.add_row(
            "meta",
            "—",
            f"{meta['name'] if meta else '(unknown)'} / {meta['market'] if meta else '-'} / corp={meta['corp_code'] if meta else '-'}",
        )

        filings = conn.execute(
            "SELECT COUNT(*) AS n, MIN(rcept_dt) AS mn, MAX(rcept_dt) AS mx FROM filings WHERE ticker = ?",
            (ticker,),
        ).fetchone()
        table.add_row("filings", str(filings["n"]), f"{filings['mn']} → {filings['mx']}")

        fin = conn.execute(
            "SELECT COUNT(*) AS n, MIN(bsns_year) AS mn, MAX(bsns_year) AS mx FROM financials WHERE ticker = ?",
            (ticker,),
        ).fetchone()
        table.add_row("financials", str(fin["n"]), f"{fin['mn']} → {fin['mx']}")

    for kind in ("prices", "marketcap"):
        df = cache.load(kind, ticker)
        if df is None or df.empty:
            table.add_row(kind, "0", "—")
        else:
            table.add_row(
                kind,
                str(len(df)),
                f"{df.index.min().date()} → {df.index.max().date()}",
            )

    console.print(table)


# ---------- diag (health check) ----------

@cli.command("diag")
@click.argument("ticker", required=False)
@click.option("--skip-network", is_flag=True, help="DART/KRX 외부 연결 검증 건너뜀 (빠른 체크)")
def diag(ticker: str | None, skip_network: bool) -> None:
    """시스템·데이터 진단. ticker 없으면 시스템 전반, 있으면 그 종목 데이터 무결성."""
    import os
    from pathlib import Path

    overall_ok = True

    # === 시스템 ===
    sys_table = Table(title="시스템 진단", show_lines=False)
    sys_table.add_column("항목")
    sys_table.add_column("상태")
    sys_table.add_column("상세")

    # .env 키 확인
    from dotenv import dotenv_values
    env_path = Path(".env")
    env_vals: dict = dotenv_values(env_path) if env_path.exists() else {}
    dart_key = env_vals.get("DART_API_KEY") or os.environ.get("DART_API_KEY") or ""
    krx_id = env_vals.get("KRX_ID") or os.environ.get("KRX_ID") or ""
    krx_pw = env_vals.get("KRX_PW") or os.environ.get("KRX_PW") or ""
    naver_id = env_vals.get("NAVER_CLIENT_ID") or os.environ.get("NAVER_CLIENT_ID") or ""
    naver_secret = env_vals.get("NAVER_CLIENT_SECRET") or os.environ.get("NAVER_CLIENT_SECRET") or ""
    sys_table.add_row(
        ".env 파일",
        "[green]✓[/green]" if env_path.exists() else "[red]✗[/red]",
        str(env_path.resolve()) if env_path.exists() else "파일 없음 — `cp .env.example .env`",
    )
    if dart_key:
        sys_table.add_row("DART_API_KEY", "[green]✓[/green]", f"{dart_key[:8]}... ({len(dart_key)}자)")
    else:
        sys_table.add_row("DART_API_KEY", "[red]✗ 누락[/red]",
                          "https://opendart.fss.or.kr/ 에서 무료 발급")
        overall_ok = False
    if krx_id and krx_pw:
        sys_table.add_row("KRX 로그인", "[green]✓ 설정[/green]", f"ID={krx_id}")
    else:
        sys_table.add_row("KRX 로그인", "[yellow]! 선택[/yellow]",
                          "단일 종목만 쓰면 무시 가능. 스크리닝은 필요.")
    if naver_id and naver_secret:
        sys_table.add_row("NAVER 뉴스 키", "[green]✓[/green]",
                          f"ID={naver_id[:6]}... / Secret {len(naver_secret)}자")
    else:
        sys_table.add_row("NAVER 뉴스 키", "[yellow]! 선택[/yellow]",
                          "뉴스 분석 쓰려면 필요 — https://developers.naver.com/apps/#/register")

    # DB 연결
    try:
        with connection() as conn:
            tcount = conn.execute("SELECT COUNT(*) AS n FROM tickers").fetchone()["n"]
            fcount = conn.execute("SELECT COUNT(*) AS n FROM financials").fetchone()["n"]
        sys_table.add_row("SQLite DB", "[green]✓[/green]",
                          f"tickers {tcount}건, financials {fcount}행")
    except Exception as e:  # noqa: BLE001
        sys_table.add_row("SQLite DB", "[red]✗[/red]", f"{type(e).__name__}: {e}")
        overall_ok = False

    # 캐시 디렉토리
    from stockprompt.config import settings as s
    cache_dir = s.cache_dir
    prices_count = len(list(cache_dir.glob("prices/*.parquet"))) if cache_dir.exists() else 0
    mcap_count = len(list(cache_dir.glob("marketcap/*.parquet"))) if cache_dir.exists() else 0
    sys_table.add_row(
        "Parquet 캐시",
        "[green]✓[/green]" if cache_dir.exists() else "[yellow]![/yellow]",
        f"prices {prices_count}종목, marketcap {mcap_count}종목"
        if cache_dir.exists() else f"{cache_dir} 없음 (첫 fetch 시 생성)",
    )

    # === 외부 연결 (network) ===
    if not skip_network:
        # DART 연결 시도
        if dart_key:
            try:
                from stockprompt.adapters import dart as dart_mod
                code = dart_mod.corp_code("005930")  # 삼성전자 → 00126380 검증
                sys_table.add_row("DART API 연결", "[green]✓[/green]",
                                  f"005930 → corp_code={code or '?'}")
            except Exception as e:  # noqa: BLE001
                sys_table.add_row("DART API 연결", "[red]✗[/red]",
                                  f"{type(e).__name__}: {str(e)[:80]}")
                overall_ok = False
        else:
            sys_table.add_row("DART API 연결", "[dim]skip[/dim]", "key 없음")

        # KRX 비로그인 (단일 종목 OHLCV) 시도
        try:
            from stockprompt.adapters import krx as krx_mod
            from datetime import date, timedelta
            end_d = date.today()
            start_d = end_d - timedelta(days=10)
            df = krx_mod.get_ohlcv("005930", start_d.strftime("%Y-%m-%d"),
                                   end_d.strftime("%Y-%m-%d"))
            sys_table.add_row("KRX OHLCV (비로그인)", "[green]✓[/green]",
                              f"005930 최근 10일 → {len(df)}행")
        except Exception as e:  # noqa: BLE001
            sys_table.add_row("KRX OHLCV (비로그인)", "[red]✗[/red]",
                              f"{type(e).__name__}: {str(e)[:80]}")
            overall_ok = False

        # NAVER 뉴스 API 연결 시도
        if naver_id and naver_secret:
            try:
                from stockprompt.adapters import naver_news as naver_mod
                items = naver_mod.search("삼성전자", display=1)
                sys_table.add_row("NAVER 뉴스 API 연결", "[green]✓[/green]",
                                  f"'삼성전자' 검색 → {len(items)}건 응답")
            except Exception as e:  # noqa: BLE001
                sys_table.add_row("NAVER 뉴스 API 연결", "[red]✗[/red]",
                                  f"{type(e).__name__}: {str(e)[:80]}")
                overall_ok = False
        else:
            sys_table.add_row("NAVER 뉴스 API 연결", "[dim]skip[/dim]", "key 없음")

    console.print(sys_table)

    # === 종목 데이터 ===
    if ticker:
        console.print()
        t = Table(title=f"{ticker} 데이터 무결성", show_lines=False)
        t.add_column("항목"); t.add_column("상태"); t.add_column("상세")

        # ticker 메타
        with connection() as conn:
            meta = conn.execute(
                "SELECT name, market, corp_code FROM tickers WHERE ticker = ?", (ticker,)
            ).fetchone()
        if meta and meta["name"]:
            t.add_row("종목 마스터", "[green]✓[/green]",
                      f"{meta['name']} / {meta['market']} / corp={meta['corp_code'] or '-'}")
        else:
            t.add_row("종목 마스터", "[red]✗[/red]",
                      f"tickers 테이블에 없음 — `sp fetch tickers` 또는 `sp fetch all {ticker}`")
            overall_ok = False

        # prices
        df = cache.load("prices", ticker)
        if df is None or df.empty:
            t.add_row("prices", "[red]✗[/red]", f"캐시 없음 — `sp fetch prices {ticker}`")
            overall_ok = False
        else:
            from datetime import date as _d, timedelta as _td
            latest = df.index[-1].date()
            stale_days = (_d.today() - latest).days
            stale = "[yellow]오래됨[/yellow]" if stale_days > 7 else "[green]최신[/green]"
            t.add_row("prices", "[green]✓[/green]",
                      f"{len(df)}행, {df.index[0].date()} → {latest} ({stale_days}일 전 · {stale})")

        # financials 연차 수
        with connection() as conn:
            yrs = conn.execute(
                "SELECT DISTINCT bsns_year FROM financials WHERE ticker=? AND reprt_code='11011' "
                "ORDER BY bsns_year DESC", (ticker,),
            ).fetchall()
        years = [r["bsns_year"] for r in yrs]
        if len(years) >= 2:
            t.add_row("financials (사업보고서)", "[green]✓[/green]",
                      f"{len(years)}개 연차: {min(years)}~{max(years)}")
        elif len(years) == 1:
            t.add_row("financials (사업보고서)", "[yellow]![/yellow]",
                      f"1개 연차만 (밸류에이션 어려움) — 추가 fetch 권장")
        else:
            t.add_row("financials (사업보고서)", "[red]✗[/red]",
                      f"없음 — `sp fetch financials {ticker} --year YYYY`")
            overall_ok = False

        # shares
        with connection() as conn:
            sh = conn.execute(
                "SELECT COUNT(*) AS n FROM shares_outstanding WHERE ticker=?", (ticker,)
            ).fetchone()
        if sh["n"] > 0:
            t.add_row("shares_outstanding", "[green]✓[/green]", f"{sh['n']}행")
        else:
            t.add_row("shares_outstanding", "[red]✗[/red]",
                      f"없음 — `sp fetch shares {ticker} --year YYYY`")
            overall_ok = False

        # filings
        with connection() as conn:
            fl = conn.execute(
                "SELECT COUNT(*) AS n, MAX(rcept_dt) AS mx FROM filings WHERE ticker=?", (ticker,)
            ).fetchone()
        if fl["n"] > 0:
            t.add_row("filings (공시)", "[green]✓[/green]",
                      f"{fl['n']}건, 최신 {fl['mx']}")
        else:
            t.add_row("filings (공시)", "[yellow]![/yellow]",
                      f"없음 (선택) — `sp fetch filings {ticker}`")

        console.print(t)

    # === 종합 ===
    console.print()
    if overall_ok:
        console.print("[green]✓ 전체 정상[/green]")
    else:
        console.print("[red]✗ 일부 항목 누락/실패[/red] — 위 상세 참고")
        raise SystemExit(1)


# ---------- analyze ----------

@cli.group()
def analyze() -> None:
    """Compute ratios, growth, quality metrics."""


def _fmt_pct(v):
    return f"{v*100:.2f}%" if isinstance(v, (int, float)) and pd.notna(v) else "-"


def _fmt_num(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "-"
    if abs(v) >= 1e12:
        return f"{v/1e12:.2f}조"
    if abs(v) >= 1e8:
        return f"{v/1e8:.1f}억"
    return f"{v:,.0f}"


@analyze.command("ratios")
@click.argument("ticker")
@click.option("--year", type=int, default=None, help="default: latest year with financials")
@click.option("--fs-div", default="CFS", type=click.Choice(["CFS", "OFS"], case_sensitive=False))
def analyze_ratios(ticker: str, year: int | None, fs_div: str) -> None:
    if year is None:
        with connection() as conn:
            row = conn.execute(
                "SELECT MAX(bsns_year) AS y FROM financials WHERE ticker=? AND reprt_code='11011'",
                (ticker,),
            ).fetchone()
        year = row["y"]
        if not year:
            console.print(f"[red]no financials cached for {ticker}[/red]")
            return

    r = analysis.ratios(ticker, year, fs_div=fs_div.upper())
    t = Table(title=f"{ticker} ratios · FY{year} · {fs_div.upper()}")
    t.add_column("metric"); t.add_column("value", justify="right")
    rows = [
        ("매출총이익률 (GM)", _fmt_pct(r.gross_margin)),
        ("영업이익률 (OPM)", _fmt_pct(r.operating_margin)),
        ("순이익률 (NPM)", _fmt_pct(r.net_margin)),
        ("ROA", _fmt_pct(r.roa)),
        ("ROE", _fmt_pct(r.roe)),
        ("부채비율 (L/E)", _fmt_pct(r.debt_ratio)),
        ("자기자본비율", _fmt_pct(r.equity_ratio)),
        ("유동비율", _fmt_pct(r.current_ratio)),
        ("CFO/NI (이익의 질)", f"{r.cfo_to_ni:.2f}" if r.cfo_to_ni else "-"),
        ("EPS (원)", _fmt_num(r.eps)),
        ("BPS (원)", _fmt_num(r.bps)),
    ]
    for k, v in rows:
        t.add_row(k, v)
    console.print(t)


@analyze.command("trend")
@click.argument("ticker")
@click.option("--days", default=300, type=int, show_default=True, help="일봉 데이터 조회 일수")
@click.option("--hold", is_flag=True, help="보유자 모드")
@click.option("--entry", type=float, default=None, help="(보유) 진입가 원")
@click.option("--entry-date", type=str, default=None, help="(보유) 진입일 YYYY-MM-DD")
@click.option("--stop", type=float, default=None, help="(보유) 현재 손절가 원")
@click.option("--save", default=None, type=click.Path(path_type=_Path), help="카톡 텍스트 저장 경로")
def analyze_trend(ticker, days, hold, entry, entry_date, stop, save):
    """추세 추종 분석 (Holy Grail · 추세 건강도 · 보유자 진단)."""
    from stockprompt.adapters import krx as krx_mod
    from stockprompt.services import ingest as ingest_mod

    end = _date.today()
    start = end - __import__("datetime").timedelta(days=int(days * 1.5))
    daily = krx_mod.get_ohlcv(ticker, start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"))
    if daily.empty or len(daily) < 60:
        console.print(f"[red]일봉 데이터 부족 (got {len(daily)})[/red]")
        return

    # 종목명 보강
    try:
        name = krx_mod.ticker_name(ticker)
        ingest_mod.upsert_ticker(ticker, name)
    except Exception:
        name = ticker

    position = None
    if hold:
        if not (entry and entry_date):
            console.print("[red]--hold 모드는 --entry 와 --entry-date 필수[/red]")
            return
        position = trend_mod.Position(
            entry_price=float(entry),
            entry_date=_date.fromisoformat(entry_date),
            current_stop=float(stop) if stop else None,
        )

    rep = trend_mod.analyze(ticker, daily, name=name, position=position)
    txt = trend_mod.render_kakao(rep)
    console.print(txt)

    if save:
        save.parent.mkdir(parents=True, exist_ok=True)
        save.write_text(txt, encoding="utf-8")
        console.print(f"\n[green]✓[/green] 저장: {save}")


@analyze.command("growth")
@click.argument("ticker")
@click.option("--years", default=5, type=int, show_default=True)
@click.option("--fs-div", default="CFS", type=click.Choice(["CFS", "OFS"], case_sensitive=False))
def analyze_growth(ticker: str, years: int, fs_div: str) -> None:
    with connection() as conn:
        rows = conn.execute(
            "SELECT DISTINCT bsns_year FROM financials WHERE ticker=? AND reprt_code='11011' ORDER BY bsns_year DESC LIMIT ?",
            (ticker, years),
        ).fetchall()
    yrs = sorted([r["bsns_year"] for r in rows])
    if len(yrs) < 2:
        console.print(f"[red]need at least 2 years of financials cached for {ticker}[/red]")
        return

    df = analysis.growth(ticker, yrs, fs_div=fs_div.upper())
    t = Table(title=f"{ticker} growth · FY{yrs[0]}—{yrs[-1]}")
    t.add_column("year"); t.add_column("매출", justify="right"); t.add_column("영업이익", justify="right")
    t.add_column("순이익", justify="right"); t.add_column("매출 YoY", justify="right")
    t.add_column("OP YoY", justify="right"); t.add_column("NI YoY", justify="right")
    for idx, row in df.iterrows():
        t.add_row(
            str(idx),
            _fmt_num(row.get("revenue")),
            _fmt_num(row.get("operating_income")),
            _fmt_num(row.get("net_income")),
            _fmt_pct(row.get("revenue_yoy")),
            _fmt_pct(row.get("op_yoy")),
            _fmt_pct(row.get("ni_yoy")),
        )
    console.print(t)


# ---------- valuate ----------

@cli.group()
def valuate() -> None:
    """Valuation: multiples, DCF."""


@valuate.command("multiples")
@click.argument("ticker")
@click.option("--year", type=int, default=None)
@click.option("--fs-div", default="CFS", type=click.Choice(["CFS", "OFS"], case_sensitive=False))
@click.option("--history/--no-history", default=True, help="include year-end multiple band")
def valuate_multiples(ticker: str, year: int | None, fs_div: str, history: bool) -> None:
    snap = mult_mod.snapshot(ticker, bsns_year=year, fs_div=fs_div.upper())
    t = Table(title=f"{ticker} multiples · price={_fmt_num(snap.price)} ({snap.as_of}) · FY{snap.bsns_year}")
    t.add_column("metric"); t.add_column("value", justify="right")
    t.add_row("PER", f"{snap.per:.2f}" if snap.per else "-")
    t.add_row("PBR", f"{snap.pbr:.2f}" if snap.pbr else "-")
    t.add_row("PSR", f"{snap.psr:.2f}" if snap.psr else "-")
    t.add_row("EV/EBIT", f"{snap.ev_ebit:.2f}" if snap.ev_ebit else "-")
    t.add_row("market cap", _fmt_num(snap.market_cap))
    t.add_row("net debt (proxy)", _fmt_num(snap.net_debt))
    t.add_row("shares", _fmt_num(snap.shares))
    console.print(t)

    if history:
        with connection() as conn:
            rows = conn.execute(
                "SELECT DISTINCT bsns_year FROM financials WHERE ticker=? AND reprt_code='11011' ORDER BY bsns_year",
                (ticker,),
            ).fetchall()
        yrs = [r["bsns_year"] for r in rows]
        if yrs:
            band = mult_mod.historical_band(ticker, yrs, fs_div=fs_div.upper())
            if not band.empty:
                bt = Table(title=f"{ticker} year-end multiples band")
                bt.add_column("year"); bt.add_column("price", justify="right")
                bt.add_column("PER", justify="right"); bt.add_column("PBR", justify="right"); bt.add_column("PSR", justify="right")
                for idx, row in band.iterrows():
                    bt.add_row(
                        str(idx),
                        _fmt_num(row["price"]),
                        f"{row['per']:.2f}" if pd.notna(row["per"]) else "-",
                        f"{row['pbr']:.2f}" if pd.notna(row["pbr"]) else "-",
                        f"{row['psr']:.2f}" if pd.notna(row["psr"]) else "-",
                    )
                console.print(bt)


@valuate.command("dcf")
@click.argument("ticker")
@click.option("--wacc", default=0.09, type=float, show_default=True)
@click.option("--g", "terminal_growth", default=0.02, type=float, show_default=True, help="terminal growth")
@click.option("--proj-g", default=None, type=float, help="projection growth (auto from CAGR if omitted)")
@click.option("--proj-years", default=5, type=int, show_default=True)
@click.option("--history-years", default=5, type=int, show_default=True)
@click.option("--fs-div", default="CFS", type=click.Choice(["CFS", "OFS"], case_sensitive=False))
@click.option("--sensitivity", is_flag=True, help="also show WACC × g grid")
def valuate_dcf(ticker, wacc, terminal_growth, proj_g, proj_years, history_years, fs_div, sensitivity):
    with connection() as conn:
        rows = conn.execute(
            "SELECT DISTINCT bsns_year FROM financials WHERE ticker=? AND reprt_code='11011' ORDER BY bsns_year DESC LIMIT ?",
            (ticker, history_years),
        ).fetchall()
    yrs = sorted([r["bsns_year"] for r in rows])
    if len(yrs) < 2:
        console.print(f"[red]need ≥2 years of financials for {ticker}[/red]")
        return

    inputs = dcf_mod.DcfInputs(
        wacc=wacc,
        terminal_growth=terminal_growth,
        projection_growth=proj_g,
        projection_years=proj_years,
    )
    res = dcf_mod.value(ticker, yrs, inputs=inputs, fs_div=fs_div.upper())

    t = Table(title=f"{ticker} DCF · WACC={wacc:.1%} g={terminal_growth:.1%} proj_g={res.inputs.projection_growth:.1%}")
    t.add_column("field"); t.add_column("value", justify="right")
    t.add_row("base FCF (3y avg)", _fmt_num(res.base_fcf))
    t.add_row("enterprise value", _fmt_num(res.enterprise_value))
    t.add_row("  ↳ terminal PV %", f"{(res.terminal_pv/res.enterprise_value):.1%}" if res.enterprise_value else "-")
    t.add_row("net debt", _fmt_num(res.net_debt))
    t.add_row("equity value", _fmt_num(res.equity_value))
    t.add_row("shares", _fmt_num(res.shares))
    t.add_row("[bold]fair price[/bold]", f"[bold]{_fmt_num(res.fair_price)}[/bold]")
    t.add_row("current price", _fmt_num(res.current_price))
    if res.upside is not None:
        color = "green" if res.upside > 0 else "red"
        t.add_row("upside", f"[{color}]{res.upside*100:+.1f}%[/{color}]")
    console.print(t)

    if sensitivity:
        grid = dcf_mod.sensitivity(ticker, yrs, base_inputs=inputs, fs_div=fs_div.upper())
        st = Table(title="sensitivity (fair price)")
        st.add_column("")
        for c in grid.columns:
            st.add_column(c, justify="right")
        for idx, row in grid.iterrows():
            st.add_row(idx, *[_fmt_num(v) for v in row.values])
        console.print(st)


# ---------- screen ----------

@cli.group()
def screen() -> None:
    """Multi-week screening on KRX / xlsx data."""


@screen.command("weekly")
@click.option("--weeks", default=4, type=int, show_default=True)
@click.option("--end", default=None, help="기준 종료일 YYYY-MM-DD (default: today)")
@click.option("--top", default=20, type=int, show_default=True)
@click.option("--mcap-min", default=500.0, type=float, show_default=True, help="최소 시총 (단위: 억)")
@click.option("--vol-min", default=10.0, type=float, show_default=True, help="주평균 최소 거래대금 (단위: 억)")
@click.option("--cum-mult", default=1.5, type=float, show_default=True, help="시장 평균 누적 대비 배수 임계")
@click.option("--outlier-pct", default=40.0, type=float, show_default=True, help="단일주 |등락률| 컷")
@click.option("--xlsx", "xlsx", multiple=True, type=click.Path(exists=True, path_type=_Path),
              help="엑셀 모드 (가장 오래된 → 최신 순으로 N개). 미지정 시 KRX 자동 페치.")
@click.option("--save", default=None, type=click.Path(path_type=_Path),
              help="결과 마크다운을 파일로 저장 (예: reports/screening_2026-05-23.md)")
def screen_weekly(weeks, end, top, mcap_min, vol_min, cum_mult, outlier_pct, xlsx, save):
    """4주(또는 N주) 정량 스크리닝: 4주 연속 상승 + 시장 평균 1.5x + 유동성 + 이상치 컷 → σ 오름차순 Top N."""
    if xlsx:
        if len(xlsx) != weeks:
            console.print(f"[red]--xlsx 파일 수({len(xlsx)})와 --weeks({weeks})가 일치해야 합니다[/red]")
            raise SystemExit(2)
        wide = screening_mod.fetch_xlsx_weekly(list(xlsx))
        source = f"xlsx ({len(xlsx)}개)"
    else:
        end_date = _date.fromisoformat(end) if end else _date.today()
        console.print(f"[dim]KRX 벌크 페치 중... (weeks={weeks}, end={end_date})[/dim]")
        wide = screening_mod.fetch_krx_weekly(weeks=weeks, end=end_date)
        source = f"KRX live (end={end_date})"

    result = screening_mod.screen(
        wide,
        weeks=weeks,
        mcap_min=mcap_min * 1e8,
        vol_min=vol_min * 1e8,
        cum_mult=cum_mult,
        outlier_pct=outlier_pct,
        top=top,
    )

    md = screening_mod.to_markdown(result, weeks=weeks)
    console.print(f"\n[bold]Top {top} ({source}, {len(result)} 통과)[/bold]\n")
    console.print(md)

    if save:
        save.parent.mkdir(parents=True, exist_ok=True)
        save.write_text(
            f"# 주간 스크리닝 결과\n\n- 소스: {source}\n- weeks: {weeks}\n"
            f"- 필터: 시총≥{mcap_min:.0f}억, 평균거래대금≥{vol_min:.0f}억, 누적≥시장×{cum_mult}, |주간|<{outlier_pct}%\n\n"
            + md + "\n",
            encoding="utf-8",
        )
        console.print(f"\n[green]✓[/green] 저장: {save}")


@screen.command("daily")
@click.option("--date", "date_str", default=None, help="기준일 YYYY-MM-DD (default: today; 비거래일이면 직전 거래일로 폴백)")
@click.option("--top", default=100, type=int, show_default=True, help="상승 종목 상위 N")
@click.option("--change-min", default=2.0, type=float, show_default=True, help="등락률 최소 (%)")
@click.option("--down-top", default=20, type=int, show_default=True, help="하락 종목 상위 N")
@click.option("--save", default=None, type=click.Path(path_type=_Path))
def screen_daily(date_str, top, change_min, down_top, save):
    """단일 거래일 거래대금 상위 종목 — 상승 Top N + 거래대금 상위 하락 종목 분리."""
    target = _date.fromisoformat(date_str) if date_str else _date.today()
    console.print(f"[dim]KRX 일자별 전종목 페치 중... (target={target})[/dim]")
    up, down, used = screening_mod.screen_daily(
        target_date=target, top=top, change_min=change_min, down_top=down_top
    )

    md = screening_mod.daily_to_markdown(up, down, used, change_min, top)
    if used != target:
        console.print(f"[yellow]ℹ️  {target} 는 비거래일 → {used} 로 폴백[/yellow]")
    console.print(md)

    if save:
        save.parent.mkdir(parents=True, exist_ok=True)
        save.write_text(md, encoding="utf-8")
        console.print(f"\n[green]✓[/green] 저장: {save}")


# ---------- prompt (자동 등록) ----------
#
# `prompts/templates/*.md.j2` 폴더의 각 파일(frontmatter 있는)이 자동으로
# `sp prompt <파일이름>` 서브커맨드가 됩니다. 비개발자는 파일 하나만 작성하면
# 명령어 추가 끝 — Python 코드 안 건드림. 자세한 규약은 prompts/registry.py 참조.

@cli.group()
def prompt() -> None:
    """LLM에 던질 완성된 분석 프롬프트 (모델 중립적, stdout)."""


@prompt.command("list")
@click.option("--names", is_flag=True, help="CLI 명령 이름도 함께 표시 (sp prompt <name>)")
def prompt_list(names: bool) -> None:
    """사용 가능한 분석 목록 — 한글 설명 + 자연어 예시."""
    import re as _re

    from stockprompt.prompts import registry

    specs = registry.listing()
    if not specs:
        console.print("[yellow]등록된 분석이 없습니다.[/yellow] "
                      "`prompts/templates/<name>.md.j2` 파일에 frontmatter를 추가하세요.")
        return

    def _example(trigger: str) -> str:
        # "<종목명/티커>" 같은 placeholder를 구체 예시로 치환해 자연어처럼
        return _re.sub(r"<[^>]*>", "삼성전자", trigger).strip()

    specs = sorted(specs, key=lambda s: s.description or s.name)
    console.print(
        f"\n[bold]📋 사용 가능한 분석 ({len(specs)}개)[/bold] "
        "— 아래처럼 [bold]자연어로 말하면[/bold] 됩니다\n"
    )
    for s in specs:
        console.print(f"[bold cyan]▸ {s.description or '(설명 없음)'}[/bold cyan]")
        seen: list[str] = []
        for t in s.triggers:
            ex = _example(t)
            if ex not in seen:
                seen.append(ex)
            if len(seen) >= 3:
                break
        if seen:
            console.print("   " + "   ·   ".join(f'[green]"{e}"[/green]' for e in seen))
        if names:
            console.print(f"   [dim]명령: sp prompt {s.name}[/dim]")
        console.print()


# 등록은 한 번만. lru_cache로 멱등성 보장.
def _register_prompts_once() -> None:
    from stockprompt.prompts import registry
    registry.register_all(prompt)


_register_prompts_once()


# ---------- skill (Claude Code 통합) ----------

@cli.group()
def skill() -> None:
    """Claude Code 통합 — 등록된 프롬프트를 .claude/skills/sp-*/SKILL.md 로 자동 동기화."""


@skill.command("sync")
@click.option("--force", is_flag=True, help="mtime/내용 비교 무시하고 전부 재생성")
@click.option("--no-clean", is_flag=True, help="템플릿이 사라진 sp-* 폴더를 정리하지 않음")
@click.option("--skip-agents", is_flag=True, help="AGENTS.md 갱신 건너뜀 (Codex/Cursor 호환 파일)")
@click.option("--skip-catalog", is_flag=True, help="PROMPTS.md 갱신 건너뜀 (사람용 카탈로그)")
def skill_sync(force: bool, no_clean: bool, skip_agents: bool, skip_catalog: bool) -> None:
    """프롬프트 → SKILL.md + AGENTS.md + PROMPTS.md 동기화.

    - SKILL.md: Claude Code의 skill 시스템 (자연어 자동 매칭)
    - AGENTS.md: Codex/Cursor/Aider 등 LLM 컨텍스트
    - PROMPTS.md: 사람용 카탈로그 (한눈에 보는 프롬프트 목록)
    """
    from stockprompt.prompts import skills

    rep = skills.sync_all(
        force=force, clean=not no_clean,
        skip_agents=skip_agents, skip_catalog=skip_catalog,
    )
    parts = []
    if rep.created:   parts.append(f"신규 {len(rep.created)}개")
    if rep.updated:   parts.append(f"갱신 {len(rep.updated)}개")
    if rep.unchanged: parts.append(f"변화없음 {len(rep.unchanged)}개")
    if rep.removed:   parts.append(f"고아 정리 {len(rep.removed)}개")
    summary = " · ".join(parts) if parts else "처리할 프롬프트 없음"
    console.print(f"[green]✓[/green] sp-* skill 동기화: {summary}")
    if rep.created:
        console.print(f"  [green]+[/green] {', '.join(rep.created)}")
    if rep.updated:
        console.print(f"  [yellow]~[/yellow] {', '.join(rep.updated)}")
    if rep.removed:
        console.print(f"  [red]-[/red] {', '.join(rep.removed)}")

    if not skip_agents:
        if rep.agents_md == "created":
            console.print("[green]✓[/green] AGENTS.md 생성 (Codex/Cursor/Aider 호환)")
        elif rep.agents_md == "updated":
            console.print("[yellow]~[/yellow] AGENTS.md 갱신")
        elif rep.agents_md == "unchanged":
            console.print("[dim]·[/dim] AGENTS.md 변화없음")

    if not skip_catalog:
        if rep.prompts_md == "created":
            console.print("[green]✓[/green] PROMPTS.md 생성 (사람용 카탈로그)")
        elif rep.prompts_md == "updated":
            console.print("[yellow]~[/yellow] PROMPTS.md 갱신")
        elif rep.prompts_md == "unchanged":
            console.print("[dim]·[/dim] PROMPTS.md 변화없음")


@skill.command("list")
def skill_list() -> None:
    """자동 생성된 sp-* skill 폴더 목록."""
    from stockprompt.prompts import skills

    folders = skills.list_managed(skills.PROJECT_SKILLS_DIR)
    if not folders:
        console.print(
            "[yellow]등록된 sp-* skill이 없습니다.[/yellow] `sp skill sync` 먼저 실행하세요."
        )
        return
    t = Table(title=f"sp-* 자동 생성 skill ({len(folders)})")
    t.add_column("name"); t.add_column("path")
    for f in folders:
        t.add_row(f.name, str(f.relative_to(skills.PROJECT_SKILLS_DIR.parent.parent)))
    console.print(t)


@skill.command("clean")
def skill_clean() -> None:
    """모든 sp-* skill 폴더 삭제 (기존 sm 기반 4개 skill은 유지)."""
    from stockprompt.prompts import skills

    removed = skills.clean_orphans(skills.PROJECT_SKILLS_DIR, valid_names=set())
    if removed:
        console.print(f"[green]✓[/green] 삭제됨: {', '.join(removed)}")
    else:
        console.print("[dim]삭제할 sp-* skill이 없습니다.[/dim]")


# ── hybrid ──────────────────────────────────────────────────────────────────

@cli.group()
def hybrid() -> None:
    """로컬 Ollama(gemma4:12b) 단일 파이프라인 — 뉴스 + 정량 데이터 종합 투자 분석."""


@hybrid.command("analyze")
@click.argument("name")
@click.option("--ticker", "-t", default=None, help="종목 코드 (예: 005930)")
@click.option("--news-limit", default=15, show_default=True, help="수집 뉴스 건수")
@click.option("--ollama-model", default=None, help="Ollama 모델 오버라이드 (기본: gemma4:12b)")
@click.option(
    "--regime",
    type=click.Choice(["BULL", "BEAR", "RANGE"], case_sensitive=False),
    default=None,
    help="시장 국면 직접 지정",
)
@click.option("--auto-classify", is_flag=True, help="KOSPI200 MA 기반 국면 자동 탐지")
@click.option("--use-macro", is_flag=True, help="환율·금리 매크로 보정 포함 국면 탐지")
def hybrid_analyze(
    name: str,
    ticker: str | None,
    news_limit: int,
    ollama_model: str | None,
    regime: str | None,
    auto_classify: bool,
    use_macro: bool,
) -> None:
    """종목명으로 뉴스를 수집하고 gemma4:12b 로 종합 투자 시그널을 스트리밍 출력합니다.

    예: sp hybrid analyze 삼성전자 --ticker 005930
        sp hybrid analyze 삼성전자 --ticker 005930 --use-macro
        sp hybrid analyze 삼성전자 --ticker 005930 --regime BULL
    """
    from stockprompt.services import hybrid_pipeline

    # 국면 결정
    detected_regime = regime
    if detected_regime is None:
        if use_macro:
            from stockprompt.services.market_classifier import classify_with_macro
            r = classify_with_macro()
            detected_regime = r
            console.print(f"[cyan]▶[/cyan] 매크로 국면 탐지: {r.summary()}")
        elif auto_classify:
            from stockprompt.services.market_classifier import classify
            r = classify()
            detected_regime = r.regime
            console.print(f"[cyan]▶[/cyan] 기술적 국면 탐지: {r.summary()}")

    console.print(f"[cyan]▶[/cyan] {name} 분석 시작 → gemma4:12b …\n")
    hybrid_pipeline.run(
        name,
        ticker=ticker,
        news_limit=news_limit,
        ollama_model=ollama_model,
        regime=detected_regime,
        stream=True,
    )


@hybrid.command("score")
@click.argument("tickers", nargs=-1, required=True)
@click.option("--window", default=60, show_default=True, help="RS·Beta 계산 영업일 창")
@click.option("--min-score", default=0.0, show_default=True, help="최소 점수 필터 (0=프로파일 기본값)")
@click.option("--top", default=20, show_default=True, help="상위 N개 출력")
@click.option(
    "--regime",
    type=click.Choice(["BULL", "BEAR", "RANGE"], case_sensitive=False),
    default=None,
    help="국면 직접 지정 (미지정 시 --auto-classify 없으면 RANGE 기본)",
)
@click.option("--auto-classify", is_flag=True, help="KOSPI 200 MA 분석으로 기술적 국면 자동 탐지")
@click.option("--use-macro", is_flag=True, help="환율·연준금리 매크로 보정 포함 국면 탐지")
@click.option("--json-out", is_flag=True, help="JSON 으로 출력")
def hybrid_score(
    tickers: tuple[str, ...],
    window: int,
    min_score: float,
    top: int,
    regime: str | None,
    auto_classify: bool,
    use_macro: bool,
    json_out: bool,
) -> None:
    """종목 코드 목록의 RS·Beta·ROE·PER 점수를 국면별 프로파일로 계산해 순위 출력.

    예: sp hybrid score 005930 000660 --auto-classify
        sp hybrid score 005930 000660 --use-macro   (매크로 보정 포함)
        sp hybrid score 005930 000660 --regime BULL
    """
    import json as _json

    from stockprompt.services.scorer import screen_and_rank

    regime_label = regime or ("매크로 보정 탐지" if use_macro else ("자동 탐지" if auto_classify else "RANGE(기본)"))
    console.print(f"[cyan]▶[/cyan] {len(tickers)}개 종목 스코어링 [국면: {regime_label}] …")
    df = screen_and_rank(
        list(tickers),
        top=top,
        min_score=min_score if min_score > 0 else None,
        window=window,
        regime=regime,
        auto_classify=auto_classify,
        use_macro=use_macro,
    )

    if df.empty:
        console.print("[yellow]스크리닝 통과 종목 없음[/yellow]")
        return

    if json_out:
        console.print(_json.dumps(df.to_dict("records"), ensure_ascii=False, indent=2))
        return

    t = Table(title=f"정량 스코어 상위 {len(df)}개")
    for col in ("rank", "ticker", "name", "total", "rs_score", "beta_score", "roe_score", "per_score", "rs", "b", "roe_pct", "per"):
        t.add_column(col)
    for _, r in df.iterrows():
        def _f(v, fmt=".2f"):
            return "-" if v is None or (isinstance(v, float) and v != v) else format(v, fmt)
        t.add_row(
            str(int(r["rank"])),
            str(r["ticker"]),
            str(r.get("name") or "-"),
            _f(r["total"]),
            _f(r["rs_score"]),
            _f(r["beta_score"]),
            _f(r["roe_score"]),
            _f(r["per_score"]),
            _f(r.get("rs")),
            _f(r.get("b")),
            _f(r.get("roe_pct")),
            _f(r.get("per")),
        )
    console.print(t)


@hybrid.command("screen-analyze")
@click.argument("tickers", nargs=-1, required=True)
@click.option("--screen-top", default=20, show_default=True, help="스크리닝 통과 상위 N개")
@click.option("--min-score", default=0.0, show_default=True, help="최소 점수 (0=프로파일 기본값)")
@click.option("--window", default=60, show_default=True, help="RS·Beta 계산 영업일 창")
@click.option("--news-limit", default=10, show_default=True, help="종목당 뉴스 건수")
@click.option(
    "--regime",
    type=click.Choice(["BULL", "BEAR", "RANGE"], case_sensitive=False),
    default=None,
    help="국면 직접 지정",
)
@click.option("--auto-classify", is_flag=True, help="KOSPI200 MA 로 국면 자동 탐지")
@click.option("--use-macro", is_flag=True, help="환율·금리 매크로 보정 포함 국면 탐지")
@click.option("--ollama-model", default=None, help="Ollama 모델 오버라이드 (기본: gemma4:12b)")
def hybrid_screen_analyze(
    tickers: tuple[str, ...],
    screen_top: int,
    min_score: float,
    window: int,
    regime: str | None,
    auto_classify: bool,
    use_macro: bool,
    news_limit: int,
    ollama_model: str | None,
) -> None:
    """정량 스크리닝(국면 적응형) → 통과 종목 gemma4:12b 종합 분석.

    TICKERS 중 국면 프로파일 기준 통과 종목만 뉴스 + 정량 데이터를 결합하여 분석합니다.

    예: sp hybrid screen-analyze 005930 000660 035420 --auto-classify
        sp hybrid screen-analyze 005930 000660 --regime BEAR --min-score 40
        sp hybrid screen-analyze 005930 000660 --use-macro
    """
    from stockprompt.services.hybrid_pipeline import run_screened_pipeline

    regime_label = regime or ("매크로 탐지" if use_macro else ("자동 탐지" if auto_classify else "RANGE(기본)"))
    console.print(
        f"[cyan]▶[/cyan] {len(tickers)}개 종목 스크리닝 [국면: {regime_label}] → gemma4:12b 파이프라인 …"
    )
    result = run_screened_pipeline(
        list(tickers),
        screen_top=screen_top,
        screen_min_score=min_score if min_score > 0 else None,
        window=window,
        news_limit=news_limit,
        ollama_model=ollama_model,
        regime=regime,
        auto_classify=auto_classify,
        use_macro=use_macro,
        stream=True,
    )

    sc = result["screening"]
    console.print(
        f"[green]✓[/green] 스크리닝: {sc['input_count']}개 → 통과 {sc['passed_count']}개"
    )

    records = sc.get("ranked_df_records", [])
    if records:
        t = Table(title="스크리닝 통과 종목 순위")
        for col in ("rank", "ticker", "name", "total", "rs", "b", "roe_pct", "per"):
            t.add_column(col)
        for r in records:
            def _f(v: Any) -> str:
                return "-" if v is None or (isinstance(v, float) and v != v) else f"{v:.2f}"
            t.add_row(
                str(int(r.get("rank", 0))),
                str(r.get("ticker", "")),
                str(r.get("name") or "-"),
                _f(r.get("total")),
                _f(r.get("rs")),
                _f(r.get("b")),
                _f(r.get("roe_pct")),
                _f(r.get("per")),
            )
        console.print(t)

    # Ollama/Claude 결과 요약
    for pr in result.get("pipeline_results", []):
        name = pr.get("name", "?")
        rel = pr.get("relevant_count", 0)
        sig = pr.get("claude_signal") or {}
        overall = sig.get("overall_signal", "N/A")
        summary = sig.get("summary", "")
        console.print(
            f"\n[bold]{name}[/bold] — 뉴스 관련 {rel}건 | 시그널: {overall}"
        )
        if summary:
            console.print(f"  {summary}")


@hybrid.command("check-ollama")
@click.option("--model", default=None, help="확인할 모델 (기본: 설정값)")
def hybrid_check_ollama(model: str | None) -> None:
    """로컬 Ollama 서버 연결 상태와 모델 확인."""
    from stockprompt.adapters.ollama import OllamaClient
    from stockprompt.config import settings

    client = OllamaClient(model=model)
    if client.is_available():
        m = model or settings.ollama_model
        console.print(f"[green]✓[/green] Ollama 서버 연결 OK ({settings.ollama_base_url})")
        console.print(f"[green]✓[/green] 사용 모델: {m}")
    else:
        console.print(
            f"[red]✗[/red] Ollama 서버에 연결할 수 없습니다 ({settings.ollama_base_url})\n"
            "  → `ollama serve` 를 실행한 뒤 다시 시도하세요."
        )


# ── market ──────────────────────────────────────────────────────────────────

@cli.group()
def market() -> None:
    """시장 국면 분류 (KOSPI 200 MA 기반)."""


@market.command("regime")
@click.option("--macro", is_flag=True, help="환율·연준금리 매크로 보정 포함 분석")
@click.option("--json-out", is_flag=True, help="JSON 으로 출력")
def market_regime(macro: bool, json_out: bool) -> None:
    """현재 KOSPI 200 국면(BULL/BEAR/RANGE)을 MA20·MA60 기준으로 판별.

    --macro 플래그를 추가하면 USD/KRW 환율·연준금리를 결합해
    기술적 BULL 신호에 매크로 위험 보정을 적용한다.

    예: sp market regime
        sp market regime --macro
    """
    import json as _json

    from stockprompt.services.market_classifier import classify, classify_with_macro

    if macro:
        console.print("[cyan]▶[/cyan] KOSPI 200 + 매크로(환율·금리) 국면 분석 중 …")
        result = classify_with_macro()
    else:
        console.print("[cyan]▶[/cyan] KOSPI 200 기술적 국면 분석 중 …")
        result = classify()

    if json_out:
        out: dict = {
            "regime": result.regime.value,
            "regime_ko": result.regime.label_ko,
            "intensity": result.intensity,
            "price": result.price,
            "ma20": result.ma20,
            "ma60": result.ma60,
            "ma20_slope": result.ma20_slope,
            "ma_gap_pct": result.ma_gap_pct,
            "as_of": str(result.as_of),
        }
        if result.macro_risk is not None:
            mr = result.macro_risk
            out["macro"] = {
                "risk_level": mr.level.value,
                "fx": {
                    "rate": mr.fx.rate,
                    "ma20": mr.fx.ma20,
                    "divergence_pct": mr.fx.divergence_pct,
                    "risk": mr.fx.risk.value,
                    "source": mr.fx.source,
                },
                "rate": {
                    "current": mr.rate.current_rate,
                    "lookback_avg": mr.rate.lookback_avg,
                    "delta_bp": mr.rate.delta_bp,
                    "trend": mr.rate.trend.value,
                    "source": mr.rate.source,
                },
            }
        console.print(_json.dumps(out, ensure_ascii=False, indent=2))
        return

    regime_color = {"BULL": "green", "BEAR": "red", "RANGE": "yellow"}[result.regime.value]
    intensity_bar = "█" * int(result.intensity * 10) + "░" * (10 - int(result.intensity * 10))
    console.print(
        f"[bold {regime_color}]{result.regime.value}[/bold {regime_color}] "
        f"({result.regime.label_ko})  기준일: {result.as_of}  "
        f"intensity: {intensity_bar} {result.intensity:.2f}"
    )

    t = Table(show_header=True)
    t.add_column("항목", style="dim")
    t.add_column("값", justify="right")
    t.add_row("KOSPI200 현재가", f"{result.price:,.1f}")
    t.add_row("MA20", f"{result.ma20:,.1f}")
    t.add_row("MA60", f"{result.ma60:,.1f}")
    slope_arrow = "↑" if result.ma20_slope > 0 else ("↓" if result.ma20_slope < 0 else "→")
    t.add_row("MA20 기울기 (5일)", f"{result.ma20_slope:+.2f} {slope_arrow}")
    t.add_row("MA20 vs MA60 갭", f"{result.ma_gap_pct:+.2f}%")

    if result.macro_risk is not None:
        mr = result.macro_risk
        risk_color = {"HIGH": "red", "MEDIUM": "yellow", "LOW": "green"}[mr.level.value]
        t.add_row("", "")
        t.add_row(f"매크로 위험", f"[{risk_color}]{mr.level.value}[/{risk_color}]")
        t.add_row("  USD/KRW", mr.fx.summary())
        t.add_row("  연준금리", mr.rate.summary())
        t.add_row("  국면 강도 (intensity)", f"{result.intensity:.2f}")

    console.print(t)
    console.print(f"\n[dim]{result.summary()}[/dim]")


@market.command("profiles")
def market_profiles() -> None:
    """국면별 ScoringProfile(가중치·임계값) 목록을 출력."""
    from stockprompt.services.scorer import _PROFILES

    for key, p in _PROFILES.items():
        console.print(f"\n[bold]{key}[/bold] — {p.label}")
        t = Table(show_header=False)
        t.add_column("항목", style="dim")
        t.add_column("값")
        t.add_row("가중치", f"RS {p.weight_rs:.0f}  Beta {p.weight_beta:.0f}  ROE {p.weight_roe:.0f}  PER {p.weight_per:.0f}")
        t.add_row("Beta 선호", f"center={p.beta_center:.2f}, radius={p.beta_radius:.2f}")
        t.add_row("최소 통과 점수", str(p.min_score))
        t.add_row("하드필터 RS 최소", str(p.rs_min or "-"))
        t.add_row("하드필터 ROE 최소", f"{p.roe_min}%" if p.roe_min else "-")
        t.add_row("하드필터 Beta 최대", str(p.beta_max or "-"))
        console.print(t)


if __name__ == "__main__":
    cli()
