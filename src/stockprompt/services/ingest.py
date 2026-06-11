"""Ingest orchestration — fetch from adapters, persist to storage."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from stockprompt.adapters import dart, krx
from stockprompt.storage import cache
from stockprompt.storage.db import connection, log_ingest, now_iso


# ---------- ticker master ----------

def ingest_ticker_master(market: str = "ALL") -> int:
    df = krx.list_tickers(market=market)
    if df.empty:
        return 0
    ts = now_iso()
    with connection() as conn:
        for row in df.itertuples(index=False):
            conn.execute(
                """INSERT INTO tickers (ticker, name, market, updated_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(ticker) DO UPDATE SET
                     name=excluded.name,
                     market=excluded.market,
                     updated_at=excluded.updated_at""",
                (row.ticker, row.name, row.market, ts),
            )
    log_ingest("tickers", params={"market": market}, rows=len(df))
    return len(df)


def upsert_ticker(ticker: str, name: str | None = None, corp_code: str | None = None) -> None:
    name = name or krx.ticker_name(ticker)
    with connection() as conn:
        conn.execute(
            """INSERT INTO tickers (ticker, name, corp_code, updated_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(ticker) DO UPDATE SET
                 name=COALESCE(excluded.name, tickers.name),
                 corp_code=COALESCE(excluded.corp_code, tickers.corp_code),
                 updated_at=excluded.updated_at""",
            (ticker, name, corp_code, now_iso()),
        )


def ensure_corp_code(ticker: str) -> str | None:
    with connection() as conn:
        row = conn.execute(
            "SELECT corp_code FROM tickers WHERE ticker = ?", (ticker,)
        ).fetchone()
    if row and row["corp_code"]:
        return row["corp_code"]
    code = dart.corp_code(ticker)
    if code:
        upsert_ticker(ticker, corp_code=code)
    return code


# ---------- prices / marketcap ----------

def _resolve_start(kind: str, ticker: str, start: str | date | None, years_back: int) -> str:
    if start:
        return str(start)
    last = cache.last_date(kind, ticker)
    if last is not None:
        return (last + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    return (date.today() - timedelta(days=365 * years_back)).strftime("%Y-%m-%d")


def ingest_prices(
    ticker: str,
    start: str | date | None = None,
    end: str | date | None = None,
    years_back: int = 5,
) -> int:
    start_s = _resolve_start("prices", ticker, start, years_back)
    df = krx.get_ohlcv(ticker, start_s, end)
    rows = cache.save("prices", ticker, df) if not df.empty else 0
    upsert_ticker(ticker)
    log_ingest("prices", ticker=ticker, params={"start": start_s, "end": str(end) if end else None}, rows=len(df))
    return rows


def ingest_marketcap(
    ticker: str,
    start: str | date | None = None,
    end: str | date | None = None,
    years_back: int = 5,
) -> int:
    """Fetch market cap + KRX fundamentals (PER/PBR/etc) and merge into one parquet."""
    start_s = _resolve_start("marketcap", ticker, start, years_back)
    mc = krx.get_market_cap(ticker, start_s, end)
    fd = krx.get_fundamental(ticker, start_s, end)
    if mc.empty and fd.empty:
        log_ingest("marketcap", ticker=ticker, params={"start": start_s}, rows=0)
        return 0
    merged = mc.join(fd, how="outer") if not mc.empty and not fd.empty else (mc if not mc.empty else fd)
    rows = cache.save("marketcap", ticker, merged)
    upsert_ticker(ticker)
    log_ingest("marketcap", ticker=ticker, params={"start": start_s, "end": str(end) if end else None}, rows=len(merged))
    return rows


# ---------- DART filings ----------

def ingest_filings(
    ticker: str,
    start: str | date | None = None,
    end: str | date | None = None,
    years_back: int = 3,
    kind: str = "A",
) -> int:
    start_s = str(start) if start else (date.today() - timedelta(days=365 * years_back)).strftime("%Y-%m-%d")
    end_s = str(end) if end else date.today().strftime("%Y-%m-%d")

    df = dart.list_filings(ticker, start=start_s, end=end_s, kind=kind)
    if df.empty:
        log_ingest("filings", ticker=ticker, params={"start": start_s, "end": end_s}, rows=0)
        return 0

    ts = now_iso()
    with connection() as conn:
        for r in df.to_dict(orient="records"):
            conn.execute(
                """INSERT INTO filings (rcept_no, ticker, corp_code, corp_name, report_nm, rcept_dt, flr_nm, rm, fetched_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(rcept_no) DO UPDATE SET
                     report_nm=excluded.report_nm,
                     rcept_dt=excluded.rcept_dt,
                     flr_nm=excluded.flr_nm,
                     rm=excluded.rm,
                     fetched_at=excluded.fetched_at""",
                (
                    str(r.get("rcept_no", "")),
                    ticker,
                    str(r.get("corp_code", "")),
                    r.get("corp_name"),
                    r.get("report_nm"),
                    _to_iso_date(r.get("rcept_dt")),
                    r.get("flr_nm"),
                    r.get("rm"),
                    ts,
                ),
            )
    log_ingest("filings", ticker=ticker, params={"start": start_s, "end": end_s}, rows=len(df))
    return len(df)


def _to_iso_date(s) -> str | None:
    if not s:
        return None
    s = str(s)
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:]}"
    return s


# ---------- DART financials ----------

def ingest_financials(
    ticker: str,
    bsns_year: int,
    reprt: str = "FY",
    fs_div: str = "CFS",
) -> int:
    df = dart.financial_statement(ticker, bsns_year, reprt=reprt, fs_div=fs_div)
    if df.empty:
        log_ingest(
            "financials",
            ticker=ticker,
            params={"year": bsns_year, "reprt": reprt, "fs_div": fs_div},
            rows=0,
        )
        return 0

    reprt_code = dart.REPRT_CODES[reprt.upper()]
    ts = now_iso()
    with connection() as conn:
        for r in df.to_dict(orient="records"):
            conn.execute(
                """INSERT INTO financials
                     (ticker, bsns_year, reprt_code, fs_div, sj_div, account_id, account_nm,
                      thstrm_amount, frmtrm_amount, bfefrmtrm_amount, currency, fetched_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(ticker, bsns_year, reprt_code, fs_div, sj_div, account_nm)
                   DO UPDATE SET
                     account_id=excluded.account_id,
                     thstrm_amount=excluded.thstrm_amount,
                     frmtrm_amount=excluded.frmtrm_amount,
                     bfefrmtrm_amount=excluded.bfefrmtrm_amount,
                     currency=excluded.currency,
                     fetched_at=excluded.fetched_at""",
                (
                    ticker,
                    int(bsns_year),
                    reprt_code,
                    fs_div,
                    r.get("sj_div"),
                    r.get("account_id"),
                    r.get("account_nm"),
                    _to_num(r.get("thstrm_amount")),
                    _to_num(r.get("frmtrm_amount")),
                    _to_num(r.get("bfefrmtrm_amount")),
                    r.get("currency") or "KRW",
                    ts,
                ),
            )
    upsert_ticker(ticker)
    log_ingest(
        "financials",
        ticker=ticker,
        params={"year": bsns_year, "reprt": reprt, "fs_div": fs_div},
        rows=len(df),
    )
    return len(df)


def ingest_shares(ticker: str, bsns_year: int, reprt: str = "FY") -> int:
    df = dart.shares_total(ticker, bsns_year, reprt=reprt)
    if df.empty:
        log_ingest("shares", ticker=ticker, params={"year": bsns_year, "reprt": reprt}, rows=0)
        return 0
    reprt_code = dart.REPRT_CODES[reprt.upper()]
    ts = now_iso()
    with connection() as conn:
        for r in df.to_dict(orient="records"):
            stock_type = r.get("se") or "합계"
            conn.execute(
                """INSERT INTO shares_outstanding
                     (ticker, bsns_year, reprt_code, stock_type, issued_total, authorized, treasury, distributed, stlm_dt, fetched_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(ticker, bsns_year, reprt_code, stock_type)
                   DO UPDATE SET
                     issued_total=excluded.issued_total,
                     authorized=excluded.authorized,
                     treasury=excluded.treasury,
                     distributed=excluded.distributed,
                     stlm_dt=excluded.stlm_dt,
                     fetched_at=excluded.fetched_at""",
                (
                    ticker,
                    int(bsns_year),
                    reprt_code,
                    stock_type,
                    _to_num(r.get("istc_totqy")),
                    _to_num(r.get("isu_stock_totqy")),
                    _to_num(r.get("tesstk_co")),
                    _to_num(r.get("distb_stock_co")),
                    r.get("stlm_dt"),
                    ts,
                ),
            )
    log_ingest("shares", ticker=ticker, params={"year": bsns_year, "reprt": reprt}, rows=len(df))
    return len(df)


def _to_num(v) -> float | None:
    if v is None or v == "":
        return None
    s = str(v).replace(",", "").strip()
    if not s or s == "-":
        return None
    try:
        return float(s)
    except ValueError:
        return None


# ---------- one-shot bundle ----------

def ingest_all(ticker: str, years_back: int = 5) -> dict:
    """Fetch everything for a single ticker. Returns counts per kind."""
    from datetime import date as _date

    ensure_corp_code(ticker)
    result = {
        "prices": ingest_prices(ticker, years_back=years_back),
        "filings": ingest_filings(ticker, years_back=min(years_back, 3)),
    }
    # Latest N years of annual financials + shares
    current_yr = _date.today().year
    fin_count = 0
    shr_count = 0
    for yr in range(current_yr - years_back, current_yr):
        try:
            fin_count += ingest_financials(ticker, yr, reprt="FY", fs_div="CFS")
            shr_count += ingest_shares(ticker, yr, reprt="FY")
        except Exception:  # noqa: BLE001 — best-effort; year may not exist yet
            pass
    result["financials_FY"] = fin_count
    result["shares_FY"] = shr_count
    return result


# ---------- NPS (국민연금) holdings ----------

def ingest_nps_holdings(
    since: str,
    until: str | None = None,
    reporter: str = "국민연금공단",
    progress_cb=None,
) -> pd.DataFrame:
    """전체 상장사 순회 → reporter 대량보유 공시 수집 → DataFrame 반환.

    Args:
        since: 조회 시작일 YYYYMMDD
        until: 조회 종료일 YYYYMMDD (None = 제한 없음)
        reporter: 필터할 보고자 (기본: 국민연금공단)
        progress_cb: (current, total, corp_name) → None 콜백 (진행 표시용)

    Returns:
        컬럼: 공시접수일, 회사코드, 회사명, 보고자, 보유비율, 보유비율증감
    """
    import time

    corps = dart.all_corp_codes()
    total = len(corps)
    results = []

    for i, corp in enumerate(corps):
        if progress_cb:
            progress_cb(i + 1, total, corp["corp_name"])

        try:
            items = dart.majorstock_by_corp(corp["corp_code"])
            for item in items:
                rcept_dt = item.get("rcept_dt", "")
                if item.get("repror") != reporter:
                    continue
                if rcept_dt < since:
                    continue
                if until and rcept_dt > until:
                    continue
                results.append({
                    "공시접수일": rcept_dt,
                    "회사코드": corp["stock_code"],
                    "회사명": item.get("corp_name", corp["corp_name"]),
                    "보고자": item.get("repror", ""),
                    "보유비율": item.get("stkrt", ""),
                    "보유비율증감": item.get("stkrt_irds", ""),
                })
            time.sleep(0.01)
        except Exception:  # noqa: BLE001
            continue

    if not results:
        return pd.DataFrame(columns=["공시접수일", "회사코드", "회사명", "보고자", "보유비율", "보유비율증감"])

    df = pd.DataFrame(results).drop_duplicates()
    df = df.sort_values("공시접수일")
    return df


def nps_holdings_path(since: str, until: str | None = None) -> "Path":
    """NPS CSV 저장 경로."""
    from stockprompt.config import settings as _s
    suffix = f"_{until}" if until else ""
    return _s.data_dir / f"nps_holdings_{since}{suffix}.csv"
