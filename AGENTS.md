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


### 스탁 산출물 교차검증 - 후보 5개 관찰 리스트 정리
- **자연어 트리거**: "교차검증", "최종 후보 5개", "후보 확정", "스탁이랑 Codex 비교", "두 AI 결과 비교", "후보 확정 전 검증", "데이터 비교"
- **명령**: `sp prompt crosscheck <ticker> [--screen-file ...]`
- **옵션**: `--screen-file`, `--screen-date`, `--source-command`, `--auto-screen`, `--screen-weeks` (기본 4), `--screen-top` (기본 20), `--screen-end`, `--mcap-min` (기본 500.0), `--vol-min` (기본 10.0), `--cum-mult` (기본 1.5), `--outlier-pct` (기본 40.0), `--save-dir` (기본 reports)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 최근 공시를 호재/악재/중립으로 판정하고 종합 모멘텀 점수 산출
- **자연어 트리거**: "<종목명/티커> 공시 호재 악재", "<종목명/티커> 공시 호재인가", "<종목명/티커> 공시 판정", "<종목명/티커> 공시 모멘텀", "<종목명/티커> 공시 점수", "<종목명/티커> 공시 평가", "<종목명/티커> 최근 공시 분석"
- **명령**: `sp prompt disclosure_judge <ticker> [--filings-months ...]`
- **옵션**: `--filings-months` (기본 6), `--news-days` (기본 30), `--news-limit` (기본 15)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 최근 N거래일 외국인 + 기관 누적 순매수 거래대금 상위 종목. 외인 단독·기관 단독·쌍끌이(둘 다 +) 종목 분류 + 섹터/테마/매크로 함의 분석.
- **자연어 트리거**: "외국인 매수 종목", "외국인이 많이 사는 종목", "외인 순매수 상위", "기관 순매수 상위", "외국인 단독 매수", "쌍끌이 종목", "외국인 기관 동시 매수", "수급 좋은 종목", "외인 매도 상위", "최근 N일 외국인 흐름", "foreign flow"
- **명령**: `sp prompt foreign_flow_top <ticker> [--markets KOSPI]`
- **옵션**: `--days` (기본 5), `--top-n` (기본 15), `--markets` (기본 KOSPI,KOSDAQ), `--min-value-mil` (기본 1000.0)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 삼성전자 갭 신호 기반 3종목(삼성전자·레버리지·인버스) 당일 동적배분 단타 전략 분석
- **자연어 트리거**: "{{ ticker }} 갭 모멘텀", "{{ ticker }} 갭 단타 전략", "{{ ticker }} 갭 모멘텀 전략 분석", "갭 모멘텀 단타 분석"
- **명령**: `sp prompt gap_momentum_intraday <ticker>`
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 해외 뉴스(지수·반도체·금리·유가)만으로 글로벌 매크로 흐름 + 한국장 함의 스캔
- **자연어 트리거**: "해외 매크로 스캔", "글로벌 매크로", "해외 뉴스 스캔", "글로벌 시황 뉴스", "해외 매크로 뉴스", "글로벌 매크로 흐름", "해외발 이슈"
- **명령**: `sp prompt global_macro_scan <ticker> [--macro-symbols ...]`
- **옵션**: `--macro-symbols`, `--macro-limit` (기본 30)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### H-AMP v1.0 - 500만원 한달 4배 단기증폭 실험 후보 분류
- **자연어 트리거**: "500만원 한달4배", "한달 4배", "단기증폭", "H-AMP", "희망 단기증폭", "고탄력 후보", "급등 후보", "실험 A"
- **명령**: `sp prompt h_amp <ticker> [--screen-file ...]`
- **옵션**: `--screen-file`, `--screen-date`, `--source-command`, `--auto-screen`, `--screen-weeks` (기본 4), `--screen-top` (기본 20), `--screen-end`, `--mcap-min` (기본 500.0), `--vol-min` (기본 10.0), `--cum-mult` (기본 1.5), `--outlier-pct` (기본 40.0), `--save-dir` (기본 reports), `--start-capital` (기본 5000000), `--target-capital` (기본 20000000)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 보유 종목의 최근 뉴스 다이제스트 + 중대 뉴스 플래그 (모니터링용)
- **자연어 트리거**: "<종목명/티커> 뉴스 다이제스트", "<종목명/티커> 뉴스 요약", "<종목명/티커> 뉴스 브리핑", "<종목명/티커> 무슨 뉴스 있었어", "<종목명/티커> 최근 뉴스 정리", "보유종목 뉴스 체크 <종목명/티커>"
- **명령**: `sp prompt holdings_news <ticker> [--news-days ...]`
- **옵션**: `--news-days` (기본 7), `--news-limit` (기본 25)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 국내 시황 브리핑 — KOSPI/KOSDAQ 12개 지수 종가·등락·등락률 + ADR(20거래일 등락비율) 통합 판정
- **자연어 트리거**: "국장 시황 브리핑", "국장 브리핑", "국내 시황", "장 마감 브리핑", "국장 지수 현황", "코스피 코스닥 현황", "국장 ADR 시황"
- **명령**: `sp prompt kr_market_briefing <ticker> [--adr-market ALL]`
- **옵션**: `--adr-window` (기본 20), `--adr-market` (기본 ALL)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 월봉 MA20 눌림 + 거래대금 증가 후발 고탄력 후보 분류
- **자연어 트리거**: "월봉 20선 아래", "MA20 눌림", "20일선 눌림 후보", "이동평균 눌림", "후발 고탄력", "눌림목 종목", "거래대금 증가 눌림"
- **명령**: `sp prompt ma20_pullback <ticker> [--screen-file ...]`
- **옵션**: `--screen-file`, `--screen-date`, `--source-command`, `--auto-screen`, `--screen-weeks` (기본 4), `--screen-top` (기본 20), `--screen-end`, `--mcap-min` (기본 500.0), `--vol-min` (기본 10.0), `--cum-mult` (기본 1.5), `--outlier-pct` (기본 40.0), `--save-dir` (기본 reports)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### KOSPI/KOSDAQ ADR(등락비율) 산출 — 20거래일 상승·하락 누계로 시장 과열/바닥권 판정
- **자연어 트리거**: "ADR 계산", "ADR 분석", "등락비율 확인", "시장 ADR", "상승 하락 비율", "시장 과열도", "시장 바닥인가", "코스피 코스닥 ADR"
- **명령**: `sp prompt market_adr <ticker> [--adr-market ALL]`
- **옵션**: `--adr-window` (기본 20), `--adr-market` (기본 ALL)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 종목의 최근 급등/급락 사유를 가격 변동 + 당일 뉴스로 진단
- **자연어 트리거**: "<종목명/티커> 왜 올랐어", "<종목명/티커> 왜 떨어졌어", "<종목명/티커> 급등 사유", "<종목명/티커> 급락 사유", "<종목명/티커> 오늘 왜 움직였어", "<종목명/티커> 주가 이유", "<종목명/티커> 등락 사유"
- **명령**: `sp prompt move_explain <ticker> [--news-days ...]`
- **옵션**: `--news-days` (기본 5), `--news-limit` (기본 15)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 최근 뉴스 센티먼트 + 재무 펀더멘탈을 결합한 종합 판단 — 뉴스 카탈리스트·호재/악재 판정에 수익성·밸류에이션 지표를 더해 투자 맥락을 제공
- **자연어 트리거**: "<종목명/티커> 뉴스 펀더멘탈", "<종목명/티커> 뉴스 재무 분석", "<종목명/티커> 뉴스 종합 분석", "<종목명/티커> 펀더멘탈 뉴스", "<종목명/티커> 뉴스랑 재무 같이 봐줘"
- **명령**: `sp prompt news_fundamental <ticker> [--fs-div CFS]`
- **옵션**: `--news-days` (기본 30), `--news-limit` (기본 20), `--fs-div` (기본 OFS)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 최근 뉴스만으로 종목의 호재/악재 센티먼트 + 카탈리스트 판정
- **자연어 트리거**: "<종목명/티커> 뉴스 호재 악재", "<종목명/티커> 뉴스 호재인가", "<종목명/티커> 뉴스 판정", "<종목명/티커> 뉴스 센티먼트", "<종목명/티커> 뉴스 분석", "<종목명/티커> 뉴스 평가", "<종목명/티커> 요즘 뉴스 어때"
- **명령**: `sp prompt news_judge <ticker> [--news-days ...]`
- **옵션**: `--news-days` (기본 30), `--news-limit` (기본 20)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 최근 시장 뉴스에서 떠오르는 테마/섹터를 군집화하고 관련 종목을 매핑
- **자연어 트리거**: "뉴스 테마 스캔", "떠오르는 테마", "요즘 뜨는 섹터", "뉴스에서 테마 찾아줘", "시장 테마 뭐 있어", "핫한 테마 종목", "뉴스 테마 발굴"
- **명령**: `sp prompt news_theme_scan <ticker> [--theme-keywords ...]`
- **옵션**: `--theme-keywords`, `--news-days` (기본 3), `--per-query` (기본 15)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 국민연금공단 대량보유 지분 변동 공시를 분석해 투자 시사점 도출
- **자연어 트리거**: "국민연금 지분 변동", "국민연금 매수 종목", "NPS 신규 편입", "국민연금 최근 공시", "연기금 지분 변동", "국민연금 포트폴리오 변화", "NPS 매수", "국민연금 공시 분석"
- **명령**: `sp prompt nps_scan <ticker> [--since ...]`
- **옵션**: `--since` (기본 ), `--until` (기본 )
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 급등/과열 후보 추격금지 및 눌림 재분류
- **자연어 트리거**: "과열 후보", "추격 금지", "추격매수 위험", "급등주 위험", "급등 종목 점검", "이거 지금 들어가도 돼", "눌림 재분류", "OVERHEATED_AVOID"
- **명령**: `sp prompt overheat_risk <ticker> [--screen-file ...]`
- **옵션**: `--screen-file`, `--screen-date`, `--source-command`, `--auto-screen`, `--screen-weeks` (기본 4), `--screen-top` (기본 20), `--screen-end`, `--mcap-min` (기본 500.0), `--vol-min` (기본 10.0), `--cum-mult` (기본 1.5), `--outlier-pct` (기본 40.0), `--save-dir` (기본 reports)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 최근 공시 10개를 가져와 각각의 의미와 투자자 관점의 함의를 분석
- **자연어 트리거**: "<종목명/티커> 최근 공시", "<종목명/티커> 최근공시 10개", "<종목명/티커> 공시 정리", "<종목명/티커> 공시 의미", "<종목명/티커> 공시별 의미 분석", "<종목명/티커> 무슨 공시 있었어", "<종목명/티커> 최근 공시 10개 분석"
- **명령**: `sp prompt recent_filings_meaning <ticker> [--filings-months ...]`
- **옵션**: `--filings-months` (기본 6)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 종목 핵심 지표 한 줄 평가
- **자연어 트리거**: "<종목명/티커> 한 줄 평가", "<종목명/티커> 어때", "<종목명/티커> 간단 분석", "<종목명/티커> 핵심 지표", "<종목명/티커> 빠른 분석", "<종목명/티커> 한 줄로"
- **명령**: `sp prompt sample <ticker> [--fs-div CFS]`
- **옵션**: `--fs-div` (기본 CFS)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 바텀업 주간 스크리닝 - 후보 지속가능성 5축 분류
- **자연어 트리거**: "후보 발굴", "오늘 볼 종목", "이번 주 종목 뽑아줘", "바텀업 스크리닝", "주간 스크리닝", "뜨는 종목 찾아줘", "시장에서 뜨는 종목"
- **명령**: `sp prompt screening <ticker> [--screen-file ...]`
- **옵션**: `--screen-file`, `--screen-date`, `--source-command`, `--auto-screen`, `--screen-weeks` (기본 4), `--screen-top` (기본 20), `--screen-end`, `--mcap-min` (기본 500.0), `--vol-min` (기본 10.0), `--cum-mult` (기본 1.5), `--outlier-pct` (기본 40.0), `--save-dir` (기본 reports)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 두 달 연속 안정 상승 + 가속 + 표편 작은 종목 N개 자동 선정 후 3단계 분석 (이유·요약·지속성)
- **자연어 트리거**: "안정 상승 종목 발굴", "두 달 연속 상승", "꾸준히 오르는 종목", "안정적 상승주", "꾸준한 상승주", "두 달 안정적 상승 종목", "변동성 낮은 상승주", "스테이블 업트렌드"
- **명령**: `sp prompt stable_uptrend <ticker> [--markets KOSPI]`
- **옵션**: `--months-back` (기본 2), `--top-n` (기본 7), `--min-change-pct` (기본 10.0), `--markets` (기본 KOSPI,KOSDAQ), `--filings-months` (기본 3), `--filings-per-ticker` (기본 8), `--skip-filings`
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 평단가 + 진입일 기반 손절/트레일링 청산 트리거 체크. 손실구간은 평단 -10% OR 지수 대비 상대 -10%, 이익구간은 진입 후 최고점 대비 지수 대비 상대 -10% 룰.
- **자연어 트리거**: "손절 체크", "손절가 계산", "트레일링 스톱", "트레일링 청산", "지수 대비 손절", "<종목명> 평단 N원 진입일 손절", "내 종목 손절 확인", "보유종목 손절선", "stop loss check"
- **명령**: `sp prompt stop_loss_check <ticker> [--index-code 1001]`
- **옵션**: `--entry` (기본 0.0), `--entry-date` (기본 ), `--index-code` (기본 1001), `--threshold-pct` (기본 10.0)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 추세 분석 - Holy Grail 셋업 / 추세 건강도 / 보유자 진단
- **자연어 트리거**: "<종목명/티커> 추세 분석", "<종목명/티커> 차트 분석", "<종목명/티커> 진입해도 돼", "<종목명/티커> 진입 검토", "<종목명/티커> 추세 보유 진단", "<종목명/티커> Holy Grail", "<종목명/티커> 20MA 눌림", "<종목명/티커> 손절선"
- **명령**: `sp prompt trend <ticker> [--days ...]`
- **옵션**: `--days` (기본 300), `--hold`, `--entry`, `--entry-date`, `--stop`
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 미국장 일간 스캔(S&P 500 + NASDAQ-100) → 섹터·테마 강세 분석 + 한국장 다음 거래일 시나리오 매핑
- **자연어 트리거**: "미국장 스캔", "오늘 미국장 정리", "어젯밤 미국장", "미국장 마감 후 분석", "장전 시황", "오전 브리핑", "미국장 결산", "글로벌 흐름 한국장 시나리오", "미국장 보고 한국장 어떻게 될지", "us to kr pulse"
- **명령**: `sp prompt us_to_kr_pulse <ticker> [--target-date ...]`
- **옵션**: `--target-date` (기본 ), `--top-movers` (기본 15), `--top-industries` (기본 15)
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 미국 국채 수익률 곡선 — 3M·5Y·10Y·30Y 금리 수치 + 장단기 스프레드(10Y-3M, 10Y-5Y) + 경기침체 시그널 해석
- **자연어 트리거**: "미국 금리차", "장단기 금리차", "수익률 곡선", "yield curve", "금리 역전", "미국 국채 금리", "단기 장기 금리"
- **명령**: `sp prompt us_yield_curve <ticker> [--target-date ...]`
- **옵션**: `--target-date` (기본 )
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.


