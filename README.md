# stockprompt

KRX + DART 데이터를 활용한 한국 주식 분석/밸류에이션 툴킷. **Claude Desktop 앱**에 stockprompt 폴더를 추가하면 자연어 한 줄로 사용 가능 (API 비용 0, 본인 Claude 구독으로 동작):

```
> 삼성전자 한 줄 평가
> 삼성전자 밸류에이션
> SK하이닉스 추세 분석
> 원익IPS 데이터 검증
> 업데이트해줘
```

자동으로 등록된 `sp-*` skill이 Claude와 연결되어, 위 자연어가 데이터 수집·분석·결과 작성까지 한 흐름으로 동작합니다.

> 터미널 CLI(`claude` 명령) 사용도 동일하게 가능. 자세한 건 [QUICKSTART_MAC](QUICKSTART_MAC.md) / [QUICKSTART_WINDOWS](QUICKSTART_WINDOWS.md) 의 부록 참고.

---

## 빠른 시작 (비개발자용 · 약 15분)

### 1. Python 3.13 설치

**macOS**:
```bash
brew install python@3.13
```
Homebrew가 없으면 먼저 https://brew.sh 에서 설치.

**Windows**:
https://www.python.org/downloads/ 에서 Python 3.13 인스톨러 다운로드 → "Add Python to PATH" 체크 후 설치.

확인:
```bash
python3.13 --version   # Python 3.13.x 가 나오면 OK
```

### 2. 프로젝트 받기

```bash
cd ~
git clone <이 저장소 URL> stockprompt   # 또는 zip 다운로드 후 압축 해제
cd stockprompt
```

### 3. 자동 설치 스크립트

**macOS / Linux**:
```bash
./setup.sh
```

**Windows (PowerShell)**:
```powershell
.\setup.ps1
```

> Windows에서 "스크립트 실행이 비활성화되어 있습니다" 에러가 나면 PowerShell을 **관리자 권한으로** 열고 한 번만:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
> ```
> 그 다음 `.\setup.ps1` 다시 실행.

이 한 줄이 다 해줍니다:
- 가상환경(`.venv/`) 생성
- 의존성 설치 (`pip install -e .`)
- SQLite 스키마 초기화
- `.env` 템플릿 복사

수동으로 하려면 [수동 설치](#수동-설치) 참고.

### 4. API 키 발급 (둘 다 무료, 둘 다 필수)

**DART OpenAPI** (재무·공시 데이터)
1. https://opendart.fss.or.kr/ 접속 → 회원가입
2. 로그인 → "인증키 신청/관리" → 신청 (즉시 발급)
3. 발급된 키 복사

**KRX 회원** (시세·종목 마스터·시총)
1. https://data.krx.co.kr/ 접속 → 회원가입
2. ID는 보통 이메일이 아니라 가입 시 정한 영문 사용자명 — KRX 사이트에서 직접 로그인 테스트해보면 확실
3. ID/비밀번호 기억

**`.env` 파일에 다 입력**
```bash
cp .env.example .env
# 편집기로 .env 열어서 세 줄 채우기:
#   DART_API_KEY=<위에서 발급받은 키>
#   KRX_ID=<KRX 사용자 ID>
#   KRX_PW=<KRX 비밀번호>
```

> KRX는 단일 종목 시계열 OHLCV만이면 이론상 없어도 동작하지만, 종목명↔코드 자동 매핑·시총·전종목 스크리닝이 다 막혀서 실사용 시 사실상 필수.

### 5. 가상환경 활성화 (이후 작업마다 필요)

**macOS / Linux**:
```bash
source .venv/bin/activate
```

**Windows (PowerShell)**:
```powershell
.\.venv\Scripts\Activate.ps1
```

**Windows (CMD)**:
```cmd
.venv\Scripts\activate.bat
```

프롬프트 앞에 `(.venv)` 가 보이면 활성화된 상태. 다른 터미널 창에서 작업할 때마다 다시 해야 합니다.

### 6. 데이터 받기는 자동 (선택사항)

`sp prompt ...` 호출 시 캐시가 없으면 자동으로 받아옵니다. 미리 받아둘 거면:

```bash
sp fetch all 005930          # 삼성전자 5년치 가격·재무·공시 한 번에
sp info 005930               # 캐시 상태 확인
```

처음 호출은 1-2분 걸려요 (정상). 캐시되면 다음부터 즉시 동작.

### 7. Claude Desktop에 폴더 추가 → 자연어 사용 (권장 흐름)

1. https://claude.ai/download 에서 **Claude Desktop 앱** 설치 (안 했으면)
2. 앱 열고 **좌측 사이드바** → "+" 또는 폴더 추가 메뉴 → `~/stockprompt` 선택
3. 그 폴더 컨텍스트의 채팅창에 자연어:

```
> 삼성전자 한 줄 평가
> SK하이닉스 밸류에이션
> 005930 진입 검토
> 데이터 검증
> 업데이트해줘
```

Claude가 알아서 적절한 `sp-*` skill 활성화 → `sp prompt <name> <ticker>` 실행 → 받은 프롬프트로 자기 자신이 분석 → 응답 작성.

> Claude Code CLI(`claude` 터미널)에서도 동일하게 동작. Claude Desktop의 폴더 추가 기능과 같은 백엔드.

### 8. (선택) CLI로 텍스트만 추출해서 다른 도구에 붙여넣기

stockprompt는 모델 중립적이라 ChatGPT·Gemini·Codex 등에도 동일 텍스트 던질 수 있어요:

```bash
sp prompt sample 005930                   # 간단 분석 (한 줄 평가 요청)
sp prompt valuation 005930                # 풀 밸류에이션 (Bull/Base/Bear)
sp prompt valuation 005930 --save out.md  # 파일로 저장

