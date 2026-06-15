"""단일 로컬 파이프라인: 뉴스 + 정량 데이터 → gemma4:12b → 투자 시그널.

흐름:
  1. 네이버 뉴스 수집 (raw)
  2. KRX/DART 정량 지표 (외부 주입 또는 scorer 직접 호출)
  3. 시장 국면 + 정량 + 뉴스를 단일 프롬프트로 결합
  4. 로컬 Ollama gemma4:12b 스트리밍 → 투자 시그널 도출

사용 예:
    from stockprompt.services.hybrid_pipeline import run
    result = run("삼성전자", ticker="005930", news_limit=10)
    print(result["analysis"])
"""

from __future__ import annotations

import logging
from typing import Any

from stockprompt.adapters.ollama import OllamaClient, OllamaError  # noqa: F401 (re-exported for callers)
from stockprompt.services import news as news_svc
from stockprompt.services.prompt_manager import MacroPromptManager

logger = logging.getLogger(__name__)


def _regime_str(regime: Any) -> tuple[str, float]:
    """regime 다형 입력 → (regime_str, intensity)."""
    if regime is None:
        return "RANGE", 1.0
    if hasattr(regime, "regime") and hasattr(regime, "intensity"):
        inner = regime.regime
        key = inner.value if hasattr(inner, "value") else str(inner)
        return key.upper(), float(regime.intensity)
    if hasattr(regime, "value"):
        return str(regime.value).upper(), 1.0
    return str(regime).upper(), 1.0


# ── 공개 진입점 ────────────────────────────────────────────────────────────────

def run(
    name: str,
    *,
    ticker: str | None = None,
    news_limit: int = 15,
    financial_data: dict[str, Any] | None = None,
    ollama_model: str | None = None,
    regime: Any = None,
    stream: bool = True,
) -> dict[str, Any]:
    """단일 파이프라인 실행 — 뉴스 수집 → 프롬프트 결합 → gemma4:12b 추론.

    Args:
        name: 종목명 (네이버 뉴스 검색어)
        ticker: 종목 코드 (메타 정보용)
        news_limit: 수집할 뉴스 최대 건수
        financial_data: 정량 지표 dict (RS, Beta, ROE, PER, total_score 등)
        ollama_model: 모델 오버라이드 (기본값: settings.ollama_model = gemma4:12b)
        regime: MarketRegime | RegimeResult | 'BULL'|'BEAR'|'RANGE' | None
        stream: True 면 터미널에 실시간 스트리밍 출력

    Returns:
        {
          "name": str, "ticker": str|None,
          "regime": str, "intensity": float,
          "news_count": int,
          "model": str,
          "analysis": str,   # gemma4 전체 응답 텍스트
        }
    """
    manager = MacroPromptManager(model=ollama_model)
    regime_key, intensity = _regime_str(regime)

    # 1. 뉴스 수집
    news_result = news_svc.recent_for(name, limit=news_limit)
    news_items = news_result.get("items", [])
    logger.info("[Pipeline] %s: 뉴스 %d건 수집 [%s / intensity=%.2f]",
                name, len(news_items), regime_key, intensity)

    # 2. ticker_data 조립 — financial_data 의 정량값 + 수집 뉴스 병합
    ticker_data: dict[str, Any] = {
        "name": name,
        "ticker": ticker,
        "news_items": news_items,
        **(financial_data or {}),
    }
    # intensity 보정 메모 (BEAR 또는 intensity < 0.5 시 dart_summary 에 주의 문구 추가)
    if intensity < 0.5:
        ticker_data.setdefault(
            "dart_summary",
            f"[매크로 경고] 국면 강도 {intensity:.0%} — 거시 위험 HIGH. 보수적 평가 필요."
        )

    # 3. MacroPromptManager → regime 페르소나 + 스트리밍 추론
    analysis = manager.generate_report(regime_key, ticker_data, stream=stream)

    return {
        "name": name,
        "ticker": ticker,
        "regime": regime_key,
        "intensity": intensity,
        "news_count": len(news_items),
        "model": manager._client.model,
        "analysis": analysis,
    }


