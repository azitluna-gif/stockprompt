"""미국장 일간 스캔 — S&P 500 + NASDAQ-100 종목의 등락률·거래대금·섹터 요약.

`/Users/elby/projects/bigbluepig/usdailyscan/us_daily_scan.py`의 핵심 로직을
이식한 모듈. yfinance로 일간 OHLCV를 벌크 다운로드하고, Wikipedia에서 GICS
섹터/산업 메타데이터를 매핑한 뒤, 섹터별 평균 등락률·거래대금·상하위 종목을
집계해 프롬프트 빌더가 바로 쓸 수 있는 dict 구조로 반환.

stdout 로깅 없음 (Click stderr는 빌더 레이어에서 처리).
"""

from __future__ import annotations

from typing import Any

import pandas as pd
import requests


WIKI_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    )
}


def _fetch_wiki_tables(url: str) -> list[pd.DataFrame]:
    from io import StringIO

    r = requests.get(url, headers=WIKI_HEADERS, timeout=20)
    r.raise_for_status()
    return pd.read_html(StringIO(r.text))


def _get_sp500() -> tuple[list[str], dict, dict, dict]:
    try:
        tables = _fetch_wiki_tables("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies")
        df = tables[0]
        df["Symbol"] = df["Symbol"].astype(str).str.replace(".", "-", regex=False)
        return (
            df["Symbol"].tolist(),
            dict(zip(df["Symbol"], df["GICS Sector"], strict=True)),
            dict(zip(df["Symbol"], df["GICS Sub-Industry"], strict=True)),
            dict(zip(df["Symbol"], df["Security"], strict=True)),
        )
    except Exception:  # noqa: BLE001
        return [], {}, {}, {}


def _get_nasdaq100() -> tuple[list[str], dict, dict, dict]:
    try:
        tables = _fetch_wiki_tables("https://en.wikipedia.org/wiki/Nasdaq-100")
        target = None
        for t in tables:
            cols = [str(c).strip() for c in t.columns]
            if any(c in cols for c in ("Ticker", "Symbol")) and any(
                c in cols for c in ("Company", "Security")
            ):
                target = t
                break
        if target is None:
            return [], {}, {}, {}
        target.columns = [str(c).strip() for c in target.columns]
        sym_col = "Ticker" if "Ticker" in target.columns else "Symbol"
        name_col = "Company" if "Company" in target.columns else "Security"
        sector_col = next(
            (c for c in target.columns if "Sector" in c or "GICS Sector" in c), None
        )
        industry_col = next(
            (c for c in target.columns if "Sub-Industry" in c or "Industry" in c), None
        )
        target[sym_col] = target[sym_col].astype(str).str.replace(".", "-", regex=False)
        tickers = target[sym_col].tolist()
        return (
            tickers,
            dict(zip(tickers, target[sector_col], strict=True)) if sector_col else {},
            dict(zip(tickers, target[industry_col], strict=True)) if industry_col else {},
            dict(zip(tickers, target[name_col], strict=True)),
        )
    except Exception:  # noqa: BLE001
        return [], {}, {}, {}


