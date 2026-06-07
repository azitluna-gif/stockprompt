# Stockprompt 소스 코드 분석 및 제공 기능 요약

이 문서는 한국 주식(KRX/DART) 데이터를 수집, 캐싱, 분석하여 다양한 프롬프트 형태로 패키징하는 툴킷인 `stockprompt` 프로젝트의 소스 코드를 분석하고 제공 기능을 정리한 문서입니다.

---

## 1. 프로젝트 전체 아키텍처 및 폴더 구조

`stockprompt`는 데이터 수집(Ingestion), 영속화(Storage), 도메인 로직 및 분석(Services), 그리고 프롬프트 생성/제어(Prompts/CLI) 계층으로 명확히 나뉘어 구성되어 있습니다.

```
src/stockprompt/
├── adapters/          # 외부 API(KRX, DART) 연동 어댑터
├── storage/           # SQLite 및 파일 기반의 캐싱/영속화 스토리지
├── services/          # 데이터 수집, 가치평가(DCF/Multiple), 기술적/추세 분석, 스크리닝 서비스
├── prompts/           # Jinja2 템플릿 렌더링, 데이터 빌더 및 Claude 스킬 동기화 엔진
└── cli.py             # Click 라이브러리 기반의 통합 CLI 컨트롤러
```

---

## 2. 계층별 제공 기능 상세

### 2.1 어댑터 계층 (`adapters/`)
외부 데이터 제공처와의 직접적인 통신을 담당하며, 요청 데이터를 Python 데이터 객체로 정제합니다.

