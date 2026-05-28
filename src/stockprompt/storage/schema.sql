-- stockmanager SQLite schema

CREATE TABLE IF NOT EXISTS tickers (
    ticker      TEXT PRIMARY KEY,            -- 6-digit KRX code
    name        TEXT NOT NULL,
    market      TEXT,                        -- KOSPI / KOSDAQ / KONEX
    sector      TEXT,
    industry    TEXT,
    corp_code   TEXT,                        -- DART 8-digit corp code
    updated_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tickers_corp_code ON tickers(corp_code);

CREATE TABLE IF NOT EXISTS filings (
    rcept_no    TEXT PRIMARY KEY,            -- DART 14-digit receipt no
    ticker      TEXT,
    corp_code   TEXT NOT NULL,
    corp_name   TEXT,
    report_nm   TEXT NOT NULL,               -- 보고서명
    rcept_dt    TEXT NOT NULL,               -- YYYY-MM-DD
    flr_nm      TEXT,                        -- 공시제출인
    rm          TEXT,                        -- 비고
    fetched_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_filings_ticker_dt ON filings(ticker, rcept_dt);
CREATE INDEX IF NOT EXISTS idx_filings_corp_dt ON filings(corp_code, rcept_dt);

-- Normalized financial line items from DART
-- One row per (ticker, period, account, fs_div)
CREATE TABLE IF NOT EXISTS financials (
    ticker         TEXT NOT NULL,
    bsns_year      INTEGER NOT NULL,         -- 사업연도
    reprt_code     TEXT NOT NULL,            -- 11013 1Q / 11012 반기 / 11014 3Q / 11011 사업
    fs_div         TEXT NOT NULL,            -- CFS(연결) / OFS(별도)
    sj_div         TEXT NOT NULL,            -- BS / IS / CIS / CF / SCE
    account_id     TEXT,                     -- ifrs-full_* or k-ifrs id
    account_nm     TEXT NOT NULL,            -- 계정명 (예: 매출액)
    thstrm_amount  REAL,                     -- 당기 금액
    frmtrm_amount  REAL,                     -- 전기
    bfefrmtrm_amount REAL,                   -- 전전기
    currency       TEXT DEFAULT 'KRW',
    fetched_at     TEXT NOT NULL,
    PRIMARY KEY (ticker, bsns_year, reprt_code, fs_div, sj_div, account_nm)
);

CREATE INDEX IF NOT EXISTS idx_financials_ticker_year ON financials(ticker, bsns_year);

-- Shares outstanding (주식의 총수) from DART
CREATE TABLE IF NOT EXISTS shares_outstanding (
    ticker          TEXT NOT NULL,
    bsns_year       INTEGER NOT NULL,
    reprt_code      TEXT NOT NULL,
    stock_type      TEXT NOT NULL,            -- 보통주 / 우선주 / 합계
    issued_total    REAL,                     -- istc_totqy (발행주식의 총수, 실제)
    authorized      REAL,                     -- isu_stock_totqy (정관상 발행한도)
    treasury        REAL,                     -- tesstk_co
    distributed     REAL,                     -- distb_stock_co
    stlm_dt         TEXT,                     -- 결산일
    fetched_at      TEXT NOT NULL,
    PRIMARY KEY (ticker, bsns_year, reprt_code, stock_type)
);

-- Track ingestion runs for incremental updates
CREATE TABLE IF NOT EXISTS ingest_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    kind         TEXT NOT NULL,              -- prices / marketcap / financials / filings / tickers
    ticker       TEXT,
    params       TEXT,                       -- JSON of input params
    rows         INTEGER,
    status       TEXT NOT NULL,              -- ok / error
    error        TEXT,
    ran_at       TEXT NOT NULL
);
