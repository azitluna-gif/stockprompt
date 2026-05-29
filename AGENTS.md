<!-- BEGIN stockprompt:auto-generated (do not edit between markers) -->

## stockprompt: 한국 주식 분석 워크플로

이 프로젝트는 KRX/DART 데이터를 LLM 분석 프롬프트로 변환하는 한국 주식 툴킷입니다.
사용자가 아래 자연어 패턴으로 요청하면, 해당 `sp prompt` 명령을 Bash로 실행해
받은 마크다운 텍스트를 분석 입력으로 사용하세요.

**핵심 원칙**:
- `sp prompt <name> <ticker>`는 LLM 호출 0건 — 데이터를 주입한 프롬프트 텍스트만 stdout으로 출력합니다.
- 데이터 캐시가 없으면 1-2분간 자동으로 KRX/DART에서 받아옵니다 (stderr에 진행 메시지).
- 출력의 "## 요청" 또는 "# 분석 요청" 섹션의 지시에 따라 한국어 마크다운으로 응답하세요.
- 매수/매도 추천이 아닌 분석 표현으로 답변합니다 ("관찰", "주의", "함의" 등).

**사용 가능한 분석**:


### 종목 핵심 지표 한 줄 평가
- **자연어 트리거**: "<종목명/티커> 한 줄 평가", "<종목명/티커> 핵심 지표 분석", "<종목명/티커> 빠른 분석"
- **명령**: `sp prompt sample <ticker> [--fs-div CFS]`
- **옵션**: `--fs-div` (기본 CFS)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 추세 분석 - Holy Grail 셋업 / 추세 건강도 / 보유자 진단
- **자연어 트리거**: "<종목명/티커> 추세 분석", "<종목명/티커> 진입 검토", "<종목명/티커> Holy Grail", "<종목명/티커> 손절선"
- **명령**: `sp prompt trend <ticker> [--days ...]`
- **옵션**: `--days` (기본 300), `--hold`, `--entry`, `--entry-date`, `--stop`
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 밸류에이션 - DCF + 멀티플 + Bull/Base/Bear 3 시나리오 (2-3년 시야)
- **자연어 트리거**: "<종목명/티커> 밸류에이션", "<종목명/티커> 적정주가", "<종목명/티커> Bull Base Bear 분석", "<종목명/티커> 목표주가"
- **명령**: `sp prompt valuation <ticker> [--fs-div CFS]`
- **옵션**: `--fs-div` (기본 CFS), `--year`, `--wacc` (기본 0.09), `--g` (기본 0.02), `--projection-growth`, `--projection-years` (기본 5), `--history-years` (기본 5), `--no-sensitivity`
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.



**추가 명령**:
- `sp prompt list` — 등록된 모든 프롬프트 표
- `sp prompt <name> --help` — 명령별 옵션 안내
- `sp fetch all <ticker>` — 종목 데이터 미리 받기 (선택, 자동 페치되긴 함)
- `sp info <ticker>` — 캐시 상태 확인
- `sp skill sync` — 새 프롬프트 추가 후 이 AGENTS.md 갱신

**비용 구조**: `sp prompt`는 텍스트 생성기일 뿐 LLM 호출 없음. 분석은 사용자가 어느 LLM (Codex/Claude/GPT 등)에 보내느냐에 따라 비용 결정.

<!-- END stockprompt:auto-generated -->
