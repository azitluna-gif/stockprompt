# 프롬프트 만들고 친구와 공유하기 (비개발자용)

> 📋 **현재 등록된 모든 프롬프트 카탈로그**: **[PROMPTS.md](PROMPTS.md)** ← 한눈에 보고 싶으면 여기로
>
> (이 파일은 `sp skill sync` 실행 시 자동 갱신됩니다 — 새 프롬프트 추가/수정 후 자동으로 최신 상태 유지)

---

자연어 명령 **4개**만 알면 됩니다. Git·Jinja2·Python 일절 안 씁니다.

```
1) "프롬프트 추가해줘"         ← 새 프롬프트 만들기
2) "데이터 검증해줘"           ← 캐시·연결 점검
3) "친구들과 공유해줘"         ← GitHub에 push (안전 점검 자동)
4) "업데이트해줘"              ← 친구가 푸시한 것 받기
```

위 4개 자연어를 Claude Desktop 또는 Claude Code 채팅창에 그대로 입력하면 됩니다.

---

## 🚀 5분 시작 — 첫 프롬프트 만들기

Claude Desktop에서 stockprompt 폴더를 연 채로:

### Step 1. 자연어로 요청
```
배당수익률 비교 프롬프트 추가해줘
```

→ Claude가 자동으로:
- 이름 정하기 (`dividend_yield`)
- 어떤 데이터 가져올지 결정 (snapshot, ratios)
- frontmatter + 본문 작성
- 파일 저장

### Step 2. 모호하면 한 줄 확인
Claude가:
> "이름은 `dividend_yield`, snapshot + ratios 데이터로 배당수익률·ROE·EPS 표시 + 배당주 적합도 평가 요청하는 걸로 만들게요. 진행할까요?"

→ "응" 또는 "이름은 `divy`로 짧게" 같이 조정.

### Step 3. 자동 검증
Claude가 005930으로 테스트 실행 → 출력 일부 보여주며:
> "이렇게 나옵니다. 어떠세요?"

→ "좋아" 또는 "여기 좀 수정해줘".

### Step 4. 친구들과 공유
```
좋아 친구들과 공유해줘
```

→ Claude가:
- 변경된 파일 확인 (시크릿 자동 체크)
- commit 메시지 제안
- 사용자 OK 받으면 → push

→ 친구는 다음에 "업데이트해줘" 한 줄로 받음.

---

## 📁 폴더 구조 (어디에 뭐가 있나)

```
stockprompt/
├── prompts/templates/          ← ⭐ 여기에 .md.j2 파일이 본인 프롬프트
│   ├── sample.md.j2            (한 줄 평가)
│   ├── trend.md.j2             (추세 분석)
│   ├── valuation.md.j2         (밸류에이션)
│   └── 본인_프롬프트.md.j2     ← 새로 만든 것
│
├── reports/                    ← 분석 결과 저장 (.gitignore — 본인만)
├── .env                        ← API 키 (절대 공유 X)
└── PROMPT_GUIDE.md             ← 이 문서
```

**중요**:
- `prompts/templates/*.md.j2` ← **공유 대상** (git에 들어감)
- `reports/*.md` ← 본인 로컬에만 (다른 친구 안 봄)
- `.env` ← 절대 push 금지 (자동 차단됨)

---

## 🧰 사용 가능한 데이터 (8개)

새 프롬프트 만들 때 어떤 데이터를 가져올지 자연어로 알려주거나 Claude가 자동 추천:

| 데이터 | 무엇 | 언제 쓰나 |
|---|---|---|
| `ticker_meta` | 종목명·시장·기준일 | 항상 (헤더용) |
| `snapshot` | 현재가·시총·발행주식수·TTM PER/PBR | 멀티플 비교, 가치 평가 |
| `ratios` | 마진·ROE·ROA·EPS·BPS·부채비율 | 재무 건전성, 수익성 |
| `growth` | 5년 매출/영업이익/순이익 + CAGR | 성장성, 사이클 진단 |
| `multiples_band` | 5년 PER/PBR/PSR 밴드 | 저평가/고평가 판단 |
| `dcf` | DCF 적정가 + WACC×g 민감도 | 본질가치 추정 (사이클 변곡점에선 신뢰도 낮음) |
| `trend_report` | 추세·HolyGrail·외국인/기관 수급 | 기술적 분석, 진입/청산 |
| `filings` | 최근 6개월 공시 + 핵심 이벤트 highlight | 이벤트 모멘텀, 가치 변동 |

자연어 예시:
- "재무 건전성 분석" → ratios + growth 추천됨
- "추세 + 수급" → trend_report
- "공시 모멘텀 + 멀티플" → filings + snapshot + multiples_band

---

## 💡 만들 만한 프롬프트 아이디어

자연어 한 줄 그대로 던지면 Claude가 만들어 줍니다:

| 자연어 한 줄 | 예상 결과 |
|---|---|
| `"배당수익률 평가 프롬프트"` | 배당 + ROE + 배당성향 표 + 적합도 평가 |
| `"PER 5년 밴드 비교"` | 현재 PER vs 5년 최저/평균/최고 표 + 저평가 여부 |
| `"수급 분석"` | 외국인·기관 5일/20일 순매수 + 추세 + 의미 해석 |
| `"공시 모멘텀 점수"` | 최근 6개월 공시 → 호재·악재 분류 + 모멘텀 점수 |
| `"광수네 숙제 단순 버전"` | 4주 누적 상승률 + 거래량 + 한 줄 코멘트 |
| `"PK 대결"` | 두 종목 사이드바이사이드 + 10개 지표 승점 + 승자 |
| `"오늘의 종목 운세"` | 추세 + 수급 + 공시로 한 줄 점괘 (재미용) |
| `"분기 어닝 프리뷰"` | 직전 분기 실적 + 컨센서스 + 호재/악재 시나리오 |