# 클립보드 복사 → 원하는 웹/앱에 붙여넣기
sp prompt valuation 005930 | pbcopy           # macOS
sp prompt valuation 005930 | Set-Clipboard    # Windows (PowerShell)
sp prompt valuation 005930 | clip             # Windows (CMD)

sp prompt list                            # 사용 가능한 프롬프트 + 옵션
sp prompt trend --help                    # 명령어별 옵션
```

---

## 명령어 한눈에

```
sp --help                       # 전체 명령어
sp db init                      # SQLite 초기화 (setup.sh가 해줌)

sp fetch all <ticker>           # 한 종목의 가격·재무·공시·주식수 한 번에 (권장)
sp fetch tickers                # KRX 전종목 마스터
sp info <ticker>                # 캐시 상태

sp analyze ratios <ticker>      # 마진/ROE/EPS/BPS
sp analyze growth <ticker>      # 5년 매출/이익 + CAGR
sp analyze trend <ticker>       # 추세 + Holy Grail (텍스트 출력)

sp valuate multiples <ticker>   # PER/PBR/PSR + 5년 밴드
sp valuate dcf <ticker> --sensitivity   # DCF + 민감도

sp screen weekly                # 4주 정량 스크리닝 (KRX 자동)
sp screen daily                 # 오늘 +2% 이상 종목

sp prompt list                  # 등록된 프롬프트
sp prompt <name> <ticker>       # 프롬프트 생성

sp skill sync                   # 프롬프트 → Claude Code skill 동기화
sp skill list                   # 등록된 sp-* skill
```

---

## 친구들과 협업 (GitHub로 프롬프트 공유)

### 원칙

- **commit 대상**: `prompts/templates/*.md.j2` (원본 템플릿) + `.claude/skills/{기존 4개}/` (사람이 작성한 자산)
- **commit 안 함**: `.claude/skills/sp-*/` (자동 생성 결과물 — `.gitignore` 처리됨)

이렇게 하면 PR 리뷰가 깔끔합니다 — 누군가 새 프롬프트 추가하면 PR에 `.md.j2` 한 파일만 보이고, 자동 생성된 `.md` 중복 변경은 없습니다.

### 협업 흐름

**새 프롬프트 추가하는 친구 (작성자)** — OS 무관:
```bash
# 1. 새 템플릿 만들기 (메모장·VSCode 등 아무 에디터)
#    prompts/templates/내분석.md.j2

# 2. 로컬에서 확인
sp skill sync                          # SKILL.md 자동 생성 (gitignore라 commit 안 됨)
sp prompt 내분석 005930                # 실제 동작 확인

