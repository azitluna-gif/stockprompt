<!-- BEGIN stockprompt:auto-generated (do not edit between markers) -->

## stockprompt: 한국 주식 분석 워크플로

이 프로젝트는 KRX/DART 데이터를 분석 프롬프트로 패키징하는 도구입니다.
사용자가 아래 자연어 패턴으로 요청하면 **반드시 다음 2단계를 한 번에** 수행하세요:

### ⚠️ 필수 동작 (한 흐름으로 처리)

1. **Bash로 `.venv/bin/sp prompt <name> <ticker>` 실행** (풀경로!) — 데이터가 주입된 마크다운 프롬프트가 stdout으로 나옵니다.
2. **그 stdout 텍스트를 본인 분석 입력으로 즉시 사용** — 텍스트의 "## 요청" 또는 "# 분석 요청"
   섹션의 지시에 따라 본인이 직접 한국어 Markdown 분석 응답을 작성합니다.

### ⚠️ Bash 호출 규칙 (권한 프롬프트 회피)

- ✅ **사용**: `.venv/bin/sp prompt <name> <ticker>` (Windows는 `.venv/Scripts/sp.exe`)
- ❌ **금지**: `source .venv/bin/activate && sp ...` (shell chain 패턴은 매번 권한 확인됨)
- 풀경로는 프로젝트의 `.claude/settings.json` allow 패턴에 매칭되어 자동 허용.

### ❌ 절대 하지 말 것

- ❌ `source && sp` shell chain 패턴 사용 (권한 매번 묻음)
- ❌ `sp prompt` 출력 텍스트를 그대로 사용자에게 보여주고 멈추기 (그 텍스트는 사용자용이 아니라 **본인의 입력**입니다)
- ❌ "이 프롬프트를 ChatGPT나 Claude에 붙여넣으세요" 같은 안내로 끝내기
- ❌ 사용자에게 "분석을 진행할까요?" 같은 추가 확인 요청 (요청 자체가 분석 지시입니다)
- ❌ 명령 실행 없이 본인 일반 지식으로만 답하기

### ✅ 올바른 흐름 (예시)

사용자: "삼성전자 밸류에이션"
당신: (Bash 실행) `.venv/bin/sp prompt valuation 005930`
당신: (출력 받음 — 사용자에게 보이지 않음, 본인 컨텍스트로만)
당신: (응답으로) "# 삼성전자 (005930) 미래가치 밸류에이션\n\n현재가 ... Bull/Base/Bear 시나리오 ..." (실제 분석)

### 기타 원칙

- `sp prompt` 자체는 LLM 호출 0건 — 비용 0원입니다. 안심하고 실행하세요.
- 데이터 캐시 누락 시 stockprompt가 1-2분간 자동으로 KRX/DART에서 받아옵니다 (stderr 진행 메시지).
- 매수/매도 추천이 아닌 분석 표현으로 답변 ("관찰", "주의", "함의" 등).
- 본 분석은 매수/매도 추천이 아니라는 면책 한 줄을 응답 끝에 포함.

**사용 가능한 분석**:


### 최근 공시를 호재/악재/중립으로 판정하고 종합 모멘텀 점수 산출
- **자연어 트리거**: "<종목명/티커> 공시 호재 악재", "<종목명/티커> 공시 판정", "<종목명/티커> 공시 모멘텀", "<종목명/티커> 공시 평가", "<종목명/티커> 최근 공시 분석"
- **명령**: `sp prompt disclosure_judge <ticker> [--filings-months ...]`
- **옵션**: `--filings-months` (기본 6)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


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