### 밸류에이션 - DCF + 멀티플 + Bull/Base/Bear 3 시나리오 (2-3년 시야)
- **자연어 트리거**: "<종목명/티커> 밸류에이션", "<종목명/티커> 적정주가", "<종목명/티커> 가치평가", "<종목명/티커> DCF 분석", "<종목명/티커> Bull Base Bear 분석", "<종목명/티커> 시나리오 분석", "<종목명/티커> 목표주가", "<종목명/티커> 비싼가 싼가"
- **명령**: `sp prompt valuation <ticker> [--fs-div CFS]`
- **옵션**: `--fs-div` (기본 CFS), `--news-days` (기본 30), `--news-limit` (기본 12), `--year`, `--wacc` (기본 0.09), `--g` (기본 0.02), `--projection-growth`, `--projection-years` (기본 5), `--history-years` (기본 5), `--no-sensitivity`
- **동작**: stdout으로 받은 프롬프트의 분석 요청 섹션에 따라 응답.



**추가 명령**:
- `sp prompt list` — 등록된 모든 프롬프트 표
- `sp prompt <name> --help` — 명령별 옵션 안내
- `sp fetch all <ticker>` — 종목 데이터 미리 받기 (선택, 자동 페치되긴 함)
- `sp info <ticker>` — 캐시 상태 확인
- `sp skill sync` — 새 프롬프트 추가 후 이 AGENTS.md 갱신