# 3. push (git 명령은 OS 무관)
git add prompts/templates/내분석.md.j2
git commit -m "feat: 내분석 프롬프트 추가"
git push
```

**프롬프트 받는 친구**:
```bash
git pull
```

`git pull` 후 처리는 OS에 따라 자동 / 수동:

- **macOS / Linux**: `setup.sh` 가 설치한 post-merge hook이 자동으로 `sp skill sync` 실행 → 추가 명령 불필요.
- **Windows**: `setup.ps1` 도 같은 hook을 설치하지만, hook은 Git for Windows의 **Git Bash**에서만 동작. PowerShell 단독 사용자는 `git pull` 후 한 줄 추가:
  ```powershell
  sp skill sync
  ```

어느 OS든 결과는 동일 — `.claude/skills/sp-내분석/SKILL.md` 자동 생성 → Claude Code에서 자연어로 즉시 호출 가능.

### 안전장치

- `.env`, `.venv/`, `data/`, `reports/`, `docs_cache/`, `__pycache__/` 모두 `.gitignore`
- `.claude/settings.local.json` (사용자별 권한 설정)도 ignore — 친구마다 다른 설정 가능
- 시크릿(API 키)은 절대 commit 안 됨

### GitHub repo 만들기

**저장소 주인 (한 번만 — OS 무관)**:
```bash
# GitHub web에서 새 repo 만든 후 (private 권장)
git remote add origin https://github.com/<user>/<repo>.git
git push -u origin main
```

**친구가 처음 받을 때**:

clone은 OS 무관:
```bash
git clone https://github.com/<user>/<repo>.git stockprompt
cd stockprompt
```

그 다음 setup 스크립트 — OS별로:

**macOS / Linux**:
```bash
./setup.sh        # 의존성 + DB + skill 동기화 + post-merge hook 설치
```

**Windows (PowerShell)**:
```powershell
.\setup.ps1       # 같은 작업을 PowerShell로
```
(처음에 "스크립트 실행이 비활성화" 에러 나면 README 트러블슈팅 섹션 참고)

---

## 노션 백업 설정 (선택)

분석 결과를 노션 페이지로 자동 저장할 수 있어요. **Claude Code 구독 안에서 동작하므로 API 비용 0원**. 친구별로 각자 노션 계정에 자기 토큰을 연결합니다 (저장소엔 토큰 commit 안 됨).

자연어 예시:
```
> 삼성전자 한 줄 평가
> 이거 노션에 저장해줘

> 삼성전기 밸류에이션 분석하고 노션에 저장해줘
```

### 1회 설정 (약 5분, OS 무관)

**1) Notion integration 생성 + 토큰 발급**

https://www.notion.so/my-integrations → **+ New integration** → "stockprompt" 같은 이름 → 워크스페이스 선택 → 저장. **Internal Integration Secret** 복사 (한 번만 표시되니 안전한 곳에).

**2) 노션에서 저장용 페이지 생성 + integration 연결**

노션에서 "stockprompt 분석" 같은 페이지 만들기 → 우측 상단 `...` → **Connections → Add connections** → 위에서 만든 integration 선택 → Confirm.

→ 이렇게 해야 integration이 그 페이지(와 자식 페이지)에 쓰기 권한을 갖습니다. 연결 안 하면 토큰이 있어도 "권한 없음" 에러.

**3) Claude Code에 Notion MCP 추가**

터미널 한 줄:
```bash
claude mcp add notion --env NOTION_TOKEN=secret_xxx -- npx -y @notionhq/notion-mcp-server
```

→ `secret_xxx` 부분에 1단계에서 복사한 토큰 붙여넣기. `~/.config/claude/` 등 사용자별 설정에 저장됩니다 (저장소엔 안 들어감).

**4) (선택) 부모 페이지 ID `.env`에 입력**

매번 노션을 검색해서 부모 페이지 찾는 게 번거로우면 `.env`에 ID 박아두기:

```bash
# .env
NOTION_PARENT_PAGE_ID=abc123def456...
```

ID는 노션 페이지 URL의 마지막 hash (예: `https://www.notion.so/elby/stockprompt-abc123def456...` 에서 `abc123def456...` 부분).

미설정 시: skill이 매번 "stockprompt" 키워드로 노션 검색해서 후보 페이지 보여주거나 ID 묻습니다.

### 동작 확인

Claude Code 재시작 후 stockprompt/ 폴더에서:
```
> 삼성전자 한 줄 평가하고 노션에 저장해줘
```

성공하면 분석 + 노션 URL을 같이 응답으로 받습니다.

### 트러블슈팅

| 증상 | 원인 / 해결 |
|---|---|
| "Notion MCP 설정 가이드..." 메시지가 나옴 | MCP 등록이 안 됨. 3단계 명령 재실행 후 Claude Code 재시작 |
| `Permission denied` 또는 `Unauthorized` | 2단계 페이지 connection 빠짐. 노션 페이지에서 integration 다시 추가 |
| `Invalid token` | 토큰 오타 또는 만료. 1단계에서 새 토큰 발급 후 MCP 재등록 |
| 한 번 저장 후 다음번에 다른 페이지에 저장됨 | `.env`의 `NOTION_PARENT_PAGE_ID`가 비어있어 매번 검색. 4단계로 ID 박아두기 |
| MCP 도구는 보이지만 페이지가 안 만들어짐 | 부모 페이지에 integration 연결됐는지·페이지가 삭제되지 않았는지 확인 |