# 위키 둘 다 실패 시 폴백 (mega/large-cap ~350개)
_FALLBACK_TICKERS = [
    "AAPL", "MSFT", "GOOGL", "GOOG", "AMZN", "NVDA", "META", "TSLA", "AVGO", "ORCL",
    "CRM", "ADBE", "NFLX", "CSCO", "INTC", "AMD", "QCOM", "TXN", "IBM", "INTU",
    "NOW", "AMAT", "MU", "LRCX", "KLAC", "ADI", "PANW", "SNPS", "CDNS", "MRVL",
    "FTNT", "CRWD", "ZS", "DDOG", "NET", "SNOW", "TEAM", "WDAY", "ADSK", "ROP",
    "ANET", "MCHP", "ON", "NXPI", "STX", "WDC", "HPE", "HPQ", "DELL", "SMCI",
    "PLTR", "UBER", "LYFT", "ABNB", "DASH", "SHOP", "PYPL", "COIN", "HOOD",
    "ROKU", "SPOT", "PINS", "SNAP", "RBLX", "TTD", "APP", "DUOL", "RDDT",
    "DIS", "CMCSA", "T", "VZ", "TMUS", "CHTR", "WBD", "PARA", "FOX", "FOXA",
    "EA", "TTWO", "LYV", "OMC",
    "HD", "LOW", "MCD", "SBUX", "NKE", "TJX", "BKNG", "MAR", "HLT", "CMG",
    "YUM", "ORLY", "AZO", "GM", "F", "ROST", "LULU", "DECK", "RCL", "CCL",
    "NCLH", "BBY", "ULTA", "EXPE", "LVS", "WYNN", "MGM", "GRMN", "ETSY",
    "WMT", "COST", "PG", "KO", "PEP", "PM", "MO", "MDLZ", "CL", "KMB",
    "GIS", "HSY", "K", "SYY", "KR", "STZ", "KHC", "MNST", "TGT", "DG", "DLTR",
    "UNH", "LLY", "JNJ", "ABBV", "MRK", "TMO", "ABT", "DHR", "PFE", "AMGN",
    "BMY", "GILD", "CVS", "CI", "ELV", "ISRG", "SYK", "MDT", "BDX",
    "BSX", "EW", "ZTS", "REGN", "VRTX", "BIIB", "MRNA", "IDXX", "ILMN",
    "BRK-B", "JPM", "BAC", "WFC", "GS", "MS", "C", "BLK", "SCHW", "AXP",
    "SPGI", "MCO", "CME", "ICE", "MMC", "BX", "KKR", "APO",
    "TRV", "PGR", "CB", "MET", "PRU", "AFL", "USB", "PNC", "COF", "DFS",
    "V", "MA", "PAYX", "ADP", "FIS", "FI",
    "XOM", "CVX", "COP", "EOG", "SLB", "PSX", "MPC", "VLO", "WMB", "OKE",
    "KMI", "HES", "OXY", "DVN", "FANG", "HAL", "BKR", "LNG", "EQT",
    "GE", "CAT", "BA", "RTX", "HON", "UPS", "UNP", "LMT", "DE", "ETN",
    "NOC", "GD", "MMM", "EMR", "ITW", "CSX", "NSC", "WM", "FDX", "CARR",
    "PCAR", "CMI", "OTIS", "TT", "JCI", "URI",
    "LIN", "APD", "SHW", "FCX", "NEM", "ECL", "DOW", "PPG", "NUE",
    "PLD", "AMT", "EQIX", "CCI", "PSA", "SPG", "O", "WELL", "DLR",
    "NEE", "SO", "DUK", "AEP", "SRE", "D", "CEG", "EXC", "XEL",
    "TSM", "ASML", "SAP", "TM", "BABA", "JD", "PDD", "NIO", "BIDU",
    "SE", "MELI", "RIVN", "LCID", "ARM", "VST", "TLN",
]


def get_universe() -> tuple[list[str], dict, dict, dict]:
    """S&P 500 + NASDAQ-100 결합. 둘 다 실패하면 폴백 mega-cap 리스트.

    Returns: (tickers, sector_map, industry_map, company_map)
    """
    sp_t, sp_sec, sp_ind, sp_comp = _get_sp500()
    nq_t, nq_sec, nq_ind, nq_comp = _get_nasdaq100()

    sector_map: dict[str, str] = {**nq_sec, **sp_sec}  # S&P GICS 우선
    industry_map: dict[str, str] = {**nq_ind, **sp_ind}
    company_map: dict[str, str] = {**nq_comp, **sp_comp}

    seen: set[str] = set()
    tickers: list[str] = []
    for t in sp_t + nq_t:
        if t and t not in seen:
            seen.add(t)
            tickers.append(t)

    if len(tickers) < 300:
        for t in _FALLBACK_TICKERS:
            if t not in seen:
                seen.add(t)
                tickers.append(t)

    return tickers, sector_map, industry_map, company_map


def download_daily(
    tickers: list[str], target_date: str | None = None
) -> tuple[pd.DataFrame, tuple[pd.Timestamp, pd.Timestamp]] | tuple[None, None]:
    """yfinance 벌크 다운로드 → 최근 2거래일 (today, yesterday) 반환.

    target_date 미지정시 오늘 기준. 주말/공휴일 대비 7일 윈도우.
    """
    import yfinance as yf

    if target_date:
        end_dt = pd.Timestamp(target_date) + pd.Timedelta(days=1)
        start_dt = pd.Timestamp(target_date) - pd.Timedelta(days=7)
    else:
        end_dt = pd.Timestamp.now()
        start_dt = end_dt - pd.Timedelta(days=7)

    data = yf.download(
        tickers,
        start=start_dt.strftime("%Y-%m-%d"),
        end=end_dt.strftime("%Y-%m-%d"),
        group_by="ticker",
        threads=True,
        progress=False,
        auto_adjust=False,
    )
    if data is None or data.empty:
        return None, None

    available = sorted(data.index.unique())
    if len(available) < 2:
        return None, None

    if target_date:
        target_ts = pd.Timestamp(target_date)
        valid = [d for d in available if d <= target_ts]
        if len(valid) < 2:
            return None, None
        today, yesterday = valid[-1], valid[-2]
    else:
        today, yesterday = available[-1], available[-2]

    return data, (today, yesterday)


