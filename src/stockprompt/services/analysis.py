"""Financial ratios, growth, and quality metrics."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import pandas as pd

from stockprompt.domain import financials as fin


def _safe_div(num: float | None, den: float | None) -> float | None:
    if num is None or den is None or den == 0:
        return None
    return num / den


@dataclass
class Ratios:
    ticker: str
    bsns_year: int
    # Profitability
    gross_margin: float | None = None
    operating_margin: float | None = None
    net_margin: float | None = None
    roa: float | None = None
    roe: float | None = None
    # Leverage / liquidity
    debt_ratio: float | None = None
    current_ratio: float | None = None
    equity_ratio: float | None = None
    # Quality
    cfo_to_ni: float | None = None
    # Per-share (denominated in 원)
    eps: float | None = None
    bps: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def ratios(ticker: str, bsns_year: int, reprt: str = "FY", fs_div: str = "CFS") -> Ratios:
    """Compute key financial ratios for a single period.

    ROE/ROA use average of beginning + ending equity/assets where available
    (uses frmtrm column for beginning). EPS/BPS based on 보통주 issued shares.
    """
    f = fin.load(ticker, bsns_year, reprt=reprt, fs_div=fs_div)

    # current and prior period
    rev = f.revenue
    op = f.operating_income
    ni = f.net_income
    gp = f.gross_profit
    if gp is None and rev is not None and f.cost_of_sales is not None:
        gp = rev - f.cost_of_sales

    ta_end = f.total_assets
    ta_beg = f.get("total_assets", prefer="frmtrm")
    eq_end = f.equity
    eq_beg = f.get("equity", prefer="frmtrm")
    tl = f.total_liabilities
    ca = f.current_assets
    cl = f.current_liabilities

    ta_avg = (ta_end + ta_beg) / 2 if ta_end is not None and ta_beg is not None else ta_end
    eq_avg = (eq_end + eq_beg) / 2 if eq_end is not None and eq_beg is not None else eq_end

    shares = fin.latest_shares(ticker, stock_type="보통주") or fin.latest_shares(ticker, stock_type="합계")

    return Ratios(
        ticker=ticker,
        bsns_year=bsns_year,
        gross_margin=_safe_div(gp, rev),
        operating_margin=_safe_div(op, rev),
        net_margin=_safe_div(ni, rev),
        roa=_safe_div(ni, ta_avg),
        roe=_safe_div(ni, eq_avg),
        debt_ratio=_safe_div(tl, eq_end),
        current_ratio=_safe_div(ca, cl),
        equity_ratio=_safe_div(eq_end, ta_end),
        cfo_to_ni=_safe_div(f.cfo, ni),
        eps=_safe_div(ni, shares),
        bps=_safe_div(eq_end, shares),
    )


def ratios_series(ticker: str, years: list[int], fs_div: str = "CFS") -> pd.DataFrame:
    rows = [ratios(ticker, y, "FY", fs_div).to_dict() for y in years]
    df = pd.DataFrame(rows).set_index("bsns_year").sort_index()
    return df


# ---------- growth ----------

@dataclass
class GrowthRow:
    bsns_year: int
    revenue: float | None
    operating_income: float | None
    net_income: float | None
    revenue_yoy: float | None = None
    op_yoy: float | None = None
    ni_yoy: float | None = None


def growth(ticker: str, years: list[int], fs_div: str = "CFS") -> pd.DataFrame:
    """YoY growth + CAGR row appended."""
    years = sorted(years)
    data = []
    for y in years:
        f = fin.load(ticker, y, "FY", fs_div)
        data.append(GrowthRow(y, f.revenue, f.operating_income, f.net_income))

    for i in range(1, len(data)):
        prev = data[i - 1]
        cur = data[i]
        cur.revenue_yoy = _safe_div(cur.revenue - prev.revenue, abs(prev.revenue)) if cur.revenue is not None and prev.revenue is not None and prev.revenue != 0 else None
        cur.op_yoy = _safe_div(cur.operating_income - prev.operating_income, abs(prev.operating_income)) if cur.operating_income is not None and prev.operating_income is not None and prev.operating_income != 0 else None
        cur.ni_yoy = _safe_div(cur.net_income - prev.net_income, abs(prev.net_income)) if cur.net_income is not None and prev.net_income is not None and prev.net_income != 0 else None

    df = pd.DataFrame([asdict(d) for d in data]).set_index("bsns_year")

    # CAGR row
    if len(data) >= 2:
        n = len(data) - 1
        first, last = data[0], data[-1]
        def cagr(a, b):
            if a is None or b is None or a <= 0 or b <= 0:
                return None
            return (b / a) ** (1 / n) - 1
        df.loc["CAGR"] = {
            "revenue": None,
            "operating_income": None,
            "net_income": None,
            "revenue_yoy": cagr(first.revenue, last.revenue),
            "op_yoy": cagr(first.operating_income, last.operating_income),
            "ni_yoy": cagr(first.net_income, last.net_income),
        }
    return df
