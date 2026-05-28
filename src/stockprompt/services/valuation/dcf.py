"""Simple 2-stage FCF DCF valuation.

Approximations (call out so caller knows the limits):
- FCF ≈ CFO + CFI  (CFI is typically negative; this nets out investing outflows)
- Net debt ≈ total_liabilities − cash  (crude; refine to interest-bearing debt later)
- Terminal value via Gordon growth on year-N FCF
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from stockprompt.domain import financials as fin
from stockprompt.storage import cache


@dataclass
class DcfInputs:
    wacc: float = 0.09
    terminal_growth: float = 0.02
    projection_growth: float | None = None  # if None, derive from historical CAGR
    projection_years: int = 5
    growth_cap: float = 0.15
    growth_floor: float = 0.0


@dataclass
class DcfResult:
    ticker: str
    inputs: DcfInputs
    base_fcf: float
    projected_fcf: list[float]
    discounted_fcf: list[float]
    terminal_value: float
    terminal_pv: float
    enterprise_value: float
    net_debt: float
    equity_value: float
    shares: float
    fair_price: float
    current_price: float | None
    upside: float | None

    def summary(self) -> dict:
        return {
            "ticker": self.ticker,
            "fair_price": self.fair_price,
            "current_price": self.current_price,
            "upside": self.upside,
            "equity_value": self.equity_value,
            "enterprise_value": self.enterprise_value,
            "terminal_pv_share": self.terminal_pv / self.enterprise_value if self.enterprise_value else None,
            "wacc": self.inputs.wacc,
            "g_terminal": self.inputs.terminal_growth,
            "g_projection": self.inputs.projection_growth,
        }


def _fcf(f) -> float | None:
    cfo, cfi = f.cfo, f.cfi
    if cfo is None:
        return None
    return cfo + (cfi or 0)


def _historical_fcf(ticker: str, years: list[int], fs_div: str = "CFS") -> list[tuple[int, float]]:
    out = []
    for y in sorted(years):
        f = fin.load(ticker, y, "FY", fs_div)
        v = _fcf(f)
        if v is not None:
            out.append((y, v))
    return out


def _cagr(values: list[float]) -> float | None:
    pos = [v for v in values if v > 0]
    if len(pos) < 2:
        return None
    first, last = pos[0], pos[-1]
    n = len(pos) - 1
    return (last / first) ** (1 / n) - 1


def value(
    ticker: str,
    history_years: list[int],
    inputs: DcfInputs | None = None,
    fs_div: str = "CFS",
    shares_type: str = "보통주",
) -> DcfResult:
    inputs = inputs or DcfInputs()
    hist = _historical_fcf(ticker, history_years, fs_div)
    if not hist:
        raise ValueError(f"no FCF history for {ticker} — fetch financials first")

    base_fcf = hist[-1][1]
    # average of last 3 if available (smooths one-off years)
    if len(hist) >= 3:
        base_fcf = float(np.mean([v for _, v in hist[-3:]]))

    g = inputs.projection_growth
    if g is None:
        derived = _cagr([v for _, v in hist])
        g = max(min(derived if derived is not None else 0.05, inputs.growth_cap), inputs.growth_floor)
    inputs = DcfInputs(**{**inputs.__dict__, "projection_growth": g})

    # Project & discount
    proj, disc = [], []
    for t in range(1, inputs.projection_years + 1):
        cf_t = base_fcf * (1 + g) ** t
        proj.append(cf_t)
        disc.append(cf_t / (1 + inputs.wacc) ** t)

    # Terminal value at year N
    cf_terminal = proj[-1] * (1 + inputs.terminal_growth)
    tv = cf_terminal / (inputs.wacc - inputs.terminal_growth)
    tv_pv = tv / (1 + inputs.wacc) ** inputs.projection_years

    ev = sum(disc) + tv_pv

    # Equity value
    latest_f = fin.load(ticker, hist[-1][0], "FY", fs_div)
    cash = latest_f.cash or 0
    debt = latest_f.total_liabilities or 0
    net_debt = debt - cash
    equity_value = ev - net_debt

    shares = fin.latest_shares(ticker, stock_type=shares_type) or fin.latest_shares(ticker, "합계")
    if not shares:
        raise ValueError("no shares outstanding cached")
    fair_price = equity_value / shares

    cur = _latest_close(ticker)
    upside = (fair_price / cur - 1) if cur else None

    return DcfResult(
        ticker=ticker,
        inputs=inputs,
        base_fcf=base_fcf,
        projected_fcf=proj,
        discounted_fcf=disc,
        terminal_value=tv,
        terminal_pv=tv_pv,
        enterprise_value=ev,
        net_debt=net_debt,
        equity_value=equity_value,
        shares=shares,
        fair_price=fair_price,
        current_price=cur,
        upside=upside,
    )


def sensitivity(
    ticker: str,
    history_years: list[int],
    waccs: list[float] | None = None,
    terminal_gs: list[float] | None = None,
    base_inputs: DcfInputs | None = None,
    fs_div: str = "CFS",
) -> pd.DataFrame:
    """Fair-price grid varying WACC (rows) × terminal growth (cols)."""
    waccs = waccs or [0.07, 0.08, 0.09, 0.10, 0.11]
    terminal_gs = terminal_gs or [0.01, 0.015, 0.02, 0.025, 0.03]
    base = base_inputs or DcfInputs()
    grid = {}
    for g in terminal_gs:
        col = []
        for w in waccs:
            inp = DcfInputs(
                wacc=w,
                terminal_growth=g,
                projection_growth=base.projection_growth,
                projection_years=base.projection_years,
            )
            try:
                r = value(ticker, history_years, inp, fs_div=fs_div)
                col.append(r.fair_price)
            except Exception:  # noqa: BLE001
                col.append(np.nan)
        grid[f"g={g:.1%}"] = col
    return pd.DataFrame(grid, index=[f"wacc={w:.1%}" for w in waccs])


def _latest_close(ticker: str) -> float | None:
    df = cache.load("prices", ticker)
    if df is None or df.empty:
        return None
    return float(df["close"].iloc[-1])
