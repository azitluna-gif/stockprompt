"""KOSPI 200 + 매크로(환율·연준금리) 결합 시장 국면 분류기.

## 기술적 국면 (Tech Regime)
KOSPI 200 일봉의 MA20·MA60 상태로 BULL/BEAR/RANGE 를 1차 판정한다.

  BULL  — price > MA20 > MA60, MA20 기울기 양수
  BEAR  — price < MA20 < MA60, MA20 기울기 음수
  RANGE — 위 두 조건 미충족 (MA 교차·혼조·조정 중)

## 매크로 신호 (Macro Signals)
두 지표를 추가로 수집해 거시 위험 수준을 평가한다.

  USD/KRW 환율  — FinanceDataReader 로 취득.
                  20일 이격도(현재가 / MA20 - 1)가 상방 임계값 초과 시 FX 위험 발생.
  미국 연준금리  — fredapi(FRED_API_KEY 설정 시) 로 FEDFUNDS 월별 데이터 취득.
                  키 없으면 yfinance ^IRX(3개월 T-Bill) 로 폴백.
                  최근 N개월 평균 대비 최신값 방향으로 인상/인하/중립 판정.

## 매크로 위험 매트릭스 (MacroRisk)
환율 위험(FxRisk) × 금리 기조(RateTrend) 를 조합해 MacroRisk 를 산출한다.

  FxRisk  HIGH + RateTrend HIKING → MacroRisk HIGH
  FxRisk  HIGH + RateTrend STABLE → MacroRisk MEDIUM
  FxRisk  LOW  + RateTrend HIKING → MacroRisk MEDIUM
  FxRisk  LOW  + RateTrend STABLE → MacroRisk LOW
  (CUTTING 은 STABLE 과 동일하게 처리 — 완화 기조는 위험 ↓)

## 최종 국면 강도 (RegimeIntensity)
기술적 국면 + 매크로 위험을 결합해 0.0~1.0 의 intensity 스칼라를 산출한다.

  BULL + MacroRisk LOW    → intensity 1.0   (풀 강세)
  BULL + MacroRisk MEDIUM → intensity 0.65  (약화된 강세)
  BULL + MacroRisk HIGH   → intensity 0.30  (매크로 경계, 사실상 RANGE)
  RANGE + MacroRisk HIGH  → intensity 0.20  (하향 압력)
  BEAR + any              → intensity 0.0   (변경 없음 — BEAR 는 보정 불필요)

intensity 는 scorer.ScoringProfile 에 전달되어 BULL 프로파일 가중치를
RANGE 프로파일 방향으로 선형 보간하는 데 사용된다.

사용 예::

    from stockprompt.services.market_classifier import classify_with_macro

    result = classify_with_macro()
    print(result.summary())          # 기술적 + 매크로 통합 한 줄 요약
    print(result.intensity)          # 0.0~1.0 강도
    print(result.macro_risk.level)   # LOW / MEDIUM / HIGH
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum
from typing import Any

import pandas as pd
from pykrx import stock as krx_stock

logger = logging.getLogger(__name__)

# ── 상수 ──────────────────────────────────────────────────────────────────

KOSPI200_CODE = "1028"
_MA_SHORT = 20
_MA_LONG = 60
_SLOPE_WINDOW = 5
_MA_GAP_THRESHOLD_PCT = 0.3

# USD/KRW 이격도 임계값 (%)
_FX_SURGE_THRESHOLD_PCT = 2.5   # MA20 대비 +2.5% 초과 = 급등 위험

# 연준금리 기조 판단: 최근 N개월 평균 대비 최신값 차이 임계값 (bp = 0.01%)
_RATE_HIKE_THRESHOLD_BP = 0.10   # +0.10%p 이상 상승 → HIKING
_RATE_CUT_THRESHOLD_BP = -0.10   # -0.10%p 이상 하락 → CUTTING
_RATE_LOOKBACK_MONTHS = 6

# BULL 국면 intensity 매핑 (MacroRisk → intensity)
_BULL_INTENSITY: dict[str, float] = {
    "LOW": 1.00,
    "MEDIUM": 0.65,
    "HIGH": 0.30,
}
_RANGE_INTENSITY: dict[str, float] = {
    "LOW": 0.50,
    "MEDIUM": 0.35,
    "HIGH": 0.20,
}
_BEAR_INTENSITY: dict[str, float] = {
    "LOW": 0.00,
    "MEDIUM": 0.00,
    "HIGH": 0.00,
}


# ── 열거형 ────────────────────────────────────────────────────────────────

class MarketRegime(str, Enum):
    BULL = "BULL"
    BEAR = "BEAR"
    RANGE = "RANGE"

    @property
    def label_ko(self) -> str:
        return {"BULL": "상승장", "BEAR": "하락장", "RANGE": "횡보장"}[self.value]


class MacroRiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class RateTrend(str, Enum):
    HIKING = "HIKING"    # 인상 기조
    CUTTING = "CUTTING"  # 인하 기조
    STABLE = "STABLE"    # 동결·중립


class FxRiskLevel(str, Enum):
    HIGH = "HIGH"   # 환율 급등 (원화 약세 위험)
    LOW = "LOW"


# ── 신호 컨테이너 ──────────────────────────────────────────────────────────

@dataclass
class FxSignal:
    """USD/KRW 환율 신호."""
    rate: float           # 최근 종가 (원)
    ma20: float           # 20일 이동평균
    divergence_pct: float # 이격도 = (rate / ma20 - 1) * 100
    is_surging: bool      # divergence_pct > _FX_SURGE_THRESHOLD_PCT
    risk: FxRiskLevel
    as_of: date
    source: str = "FinanceDataReader"

    def summary(self) -> str:
        flag = "⚠️ 급등" if self.is_surging else "안정"
        return (
            f"USD/KRW={self.rate:,.1f} MA20={self.ma20:,.1f} "
            f"이격={self.divergence_pct:+.2f}% [{flag}]"
        )


@dataclass
class RateSignal:
    """연준 기준금리 신호."""
    current_rate: float    # 최신 금리 (%)
    lookback_avg: float    # 최근 N개월 평균
    delta_bp: float        # 최신 - 평균 (% 단위)
    trend: RateTrend
    as_of: date
    source: str = "FRED/FEDFUNDS"

    def summary(self) -> str:
        arrow = {"HIKING": "↑ 인상", "CUTTING": "↓ 인하", "STABLE": "→ 동결"}[self.trend.value]
        return (
            f"FEDFUNDS={self.current_rate:.2f}% avg{_RATE_LOOKBACK_MONTHS}m={self.lookback_avg:.2f}% "
            f"Δ={self.delta_bp:+.2f}%p [{arrow}]"
        )


@dataclass
class MacroRisk:
    """매크로 위험 통합 평가."""
    fx: FxSignal
    rate: RateSignal
    level: MacroRiskLevel

    def summary(self) -> str:
        return (
            f"MacroRisk={self.level.value} | "
            f"FX={self.fx.risk.value}({self.fx.divergence_pct:+.1f}%) | "
            f"Rate={self.rate.trend.value}({self.rate.delta_bp:+.2f}%p)"
        )


# ── 결과 컨테이너 ──────────────────────────────────────────────────────────

@dataclass
class RegimeResult:
    """기술적 국면만 담는 기본 결과. classify() 가 반환."""
    regime: MarketRegime
    price: float
    ma20: float
    ma60: float
    ma20_slope: float
    as_of: date
    ma_gap_pct: float
    # 매크로 확장 필드 (classify_with_macro 에서 채워짐)
    macro_risk: MacroRisk | None = field(default=None)
    intensity: float = field(default=1.0)  # 0.0~1.0, 1.0=풀 신호

    def summary(self) -> str:
        arrow = "↑" if self.ma20_slope > 0 else ("↓" if self.ma20_slope < 0 else "→")
        base = (
            f"[{self.regime.value}/{self.regime.label_ko}] "
            f"기준일={self.as_of} | "
            f"KOSPI200={self.price:,.1f} | "
            f"MA20={self.ma20:,.1f}{arrow} | "
            f"MA60={self.ma60:,.1f} | "
            f"갭={self.ma_gap_pct:+.2f}%"
        )
        if self.macro_risk is not None:
            base += (
                f"\n  매크로: {self.macro_risk.summary()} | "
                f"intensity={self.intensity:.2f}"
            )
        return base


# ── KOSPI 200 데이터 ───────────────────────────────────────────────────────

def _fetch_kospi200_close(lookback_calendar_days: int = 200) -> pd.Series:
    end = date.today()
    start = end - timedelta(days=lookback_calendar_days)
    df = krx_stock.get_index_ohlcv(
        start.strftime("%Y%m%d"), end.strftime("%Y%m%d"), KOSPI200_CODE
    )
    if df is None or df.empty:
        raise RuntimeError("KOSPI 200 데이터를 불러올 수 없습니다 (pykrx)")
    col = "종가" if "종가" in df.columns else df.columns[-1]
    df.index = pd.to_datetime(df.index)
    series = df[col].sort_index().rename("kospi200")
    if series.empty:
        raise RuntimeError("KOSPI 200 종가 데이터가 비어 있습니다")
    return series


def _linear_slope(series: pd.Series) -> float:
    tail = series.tail(_SLOPE_WINDOW)
    if len(tail) < 2:
        return 0.0
    x = pd.Series(range(len(tail)), dtype=float)
    y = tail.values.astype(float)
    x_mean, y_mean = x.mean(), y.mean()
    denom = ((x - x_mean) ** 2).sum()
    if denom < 1e-10:
        return 0.0
    return float(((x - x_mean) * (y - y_mean)).sum() / denom)


# ── 환율 데이터 ────────────────────────────────────────────────────────────

def fetch_usdkrw(
    days: int = 60,
    *,
    surge_threshold_pct: float = _FX_SURGE_THRESHOLD_PCT,
) -> FxSignal:
    """USD/KRW 환율을 FinanceDataReader 로 취득하고 FxSignal 반환.

    이격도 = (최근 종가 / MA20 - 1) × 100
    이격도가 surge_threshold_pct 초과 시 급등(FxRisk.HIGH) 판정.

    Args:
        days: 이동평균 계산에 필요한 최소 달력 일수 (MA20 이므로 최소 40 권장)
        surge_threshold_pct: 급등 판정 이격도 임계값 (기본 +2.5%)
    """
    try:
        import FinanceDataReader as fdr  # noqa: PLC0415
    except ImportError as e:
        raise ImportError(
            "finance-datareader 패키지가 없습니다. `pip install finance-datareader`"
        ) from e

    end = date.today()
    start = end - timedelta(days=max(days, 60))
    df = fdr.DataReader("USD/KRW", start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"))

    if df is None or df.empty:
        raise RuntimeError("USD/KRW 데이터 조회 실패 (FinanceDataReader)")

    close = df["Close"].dropna().rename("usdkrw")
    if len(close) < _MA_SHORT:
        raise RuntimeError(f"USD/KRW 데이터 부족 ({len(close)}일, MA20 계산 불가)")

    ma20 = float(close.rolling(_MA_SHORT).mean().iloc[-1])
    rate = float(close.iloc[-1])
    divergence_pct = (rate / ma20 - 1) * 100
    is_surging = divergence_pct > surge_threshold_pct
    risk = FxRiskLevel.HIGH if is_surging else FxRiskLevel.LOW
    as_of = close.index[-1].date() if hasattr(close.index[-1], "date") else date.today()

    logger.info("[macro] FX: %s", f"rate={rate:.1f} ma20={ma20:.1f} div={divergence_pct:+.2f}%")
    return FxSignal(
        rate=rate,
        ma20=ma20,
        divergence_pct=divergence_pct,
        is_surging=is_surging,
        risk=risk,
        as_of=as_of,
    )


# ── 연준 금리 데이터 ───────────────────────────────────────────────────────

def _fetch_fedfunds_fred(lookback_months: int) -> pd.Series:
    """fredapi 로 FEDFUNDS 월별 데이터 취득. FRED_API_KEY 환경변수 필요."""
    import os  # noqa: PLC0415

    from fredapi import Fred  # noqa: PLC0415

    api_key = os.getenv("FRED_API_KEY")
    if not api_key:
        raise RuntimeError("FRED_API_KEY 환경변수가 설정되지 않았습니다")

    fred = Fred(api_key=api_key)
    start = (date.today() - timedelta(days=lookback_months * 31 + 60)).strftime("%Y-%m-%d")
    series = fred.get_series("FEDFUNDS", observation_start=start)
    if series is None or series.empty:
        raise RuntimeError("FRED FEDFUNDS 데이터 조회 실패")
    return series.dropna().rename("fedfunds")


def _fetch_fedfunds_yfinance_fallback(lookback_months: int) -> pd.Series:
    """yfinance ^IRX (3개월 T-Bill) 로 연준금리 폴백.

    ^IRX 는 연환산 3개월 국채 수익률(%). FEDFUNDS 와 매우 높은 상관관계를 가지며
    API 키 없이 실시간 데이터를 제공한다.
    """
    import yfinance as yf  # noqa: PLC0415

    end = date.today()
    start = end - timedelta(days=lookback_months * 31 + 60)
    raw = yf.download("^IRX", start=start.strftime("%Y-%m-%d"), progress=False, auto_adjust=True)
    if raw is None or raw.empty:
        raise RuntimeError("yfinance ^IRX 데이터 조회 실패")

    # yfinance 0.2+ 는 MultiIndex 반환하는 경우 있음
    close = raw["Close"] if "Close" in raw.columns else raw.iloc[:, 0]
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    return close.dropna().rename("fedfunds")


def fetch_fedfunds(
    lookback_months: int = _RATE_LOOKBACK_MONTHS,
    *,
    hike_threshold_bp: float = _RATE_HIKE_THRESHOLD_BP,
    cut_threshold_bp: float = _RATE_CUT_THRESHOLD_BP,
) -> RateSignal:
    """연준 기준금리를 취득해 RateSignal 반환.

    취득 우선순위:
      1. fredapi (FRED_API_KEY 환경변수 설정 시)
      2. yfinance ^IRX (3개월 T-Bill 폴백)

    금리 기조 판정:
      최근 lookback_months 개월 평균 대비 최신값 차이 delta_bp 로 판단.
      delta_bp ≥ hike_threshold_bp  → HIKING
      delta_bp ≤ cut_threshold_bp   → CUTTING
      그 외                          → STABLE

    Args:
        lookback_months: 기조 판단 기준 기간 (기본 6개월)
        hike_threshold_bp: 인상 기조 판정 임계값 (기본 +0.10%p)
        cut_threshold_bp: 인하 기조 판정 임계값 (기본 -0.10%p)
    """
    source = "FRED/FEDFUNDS"
    series: pd.Series | None = None

    # 1차 시도: FRED
    try:
        series = _fetch_fedfunds_fred(lookback_months)
        logger.info("[macro] FEDFUNDS from FRED: %d rows", len(series))
    except Exception as e:
        logger.info("[macro] FRED 조회 실패 (%s), yfinance ^IRX 폴백", e)

    # 폴백: yfinance
    if series is None or series.empty:
        try:
            series = _fetch_fedfunds_yfinance_fallback(lookback_months)
            source = "yfinance/^IRX"
            logger.info("[macro] ^IRX from yfinance: %d rows", len(series))
        except Exception as e:
            raise RuntimeError(f"연준 금리 데이터 취득 실패 (FRED + yfinance 모두 실패): {e}") from e

    # 최근 lookback_months 개월치만 사용
    cutoff = date.today() - timedelta(days=lookback_months * 31)
    cutoff_ts = pd.Timestamp(cutoff)
    recent = series[series.index >= cutoff_ts]
    if recent.empty:
        recent = series.tail(lookback_months)

    current_rate = float(recent.iloc[-1])
    lookback_avg = float(recent.mean())
    delta_bp = current_rate - lookback_avg

    if delta_bp >= hike_threshold_bp:
        trend = RateTrend.HIKING
    elif delta_bp <= cut_threshold_bp:
        trend = RateTrend.CUTTING
    else:
        trend = RateTrend.STABLE

    as_of = recent.index[-1].date() if hasattr(recent.index[-1], "date") else date.today()

    logger.info(
        "[macro] Rate: current=%.2f avg=%.2f delta=%+.2f trend=%s",
        current_rate, lookback_avg, delta_bp, trend.value
    )
    return RateSignal(
        current_rate=current_rate,
        lookback_avg=lookback_avg,
        delta_bp=delta_bp,
        trend=trend,
        as_of=as_of,
        source=source,
    )


# ── 매크로 위험 매트릭스 ───────────────────────────────────────────────────

def compute_macro_risk(fx: FxSignal, rate: RateSignal) -> MacroRisk:
    """FxSignal × RateSignal → MacroRisk 매트릭스.

    위험 조합 테이블:
      FxRisk HIGH + RateTrend HIKING  → HIGH   (원화 약세 + 긴축 이중 충격)
      FxRisk HIGH + RateTrend STABLE  → MEDIUM (원화 약세만)
      FxRisk HIGH + RateTrend CUTTING → MEDIUM (긴축 해소 일부 상쇄)
      FxRisk LOW  + RateTrend HIKING  → MEDIUM (금리 인상 압박)
      FxRisk LOW  + RateTrend STABLE  → LOW    (매크로 중립)
      FxRisk LOW  + RateTrend CUTTING → LOW    (완화 기조, 위험 ↓)
    """
    fx_high = fx.risk == FxRiskLevel.HIGH
    hiking = rate.trend == RateTrend.HIKING
    cutting = rate.trend == RateTrend.CUTTING

    if fx_high and hiking:
        level = MacroRiskLevel.HIGH
    elif fx_high and not cutting:    # HIGH + STABLE
        level = MacroRiskLevel.MEDIUM
    elif fx_high:                    # HIGH + CUTTING
        level = MacroRiskLevel.MEDIUM
    elif hiking:                     # LOW + HIKING
        level = MacroRiskLevel.MEDIUM
    else:                            # LOW + STABLE or LOW + CUTTING
        level = MacroRiskLevel.LOW

    logger.info("[macro] MacroRisk=%s (FX=%s, Rate=%s)", level.value, fx.risk.value, rate.trend.value)
    return MacroRisk(fx=fx, rate=rate, level=level)


# ── 최종 국면 강도 계산 ───────────────────────────────────────────────────

def _compute_intensity(regime: MarketRegime, macro_risk: MacroRisk) -> float:
    """기술적 국면 + 매크로 위험 → intensity (0.0~1.0).

    BULL 이더라도 매크로 위험이 높으면 intensity 가 낮아져
    scorer 가 BULL 프로파일을 RANGE 방향으로 보간하게 된다.
    """
    level = macro_risk.level.value
    if regime == MarketRegime.BULL:
        return _BULL_INTENSITY[level]
    if regime == MarketRegime.RANGE:
        return _RANGE_INTENSITY[level]
    # BEAR: intensity=0 고정 (BEAR 에서 하향 보정은 불필요)
    return _BEAR_INTENSITY[level]


# ── 기술적 국면 분류 (기존 호환) ──────────────────────────────────────────

def _tech_classify(
    close: pd.Series,
    ma_gap_threshold_pct: float = _MA_GAP_THRESHOLD_PCT,
) -> tuple[MarketRegime, float, float, float, float, date]:
    """KOSPI200 종가 Series → (regime, price, ma20, ma60, slope, as_of)."""
    if len(close) < _MA_LONG:
        raise RuntimeError(f"MA{_MA_LONG} 계산 데이터 부족 ({len(close)}일)")

    ma20_s = close.rolling(_MA_SHORT).mean()
    ma60_s = close.rolling(_MA_LONG).mean()

    price = float(close.iloc[-1])
    ma20 = float(ma20_s.iloc[-1])
    ma60 = float(ma60_s.iloc[-1])
    slope = _linear_slope(ma20_s.dropna())
    as_of = close.index[-1].date()
    ma_gap_pct = (ma20 / ma60 - 1) * 100 if ma60 != 0 else 0.0

    if abs(ma_gap_pct) < ma_gap_threshold_pct:
        regime = MarketRegime.RANGE
    elif price > ma20 and ma20 > ma60 and slope > 0:
        regime = MarketRegime.BULL
    elif price < ma20 and ma20 < ma60 and slope < 0:
        regime = MarketRegime.BEAR
    else:
        regime = MarketRegime.RANGE

    return regime, price, ma20, ma60, slope, as_of


# ── 공개 API ──────────────────────────────────────────────────────────────

def classify(
    *,
    lookback_calendar_days: int = 200,
    ma_gap_threshold_pct: float = _MA_GAP_THRESHOLD_PCT,
) -> RegimeResult:
    """KOSPI 200 기술적 국면만 계산해 RegimeResult 반환 (매크로 없음).

    기존 호출 코드와 100% 호환. 매크로 보정이 필요하면 classify_with_macro() 사용.
    """
    close = _fetch_kospi200_close(lookback_calendar_days)
    regime, price, ma20, ma60, slope, as_of = _tech_classify(close, ma_gap_threshold_pct)
    ma_gap_pct = (ma20 / ma60 - 1) * 100 if ma60 != 0 else 0.0

    result = RegimeResult(
        regime=regime,
        price=price,
        ma20=ma20,
        ma60=ma60,
        ma20_slope=slope,
        as_of=as_of,
        ma_gap_pct=ma_gap_pct,
    )
    logger.info("[market_classifier] tech: %s", result.summary())
    return result


def classify_with_macro(
    *,
    lookback_calendar_days: int = 200,
    ma_gap_threshold_pct: float = _MA_GAP_THRESHOLD_PCT,
    fx_surge_threshold_pct: float = _FX_SURGE_THRESHOLD_PCT,
    rate_lookback_months: int = _RATE_LOOKBACK_MONTHS,
    skip_macro_on_error: bool = True,
) -> RegimeResult:
    """KOSPI 200 기술적 국면 + 매크로(환율·연준금리) 보정 결합 국면 분류.

    기술적 국면을 1차 판정하고, 매크로 위험 수준(MacroRisk)으로 intensity 를 조정한다.
    intensity 는 scorer.ScoringProfile 에 전달되어 BULL 프로파일을 RANGE 방향으로 보간한다.

    Args:
        lookback_calendar_days: KOSPI 200 MA 계산 조회 기간
        ma_gap_threshold_pct: MA20-MA60 갭 임계값 (미만이면 RANGE)
        fx_surge_threshold_pct: 환율 이격도 급등 임계값 (기본 +2.5%)
        rate_lookback_months: 연준금리 기조 판단 기간 (기본 6개월)
        skip_macro_on_error: True 면 매크로 데이터 취득 실패 시 기술적 국면만 반환

    Returns:
        RegimeResult — macro_risk 필드가 채워진 확장 결과.
        매크로 오류이고 skip_macro_on_error=True 면 macro_risk=None, intensity=1.0.
    """
    # 1. 기술적 국면
    close = _fetch_kospi200_close(lookback_calendar_days)
    regime, price, ma20, ma60, slope, as_of = _tech_classify(close, ma_gap_threshold_pct)
    ma_gap_pct = (ma20 / ma60 - 1) * 100 if ma60 != 0 else 0.0

    # 2. 매크로 신호
    macro_risk: MacroRisk | None = None
    intensity = 1.0

    try:
        fx = fetch_usdkrw(surge_threshold_pct=fx_surge_threshold_pct)
        rate = fetch_fedfunds(lookback_months=rate_lookback_months)
        macro_risk = compute_macro_risk(fx, rate)
        intensity = _compute_intensity(regime, macro_risk)
    except Exception as e:
        if skip_macro_on_error:
            logger.warning(
                "[market_classifier] 매크로 데이터 취득 실패 (%s) — 기술적 국면만 사용", e
            )
        else:
            raise

    result = RegimeResult(
        regime=regime,
        price=price,
        ma20=ma20,
        ma60=ma60,
        ma20_slope=slope,
        as_of=as_of,
        ma_gap_pct=ma_gap_pct,
        macro_risk=macro_risk,
        intensity=intensity,
    )
    logger.info("[market_classifier] final: %s", result.summary())
    return result


# ── 히스토리 (백테스팅·시각화용) ─────────────────────────────────────────

def classify_history(
    lookback_calendar_days: int = 400,
    *,
    ma_gap_threshold_pct: float = _MA_GAP_THRESHOLD_PCT,
) -> pd.DataFrame:
    """전체 기간 날짜별 기술적 국면 DataFrame (매크로 없음).

    Columns: date, price, ma20, ma60, ma20_slope, ma_gap_pct, regime
    """
    close = _fetch_kospi200_close(lookback_calendar_days)
    ma20_s = close.rolling(_MA_SHORT).mean()
    ma60_s = close.rolling(_MA_LONG).mean()

    records = []
    for ts in close.index[_MA_LONG - 1:]:
        p = float(close.loc[ts])
        m20 = float(ma20_s.loc[ts])
        m60 = float(ma60_s.loc[ts])
        slope = _linear_slope(ma20_s.loc[:ts].dropna())
        gap_pct = (m20 / m60 - 1) * 100 if m60 != 0 else 0.0

        if abs(gap_pct) < ma_gap_threshold_pct:
            reg = MarketRegime.RANGE
        elif p > m20 and m20 > m60 and slope > 0:
            reg = MarketRegime.BULL
        elif p < m20 and m20 < m60 and slope < 0:
            reg = MarketRegime.BEAR
        else:
            reg = MarketRegime.RANGE

        records.append({
            "date": ts.date(),
            "price": p, "ma20": m20, "ma60": m60,
            "ma20_slope": slope, "ma_gap_pct": gap_pct,
            "regime": reg.value,
        })
    return pd.DataFrame(records)
