"""Weekly screening: KRX bulk fetch or xlsx files → filters → Top N."""

from __future__ import annotations

import unicodedata
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from pykrx import stock


# ---------- KRX auto-fetch ----------

def _krx_fmt(d: date) -> str:
    return d.strftime("%Y%m%d")


def _week_ranges(end: date, weeks: int) -> list[tuple[date, date]]:
    """Return [(monday, friday), ...] for the last N completed weeks ending ≤ end."""
    end_ts = pd.Timestamp(end)
    week_ends = pd.date_range(end=end_ts, periods=weeks, freq="W-FRI")
    return [((w - pd.Timedelta(days=4)).date(), w.date()) for w in week_ends]


def fetch_krx_weekly(
    weeks: int = 4,
    end: date | None = None,
    markets: tuple[str, ...] = ("KOSPI", "KOSDAQ"),
) -> pd.DataFrame:
    """Fetch wide-form weekly data from KRX bulk endpoints.

    Returns columns: ticker, name, market, mcap, w1..wN, vol1..volN
    """
    end = end or date.today()
    ranges = _week_ranges(end, weeks)

    # 1) Market-cap + name snapshot as of latest week's end
    snap_end = ranges[-1][1]
    snapshots = []
    for mkt in markets:
        df = stock.get_market_ohlcv_by_ticker(_krx_fmt(snap_end), market=mkt)
        if df is None or df.empty:
            continue
        df = df.rename(columns={"시가총액": "mcap"})[["mcap"]]
        df["market"] = mkt
        df.index.name = "ticker"
        snapshots.append(df.reset_index())
    if not snapshots:
        raise RuntimeError("KRX 스냅샷 조회 실패 — KRX_ID/KRX_PW 확인")
    snap = pd.concat(snapshots, ignore_index=True)

    # 2) Weekly returns + volume per week per market
    weekly_chunks = []
    for i, (ws, we) in enumerate(ranges, start=1):
        for mkt in markets:
            df = stock.get_market_price_change_by_ticker(_krx_fmt(ws), _krx_fmt(we), market=mkt)
            if df is None or df.empty:
                continue
            df = df.rename(columns={"종목명": "name", "등락률": "ret", "거래대금": "vol"})[
                ["name", "ret", "vol"]
            ]
            df["week"] = i
            df["market"] = mkt
            df.index.name = "ticker"
            weekly_chunks.append(df.reset_index())
    if not weekly_chunks:
        raise RuntimeError("KRX 주간 등락률 조회 실패")
    long_df = pd.concat(weekly_chunks, ignore_index=True)

    # 3) Pivot to wide
    ret_wide = long_df.pivot_table(
        index=["ticker", "name", "market"], columns="week", values="ret"
    ).reset_index()
    ret_wide.columns = ["ticker", "name", "market"] + [f"w{i}" for i in range(1, weeks + 1)]

    vol_wide = long_df.pivot_table(index="ticker", columns="week", values="vol").reset_index()
    vol_wide.columns = ["ticker"] + [f"vol{i}" for i in range(1, weeks + 1)]

    wide = ret_wide.merge(vol_wide, on="ticker", how="left").merge(
        snap[["ticker", "mcap"]], on="ticker", how="left"
    )
    return wide


# ---------- daily snapshot ----------

def fetch_krx_daily(
    target_date: date | None = None,
    markets: tuple[str, ...] = ("KOSPI", "KOSDAQ"),
    lookback_days: int = 7,
) -> tuple[pd.DataFrame, date]:
    """단일 일자 전종목 스냅샷. target_date가 비거래일이면 가장 가까운 직전 거래일로 폴백.

    Returns (df, actual_date_used). df columns:
      ticker, market, open, high, low, close, volume, value, change, mcap
    """
    target = target_date or date.today()
    for delta in range(lookback_days):
        d = target - timedelta(days=delta)
        chunks = []
        for mkt in markets:
            df = stock.get_market_ohlcv_by_ticker(_krx_fmt(d), market=mkt)
            if df is None or df.empty:
                continue
            df = df.rename(
                columns={
                    "시가": "open", "고가": "high", "저가": "low", "종가": "close",
                    "거래량": "volume", "거래대금": "value",
                    "등락률": "change", "시가총액": "mcap",
                }
            )
            df["market"] = mkt
            df.index.name = "ticker"
            chunks.append(df.reset_index())
        if not chunks:
            continue
        result = pd.concat(chunks, ignore_index=True)
        # pykrx returns all-zero rows for non-trading days — detect via volume sum
        if result["volume"].sum() == 0:
            continue
        return result, d
    raise RuntimeError(f"최근 {lookback_days}일 내 거래일을 찾을 수 없음 (target={target})")