**비용 구조**: `sp prompt`는 텍스트 생성기일 뿐 LLM 호출 없음. 분석은 사용자가 어느 LLM (Codex/Claude/GPT 등)에 보내느냐에 따라 비용 결정.



## 추가 자연어 워크플로 (손글씨 skill)

다음 자연어 패턴들은 단순 sp 명령 호출이 아니라 더 복잡한 워크플로입니다.
각 패턴이 매칭되면 대응 SKILL.md 파일을 **직접 읽어** 그 안의 지시를 따르세요.
SKILL.md는 한국어 마크다운이라 그대로 해석 가능합니다.


### 📈 daily-market-scan
- **자연어 트리거**: "데일리 마켓 스캔", "오늘 시장 정리", "장마감 분석", "거래대금 상위 분석"
- **SKILL.md 경로**: `.claude/skills/daily-market-scan/SKILL.md`
- **요약**: 코스피/코스닥 단일 거래일의 거래대금 상위 종목을 KRX에서 자동 수집해 +2% 이상 상승 종목을 섹터·테마별로 분류하고 상승 사유를 분석한다. 카톡 공유용 텍스트와 한국 컬러스킴(상승=빨강, 하락=파랑)의 HTML 두 가지 결과물을 생성한다


### 🧩 data-source-priority
- **자연어 트리거**: "데이터 어디서 가져와?", "시세 조회 방법", "API 순서", "데이터 소스"
- **SKILL.md 경로**: `.claude/skills/data-source-priority/SKILL.md`
- **요약**: 주가·공시·뉴스 데이터 조회 시 사용할 API 우선순위 규칙