→ 친구가 만든 거 받으면 본인 환경에서 그대로 동작.

---

## 🎯 자연어 명령 cheatsheet

### 일상 사용
| 자연어 | 동작 |
|---|---|
| `"삼성전자 한 줄 평가"` | sp-sample 활성화 |
| `"삼성전자 밸류에이션"` | sp-valuation 활성화 (WebSearch 컨센서스 강제) |
| `"삼성전자 추세 분석"` | sp-trend 활성화 |
| `"SK하이닉스 진입 검토"` | sp-trend (Holy Grail 5체크) |

### 프롬프트 관리
| 자연어 | 동작 |
|---|---|
| `"프롬프트 추가해줘"` | prompt-create — 새 분석 만들기 |
| `"내가 만든 프롬프트 보여줘"` | prompts/templates/ 폴더 list |
| `"<프롬프트> 수정해줘"` | 본인이 만든 거 손보기 |
| `"<프롬프트> 삭제해줘"` | 파일 + skill 정리 |

### 데이터·검증
| 자연어 | 동작 |
|---|---|
| `"데이터 검증"` | sp diag — 환경·캐시·연결 진단 |
| `"<티커> 데이터 확인"` | 그 종목의 무결성 + 최신성 |

### 공유·받기
| 자연어 | 동작 |
|---|---|
| `"친구들과 공유해줘"` | share-prompt — git push (안전 점검 자동) |
| `"업데이트해줘"` | update — git pull + sync |
| `"이거 노션에 저장"` | notion-archive — Notion MCP로 보관 |

---

## 🛟 트러블슈팅

### "프롬프트 만들었는데 자연어로 안 잡혀요"
1. **Claude Desktop/Code 재시작** — skill은 세션 시작 시 로드. 새 skill 추가 후 재시작 필수.
2. 또는 자연어로: `"sp skill sync"` (수동 동기화)

### "친구가 푸시한 거 안 보여요"
```
업데이트해줘
```
→ git pull + skill sync 자동. 그 다음 Claude 재시작.

### "푸시했는데 친구한테 안 보임"
- 친구가 `git pull` 안 했을 수도. 친구에게 `"업데이트해줘"` 안내.

### "공유하려는데 충돌이래요"
```
최신 받고 다시 공유해줘
```
→ Claude가 update → share 연쇄 호출.

### "출력에 이상한 변수가 보임 ({{ snapshot.xxx }})"
프롬프트 본문에 카탈로그에 없는 필드 썼을 가능성. 자연어로:
```
이 프롬프트 디버깅해줘
```
→ Claude가 jinja2 에러 분석 + 본문 수정 제안.

### "API 키·환경 문제"
```
데이터 검증해줘
```
→ DART/KRX 연결, .env 키, 캐시 상태 자동 점검.

---

## 🔒 자동 안전장치 (몰라도 됨, 안심하라는 의미)

stockprompt가 자동으로 처리:

| 항목 | 자동 처리 |
|---|---|
| `.env`·`.env.*` API 키 | 절대 git에 안 들어감 (`.gitignore`) |
| `data/`·`reports/`·`docs_cache/` | 본인 로컬에만 |
| `.claude/skills/sp-*/` | 자동 생성이라 commit 안 함 |
| `.claude/settings.local.json` | 본인 환경 설정 |
| 위 파일이 실수로 staged | `share-prompt` skill이 push 직전 자동 점검 + 경고 |
| 친구가 commit하지 않은 변경 있는데 `git pull` | rebase 충돌 시 사용자 확인 요구 (자동 force 금지) |

→ 시크릿 노출, 데이터 손실, 친구 코드 덮어쓰기 같은 사고를 자동으로 막습니다.

---

## ⚙️ 고급: 본인이 직접 .md.j2 파일 쓰고 싶을 때

Claude한테 안 시키고 직접 편집하고 싶으면:

1. `prompts/templates/<name>.md.j2` 새 파일
2. 상단에 frontmatter:
   ```yaml
   ---
   description: 한 줄 설명
   triggers:
     - "<티커> <분석명>"
   needs: [ticker_meta, snapshot, ratios]
   options:
     fs-div: { default: CFS, choices: [CFS, OFS] }
   ---
   ```
3. 본문에 Jinja2 변수 사용:
   ```jinja
   # {{ name }} ({{ ticker }}) 분석
   - 현재가: {{ snapshot.price|fmt_price }}
   - PER: {{ snapshot.per|fmt_mult }}
   - ROE: {{ ratios.roe|fmt_pct }}
   ```
4. Jinja2 필터 사용:
   - `|fmt_num` — 큰 숫자 (1.50조, 15.0억)
   - `|fmt_pct` — 비율 (12.34%)
   - `|fmt_price` — 가격 (292,500원)
   - `|fmt_mult` — 배수 (14.50x)
5. 자연어 `"sp skill sync"` 또는 터미널 `sp skill sync`

→ 기존 `sample.md.j2`, `valuation.md.j2`를 복사해서 변형하는 게 가장 빠른 학습.

---

## 📚 더 알고 싶을 때

- 자연어 트리거 동작 원리: `AGENTS.md`
- 시스템 아키텍처: `README.md`
- 데이터 수집 흐름: `src/stockprompt/services/`
- 새 데이터 빌더 추가 (Python 필요): `src/stockprompt/prompts/builders.py`

질문 있으면 단톡방에서 자연어로 물어보세요. 또는 Claude Desktop에서 `"이런 거 만들고 싶은데 어떻게?"` 같이 시작하면 됩니다.
