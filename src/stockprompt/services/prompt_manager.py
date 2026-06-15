"""MacroPromptManager — 매크로 국면별 Gemma 분석 페르소나 스위처.

판별된 시장 국면(BULL / BEAR / RANGE)에 따라 로컬 Gemma 모델의
시스템 지시문(System Instruction)과 평가지표 우선순위를 동적으로 변경한다.

    - BULL  : 모멘텀·하이베타·ROE 성장 중심, 공격적 추론
    - BEAR  : 로우베타·채무리스크·안전마진 중심, 극도 보수적 추론
    - RANGE : 고배당·FCF·박스권 돌파 가능성 중심, 가치-배당 추론

업그레이드 포인트 (VERSION 변경 시 여기를 수정):
    1. system_instructions  — 국면별 페르소나 문구 조정
    2. _temperature()       — 국면별 온도(temperature) 정책 조정
    3. _assemble_context()  — 입력 데이터 스키마 확장
    4. SUPPORTED_REGIMES    — 새 국면 추가 (예: CRISIS)
"""

from __future__ import annotations

import logging
import sys
from typing import Any

from stockprompt.adapters.ollama import OllamaClient, OllamaError

logger = logging.getLogger(__name__)

# ── 버전 ───────────────────────────────────────────────────────────────────────
VERSION = "1.0"
SUPPORTED_REGIMES = ("BULL", "BEAR", "RANGE")