### 🩺 data-verify
- **자연어 트리거**: "데이터 검증", "<티커> 데이터 확인", "데이터 헬스체크", "stockprompt 정상 동작?"
- **SKILL.md 경로**: `.claude/skills/data-verify/SKILL.md`
- **요약**: stockprompt가 DART/KRX/네이버 에서 데이터를 제대로 가져오는지·캐시 무결성·환경 설정을 진단한다. ticker를 주면 그 종목의 데이터 완성도까지 검사


### 💎 future-value-valuation
- **자연어 트리거**: "<종목명/티커> 밸류에이션", "<티커> 미래가치 분석", "<티커> 목표주가", "엘비의 AI 밸류에이션 보고서 작성"
- **SKILL.md 경로**: `.claude/skills/future-value-valuation/SKILL.md`
- **요약**: 한국 상장 종목의 "미래 가치" 관점 밸류에이션과 목표주가 산출. 과거 회고는 최소화하고 향후 2~3년 EPS·매출·이익 전망에 집중하여 Bull/Base/Bear 3 시나리오의 목표주가를 도출하고 HTML 보고서를 생성한다. KRX/DART 데이터를 `sp` CLI로 자동 수집 + 웹 리서치(컨센서스·글로벌 peer·증권사 목표가)를 결합한다. 사용


