---
name: prompt-create
description: stockprompt에 새 분석 프롬프트를 자연어 요청으로 추가한다. 사용자가 "PER 밴드 분석 프롬프트 추가해줘" 같이 요청하면 frontmatter·본문 작성 → 파일 생성 → sp skill sync → 동작 확인까지 한 흐름. 트리거 예: "프롬프트 추가", "프롬프트 만들어줘", "<분석명> 프롬프트 새로 만들어줘", "새 분석 추가", "내가 쓸 분석 templates에 등록".
---

# 새 프롬프트 자동 생성 워크플로

비개발자가 새 분석 패턴을 자연어로 요청하면 Claude가 Jinja2 템플릿을 작성하고 시스템에 등록한다. 사용자는 Python·git 일절 안 건드림.

## 0. 사용 가능한 데이터 카탈로그 (먼저 확인)

`needs:` 필드에 쓸 수 있는 빌더 (`sp prompt list`로도 확인 가능):

| 빌더 | 들어가는 변수 | 출처 |
|---|---|---|
| `ticker_meta` | `name`, `market`, `as_of`, `ticker` | 종목 마스터 |
| `snapshot` | `snapshot.{price, market_cap, shares, per, pbr, psr, ev_ebit, revenue, net_income, operating_income, equity, net_debt}` | 현재가 + 멀티플 |
| `ratios` | `ratios.{gross_margin, operating_margin, net_margin, roa, roe, debt_ratio, current_ratio, equity_ratio, cfo_to_ni, eps, bps, bsns_year}` | 재무비율 |
| `growth` | `growth_rows` (연도별 dict 리스트: year, revenue, operating_income, net_income, revenue_yoy, op_yoy, ni_yoy) | 5년 성장 |
| `multiples_band` | `hist_multiples_rows` (연도별: year, as_of, price, market_cap, per, pbr, psr) | 5년 멀티플 밴드 |
| `dcf` | `dcf.{fair_price, upside, enterprise_value, equity_value, base_fcf, ...}`, `terminal_pv_share`, `sensitivity` | DCF + 민감도 |
| `trend_report` | `report.{close, change_pct, weekly_trend, daily_trend, health, holy_grail, last_swing_low/high, ma5/20/60/200, fib_*, foreign_5d/20d, inst_5d/20d, atr14, ...}` | 추세 분석 |

사용 가능한 Jinja2 필터: `|fmt_num`, `|fmt_pct`, `|fmt_price`, `|fmt_mult`.

## 1. 사용자 요청 파싱

사용자 자연어에서 다음을 추출 (모자라면 1회 질문):

| 필드 | 예시 | 유추 가능? |
|---|---|---|
| `name` (파일명) | "per_band", "momentum", "dividend_yield" | 영문 snake_case로 변환 |
| `description` | "현재 PER이 5년 밴드의 어디인지 평가" | 사용자 표현 그대로 |
| `triggers` (자연어 예시) | ["<티커> PER 밴드", "<티커> 멀티플 위치"] | description에서 1-3개 유추 |
| `needs` (어떤 데이터) | `[ticker_meta, snapshot, multiples_band]` | 분석 성격에서 카탈로그 매핑 |
| `options` (CLI 옵션) | `fs-div` (기본 CFS) | 보통은 없거나 기본만 |
| 본문 구조 | 어떤 데이터 표시 + 어떤 분석 요청 | description 확장 |

**모호하면 한 줄로 사용자 확인** (예시):
> "OK, 이름은 `per_band`, 데이터는 snapshot + multiples_band 두 개 가져오고, 본문에서 PER/PBR 현재 vs 5년 밴드 표 보여주고 저평가 여부 평가 요청하는 걸로 만들게요. 진행할까요?"

## 2. 템플릿 파일 작성

`src/stockprompt/prompts/templates/<name>.md.j2` 파일 생성 (Write 도구).

표준 구조:

```jinja
---
description: <한 줄 설명>
triggers:
  - "<티커> <분석명>"
  - "<티커> <분석명> 분석"
needs: [ticker_meta, snapshot, ...]
options:
  fs-div: { default: CFS, choices: [CFS, OFS], help: "재무제표 구분" }
---
# {{ name }} ({{ ticker }}) <분석명>

기준일: {{ as_of }} · 시장: {{ market }}

## 핵심 지표

- 현재가: {{ snapshot.price|fmt_price }}
- 시총: {{ snapshot.market_cap|fmt_num }}
- PER: {{ snapshot.per|fmt_mult }}
- ROE: {{ ratios.roe|fmt_pct }}

## 요청

위 데이터를 바탕으로 다음을 작성해주세요:

1. **<핵심 평가 1>** — 한 단락
2. **<추가 확인 항목>** — 3가지

매수/매도 추천이 아닌 객관적 분석 표현으로 부탁합니다.
```