class MacroPromptManager:
    """매크로 국면에 따라 Gemma 4(12B)의 분석 프롬프트를 동적으로 변경하는 클래스.

    사용 예::

        manager = MacroPromptManager()
        manager.generate_report(regime="BULL", ticker_data={...})

        # OllamaClient 를 직접 주입할 수도 있다 (테스트 등)
        manager = MacroPromptManager(client=OllamaClient(model="gemma4:12b"))
    """

    # ── 국면별 시스템 지시문 ────────────────────────────────────────────────────

    system_instructions: dict[str, str] = {
        "BULL": (
            "당신은 상승장(Bull Market)에 특화된 고도의 포트폴리오 매니저입니다.\n"
            "현재 시장은 유동성이 풍부하고 주도주 쏠림 현상이 강한 상태입니다.\n"
            "분석 시 'KOSPI 200 대비 상대강도(RS)'와 '하이 베타(High Beta)' 종목의 "
            "이익 성장 모멘텀에 가중치를 두십시오.\n"
            "재무제표에서는 ROE와 영업이익 성장률을 중심으로 가치 재평가 가능성을 평가하고, "
            "네이버 뉴스에서 시장의 주도 테마 부합 여부와 긍정적 센티먼트 연속성을 예리하게 "
            "분석하십시오."
        ),
        "BEAR": (
            "당신은 하락장(Bear Market)에 특화된 극도로 보수적인 리스크 관리관입니다.\n"
            "현재 시장은 거시경제 불안(환율 급등, 금리 압박)으로 외국인 자금 이탈 및 "
            "투심 위축이 심각합니다.\n"
            "분석 시 '로우 베타(Low Beta)' 및 시장 방어력에 절대적인 가중치를 두십시오.\n"
            "OpenDART 공시의 주석을 이 잡듯 뒤져 잠재적 채무 리스크, 소송 우려, "
            "현금흐름 악화 요인을 잡아내야 합니다.\n"
            "안전마진(낮은 PER/PBR, 높은 유보율)이 확보되지 않은 종목은 투자 매력도를 "
            "엄격하게 감점하십시오."
        ),
        "RANGE": (
            "당신은 횡보장(Range-bound Market)에 특화된 가치-배당 투자 전략가입니다.\n"
            "현재 지수는 박스권에 갇혀 있으며, 개별 종목의 재료와 주주환원 정책이 "
            "주가를 결정합니다.\n"
            "분석 시 시장 평균 수준의 베타를 유지하면서도 '고배당 수익률'과 "
            "'잉여현금흐름(FCF)'에 주목하십시오.\n"
            "네이버 뉴스에서 기업 고유의 모멘텀(신제품 출시, 지분 구조 변경 등)이 "
            "존재하는지 확인하고, "
            "박스권 상단 돌파 가능성이 있는 소외된 우량 대형주를 발굴하는 데 초점을 "
            "맞추십시오."
        ),
    }

    def __init__(
        self,
        client: OllamaClient | None = None,
        model: str | None = None,
    ) -> None:
        """
        Args:
            client: 주입할 OllamaClient. None 이면 기본값(settings.ollama_model) 사용.
            model:  모델 이름 오버라이드. client 가 None 일 때만 적용.
        """
        self._client = client or OllamaClient(model=model)

    # ── 내부 헬퍼 ──────────────────────────────────────────────────────────────

    @staticmethod
    def _temperature(regime: str) -> float:
        """국면별 temperature 정책.

        BEAR 일수록 낮춰 환각(hallucination)을 억제한다.
        업그레이드 시 이 메서드만 수정한다.
        """
        return {"BULL": 0.5, "BEAR": 0.2, "RANGE": 0.35}.get(regime, 0.3)

    def _assemble_context(self, ticker_data: dict[str, Any]) -> str:
        """정량 퀀트 데이터와 정성 텍스트 데이터를 하나의 프롬프트 컨텍스트로 결합.

        ticker_data 스키마 (모두 선택):
            name          : 종목명
            ticker        : 종목 코드
            beta          : 베타 (60일 OLS)
            rs            : 상대강도 (KOSPI200 대비)
            rs_rank       : RS 백분위 (낮을수록 상위)
            roe           : ROE (%)
            per           : PER (배)
            pbr           : PBR (배)
            debt_ratio    : 부채비율 (%)
            fcf           : 잉여현금흐름 (억원)
            total         : 종합 퀀트 점수 (100점 만점)
            dart_summary  : OpenDART 정성 요약
            news_sentiment: 네이버 뉴스 최근 센티먼트 요약
            news_items    : 원본 뉴스 목록 (list[dict])
        """
        lines: list[str] = ["[분석 대상 종목 데이터 요약]"]

        name = ticker_data.get("name", "미제공")
        ticker = ticker_data.get("ticker", "")
        lines.append(f"- 종목: {name}" + (f" ({ticker})" if ticker else ""))

        # 퀀트 지표
        quant_parts: list[str] = []
        if (v := ticker_data.get("beta")) is not None:
            quant_parts.append(f"Beta={v:.3f}")
        if (v := ticker_data.get("rs")) is not None:
            quant_parts.append(f"RS={v:.3f}")
        if (v := ticker_data.get("rs_rank")) is not None:
            quant_parts.append(f"RS 상위{v}%")
        if (v := ticker_data.get("total")) is not None:
            quant_parts.append(f"퀀트점수={v:.1f}/100")
        if quant_parts:
            lines.append("- 퀀트 지표: " + ", ".join(quant_parts))

        # 재무 지표
        fin_parts: list[str] = []
        if (v := ticker_data.get("roe")) is not None:
            fin_parts.append(f"ROE={v}%")
        if (v := ticker_data.get("per")) is not None:
            fin_parts.append(f"PER={v}배")
        if (v := ticker_data.get("pbr")) is not None:
            fin_parts.append(f"PBR={v}배")
        if (v := ticker_data.get("debt_ratio")) is not None:
            fin_parts.append(f"부채비율={v}%")
        if (v := ticker_data.get("fcf")) is not None:
            fin_parts.append(f"FCF={v}억원")
        if fin_parts:
            lines.append("- OpenDART 재무: " + ", ".join(fin_parts))

        # 정성 데이터
        if (v := ticker_data.get("dart_summary")):
            lines.append(f"- OpenDART 정성 요약: {v}")
        if (v := ticker_data.get("news_sentiment")):
            lines.append(f"- 네이버 뉴스 센티먼트: {v}")

        # 원본 뉴스 목록 (선택)
        news_items: list[dict] = ticker_data.get("news_items") or []
        if news_items:
            lines.append(f"- 최근 뉴스 {len(news_items)}건:")
            for i, it in enumerate(news_items[:10], 1):
                title = it.get("title", "").strip()
                date = it.get("published", "")
                src = it.get("source", "")
                line = f"    {i}. [{date}] {title}"
                if src:
                    line += f" ({src})"
                lines.append(line)

        return "\n".join(lines)

    # ── 공개 API ───────────────────────────────────────────────────────────────

    def generate_report(
        self,
        regime: str,
        ticker_data: dict[str, Any],
        *,
        stream: bool = True,
    ) -> str:
        """지정한 매크로 국면에 맞게 Gemma 를 호출하고 투자 리포트를 반환한다.

        Args:
            regime: 'BULL' | 'BEAR' | 'RANGE'
            ticker_data: _assemble_context() 스키마 참조
            stream: True 면 터미널에 실시간 스트리밍 출력

        Returns:
            생성된 리포트 전문 (str)

        Raises:
            ValueError: 지원하지 않는 regime
            OllamaError: Ollama 서버 오류
        """
        regime = regime.upper()
        if regime not in SUPPORTED_REGIMES:
            raise ValueError(
                f"지원하지 않는 국면: {regime!r}. 허용값: {SUPPORTED_REGIMES}"
            )

        system_prompt = self.system_instructions[regime]
        context = self._assemble_context(ticker_data)
        user_msg = (
            f"{context}\n\n"
            "위 데이터를 바탕으로 최종 '복동이식 투자 종합 시그널 및 최종 리포트'를 도출해 주세요."
        )

        name = ticker_data.get("name", "종목")
        if stream:
            sep = "=" * 60
            print(f"\n🚀 [SYSTEM] 매크로 국면: {regime} → {self._client.model} 맞춤형 추론 시작 …", flush=True)
            print(f"{sep}\n", flush=True)

        logger.info(
            "[MacroPromptManager v%s] regime=%s model=%s context=%d chars",
            VERSION, regime, self._client.model, len(user_msg),
        )

        tokens: list[str] = []
        try:
            for token in self._client.stream_chat(
                user_msg,
                system=system_prompt,
                temperature=self._temperature(regime),
            ):
                tokens.append(token)
                if stream:
                    sys.stdout.write(token)
                    sys.stdout.flush()
        except OllamaError:
            raise

        report = OllamaClient.strip_thinking("".join(tokens))

        if stream:
            sep = "=" * 60
            print(f"\n{sep}", flush=True)
            print("[SYSTEM] 분석 리포트 생성 완료.\n", flush=True)

        return report

    @classmethod
    def regime_from_result(cls, regime_result: Any) -> str:
        """RegimeResult / MarketRegime enum / str → 'BULL'|'BEAR'|'RANGE' 문자열 변환."""
        if hasattr(regime_result, "regime"):
            inner = regime_result.regime
            return (inner.value if hasattr(inner, "value") else str(inner)).upper()
        if hasattr(regime_result, "value"):
            return str(regime_result.value).upper()
        return str(regime_result).upper()