def _attach_names(df: pd.DataFrame) -> pd.DataFrame:
    """SQLite tickers 테이블에서 종목명 붙임. 비어있으면 KRX에서 마스터 갱신."""
    from stockprompt.services.ingest import ingest_ticker_master
    from stockprompt.storage.db import connection

    with connection() as conn:
        n = conn.execute("SELECT COUNT(*) AS n FROM tickers").fetchone()["n"]
    if n < 100:
        ingest_ticker_master()

    with connection() as conn:
        rows = conn.execute("SELECT ticker, name FROM tickers").fetchall()
    names = pd.DataFrame([dict(r) for r in rows])
    out = df.merge(names, on="ticker", how="left")
    # KRX에는 있지만 ticker master에는 없는 경우 → name=None → ticker로 대체
    out["name"] = out["name"].fillna(out["ticker"])
    return out


def screen_daily(
    target_date: date | None = None,
    top: int = 100,
    change_min: float = 2.0,
    down_top: int = 20,
) -> tuple[pd.DataFrame, pd.DataFrame, date]:
    """거래대금 상위 종목 중 +change_min% 이상만 추리고, 별도로 거래대금 상위 중 하락도 반환.

    Returns (up_df, down_df, actual_date)
    """
    raw, used_date = fetch_krx_daily(target_date)
    raw = _attach_names(raw)
    raw = raw.sort_values("value", ascending=False).reset_index(drop=True)
    raw["rank_by_value"] = raw.index + 1

    # 거래대금 상위에서 우선 컷 (top*3 정도 풀에서 필터)
    pool = raw.head(max(top * 3, 200))
    up = pool[pool["change"] >= change_min].head(top).reset_index(drop=True)
    down = pool[pool["change"] < 0].head(down_top).reset_index(drop=True)
    return up, down, used_date


# ---------- daily rendering ----------

