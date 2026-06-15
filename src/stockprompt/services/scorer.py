"""Quantitative scorer — RS, Beta, ROE, PER → 1차 스크리닝 점수.

KOSPI 200(코드 1028)을 벤치마크로 60일 기준 Relative Strength(RS)와
Beta 를 계산하고, OpenDART ROE + KRX PER 을 결합해 100점 만점 종합 점수를
산출한다.

시장 국면(MarketRegime)을 전달받으면 ScoringProfile 이 동적으로 전환된다:

  BULL 상승장 — RS·Beta 가중치↑  (하이베타·모멘텀 중심)
               Beta 선호 범위: 1.2~1.5  |  최소 통과 점수: 50
  BEAR 하락장 — ROE·PER 가중치↑  (로우베타·재무건전성 중심)
               Beta 선호 범위: 0.5~0.9  |  ROE 최소 5% 하드 필터
  RANGE 횡보장 — 균형 프로파일 (기본값)

ScoringProfile 은 scorer.py 내부에 정의되어 있고,
market_classifier.MarketRegime 을 키로 매핑한다 (순환 임포트 없음).

사용 예::
    from stockprompt.services.scorer import score_ticker, screen_and_rank
    from stockprompt.services.market_classifier import classify

    regime_result = classify()
    df = screen_and_rank(["005930", "000660"], regime=regime_result.regime)
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

import pandas as pd
from pykrx import stock as krx_stock

from stockprompt.adapters.krx import get_fundamental, get_ohlcv

if TYPE_CHECKING:
    from stockprompt.services.market_classifier import MarketRegime

logger = logging.getLogger(__name__)

# ── 상수 ──────────────────────────────────────────────────────────────────

KOSPI200_CODE = "1028"
DEFAULT_WINDOW = 60

_DEFAULT_TOP = 20


# ── ScoringProfile — 국면별 가중치·임계값 정의 ────────────────────────────

@dataclass(frozen=True)
class ScoringProfile:
    """국면별 스코어링 파라미터 묶음.

    가중치 합계(weight_rs + weight_beta + weight_roe + weight_per)가
    정확히 100 이어야 한다.
    """
    label: str

    # 점수 가중치 (합계 = 100)
    weight_rs: float    # Relative Strength
    weight_beta: float  # Beta
    weight_roe: float   # ROE
    weight_per: float   # PER

    # Beta 선호 범위 (중심 ± 반경 내 선형 만점)
    beta_center: float
    beta_radius: float

    # 스크리닝 통과 임계값
    min_score: float    # 총점 미만이면 탈락

    # 하드 필터 (None 이면 미적용)
    rs_min: float | None = None    # RS 최솟값
    roe_min: float | None = None   # ROE(%) 최솟값
    beta_max: float | None = None  # Beta 상한 (BEAR 에서 고베타 배제)

    def __post_init__(self) -> None:
        total = self.weight_rs + self.weight_beta + self.weight_roe + self.weight_per
        if abs(total - 100.0) > 0.01:
            raise ValueError(f"ScoringProfile '{self.label}': 가중치 합={total:.2f} ≠ 100")

    def interpolate(self, target: "ScoringProfile", t: float) -> "ScoringProfile":
        """self 에서 target 방향으로 t(0~1) 만큼 선형 보간한 새 프로파일 반환.

        t=0.0 → self 그대로, t=1.0 → target 그대로.
        가중치는 보간 후 100 으로 재정규화한다.

        사용 예 (BULL 프로파일을 RANGE 방향으로 30% 보간):
            bull_profile.interpolate(range_profile, t=0.3)

        intensity → t 변환 규칙 (호출 쪽에서 처리):
            t = 1.0 - intensity   # intensity 가 낮을수록 target(RANGE) 에 가까워짐
        """
        def _lerp(a: float, b: float) -> float:
            return a * (1.0 - t) + b * t

        def _lerp_opt(a: float | None, b: float | None) -> float | None:
            if a is None and b is None:
                return None
            if a is None:
                return b if t >= 0.5 else None
            if b is None:
                return a if t < 0.5 else None
            return _lerp(a, b)

        # 가중치 보간 후 재정규화
        w_rs = _lerp(self.weight_rs, target.weight_rs)
        w_beta = _lerp(self.weight_beta, target.weight_beta)
        w_roe = _lerp(self.weight_roe, target.weight_roe)
        w_per = _lerp(self.weight_per, target.weight_per)
        total_w = w_rs + w_beta + w_roe + w_per
        scale = 100.0 / total_w if total_w > 0 else 1.0

        return ScoringProfile(
            label=f"{self.label} →[t={t:.2f}]→ {target.label}",
            weight_rs=w_rs * scale,
            weight_beta=w_beta * scale,
            weight_roe=w_roe * scale,
            weight_per=w_per * scale,
            beta_center=_lerp(self.beta_center, target.beta_center),
            beta_radius=_lerp(self.beta_radius, target.beta_radius),
            min_score=_lerp(self.min_score, target.min_score),
            rs_min=_lerp_opt(self.rs_min, target.rs_min),
            roe_min=_lerp_opt(self.roe_min, target.roe_min),
            beta_max=_lerp_opt(self.beta_max, target.beta_max),
        )


# ── 국면별 프로파일 정의 ───────────────────────────────────────────────────
#
# BULL — 하이베타·모멘텀 선호
#   RS 와 Beta 에 가중치 집중, 고베타 선호(center 1.3), 최소 RS > 1.0 하드필터
#
# BEAR — 로우베타·재무건전성 선호
#   ROE·PER 에 가중치 이동, 저베타 선호(center 0.7), Beta > 1.5 배제,
#   ROE 5% 미만 하드필터로 적자 기업 제거
#
# RANGE — 균형 프로파일
#   중간 가중치, Beta 중립(center 1.0), 소프트한 하드필터

_PROFILES: dict[str, ScoringProfile] = {
    "BULL": ScoringProfile(
        label="BULL (상승장 — 하이베타/모멘텀)",
        weight_rs=45.0,
        weight_beta=25.0,
        weight_roe=20.0,
        weight_per=10.0,
        beta_center=1.30,
        beta_radius=1.10,   # 0.2~2.4 범위가 0점 경계
        min_score=50.0,
        rs_min=1.0,         # 시장 대비 초과 성과 필수
        roe_min=None,
        beta_max=None,
    ),
    "BEAR": ScoringProfile(
        label="BEAR (하락장 — 로우베타/재무건전성)",
        weight_rs=15.0,
        weight_beta=25.0,
        weight_roe=38.0,
        weight_per=22.0,
        beta_center=0.70,
        beta_radius=0.80,   # -0.1~1.5 범위가 0점 경계
        min_score=40.0,
        rs_min=None,
        roe_min=5.0,        # 적자 기업 배제
        beta_max=1.5,       # 고베타 배제
    ),
    "RANGE": ScoringProfile(
        label="RANGE (횡보장 — 균형)",
        weight_rs=35.0,
        weight_beta=20.0,
        weight_roe=28.0,
        weight_per=17.0,
        beta_center=1.00,
        beta_radius=1.10,
        min_score=38.0,
        rs_min=None,
        roe_min=None,
        beta_max=None,
    ),
}


def get_profile(
    regime: "MarketRegime | str | RegimeResult | None" = None,
    *,
    intensity: float | None = None,
) -> ScoringProfile:
    """MarketRegime / RegimeResult / 문자열 → ScoringProfile.

    RegimeResult 를 전달하면 intensity 필드를 자동으로 읽어 BULL 프로파일을
    RANGE 방향으로 선형 보간한다.  intensity 를 직접 지정하면 그 값이 우선한다.

    보간 규칙:
      intensity=1.0 → 해당 국면 프로파일 그대로 (매크로 위험 없음)
      intensity=0.5 → 국면 프로파일과 RANGE 프로파일의 정확한 중간값
      intensity=0.0 → RANGE 프로파일과 동일 (매크로 위험 최대)

    BEAR 프로파일은 보간하지 않는다 (안전 지향이므로 희석 불필요).
    None 이면 RANGE 반환.
    """
    # RegimeResult 객체인 경우 분해
    resolved_regime = regime
    resolved_intensity = intensity

    # RegimeResult duck-type 확인 (순환 임포트 방지 — isinstance 대신 hasattr)
    if hasattr(regime, "regime") and hasattr(regime, "intensity"):
        if resolved_intensity is None:
            resolved_intensity = float(regime.intensity)  # type: ignore[union-attr]
        resolved_regime = regime.regime  # type: ignore[union-attr]

    if resolved_regime is None:
        return _PROFILES["RANGE"]

    key = resolved_regime.value if hasattr(resolved_regime, "value") else str(resolved_regime).upper()
    if key not in _PROFILES:
        raise KeyError(f"알 수 없는 국면: {key!r}. 허용값: {list(_PROFILES)}")

    base = _PROFILES[key]

    # BEAR 는 보간 없음
    if key == "BEAR":
        return base

    # intensity 가 1.0 이거나 미지정이면 보간 불필요
    if resolved_intensity is None or resolved_intensity >= 0.999:
        return base

    t = 1.0 - max(0.0, min(1.0, resolved_intensity))  # intensity↓ → t↑ (RANGE 쪽으로)
    return base.interpolate(_PROFILES["RANGE"], t)


# ── 데이터 취득 ────────────────────────────────────────────────────────────

def _fetch_index_close(start: date, end: date) -> pd.Series:
    """KOSPI 200 일별 종가 Series (index = date)."""
    df = krx_stock.get_index_ohlcv(
        start.strftime("%Y%m%d"), end.strftime("%Y%m%d"), KOSPI200_CODE
    )
    if df is None or df.empty:
        raise RuntimeError("KOSPI 200 데이터 조회 실패")
    col = "종가" if "종가" in df.columns else df.columns[-1]
    df.index = pd.to_datetime(df.index)
    return df[col].rename("index_close")


def _fetch_stock_close(ticker: str, start: date, end: date) -> pd.Series:
    """종목 일별 종가 Series (index = date)."""
    df = get_ohlcv(ticker, start, end)
    if df is None or df.empty:
        raise RuntimeError(f"{ticker} OHLCV 데이터 조회 실패")
    df.index = pd.to_datetime(df.index)
    return df["close"].rename("stock_close")


def _aligned_returns(
    ticker: str, window_days: int = DEFAULT_WINDOW
) -> tuple[pd.Series, pd.Series]:
    """종목·KOSPI200 일별 수익률을 날짜 정렬해 반환 (같은 날짜만 포함)."""
    end = date.today()
    start = end - timedelta(days=window_days * 2)

    stock_close = _fetch_stock_close(ticker, start, end)
    idx_close = _fetch_index_close(start, end)

    combined = pd.concat([stock_close, idx_close], axis=1).dropna()
    combined = combined.tail(window_days)

    if len(combined) < max(window_days // 2, 10):
        raise RuntimeError(
            f"{ticker}: 데이터 부족 ({len(combined)}일, 최소 {window_days // 2}일 필요)"
        )

    stock_ret = combined["stock_close"].pct_change().dropna()
    index_ret = combined["index_close"].pct_change().dropna()
    shared = stock_ret.index.intersection(index_ret.index)
    return stock_ret.loc[shared], index_ret.loc[shared]


# ── 지표 계산 ──────────────────────────────────────────────────────────────

def relative_strength(ticker: str, window: int = DEFAULT_WINDOW) -> float:
    """60일 기준 RS = (1 + 종목 누적 수익률) / (1 + KOSPI200 누적 수익률)."""
    end = date.today()
    start = end - timedelta(days=window * 2)

    stock_close = _fetch_stock_close(ticker, start, end).tail(window + 1)
    idx_close = _fetch_index_close(start, end).tail(window + 1)

    combined = pd.concat([stock_close, idx_close], axis=1).dropna()
    if len(combined) < 2:
        raise RuntimeError(f"{ticker}: RS 계산을 위한 데이터 부족")

    stock_ret_cum = combined["stock_close"].iloc[-1] / combined["stock_close"].iloc[0] - 1
    idx_ret_cum = combined["index_close"].iloc[-1] / combined["index_close"].iloc[0] - 1

    if abs(idx_ret_cum) < 1e-6:
        return 1.0 + stock_ret_cum
    return (1 + stock_ret_cum) / (1 + idx_ret_cum)


def beta(ticker: str, window: int = DEFAULT_WINDOW) -> float:
    """OLS Beta = cov(r_stock, r_index) / var(r_index)."""
    stock_ret, index_ret = _aligned_returns(ticker, window)
    cov_matrix = pd.concat([stock_ret, index_ret], axis=1).cov()
    var_idx = cov_matrix.iloc[1, 1]
    if var_idx < 1e-12:
        return 1.0
    return float(cov_matrix.iloc[0, 1] / var_idx)


# ── 프로파일 기반 점수화 ───────────────────────────────────────────────────

def _score_rs(rs: float | None, profile: ScoringProfile) -> float:
    """RS 점수. RS 2.0 이상 = weight_rs 만점."""
    if rs is None or rs != rs:
        return 0.0
    return float(min(max(rs, 0.0) / 2.0, 1.0) * profile.weight_rs)


def _score_beta(b: float | None, profile: ScoringProfile) -> float:
    """Beta 점수. profile.beta_center 에서 최대, beta_radius 벗어날수록 감점."""
    if b is None or b != b:
        return 0.0
    dist = abs(b - profile.beta_center)
    return float(max(0.0, 1.0 - dist / profile.beta_radius) * profile.weight_beta)


def _score_roe(roe_pct: float | None, profile: ScoringProfile) -> float:
    """ROE 점수. 25% 이상 = weight_roe 만점, 음수 = 0점."""
    if roe_pct is None or roe_pct != roe_pct or roe_pct <= 0:
        return 0.0
    return float(min(roe_pct / 25.0, 1.0) * profile.weight_roe)


def _score_per(per: float | None, profile: ScoringProfile) -> float:
    """PER 점수. 5~20배 = weight_per 만점, 음수·0·50초과 = 0점."""
    if per is None or per != per or per <= 0:
        return 0.0
    if per < 5:
        return float((per / 5.0) * profile.weight_per * 0.7)
    if per <= 20:
        return float(profile.weight_per)
    if per <= 50:
        return float(max(0.0, (50.0 - per) / 30.0) * profile.weight_per)
    return 0.0


# ── 하드 필터 ──────────────────────────────────────────────────────────────

def _passes_hard_filter(
    rs: float | None,
    b: float | None,
    roe_pct: float | None,
    profile: ScoringProfile,
) -> tuple[bool, str | None]:
    """프로파일 하드 필터 통과 여부 (통과=True, 탈락=False + 사유).

    하드 필터는 점수와 무관하게 종목을 제거한다:
      BULL: RS < rs_min → 탈락
      BEAR: ROE < roe_min → 탈락, Beta > beta_max → 탈락
    """
    if profile.rs_min is not None:
        if rs is None or rs < profile.rs_min:
            return False, f"RS {rs:.3f} < 최소 {profile.rs_min} (하드필터)"
    if profile.roe_min is not None:
        if roe_pct is None or roe_pct < profile.roe_min:
            return False, f"ROE {roe_pct}% < 최소 {profile.roe_min}% (하드필터)"
    if profile.beta_max is not None:
        if b is not None and b > profile.beta_max:
            return False, f"Beta {b:.2f} > 최대 {profile.beta_max} (하드필터)"
    return True, None


# ── KRX PER 취득 ──────────────────────────────────────────────────────────

def _latest_per(ticker: str) -> float | None:
    end = date.today()
    start = end - timedelta(days=30)
    try:
        df = get_fundamental(ticker, start, end)
        if df is None or df.empty:
            return None
        if "per" not in df.columns:
            return None
        series = df["per"].replace(0, None).dropna()
        return float(series.iloc[-1]) if not series.empty else None
    except Exception as e:
        logger.debug("%s PER 조회 실패: %s", ticker, e)
        return None


# ── ROE 취득 ──────────────────────────────────────────────────────────────

def _latest_roe(ticker: str) -> float | None:
    try:
        from stockprompt.services.analysis import ratios  # noqa: PLC0415

        current_year = date.today().year
        for year in (current_year - 1, current_year - 2):
            r = ratios(ticker, year)
            if r.roe is not None:
                return float(r.roe * 100)
    except Exception as e:
        logger.debug("%s ROE 조회 실패: %s", ticker, e)
    return None


# ── 종합 점수 ──────────────────────────────────────────────────────────────

@dataclass
class ScoreResult:
    ticker: str
    name: str | None

    # 계산된 지표
    rs: float | None
    b: float | None       # Beta
    roe_pct: float | None
    per: float | None

    # 항목별 점수
    rs_score: float
    beta_score: float
    roe_score: float
    per_score: float
    total: float

    # 적용된 국면
    regime: str = "RANGE"

    # 하드 필터 탈락 사유 (None = 통과)
    filter_reason: str | None = None

    # 데이터 수집 오류 (있어도 나머지 점수는 유효)
    error: str | None = None

    @property
    def passed(self) -> bool:
        """하드 필터 통과 여부."""
        return self.filter_reason is None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def score_ticker(
    ticker: str,
    name: str | None = None,
    window: int = DEFAULT_WINDOW,
    regime: "MarketRegime | str | RegimeResult | None" = None,
) -> ScoreResult:
    """단일 종목을 국면 프로파일에 따라 점수화해 ScoreResult 반환.

    Args:
        ticker: KRX 종목 코드
        name: 종목명 (없어도 무방)
        window: RS·Beta 계산 영업일 창
        regime: MarketRegime / RegimeResult / 'BULL'|'BEAR'|'RANGE' 문자열.
                RegimeResult 를 전달하면 intensity 가 자동으로 반영된다.
                None 이면 RANGE(균형) 프로파일 사용.
    """
    profile = get_profile(regime)
    # regime_str: RegimeResult → .regime.value, Enum → .value, str → 그대로
    if hasattr(regime, "regime"):
        raw_regime = regime.regime  # type: ignore[union-attr]
        regime_str = raw_regime.value if hasattr(raw_regime, "value") else str(raw_regime)
    elif hasattr(regime, "value"):
        regime_str = regime.value  # type: ignore[union-attr]
    else:
        regime_str = str(regime) if regime else "RANGE"

    rs_val: float | None = None
    beta_val: float | None = None
    err: str | None = None

    try:
        rs_val = relative_strength(ticker, window)
    except Exception as e:
        logger.warning("[scorer] %s RS 실패: %s", ticker, e)
        err = f"RS: {e}"

    try:
        beta_val = beta(ticker, window)
    except Exception as e:
        logger.warning("[scorer] %s Beta 실패: %s", ticker, e)
        if err is None:
            err = f"Beta: {e}"

    roe_val = _latest_roe(ticker)
    per_val = _latest_per(ticker)

    # 하드 필터 — 점수 계산 전에 먼저 체크
    passed, filter_reason = _passes_hard_filter(rs_val, beta_val, roe_val, profile)

    rs_s = _score_rs(rs_val, profile)
    beta_s = _score_beta(beta_val, profile)
    roe_s = _score_roe(roe_val, profile)
    per_s = _score_per(per_val, profile)
    total = rs_s + beta_s + roe_s + per_s

    return ScoreResult(
        ticker=ticker,
        name=name,
        rs=rs_val,
        b=beta_val,
        roe_pct=roe_val,
        per=per_val,
        rs_score=rs_s,
        beta_score=beta_s,
        roe_score=roe_s,
        per_score=per_s,
        total=total,
        regime=regime_str,
        filter_reason=filter_reason,
        error=err,
    )


# ── 배치 스크리닝 ──────────────────────────────────────────────────────────

def screen_and_rank(
    tickers: list[dict[str, str]] | list[str],
    *,
    top: int = _DEFAULT_TOP,
    min_score: float | None = None,
    window: int = DEFAULT_WINDOW,
    regime: "MarketRegime | str | RegimeResult | None" = None,
    auto_classify: bool = False,
    use_macro: bool = False,
) -> pd.DataFrame:
    """여러 종목을 국면 프로파일(intensity 보간 포함)로 점수화해 상위 top 개 DataFrame 반환.

    Args:
        tickers: ["005930", ...] 또는 [{"ticker": "005930", "name": "삼성전자"}, ...]
        top: 반환할 최대 종목 수
        min_score: 최소 통과 점수. None 이면 profile.min_score 사용.
        window: RS/Beta 계산 영업일 수
        regime: MarketRegime / RegimeResult / 문자열 / None.
                RegimeResult(intensity 포함) 를 넘기면 매크로 보정이 자동 적용.
        auto_classify: True 이면 classify() 로 기술적 국면만 탐지 (매크로 없음).
        use_macro: True 이면 classify_with_macro() 로 매크로 보정 포함 탐지.
                   regime 이 None 이고 use_macro=True 일 때만 호출.

    Returns:
        DataFrame columns:
          rank, ticker, name, regime, total,
          rs, rs_score, b, beta_score, roe_pct, roe_score, per, per_score,
          filter_reason, error
    """
    if regime is None:
        if use_macro:
            from stockprompt.services.market_classifier import classify_with_macro  # noqa: PLC0415
            regime = classify_with_macro()
            logger.info("[screen_and_rank] 매크로 보정 국면 탐지: %s", regime.summary())
        elif auto_classify:
            from stockprompt.services.market_classifier import classify  # noqa: PLC0415
            regime = classify()
            logger.info("[screen_and_rank] 기술적 국면 탐지: %s", regime.summary())

    profile = get_profile(regime)
    threshold = min_score if min_score is not None else profile.min_score

    # 입력 정규화
    items: list[dict[str, str | None]] = []
    for t in tickers:
        if isinstance(t, str):
            items.append({"ticker": t, "name": None})
        else:
            items.append({"ticker": t.get("ticker", ""), "name": t.get("name")})

    results: list[ScoreResult] = []
    for item in items:
        tk = item["ticker"]
        nm = item.get("name")
        logger.info("[screen_and_rank] scoring %s (%s) [%s]", tk, nm or "-", profile.label)
        results.append(score_ticker(tk, name=nm, window=window, regime=regime))

    rows = [r.to_dict() for r in results]
    df = pd.DataFrame(rows)
    if df.empty:
        return df

    # 하드 필터 탈락 제거
    df = df[df["filter_reason"].isna()].copy()

    # 최소 점수 필터
    if threshold > 0:
        df = df[df["total"] >= threshold]

    df = df.sort_values("total", ascending=False).head(top).reset_index(drop=True)
    df.insert(0, "rank", df.index + 1)
    return df


# ── 파이프라인 연결 헬퍼 ───────────────────────────────────────────────────

def rank_to_pipeline_input(df: pd.DataFrame) -> list[dict[str, Any]]:
    """screen_and_rank 결과 DataFrame → hybrid_pipeline.run_batch 입력 형식 변환.

    Returns: [{"name": str, "ticker": str, "financial_data": {...}}, ...]
    financial_data 에 국면·점수 정보가 함께 포함된다.
    """
    out = []
    for _, row in df.iterrows():
        fin: dict[str, Any] = {}
        for col, key in [("rs", "rs_60d"), ("b", "beta_60d"), ("roe_pct", "roe_pct"), ("per", "per")]:
            v = row.get(col)
            if v is not None and not (isinstance(v, float) and v != v):
                fin[key] = round(float(v), 3)
        fin["quant_score"] = round(float(row["total"]), 2)
        fin["regime"] = str(row.get("regime", "RANGE"))
        out.append({
            "name": row.get("name") or row["ticker"],
            "ticker": row["ticker"],
            "financial_data": fin,
        })
    return out
