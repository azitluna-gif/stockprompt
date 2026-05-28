"""Multiples-based valuation: PER, PBR, PSR, EV/EBIT."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import pandas as pd

from stockprompt.domain import financials as fin
from stockprompt.storage import cache


def _latest_close(ticker: str, as_of: pd.Timestamp | None = None) -> tuple[pd.Timestamp, float] | None:
    df = cache.load("prices", ticker)
    if df is None or df.empty:
        return None
    if as_of is not None:
        df = df.loc[:as_of]
        if df.empty:
            return None
    last = df.tail(1)
    return last.index[0], float(last["close"].iloc[0])


@dataclass
class MultiplesSnapshot:
    ticker: str
    as_of: str
    price: float
    shares: float
    market_cap: float
    bsns_year: int
    revenue: float | None
    net_income: float | None
    operating_income: float | None
    equity: float | None
    net_debt: float | None
    per: float | None
    pbr: float | None
    psr: float | None
    ev_ebit: float | None

    def to_dict(self) -> dict:
        return asdict(self)


def snapshot(
    ticker: str,
    bsns_year: int | None = None,
    fs_div: str = "CFS",
    shares_type: str = "보통주",
) -> MultiplesSnapshot:
    """Current multiples based on latest cached price and given year's financials."""
    latest = _latest_close(ticker)
    if latest is None:
        raise ValueError(f"no price cache for {ticker} — run `sp fetch prices {ticker}` first")
    as_of, price = latest

    if bsns_year is None:
        bsns_year = _latest_financial_year(ticker)
        if bsns_year is None:
            raise ValueError(f"no financials for {ticker} — run `sp fetch financials {ticker} --year YYYY`")

    f = fin.load(ticker, bsns_year, "FY", fs_div)
    shares = fin.latest_shares(ticker, stock_type=shares_type) or fin.latest_shares(ticker, "합계")
    if not shares:
        raise ValueError(f"no shares outstanding for {ticker} — run `sp fetch shares` for it")

    market_cap = price * shares
    cash = f.cash
    debt_proxy = (f.total_liabilities or 0)  # crude; refine if needed (차입금 only)
    net_debt = debt_proxy - (cash or 0) if cash is not None else debt_proxy
    ev = market_cap + (net_debt or 0)

    return MultiplesSnapshot(
        ticker=ticker,
        as_of=as_of.strftime("%Y-%m-%d"),
        price=price,
        shares=shares,
        market_cap=market_cap,
        bsns_year=bsns_year,
        revenue=f.revenue,
        net_income=f.net_income,
        operating_income=f.operating_income,
        equity=f.equity,
        net_debt=net_debt,
        per=(market_cap / f.net_income) if f.net_income and f.net_income > 0 else None,
        pbr=(market_cap / f.equity) if f.equity and f.equity > 0 else None,
        psr=(market_cap / f.revenue) if f.revenue and f.revenue > 0 else None,
        ev_ebit=(ev / f.operating_income) if f.operating_income and f.operating_income > 0 else None,
    )


def historical_band(ticker: str, years: list[int], fs_div: str = "CFS", shares_type: str = "보통주") -> pd.DataFrame:
    """Year-end multiples for each year (price = last close of that year)."""
    shares = fin.latest_shares(ticker, stock_type=shares_type) or fin.latest_shares(ticker, "합계")
    if not shares:
        raise ValueError("no shares outstanding cached")

    prices = cache.load("prices", ticker)
    if prices is None or prices.empty:
        raise ValueError("no price cache")

    rows = []
    for y in sorted(years):
        # last trading day of year
        yp = prices.loc[f"{y}-01-01":f"{y}-12-31"]
        if yp.empty:
            continue
        as_of = yp.index[-1]
        price = float(yp["close"].iloc[-1])
        f = fin.load(ticker, y, "FY", fs_div)
        mc = price * shares
        rows.append({
            "year": y,
            "as_of": as_of.strftime("%Y-%m-%d"),
            "price": price,
            "market_cap": mc,
            "per": (mc / f.net_income) if f.net_income and f.net_income > 0 else None,
            "pbr": (mc / f.equity) if f.equity and f.equity > 0 else None,
            "psr": (mc / f.revenue) if f.revenue and f.revenue > 0 else None,
        })
    return pd.DataFrame(rows).set_index("year")


def _latest_financial_year(ticker: str) -> int | None:
    from stockprompt.storage.db import connection
    with connection() as conn:
        row = conn.execute(
            "SELECT MAX(bsns_year) AS y FROM financials WHERE ticker = ? AND reprt_code = '11011'",
            (ticker,),
        ).fetchone()
    return row["y"] if row and row["y"] else None