def daily_to_markdown(
    up: pd.DataFrame,
    down: pd.DataFrame,
    used_date: date,
    change_min: float,
    top: int,
) -> str:
    lines = [
        f"# 거래대금 상위 종목 — {used_date.strftime('%Y-%m-%d')} ({['월','화','수','목','금','토','일'][used_date.weekday()]})",
        "",
        f"- 필터: 거래대금 상위 풀 중 등락률 ≥ +{change_min:.1f}%, 상위 {top}",
        "",
        f"## 📈 상승 종목 ({len(up)}개)",
        "",
        "| 순위 | 종목코드 | 종목명 | 시장 | 종가 | 등락률 | 거래대금 | 시총 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for _, r in up.iterrows():
        lines.append(
            f"| {int(r['rank_by_value'])} | {r['ticker']} | {r['name']} | {r['market']} | "
            f"{int(r['close']):,} | +{r['change']:.2f}% | {_fmt_amt(r['value'])} | {_fmt_amt(r['mcap'])} |"
        )
    if not down.empty:
        lines += [
            "",
            f"## ⚠️ 거래대금 상위 하락 종목 ({len(down)}개)",
            "",
            "| 순위 | 종목코드 | 종목명 | 시장 | 종가 | 등락률 | 거래대금 |",
            "|---|---|---|---|---|---|---|",
        ]
        for _, r in down.iterrows():
            lines.append(
                f"| {int(r['rank_by_value'])} | {r['ticker']} | {r['name']} | {r['market']} | "
                f"{int(r['close']):,} | {r['change']:.2f}% | {_fmt_amt(r['value'])} |"
            )
    lines.append("")
    return "\n".join(lines)


# ---------- xlsx mode ----------

_COL_ALIASES = {
    "ticker": ["종목코드", "단축코드", "코드"],
    "name": ["종목명", "한글종목명"],
    "market": ["시장구분", "시장", "소속부"],
    "ret": ["주간등락률", "등락률", "수익률", "주간수익률"],
    "mcap": ["시가총액", "시총"],
    "vol": ["거래대금", "주간거래대금"],
}


def _norm(s: str) -> str:
    return (
        unicodedata.normalize("NFKC", str(s))
        .strip()
        .replace(" ", "")
        .replace("(%)", "")
        .replace("(원)", "")
    )


def _resolve_columns(df: pd.DataFrame) -> dict[str, str]:
    norm_to_real = {_norm(c): c for c in df.columns}
    out = {}
    for canonical, aliases in _COL_ALIASES.items():
        for alias in aliases:
            if _norm(alias) in norm_to_real:
                out[canonical] = norm_to_real[_norm(alias)]
                break
        if canonical not in out:
            raise ValueError(
                f"엑셀 컬럼 매칭 실패: '{canonical}' (시도: {aliases}, 실제 컬럼: {list(df.columns)})"
            )
    return out


def _to_num(s: pd.Series) -> pd.Series:
    if s.dtype.kind in "fi":
        return s.astype(float)
    return pd.to_numeric(
        s.astype(str).str.replace(",", "").str.replace("%", "").str.strip(),
        errors="coerce",
    )


def fetch_xlsx_weekly(paths: list[Path]) -> pd.DataFrame:
    """Wide DataFrame from N xlsx files (oldest → latest)."""
    weeks = len(paths)
    per_week = []
    for p in paths:
        raw = pd.read_excel(p)
        cols = _resolve_columns(raw)
        df = pd.DataFrame(
            {
                "ticker": raw[cols["ticker"]].astype(str).str.zfill(6),
                "name": raw[cols["name"]].astype(str),
                "market": raw[cols["market"]].astype(str).str.strip(),
                "ret": _to_num(raw[cols["ret"]]),
                "mcap": _to_num(raw[cols["mcap"]]),
                "vol": _to_num(raw[cols["vol"]]),
            }
        ).dropna(subset=["ticker", "ret"])
        per_week.append(df)

    wide = per_week[0][["ticker"]].copy()
    for i, df in enumerate(per_week, start=1):
        wide = wide.merge(
            df[["ticker", "ret", "vol"]].rename(columns={"ret": f"w{i}", "vol": f"vol{i}"}),
            on="ticker",
            how="outer",
        )
    # name/market/mcap from latest week
    latest = per_week[-1][["ticker", "name", "market", "mcap"]]
    wide = wide.merge(latest, on="ticker", how="left")
    return wide


# ---------- shared filter ----------

def screen(
    wide: pd.DataFrame,
    weeks: int = 4,
    mcap_min: float = 5e10,         # 500억
    vol_min: float = 1e9,           # 10억
    cum_mult: float = 1.5,
    outlier_pct: float = 40.0,
    top: int = 20,
) -> pd.DataFrame:
    w_cols = [f"w{i}" for i in range(1, weeks + 1)]
    v_cols = [f"vol{i}" for i in range(1, weeks + 1)]

    wide = wide.dropna(subset=w_cols + ["mcap"]).copy()
    wide["avg_vol"] = wide[v_cols].mean(axis=1)

    # Cumulative compounded return (%)
    cum = (wide[w_cols] / 100 + 1).prod(axis=1) - 1
    wide["cum"] = cum * 100

    # Market mean cumulative (per market)
    wide["market_mean_cum"] = wide.groupby("market")["cum"].transform("mean")
    threshold = wide["market_mean_cum"] * cum_mult

    f_pos = (wide[w_cols] > 0).all(axis=1)
    f_cum = wide["cum"] >= threshold
    f_mcap = wide["mcap"] >= mcap_min
    f_vol = wide["avg_vol"] >= vol_min
    f_out = (wide[w_cols].abs() < outlier_pct).all(axis=1)

    keep = wide[f_pos & f_cum & f_mcap & f_vol & f_out].copy()
    keep["std"] = keep[w_cols].std(axis=1)
    keep["mean"] = keep[w_cols].mean(axis=1)
    keep["cv"] = keep["std"] / keep["mean"]
    keep = keep.sort_values("std", ascending=True).head(top).reset_index(drop=True)
    keep.insert(0, "rank", keep.index + 1)
    return keep


# ---------- rendering ----------

def _fmt_pct(x) -> str:
    return "-" if pd.isna(x) else f"{x:+.2f}"


def _fmt_amt(x) -> str:
    if pd.isna(x):
        return "-"
    if abs(x) >= 1e12:
        return f"{x/1e12:.2f}조"
    if abs(x) >= 1e8:
        return f"{x/1e8:.0f}억"
    return f"{x:,.0f}"


def to_markdown(df: pd.DataFrame, weeks: int = 4) -> str:
    if df.empty:
        return "_정량 필터 통과 종목 0개. 임계값 또는 입력 데이터 확인 필요._\n"
    w_cols = [f"w{i}" for i in range(1, weeks + 1)]
    header = (
        ["순위", "종목코드", "종목명", "시장"]
        + [f"W{i}" for i in range(1, weeks + 1)]
        + ["누적", "σ", "CV", "시총", "평균거래대금"]
    )
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    for _, r in df.iterrows():
        row = [
            str(int(r["rank"])),
            str(r["ticker"]),
            str(r["name"]),
            str(r["market"]),
        ]
        row += [_fmt_pct(r[c]) for c in w_cols]
        row += [
            _fmt_pct(r["cum"]),
            f"{r['std']:.2f}",
            f"{r['cv']:.2f}",
            _fmt_amt(r["mcap"]),
            _fmt_amt(r["avg_vol"]),
        ]
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    market_means = df.groupby("market")["market_mean_cum"].first()
    for m, v in market_means.items():
        lines.append(f"_{m} {weeks}주 평균 누적: {v:+.2f}% / 1.5x 임계: {v*1.5:+.2f}%_")
    return "\n".join(lines)