def calc_changes(
    data: pd.DataFrame,
    dates: tuple[pd.Timestamp, pd.Timestamp],
    tickers: list[str],
    sector_map: dict[str, str],
    industry_map: dict[str, str],
    company_map: dict[str, str],
) -> pd.DataFrame:
    """종목별 등락률 + 거래대금 (백만 USD) DataFrame. 거래대금 desc 정렬."""
    today, yesterday = dates
    rows: list[dict[str, Any]] = []

    for ticker in tickers:
        try:
            if len(tickers) > 1:
                close_t = data[(ticker, "Close")].loc[today]
                close_y = data[(ticker, "Close")].loc[yesterday]
                volume_t = data[(ticker, "Volume")].loc[today]
            else:
                close_t = data["Close"].loc[today]
                close_y = data["Close"].loc[yesterday]
                volume_t = data["Volume"].loc[today]

            if pd.isna(close_t) or pd.isna(close_y) or close_y == 0:
                continue

            change_pct = (close_t - close_y) / close_y * 100
            trading_value_m = float(close_t) * float(volume_t) / 1_000_000

            rows.append({
                "Ticker": ticker,
                "Company": company_map.get(ticker, ""),
                "Sector": sector_map.get(ticker, "Unknown"),
                "Industry": industry_map.get(ticker, "Unknown"),
                "Close": round(float(close_t), 2),
                "Change(%)": round(float(change_pct), 2),
                "Volume": int(volume_t),
                "TradingValue($M)": round(trading_value_m, 1),
            })
        except Exception:  # noqa: BLE001
            continue

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = df.sort_values("TradingValue($M)", ascending=False).reset_index(drop=True)
    df.index = df.index + 1
    df.index.name = "Rank"
    return df


def sector_summary(df: pd.DataFrame) -> list[dict[str, Any]]:
    """섹터별 평균 등락률 + 거래대금 + 종목수 + 상하위 종목.

    거래대금 desc 정렬.
    """
    if df.empty:
        return []

    g = df.groupby("Sector").agg(
        avg_change=("Change(%)", "mean"),
        total_value=("TradingValue($M)", "sum"),
        count=("Ticker", "count"),
    ).sort_values("total_value", ascending=False)

    out: list[dict[str, Any]] = []
    for sector, row in g.iterrows():
        sub = df[df["Sector"] == sector]
        top_gain = sub.loc[sub["Change(%)"].idxmax()]
        top_lose = sub.loc[sub["Change(%)"].idxmin()]
        out.append({
            "sector": sector,
            "avg_change": round(float(row["avg_change"]), 2),
            "total_value_m": round(float(row["total_value"]), 0),
            "count": int(row["count"]),
            "top_gainer": f"{top_gain['Ticker']} ({top_gain['Change(%)']}%)",
            "top_loser": f"{top_lose['Ticker']} ({top_lose['Change(%)']}%)",
        })
    return out


def industry_summary(df: pd.DataFrame, top_n: int = 15) -> list[dict[str, Any]]:
    """산업(GICS Sub-Industry)별 평균 등락률 — 상위 N개. 평균 등락률 desc."""
    if df.empty:
        return []

    g = df.groupby(["Sector", "Industry"]).agg(
        avg_change=("Change(%)", "mean"),
        total_value=("TradingValue($M)", "sum"),
        count=("Ticker", "count"),
    ).reset_index()
    g = g[g["count"] >= 2]  # 단일 종목 산업은 노이즈로 간주
    g = g.sort_values("avg_change", ascending=False).head(top_n)

    return [
        {
            "sector": r["Sector"],
            "industry": r["Industry"],
            "avg_change": round(float(r["avg_change"]), 2),
            "total_value_m": round(float(r["total_value"]), 0),
            "count": int(r["count"]),
        }
        for _, r in g.iterrows()
    ]


def top_movers(df: pd.DataFrame, n: int = 15) -> dict[str, list[dict[str, Any]]]:
    """거래대금 상위·등락률 상위·하위 종목."""
    if df.empty:
        return {"by_value": [], "by_gain": [], "by_loss": []}

    def _rows(sub: pd.DataFrame) -> list[dict[str, Any]]:
        return sub[
            ["Ticker", "Company", "Sector", "Close", "Change(%)", "TradingValue($M)"]
        ].to_dict(orient="records")

    by_value = _rows(df.head(n))
    by_gain = _rows(df.sort_values("Change(%)", ascending=False).head(n))
    by_loss = _rows(df.sort_values("Change(%)", ascending=True).head(n))
    return {"by_value": by_value, "by_gain": by_gain, "by_loss": by_loss}