### 안전 가이드

- **NOTION_TOKEN 절대 git commit 금지**. `.env` 자체가 `.gitignore` 처리되어 있지만, 실수로 다른 파일에 노출시키지 말 것.
- 토큰 노출되면 즉시 노션 integration 페이지에서 revoke 후 새 토큰 발급.
- integration은 워크스페이스 전체 접근이 아닌 **연결된 페이지만** 접근합니다 (Notion API 정책).

---

## 다른 CLI에서 사용 (Codex / Cursor / Aider / OpenCode)

stockprompt는 Claude Code뿐 아니라 **AGENTS.md 표준을 따르는 모든 CLI에서 자연어로 동작**합니다. `sp skill sync` 실행 시 프로젝트 루트에 `AGENTS.md`가 자동 생성되어 다른 도구들이 컨텍스트로 사용합니다.

### 어떻게 동작?

- **Claude Code**: `.claude/skills/sp-*/SKILL.md`로 구조적 매칭 (정확도 ~100%)
- **Codex / Cursor / Aider / OpenCode**: `AGENTS.md` 컨텍스트 기반 LLM 추론 매칭 (정확도 ~95%)

| 도구 | 인식 파일 | 자연어 매칭 |
|---|---|---|
| Claude Code | `.claude/skills/*/SKILL.md` | 구조적 (skill 단위) |
| Codex CLI | `AGENTS.md` | 모델이 컨텍스트에서 추론 |
| Cursor | `AGENTS.md` 또는 `.cursorrules` | 모델이 추론 |
| Aider | `AGENTS.md` 또는 `CONVENTIONS.md` | 모델이 추론 |
| OpenCode | `AGENTS.md` | 모델이 추론 |
| Gemini CLI | `GEMINI.md` (수동 복사 필요) | 모델이 추론 |
| ChatGPT 웹 | 사용자가 AGENTS.md를 Custom Instructions에 붙여넣기 | 모델이 추론 |

### Codex CLI 예시

```bash
cd ~/projects/stockprompt
codex
> 삼성전자 한 줄 평가
```

→ Codex가 AGENTS.md를 읽고 "한 줄 평가" 패턴 매칭 → Bash로 `sp prompt sample 005930` 실행 → 받은 텍스트로 분석 응답.

### Cursor 사용 예시

Cursor를 stockprompt 폴더에서 열고 채팅창에:
```
삼성전기 밸류에이션 분석해줘
```

→ Cursor가 AGENTS.md 컨텍스트로 적절한 sp 명령 호출.

### 한계

- 프롬프트가 30개 이상으로 늘어나면 AGENTS.md가 길어져 토큰 비용 증가
- 트리거가 모호한 경우 (예: "삼성전자 봐줘") Claude Code보다 매칭이 흐릴 수 있음
- 모델이 가끔 명령 실행 없이 자기 지식으로 답할 수 있음 → "꼭 `sp prompt`를 사용해서" 같이 명시적으로 요청하면 해결

### AGENTS.md 갱신

새 프롬프트 추가 후:
```bash
sp skill sync                  # SKILL.md + AGENTS.md 둘 다 갱신
sp skill sync --skip-agents    # AGENTS.md 갱신 건너뜀
```

AGENTS.md의 stockprompt 섹션은 marker 사이만 자동 교체되므로, 다른 도구나 친구가 AGENTS.md에 손글씨 내용을 추가해도 보존됩니다.

---

## 새 프롬프트 만들기

> 💡 **비개발자라면 [PROMPT_GUIDE.md](PROMPT_GUIDE.md) 먼저 읽으세요** — 자연어 4개 명령으로 모든 흐름이 처리됩니다 (Git·Jinja2 일절 안 씁니다).

자연어 한 줄로 끝:

```
프롬프트 추가해줘 — 배당수익률 비교
```

→ Claude가 자동으로 파일 작성·검증·sync. 만족스러우면:

```
친구들과 공유해줘
```

→ git push까지 자동 (시크릿·캐시 자동 점검). 친구들은 `"업데이트해줘"` 한 줄로 받음.

### 직접 .md.j2 파일 쓰는 법 (고급)

`prompts/templates/내프롬프트.md.j2` 파일을 만들면 끝:

```jinja
---
description: 내가 만든 분석 프롬프트
needs: [ticker_meta, snapshot, ratios]
options:
  fs-div: { default: CFS, choices: [CFS, OFS] }
---
# {{ name }} ({{ ticker }}) 분석

- 현재가: {{ snapshot.price|fmt_price }}
- 시총: {{ snapshot.market_cap|fmt_num }}
- PER: {{ snapshot.per|fmt_mult }}
- ROE: {{ ratios.roe|fmt_pct }}

이 종목을 한 문장으로 평가해주세요.
```

