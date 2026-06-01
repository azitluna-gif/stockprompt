"""Smoke tests — Jinja env loads, filters work, valuation/trend templates render
with hand-built mock contexts that mirror real services' output shapes.

These don't hit KRX/DART — they verify the templates can consume the dataclass
shapes without crashing.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

import pandas as pd
import pytest

from stockprompt.prompts import fmt_num, fmt_pct, fmt_price, render_prompt
from stockprompt.services import trend as trend_mod
from stockprompt.services.analysis import Ratios
from stockprompt.services.valuation.dcf import DcfInputs, DcfResult
from stockprompt.services.valuation.multiples import MultiplesSnapshot


# ---------- filters ----------

class TestFilters:
    def test_fmt_num_jo(self):
        assert fmt_num(1_500_000_000_000) == "1.50조"

    def test_fmt_num_eok(self):
        assert fmt_num(150_000_000) == "1.5억"

    def test_fmt_num_small(self):
        assert fmt_num(1234) == "1,234"

    def test_fmt_num_none(self):
        assert fmt_num(None) == "-"

    def test_fmt_num_nan(self):
        assert fmt_num(float("nan")) == "-"

    def test_fmt_pct(self):
        assert fmt_pct(0.1234) == "12.34%"

    def test_fmt_pct_none(self):
        assert fmt_pct(None) == "-"

    def test_fmt_price(self):
        assert fmt_price(72500.4) == "72,500원"

    def test_fmt_price_none(self):
        assert fmt_price(None) == "-"


# ---------- valuation template ----------

def _mock_valuation_ctx() -> dict:
    snap = MultiplesSnapshot(
        ticker="005930", as_of="2026-05-23",
        price=72500.0, shares=5_969_782_550,
        market_cap=72500.0 * 5_969_782_550,
        bsns_year=2024,
        revenue=300_000_000_000_000,
        net_income=30_000_000_000_000,
        operating_income=35_000_000_000_000,
        equity=380_000_000_000_000,
        net_debt=-50_000_000_000_000,
        per=14.5, pbr=1.1, psr=1.4, ev_ebit=12.0,
    )
    ratios = Ratios(
        ticker="005930", bsns_year=2024,
        gross_margin=0.40, operating_margin=0.12, net_margin=0.10,
        roa=0.06, roe=0.09,
        debt_ratio=0.45, current_ratio=2.10, equity_ratio=0.68,
        cfo_to_ni=1.15, eps=5024.0, bps=63654.0,
    )
    dcf = DcfResult(
        ticker="005930",
        inputs=DcfInputs(wacc=0.09, terminal_growth=0.02,
                         projection_growth=0.05, projection_years=5),
        base_fcf=50_000_000_000_000,
        projected_fcf=[52e12, 54.6e12, 57.3e12, 60.2e12, 63.2e12],
        discounted_fcf=[47.7e12, 45.9e12, 44.2e12, 42.5e12, 40.9e12],
        terminal_value=900e12,
        terminal_pv=585e12,
        enterprise_value=806e12,
        net_debt=-50e12,
        equity_value=856e12,
        shares=5_969_782_550,
        fair_price=143_400,
        current_price=72_500,
        upside=0.978,
    )
    growth_rows = [
        {"year": 2022, "revenue": 280e12, "operating_income": 40e12, "net_income": 36e12,
         "revenue_yoy": None, "op_yoy": None, "ni_yoy": None},
        {"year": 2023, "revenue": 260e12, "operating_income": 6e12, "net_income": 8e12,
         "revenue_yoy": -0.071, "op_yoy": -0.85, "ni_yoy": -0.78},
        {"year": 2024, "revenue": 300e12, "operating_income": 35e12, "net_income": 30e12,
         "revenue_yoy": 0.154, "op_yoy": 4.83, "ni_yoy": 2.75},
        {"year": "CAGR", "revenue": None, "operating_income": None, "net_income": None,
         "revenue_yoy": 0.035, "op_yoy": -0.067, "ni_yoy": -0.087},
    ]
    hist_multiples_rows = [
        {"year": 2022, "as_of": "2022-12-29", "price": 55_300, "market_cap": 330e12,
         "per": 9.2, "pbr": 1.2, "psr": 1.2},
        {"year": 2023, "as_of": "2023-12-28", "price": 78_500, "market_cap": 469e12,
         "per": 58.6, "pbr": 1.4, "psr": 1.8},
        {"year": 2024, "as_of": "2024-12-30", "price": 53_900, "market_cap": 322e12,
         "per": 10.7, "pbr": 0.85, "psr": 1.07},
    ]
    sensitivity = {
        "col_headers": ["g=1.0%", "g=2.0%", "g=3.0%"],
        "rows": [
            {"row_label": "wacc=8.0%", "cells": [120_000, 145_000, 180_000]},
            {"row_label": "wacc=9.0%", "cells": [108_000, 130_000, 162_000]},
            {"row_label": "wacc=10.0%", "cells": [98_000, 117_000, 145_000]},
        ],
    }
    filings_rows = [
        {"rcept_dt": "2026-05-20", "category": "거래소",
         "report_nm": "단일판매ㆍ공급계약체결", "flr_nm": "삼성전자", "highlight": True},
        {"rcept_dt": "2026-05-15", "category": "정기",
         "report_nm": "분기보고서 (2026.03)", "flr_nm": "삼성전자", "highlight": False},
        {"rcept_dt": "2026-04-30", "category": "거래소",
         "report_nm": "연결재무제표기준영업(잠정)실적(공정공시)",
         "flr_nm": "삼성전자", "highlight": True},
    ]
    filings_highlights = [f for f in filings_rows if f["highlight"]]
    return {
        "ticker": "005930", "name": "삼성전자", "market": "KOSPI",
        "as_of": "2026-05-25",
        "snapshot": snap, "ratios": ratios,
        "growth_rows": growth_rows, "hist_multiples_rows": hist_multiples_rows,
        "dcf": dcf, "terminal_pv_share": 585e12 / 806e12,
        "sensitivity": sensitivity,
        "filings_rows": filings_rows,
        "filings_highlights": filings_highlights,
        "filings_period": {"start": "2025-12-01", "end": "2026-05-25", "months": 6},
    }


def test_valuation_template_renders():
    text = render_prompt("valuation", **_mock_valuation_ctx())
    # 핵심 키워드 확인
    assert "삼성전자" in text
    assert "005930" in text
    assert "Bull" in text and "Base" in text and "Bear" in text
    assert "72,500원" in text  # current price formatted
    assert "143,400원" in text  # fair price formatted
    assert "97.80%" in text  # upside
    # 시총 (433조)
    assert "조" in text
    # sensitivity 표가 들어갔는지
    assert "wacc=9.0%" in text
    # 출력 규칙 블록
    assert "출력 규칙" in text


def test_valuation_template_without_sensitivity():
    ctx = _mock_valuation_ctx()
    ctx["sensitivity"] = None
    text = render_prompt("valuation", **ctx)
    assert "wacc=9.0%" not in text
    assert "삼성전자" in text


# ---------- trend template ----------

def _mock_trend_ctx(mode: str = "entry") -> dict:
    hg = trend_mod.HolyGrail(
        is_uptrend=True, near_20ma=True, volume_pattern=False,
        support_candle=True, investor_buying=True,
        bonuses=["ADX=27.5"],
    )
    damage = trend_mod.DamageSignals(
        death_cross=False, ma20_break_with_volume=False, adx_falling=False,
        foreign_inst_5d_sell=False, distribution_day=False, bear_reversal=False,
    )
    position = None
    if mode == "hold":
        position = trend_mod.Position(
            entry_price=65_000, entry_date=date(2026, 3, 1), current_stop=62_000,
        )
    report = trend_mod.Report(
        ticker="005930", name="삼성전자", as_of=pd.Timestamp("2026-05-23"),
        close=72_500, change_pct=1.25, volume=15_000_000,
        weekly_trend="상승", weekly_adx_dir="상승중",
        daily_trend="상승", daily_ma_arrangement="정배열",
        above_200ma=True,
        daily_adx_dir="상승중", daily_adx_value=27.5,
        health="건강", health_reasons=[],
        last_swing_low=(pd.Timestamp("2026-04-15"), 68_000),
        last_swing_high=(pd.Timestamp("2026-05-10"), 74_000),
        ma5=72_000, ma20=71_500, ma60=69_000, ma200=65_000,
        fib_382=71_700, fib_500=71_000, fib_618=70_300,
        clusters=[(71_500, ["20MA", "피보 38.2%"])],
        atr14=1_200, atr2x=2_400,
        foreign_5d=1.2e11, inst_5d=8e10,
        foreign_20d=5e11, inst_20d=2.5e11,
        supply_available=True,
        holy_grail=hg if mode == "entry" else None,
        entry_price=72_500 if mode == "entry" else None,
        init_stop=68_320 if mode == "entry" else None,
        init_stop_pct=-5.77 if mode == "entry" else None,
        stop_rationale="직전 스윙 저점 -1%" if mode == "entry" else "",
        position=position,
        pnl_pct=(72_500 - 65_000) / 65_000 * 100 if mode == "hold" else None,
        recommended_stop=71_500 if mode == "hold" else None,
        recommended_stop_pct=-1.38 if mode == "hold" else None,
        stop_rationale_hold="20MA" if mode == "hold" else "",
        damage=damage if mode == "hold" else None,
        overall="건강도=건강, 추천=매수 진입",
        recommendation="매수 진입", confidence=4,
        mode=mode,
    )
    return {
        "ticker": "005930", "name": "삼성전자", "market": "KOSPI",
        "as_of": "2026-05-23", "report": report,
    }


def test_trend_template_renders_entry_mode():
    text = render_prompt("trend", **_mock_trend_ctx("entry"))
    assert "삼성전자" in text
    assert "# 2. Holy Grail 셋업" in text  # entry 모드 전용 섹션
    assert "4/5" in text
    assert "정배열" in text
    assert "72,500원" in text  # entry price
    assert "68,320원" in text  # initial stop
    assert "# 5. 보유 진단" not in text  # entry 모드면 보유 진단 섹션 안 보여야


def test_trend_template_renders_hold_mode():
    text = render_prompt("trend", **_mock_trend_ctx("hold"))
    assert "# 5. 보유 진단" in text
    assert "# 2. Holy Grail 셋업" not in text  # hold 모드면 셋업 섹션 안 보여야
    assert "65,000원" in text  # entry price
    assert "권장 손절" in text


# ---------- err on unknown kind ----------

def test_render_prompt_unknown_kind_raises():
    from jinja2 import TemplateNotFound
    with pytest.raises(TemplateNotFound):
        render_prompt("nonexistent")