def run_batch(
    targets: list[dict[str, Any]],
    *,
    news_limit: int = 10,
    ollama_model: str | None = None,
    regime: Any = None,
    stream: bool = True,
) -> list[dict[str, Any]]:
    """여러 종목을 순차 처리.

    targets 예: [{"name": "삼성전자", "ticker": "005930", "financial_data": {...}}, ...]
    """
    return [
        run(
            t["name"],
            ticker=t.get("ticker"),
            news_limit=news_limit,
            financial_data=t.get("financial_data"),
            ollama_model=ollama_model,
            regime=regime,
            stream=stream,
        )
        for t in targets
    ]


def run_screened_pipeline(
    tickers: list[dict[str, str]] | list[str],
    *,
    screen_top: int = 20,
    screen_min_score: float | None = None,
    window: int = 60,
    news_limit: int = 10,
    ollama_model: str | None = None,
    regime: Any = None,
    auto_classify: bool = False,
    use_macro: bool = False,
    stream: bool = True,
) -> dict[str, Any]:
    """정량 스크리닝 → 상위 종목만 gemma4 분석.

    흐름:
      tickers → scorer.screen_and_rank → 상위 screen_top 개
              → run_batch (뉴스 + 정량 → gemma4)

    Args:
        tickers: 종목 코드 목록 (str 또는 {"ticker", "name"} dict)
        screen_top: 스크리닝 통과 상위 N개
        screen_min_score: 최소 점수 (None 이면 국면 프로파일 기본값)
        window: RS·Beta 계산 영업일 창
        news_limit: 종목당 뉴스 건수
        ollama_model: 모델 오버라이드
        regime: 국면 직접 지정 (None 이면 auto_classify/use_macro 확인)
        auto_classify: True 면 KOSPI200 MA 기술적 국면 자동 탐지
        use_macro: True 면 환율·금리 매크로 보정 포함 국면 탐지
        stream: 터미널 스트리밍 여부

    Returns:
        {
          "screening": {"input_count", "passed_count", "regime", "ranked_df_records"},
          "pipeline_results": list[dict],
        }
    """
    from stockprompt.services.scorer import rank_to_pipeline_input, screen_and_rank  # noqa: PLC0415

    # 국면 탐지
    detected_regime = regime
    if detected_regime is None:
        if use_macro:
            from stockprompt.services.market_classifier import classify_with_macro  # noqa: PLC0415
            regime_result = classify_with_macro()
            detected_regime = regime_result
            logger.info("[screened_pipeline] 매크로 국면 탐지: %s", regime_result.summary())
        elif auto_classify:
            from stockprompt.services.market_classifier import classify  # noqa: PLC0415
            regime_result = classify()
            detected_regime = regime_result.regime
            logger.info("[screened_pipeline] 기술적 국면 탐지: %s", regime_result.summary())

    logger.info("[screened_pipeline] 정량 스크리닝: %d 종목", len(tickers))
    ranked_df = screen_and_rank(
        tickers,
        top=screen_top,
        min_score=screen_min_score,
        window=window,
        regime=detected_regime,
    )

    passed_count = len(ranked_df)
    logger.info("[screened_pipeline] 통과: %d / %d", passed_count, len(tickers))

    pipeline_results: list[dict[str, Any]] = []
    if passed_count > 0:
        targets = rank_to_pipeline_input(ranked_df)
        pipeline_results = run_batch(
            targets,
            news_limit=news_limit,
            ollama_model=ollama_model,
            regime=detected_regime,
            stream=stream,
        )

    regime_label, _ = _regime_str(detected_regime)
    return {
        "screening": {
            "input_count": len(tickers),
            "passed_count": passed_count,
            "regime": regime_label,
            "ranked_df_records": ranked_df.to_dict("records") if not ranked_df.empty else [],
        },
        "pipeline_results": pipeline_results,
    }