### 🧩 kr_evening_brief
- **자연어 트리거**: "장 마감 브리핑", "장마감 보고서", "오늘 시황 정리", "마감 리포트"
- **SKILL.md 경로**: `.claude/skills/kr_evening_brief/SKILL.md`
- **요약**: 장 마감 후 일일 시황 브리핑. 당일 코스피/코스닥 거래대금 상위 종목을 KRX에서 자동 수집하고, 핵심 뉴스 이벤트와 수혜 섹터를 1:1 매핑한 카드(C안)와 섹터별 강도 바 차트(A안)를 결합한 HTML 리포트를 생성한다. 카톡 공유용 텍스트도 함께 출력


### 🧩 kr_morning_brief
- **자연어 트리거**: "모닝 브리핑", "장 시작 전 브리핑", "오전 시황", "미장 마감 요약"
- **SKILL.md 경로**: `.claude/skills/kr_morning_brief/SKILL.md`
- **요약**: 장 시작 전 모닝 브리핑. 전일 코스피/코스닥 마감 + 밤사이 미국·일본 시장(지수·섹터·환율·원자재·채권) + 핵심 뉴스를 취합해 인포그래픽 포함 HTML 한 장으로 정리한다. Yahoo Finance 우선, 실패 시 WebSearch 폴백


### 📝 notion-archive
- **자연어 트리거**: "노션에 저장", "분석 노션 아카이브", "이거 노션에 백업", "Notion save"
- **SKILL.md 경로**: `.claude/skills/notion-archive/SKILL.md`
- **요약**: stockprompt로 만든 종목 분석 결과(또는 reports/ 폴더의 마크다운 파일)를 사용자의 노션 워크스페이스에 페이지로 저장한다. Claude Code의 Notion MCP를 통해 동작하므로 친구별로 자기 노션 토큰을 사용한다 (저장소엔 토큰 commit 안 함)