- **[dart.py](file://<stockprompt_local>/stockprompt/src/stockprompt/adapters/dart.py)**:
  - `OpenDartReader`를 활용하여 DART OpenAPI와 연동합니다.
  - 특정 종목의 최근 공시 목록(`get_filings`) 및 재무제표(`get_financial_statements`) 데이터를 조회합니다.
- **[krx.py](file://<stockprompt_local>/stockprompt/src/stockprompt/adapters/krx.py)**:
  - `pykrx` 라이브러리를 활용하여 한국거래소(KRX)와 연동합니다.
  - 전 종목 마스터 정보, 시가총액, 개별 종목의 일별 시세(OHLCV) 히스토리를 조회합니다.

### 2.2 스토리지 계층 (`storage/`)
외부 API 호출을 최소화하고 실행 속도를 보장하기 위해 데이터 영속화 및 캐싱을 처리합니다.

- **[schema.sql](file://<stockprompt_local>/stockprompt/src/stockprompt/storage/schema.sql)**:
  - SQLite 데이터베이스 스키마 정의.
  - `tickers`(종목 정보), `fs_statements`(재무제표), `filings`(공시 정보), `fcf_history`(잉여현금흐름 내역) 등의 테이블을 관리합니다.
- **[db.py](file://<stockprompt_local>/stockprompt/src/stockprompt/storage/db.py)**:
  - SQLite 연결 수립, 초기 설정(`init_db`) 및 데이터 조회/삽입 편의 함수를 제공합니다.
- **[cache.py](file://<stockprompt_local>/stockprompt/src/stockprompt/storage/cache.py)**:
  - 주로 일별 가격(OHLCV) 및 거래대금 등 크기가 크고 자주 바뀌지 않는 시계열 데이터를 파일 시스템(Parquet 등) 형태로 저장 및 로드하는 캐싱 메커니즘을 제공합니다.

### 2.3 서비스 계층 (`services/`)
핵심 비즈니스 로직 및 분석 연산을 담당합니다.

- **[ingest.py](file://<stockprompt_local>/stockprompt/src/stockprompt/services/ingest.py)**:
  - KRX 및 DART 어댑터로부터 종목 기본 정보, 가격 시계열, 연간 재무제표, 분기별 공시 정보를 종합적으로 수집해 로컬 DB/캐시에 저장하는 수집 통합 엔진을 제공합니다.
- **[analysis.py](file://<stockprompt_local>/stockprompt/src/stockprompt/services/analysis.py)**:
  - 재무 데이터의 전처리 및 지표 가공을 수행합니다.
  - ROE, ROA, Gross Margin, EPS, BPS 등의 주요 재무비율 계산.
  - 최근 5개년 매출/이익 성장 추이 및 연평균 성장률(CAGR) 산출.
- **[valuation/dcf.py](file://<stockprompt_local>/stockprompt/src/stockprompt/services/valuation/dcf.py)**:
  - 현금흐름할인법(DCF, Discounted Cash Flow) 모델을 통한 적정주가 산출을 처리합니다.
  - 영구성장률(g), 할인율(WACC)을 조절하여 표 형태의 2차원 민감도 분석(Sensitivity Analysis) 테이블을 도출합니다.
- **[valuation/multiples.py](file://<stockprompt_local>/stockprompt/src/stockprompt/services/valuation/multiples.py)**:
  - 시장 배수(Multiple) 기반의 밸류에이션을 담당합니다.
  - PER, PBR, PSR의 역사적 밴드(최대/최소/평균)를 계산하고, 현재가 대비 적정 가치 범위를 제공합니다.
- **[technical.py](file://<stockprompt_local>/stockprompt/src/stockprompt/services/technical.py) & [trend.py](file://<stockprompt_local>/stockprompt/src/stockprompt/services/trend.py)**:
  - 기술적 분석 및 추세 추종 전략을 구현합니다.
  - 이동평균선(MA) 정배열/역배열 상태 및 ADX를 활용한 추세 건강도 진단.
  - **Holy Grail (20MA 눌림목)** 진입 조건 5가지(20MA 우상향, 20MA 첫 터치 여부, ADX 등)에 대한 정량 체크리스트 평가.
  - 현재 가격 기준의 추천 손절선(Stop loss) 및 트레일링 스탑 지지선 도출.
- **[screening.py](file://<stockprompt_local>/stockprompt/src/stockprompt/services/screening.py)**:
  - 종목 발굴(Screener) 기능을 수행합니다.
  - **주간 스크리닝(Weekly Screening)**: 최근 4주 연속 가격 상승, 평균 거래대금 충족 여부, 이상치 필터링을 통해 주간 관심종목 리스트를 추출합니다.
  - **일간 스크리닝(Daily Screening)**: 당일 장 마감 기준 거래대금 상위 종목 중 +2% 이상 상승한 종목들의 정보를 수집하고 정렬합니다.

### 2.4 프롬프트 및 스킬 통합 계층 (`prompts/`)
수집 및 분석된 원시 데이터를 LLM이 가장 잘 이해할 수 있는 형태의 마크다운 프롬프트로 변환하고, 외부 LLM 에이전트(Claude 등)와 통합합니다.

- **[builders.py](file://<stockprompt_local>/stockprompt/src/stockprompt/prompts/builders.py)**:
  - 템플릿 렌더링에 필요한 컨텍스트 데이터 공급을 정의합니다.
  - `ticker_meta`, `snapshot`, `ratios`, `growth`, `multiples_band`, `dcf`, `trend_report` 등의 도메인 데이터를 템플릿 바인딩 규격에 맞게 매핑해 줍니다.
- **[registry.py](file://<stockprompt_local>/stockprompt/src/stockprompt/prompts/registry.py)**:
  - `templates/` 하위의 Jinja2(`.md.j2`) 프롬프트 파일을 파싱하고 관리합니다.
  - 각 프롬프트 템플릿의 Frontmatter 설정(의존성 `needs`, 옵션 `options`)에 따라 CLI 명령어를 동적으로 정의하고 등록합니다.
- **[render.py](file://<stockprompt_local>/stockprompt/src/stockprompt/prompts/render.py)**:
  - Jinja2 템플릿 엔진을 로드하여 숫자의 통화 포맷팅(`fmt_price`), 백분율 포맷팅(`fmt_pct`), 큰 숫자 단축 포맷팅(`fmt_num`) 등의 커스텀 필터를 제공하고 렌더링합니다.
- **[skills.py](file://<stockprompt_local>/stockprompt/src/stockprompt/prompts/skills.py)**:
  - 생성된 템플릿에 맞추어 Claude Desktop/Claude Code와 연동되는 **`SKILL.md`** 및 타사 에이전트 연동용 **`AGENTS.md`** 문서를 자동으로 갱신(Sync)하고 배포합니다.
  - 자연어 요청(예: "삼성전자 밸류에이션")이 들어오면 LLM이 이를 인지하고 적절한 CLI 스크립트 실행 명령어를 유도하도록 설계되어 있습니다.

### 2.5 CLI 엔트리포인트 (`cli.py`)
- Click 라이브러리를 통해 상기 기술된 모든 컴포넌트들을 통합 터미널 명령어로 맵핑합니다.
- 사용자는 `sp fetch`, `sp analyze`, `sp valuate`, `sp screen`, `sp prompt` 등의 간결한 서브커맨드들을 사용할 수 있습니다.

---

## 3. 핵심 제공 기능 및 워크플로 시나리오

1. **데이터 자동 Ingestion 및 캐싱**
   - 로컬 DB/파일 캐시를 두어 DART OpenAPI/KRX 호출 속도를 최적화하고 일별 데이터 누적 처리가 가능합니다.
2. **밸류에이션 리포팅 (DCF & Multiple)**
   - 연간 재무제표 및 주식 수 정보를 토대로 현재 주가와 적정 주가를 도출하고, WACC/g 등에 기반한 시나리오 분석 프롬프트를 빌드합니다.
3. **추세 추종 기술적 진단 (Holy Grail)**
   - 20일 이동평균선과 ADX, 거래량 등의 지표를 활용하여 추세 이탈 가능성을 확인하고, 매수 진입 시의 손절 기준을 판단하는 데이터를 추출합니다.
4. **LLM 연동형 프롬프트 패키징**
   - 위에서 가공된 모든 재무/시세/추세/공시 데이터를 Jinja2 기반 템플릿에 동적으로 바인딩하여 LLM에 바로 전달할 수 있는 형태로 출력합니다.
5. **Claude/에이전트 통합 (Skill Sync)**
   - 개발자와 비개발자 모두 자연어로 한국 주식을 분석하고 노션에 백업하는 복잡한 매칭 워크플로를 CLI와 에이전트 상에서 심리스하게 실행 가능하게 돕습니다.
