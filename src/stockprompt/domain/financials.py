"""Normalize DART financial line items into canonical accessors.

DART's full statement (`finstate_all`) returns 100~300 line items per filing with
mixed IFRS tags and Korean-localized account names. This module maps both to a
small, stable canonical vocabulary used by analysis/valuation code.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from stockprompt.adapters.dart import REPRT_CODES
from stockprompt.storage.db import connection


# Canonical account → exact IFRS/DART account_ids + Korean name aliases.
# IDs are matched EXACTLY (not prefix) to avoid catching siblings like
# ifrs-full_EquityAndLiabilities when looking up ifrs-full_Equity.
# `sj_hint` (optional) constrains which statement section the row must belong to.
CANONICAL: dict[str, dict] = {
    # Income statement
    "revenue": {
        "sj": ("IS", "CIS"),
        "ids": ["ifrs-full_Revenue"],
        "names": ["매출액", "수익(매출액)", "영업수익", "수익"],
    },
    "cost_of_sales": {
        "sj": ("IS", "CIS"),
        "ids": ["ifrs-full_CostOfSales"],
        "names": ["매출원가"],
    },
    "gross_profit": {
        "sj": ("IS", "CIS"),
        "ids": ["ifrs-full_GrossProfit"],
        "names": ["매출총이익", "매출총이익(손실)"],
    },
    "operating_income": {
        "sj": ("IS", "CIS"),
        "ids": ["dart_OperatingIncomeLoss", "ifrs-full_OperatingIncomeLoss"],
        "names": ["영업이익", "영업이익(손실)"],
    },
    "pretax_income": {
        "sj": ("IS", "CIS"),
        "ids": ["ifrs-full_ProfitLossBeforeTax"],
        "names": ["법인세비용차감전순이익", "법인세비용차감전순이익(손실)"],
    },
    "net_income": {
        "sj": ("IS", "CIS"),
        "ids": ["ifrs-full_ProfitLoss"],
        "names": ["당기순이익", "당기순이익(손실)", "분기순이익", "반기순이익"],
    },
    "net_income_controlling": {
        "sj": ("IS", "CIS"),
        "ids": ["ifrs-full_ProfitLossAttributableToOwnersOfParent"],
        "names": ["지배기업의 소유주에게 귀속되는 당기순이익", "지배기업 소유주지분 순이익"],
    },
    "eps_basic": {
        "sj": ("IS", "CIS"),
        "ids": ["ifrs-full_BasicEarningsLossPerShare"],
        "names": ["기본주당이익", "기본주당이익(손실)", "주당이익"],
    },
    # Balance sheet
    "total_assets": {
        "sj": ("BS",),
        "ids": ["ifrs-full_Assets"],
        "names": ["자산총계"],
    },
    "current_assets": {
        "sj": ("BS",),
        "ids": ["ifrs-full_CurrentAssets"],
        "names": ["유동자산"],
    },
    "noncurrent_assets": {
        "sj": ("BS",),
        "ids": ["ifrs-full_NoncurrentAssets"],
        "names": ["비유동자산"],
    },
    "total_liabilities": {
        "sj": ("BS",),
        "ids": ["ifrs-full_Liabilities"],
        "names": ["부채총계"],
    },
    "current_liabilities": {
        "sj": ("BS",),
        "ids": ["ifrs-full_CurrentLiabilities"],
        "names": ["유동부채"],
    },
    "noncurrent_liabilities": {
        "sj": ("BS",),
        "ids": ["ifrs-full_NoncurrentLiabilities"],
        "names": ["비유동부채"],
    },
    "equity": {
        "sj": ("BS",),
        "ids": ["ifrs-full_Equity"],
        "names": ["자본총계"],
    },
    "equity_controlling": {
        "sj": ("BS",),
        "ids": ["ifrs-full_EquityAttributableToOwnersOfParent"],
        "names": ["지배기업의 소유주에게 귀속되는 자본", "지배기업 소유주지분"],
    },
    "cash_and_equivalents": {
        "sj": ("BS",),
        "ids": ["ifrs-full_CashAndCashEquivalents"],
        "names": ["현금및현금성자산"],
    },
    # Cash flow
    "cfo": {
        "sj": ("CF",),
        "ids": ["ifrs-full_CashFlowsFromUsedInOperatingActivities"],
        "names": ["영업활동현금흐름", "영업활동으로 인한 현금흐름", "영업활동으로인한현금흐름"],
    },
    "cfi": {
        "sj": ("CF",),
        "ids": ["ifrs-full_CashFlowsFromUsedInInvestingActivities"],
        "names": ["투자활동현금흐름", "투자활동으로 인한 현금흐름"],
    },
    "cff": {
        "sj": ("CF",),
        "ids": ["ifrs-full_CashFlowsFromUsedInFinancingActivities"],
        "names": ["재무활동현금흐름", "재무활동으로 인한 현금흐름"],
    },
}


@dataclass
class Financials:
    """Single-period financials accessible by canonical name."""

    ticker: str
    bsns_year: int
    reprt_code: str
    fs_div: str
    rows: list[dict] = field(default_factory=list)

    def get(self, canonical: str, prefer: str = "thstrm") -> float | None:
        """Return amount for the canonical account.

        prefer: thstrm (당기) / frmtrm (전기) / bfefrmtrm (전전기)
        """
        spec = CANONICAL.get(canonical)
        if not spec:
            raise KeyError(f"unknown canonical account: {canonical}")
        col = f"{prefer}_amount"
        allowed_sj = spec.get("sj")

        def candidates():
            for r in self.rows:
                if allowed_sj and (r.get("sj_div") or "") not in allowed_sj:
                    continue
                yield r

        # 1) Exact account_id match (NOT prefix — siblings like EquityAndLiabilities would collide)
        for row in candidates():
            aid = (row.get("account_id") or "").strip()
            if aid and aid in spec["ids"]:
                val = row.get(col)
                if val is not None:
                    return val

        # 2) account_nm fallback (whitespace-insensitive)
        wanted_names = {n.replace(" ", "") for n in spec["names"]}
        for row in candidates():
            nm = (row.get("account_nm") or "").strip().replace(" ", "")
            if nm in wanted_names:
                val = row.get(col)
                if val is not None:
                    return val
        return None

    # Convenience attribute-style accessors
    @property
    def revenue(self) -> float | None: return self.get("revenue")
    @property
    def operating_income(self) -> float | None: return self.get("operating_income")
    @property
    def net_income(self) -> float | None: return self.get("net_income")
    @property
    def total_assets(self) -> float | None: return self.get("total_assets")
    @property
    def total_liabilities(self) -> float | None: return self.get("total_liabilities")
    @property
    def equity(self) -> float | None: return self.get("equity")
    @property
    def current_assets(self) -> float | None: return self.get("current_assets")
    @property
    def current_liabilities(self) -> float | None: return self.get("current_liabilities")
    @property
    def cfo(self) -> float | None: return self.get("cfo")
    @property
    def cfi(self) -> float | None: return self.get("cfi")
    @property
    def cff(self) -> float | None: return self.get("cff")
    @property
    def cash(self) -> float | None: return self.get("cash_and_equivalents")
    @property
    def gross_profit(self) -> float | None: return self.get("gross_profit")
    @property
    def cost_of_sales(self) -> float | None: return self.get("cost_of_sales")


def load(ticker: str, bsns_year: int, reprt: str = "FY", fs_div: str = "CFS") -> Financials:
    reprt_code = REPRT_CODES[reprt.upper()]
    with connection() as conn:
        rows = conn.execute(
            """SELECT sj_div, account_id, account_nm, thstrm_amount, frmtrm_amount, bfefrmtrm_amount
                 FROM financials
                WHERE ticker = ? AND bsns_year = ? AND reprt_code = ? AND fs_div = ?""",
            (ticker, bsns_year, reprt_code, fs_div),
        ).fetchall()
    return Financials(
        ticker=ticker,
        bsns_year=bsns_year,
        reprt_code=reprt_code,
        fs_div=fs_div,
        rows=[dict(r) for r in rows],
    )


def load_series(
    ticker: str,
    years: list[int],
    reprt: str = "FY",
    fs_div: str = "CFS",
) -> dict[int, Financials]:
    """Load multiple years."""
    return {y: load(ticker, y, reprt=reprt, fs_div=fs_div) for y in years}


def latest_shares(ticker: str, stock_type: str = "보통주") -> float | None:
    """Most recent issued-shares total (보통주 by default)."""
    with connection() as conn:
        row = conn.execute(
            """SELECT issued_total FROM shares_outstanding
                WHERE ticker = ? AND stock_type = ? AND issued_total IS NOT NULL
                ORDER BY bsns_year DESC, reprt_code DESC LIMIT 1""",
            (ticker, stock_type),
        ).fetchone()
    return row["issued_total"] if row else None