### 🧩 obsidian-export
- **자연어 트리거**: "옵시디언으로 해줘", "옵시디언 형식으로", "프론트매터 추가해줘", "야믈 넣어줘"
- **SKILL.md 경로**: `.claude/skills/obsidian-export/SKILL.md`
- **요약**: 직전 분석 결과에 옵시디언 YAML 프론트매터를 추가해 내보낸다


### 🆕 prompt-create
- **자연어 트리거**: "프롬프트 추가", "프롬프트 만들어줘", "<분석명> 프롬프트 새로 만들어줘", "새 분석 추가"
- **SKILL.md 경로**: `.claude/skills/prompt-create/SKILL.md`
- **요약**: stockprompt에 새 분석 프롬프트를 자연어 요청으로 추가한다. 사용자가 "PER 밴드 분석 프롬프트 추가해줘" 같이 요청하면 frontmatter·본문 작성 → 파일 생성 → sp skill sync → 동작 확인까지 한 흐름


### 📤 share-prompt
- **자연어 트리거**: "친구들과 공유해줘", "푸시해", "프롬프트 공유", "내가 만든 거 올려줘"
- **SKILL.md 경로**: `.claude/skills/share-prompt/SKILL.md`
- **요약**: stockprompt에 추가한 프롬프트 또는 변경사항을 GitHub에 푸시해 친구들과 공유한다. 자연어 "친구들과 공유해줘", "푸시해", "프롬프트 공유", "내가 만든 거 올려줘" 한 줄로 git add → commit → push 자동 처리. 사용자 명시 승인 + 안전성 점검 후에만 진행


### 📉 trend-analysis
- **자연어 트리거**: "추세 분석", "Holy Grail", "20MA 눌림목", "<티커> 손절선"
- **SKILL.md 경로**: `.claude/skills/trend-analysis/SKILL.md`
- **요약**: 한국 주식 추세 추종(trend-following) 기술적 분석. MA + ADX 방향으로 추세 건강도를 보고, "20MA 눌림목(Holy Grail)" 5체크로 진입을 평가하거나, 보유 포지션의 손절선·트레일링·청산 시그널을 진단한다. 외국인/기관 수급은 가중치 신호. RSI/MACD/볼린저밴드 사용 안 함. 매수/매도 추천이 아닌 기술적 분석


### 🔄 update
- **자연어 트리거**: "업데이트해줘", "stockprompt 업데이트", "git pull 해줘", "최신 받기"
- **SKILL.md 경로**: `.claude/skills/update/SKILL.md`
- **요약**: stockprompt 저장소를 최신으로 업데이트한다. git pull (원격 새 commit 받기) + sp skill sync (새/변경된 프롬프트의 SKILL.md·AGENTS.md 재생성)를 한 흐름으로 처리


### 🧩 volatility-compare
- **자연어 트리거**: "삼성 하이닉스 변동성 비교", "<종목들> 변동성 추이", "변동성 지수 계산", "ATR 비교"
- **SKILL.md 경로**: `.claude/skills/volatility-compare/SKILL.md`
- **요약**: 여러 종목의 일자별 변동성 지수(TR%, ATR%, Parkinson, HV20, ATR z-score)를 표준화해 계산하고, 기간별(기본 2개월) 추이를 SVG 차트 + CSV/HTML 표로 뽑아 비교한다. 가격대가 다른 종목도 % 단위 표준화로 같은 잣대 비교. 한국 컬러스킴(상승=빨강, 하락=파랑)


### 📊 weekly-screening
- **자연어 트리거**: "4주 주간 상승 종목 발굴", "주간 스크리닝", "주간 안정 상승 종목"
- **SKILL.md 경로**: `.claude/skills/weekly-screening/SKILL.md`
- **요약**: 안정 상승 발굴 4주 확장판 — 최근 4주 코스피/코스닥 전종목 데이터를 KRX에서 자동 수집해 (1) 4주 연속 상승·유동성·이상치 컷 등 정량 스크리닝으로 상위 20종목을 뽑고, (2) DART 공시 + 뉴스 + 컨센서스로 상승 사유를 조사한 뒤, (3) 5축 지속가능성 매트릭스로 "올랐지만 지속 어려운" 후보군을 남기는 학습용 소거 분석

<!-- END stockprompt:auto-generated -->