저장하는 순간 `sp prompt 내프롬프트 005930` 으로 동작합니다.

**사용 가능한 데이터 (`needs:`에 넣을 수 있는 키)**:

| 키 | 들어가는 변수 | 출처 |
|---|---|---|
| `ticker_meta` | `name`, `market`, `as_of` | 종목 마스터 |
| `snapshot` | `snapshot.{price,market_cap,shares,per,pbr,psr,...}` | 현재가 + 멀티플 |
| `ratios` | `ratios.{roe,roa,gross_margin,eps,bps,...}` | 재무비율 |
| `growth` | `growth_rows` (연도별 매출·이익 리스트) | 5년 성장 |
| `multiples_band` | `hist_multiples_rows` (연도별 PER/PBR/PSR) | 5년 멀티플 밴드 |
| `dcf` | `dcf.{fair_price,upside,...}`, `sensitivity` | DCF + 민감도 |
| `trend_report` | `report.{close,health,holy_grail,...}` | 추세 분석 |

**사용 가능한 필터**:

| 필터 | 입력 | 출력 |
|---|---|---|
| `\|fmt_num` | 큰 숫자 (원) | `1731.49조`, `15.0억`, `1,234` |
| `\|fmt_pct` | 소수 비율 (0.1234) | `12.34%` |
| `\|fmt_price` | 가격 (원) | `292,500원` |
| `\|fmt_mult` | 배수 | `14.50x`, `-` |

`sample.md.j2` 또는 `valuation.md.j2`를 복사해서 변형하는 게 가장 빠른 학습 방법.

---

## 트러블슈팅

**`sp: command not found` 또는 `sp: 명령을 찾을 수 없음`** → 가상환경 활성화 안 됨. macOS는 `source .venv/bin/activate`, Windows는 `.\.venv\Scripts\Activate.ps1` 다시.

**`KRX 로그인 실패`** → `.env`에 `KRX_ID`/`KRX_PW` 안 적었거나 비밀번호 틀림. 단일 종목 시계열만 쓸 거면 무시 가능.

**`no FCF history for X`** → 그 종목 재무 데이터 안 받음. `sp fetch all X` 먼저.

**`재무 데이터 2년 미만`** → `sp fetch all X` 했는데도 나오면 그 종목 상장한 지 얼마 안 됐을 가능성. `--history-years 2` 옵션 시도.

**Python 3.13 외 다른 버전으로 설치됨** → `.venv` 폴더 지우고 setup 스크립트 다시.

### Windows 전용

**`이 시스템에서 스크립트를 실행할 수 없으므로...` (PowerShell)** → 실행 정책 차단. PowerShell을 **관리자 권한으로** 한 번만:
```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

**`py: 명령을 찾을 수 없습니다`** → Python 설치 시 "Add Python to PATH" 체크 안 했음. Python 인스톨러 다시 받아서 같은 화면에서 체크 후 설치.

**한글이 깨져서 보임 (CMD)** → CMD에서:
```cmd
chcp 65001
```
한 번 실행하면 UTF-8 모드. PowerShell은 기본 UTF-8이라 보통 문제없음.

**`.\.venv\Scripts\Activate.ps1` 실행 안 됨** → 위 실행 정책 문제일 확률 큼. 같은 해결책.

---

## 수동 설치

`setup.sh` / `setup.ps1` 안 쓰고 직접:

**macOS / Linux**:
```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,viz]"
sp db init
cp .env.example .env
# .env 파일 편집
```

**Windows (PowerShell)**:
```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,viz]"
sp db init
Copy-Item .env.example .env
notepad .env
```

---

## 구조

- `src/stockprompt/adapters/` — KRX(pykrx), DART(OpenDartReader) 래퍼
- `src/stockprompt/storage/` — SQLite(메타·재무) + Parquet(시세 캐시)
- `src/stockprompt/services/` — 데이터 수집, 비율 계산, DCF, 추세 분석
- `src/stockprompt/prompts/` — 프롬프트 자동 등록 시스템
  - `templates/*.md.j2` — 비개발자 친화 프롬프트 (이 폴더에 추가하면 자동으로 명령어 생성)
  - `builders.py` — 데이터 빌더 카탈로그
  - `registry.py` — 자동 discovery + Click 동적 등록
- `tests/` — pytest

---

## 면책

본 도구는 학습·연구 목적입니다. 생성된 프롬프트와 LLM 답변은 매수/매도 추천이 아니며, 투자 판단의 모든 책임은 사용자에게 있습니다.