**작성 원칙**:
- frontmatter 정확히 YAML 형식 (들여쓰기 2칸, 따옴표 일관)
- 본문은 한국어 마크다운
- 데이터 표시 시 위 카탈로그의 변수만 사용 (없는 필드 만들지 말 것)
- 멀티플은 `|fmt_mult`, 가격은 `|fmt_price`, 비율(0.123)은 `|fmt_pct`, 큰 숫자는 `|fmt_num`
- "## 요청" 섹션에 분석 지시 명시 (LLM이 받아서 응답)
- 매수/매도 추천 금지 표현 포함

## 3. 등록 + 동작 확인

작성 후 Bash로:

```bash
.venv/bin/sp skill sync
```

→ 다음 3개 파일이 자동 갱신:
- `.claude/skills/sp-<name>/SKILL.md` (Claude Code의 자연어 매칭용)
- `AGENTS.md` (Codex/Cursor 등 LLM 컨텍스트)
- **`PROMPTS.md` (사람용 카탈로그 — 새 프롬프트가 한눈에 보이는 목록)**

그 다음 실제 동작 검증 (사용자가 종목 안 알려줬으면 005930 기본):

```bash
.venv/bin/sp prompt <name> 005930 2>/dev/null | head -50
```

→ 출력이 정상이면 사용자에게 결과 일부 보여주며 "이렇게 나옵니다, 어떠세요?" 확인.
출력이 에러나면 (예: needs 빌더 누락 변수 사용) 본문 수정 후 재시도.

## 4. (선택) 공유 — git commit + push

사용자에게 명시적으로 확인:

> "친구들과 공유하시겠어요?
> A) 네 git add + commit + push 진행
> B) 일단 로컬에만 — 시험 더 해보고 나중에"

A를 선택하면:

```bash
git add src/stockprompt/prompts/templates/<name>.md.j2
git commit -m "feat: <name> 프롬프트 추가 - <description>"
git push
```

→ 친구들이 `git pull` 받으면 post-merge hook이 자동으로 sp skill sync 돌려서 즉시 자연어 호출 가능.

**중요**:
- SKILL.md (.claude/skills/sp-<name>/) 는 .gitignore 처리되어 commit 안 됨 (자동 생성)
- 친구 측에서 sp skill sync로 자동 재생성됨
- AGENTS.md는 commit 됨 (변경됐으면 같이 staged)

## 절대 하지 말 것

- ❌ 사용자 확인 없이 git push (commit/push는 항상 명시 승인)
- ❌ 카탈로그에 없는 빌더 이름 (`needs: [random_thing]`) 사용 — 등록 시 에러
- ❌ 데이터 카탈로그에 없는 변수 (`{{ random_field }}`) 사용 — 렌더 시 StrictUndefined 에러
- ❌ 한 번에 여러 프롬프트 생성 — 한 번에 하나씩 검증
- ❌ 본문에서 `{% for %}` 등 복잡한 Jinja 로직 남발 — 단순한 표·리스트가 안정적

## 빠른 호출 예

```
사용자: "PER 밴드 분석 프롬프트 추가해줘"
skill:
  1) 이름 'per_band', needs=[ticker_meta, snapshot, multiples_band] 결정
  2) 사용자 확인 (한 줄)
  3) templates/per_band.md.j2 작성 (현재 멀티플 + 5년 밴드 표 + 평가 요청)
  4) sp skill sync 실행
  5) sp prompt per_band 005930 으로 동작 검증
  6) 결과 일부 보여주고 push 여부 묻기
```

```
사용자: "배당수익률 비교 프롬프트 만들어줘. 005930으로 테스트해줘"
skill:
  1) 'dividend_yield' 이름, needs=[ticker_meta, snapshot, ratios]
  2) (사용자가 종목 명시했으니 확인 생략하고 진행)
  3) 파일 작성 → sync → 005930으로 검증
  4) 결과 보고 + push 여부 확인
```

```
사용자: "내가 쓸 분석 templates에 등록만 해두고 push는 안 할거야"
skill:
  1) 위 1~5단계까지만
  2) commit/push 생략, 'local 등록 완료 — 시험 후 나중에 push 가능' 보고
```
