# stockprompt 빠른 시작 — macOS 🍎

완전 처음이라도 따라하면 됩니다. **약 30분**.

목표: Claude Desktop 앱에서 자연어로 "삼성전자 밸류에이션" 같이 한 줄 치면 끝.

---

## 1️⃣ 터미널 열기

`⌘ + Space` → "터미널" 검색 → Enter

검은 창이 뜨면 OK. 무서워하지 마세요, 6번까지만 쓰고 그 다음은 Claude Desktop GUI로 갑니다.

---

## 2️⃣ Homebrew 설치 (개발자 도구 매니저, 한 번만)

터미널에 아래 한 줄 복사 → Enter → 비밀번호 입력 (맥 로그인 비밀번호, 화면에 안 보여도 정상):

```
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

설치 후 안내 나오는 두 줄(echo 어쩌고, eval 어쩌고) 복사해서 추가 실행.

---

## 3️⃣ 필요한 도구 설치 (한 줄)

```
brew install git python@3.13 gh
```

설치 5-10분.

---

## 4️⃣ AI 도구 설치 — Claude Desktop 또는 Codex (둘 다도 OK)

stockprompt는 두 가지 AI 도구에서 동일하게 동작합니다. 선호하는 거 또는 둘 다 설치:

### A) Claude Desktop (Anthropic Claude Pro/Max 구독 사용자)

1. https://claude.ai/download 접속
2. macOS 다운로드 → 설치
3. 앱 열고 본인 Claude 계정 로그인

### B) Codex (OpenAI ChatGPT Plus/Pro 구독 사용자)

1. https://chatgpt.com/codex 접속 또는 ChatGPT 데스크탑 앱의 Codex 기능 사용
2. 본인 ChatGPT 계정 로그인

> 둘 다 폴더 추가 방식이라 워크플로 동일. 사용 중인 LLM 구독에 따라 선택하면 됩니다.

---

## 5️⃣ GitHub 로그인 (Private repo 접근용)

stockprompt는 private repo라 GitHub 계정 인증 필요. 터미널에서:

```
gh auth login
```

순서대로:
- "GitHub.com" → Enter
- "HTTPS" → Enter
- "Login with a web browser" → Enter
- 화면에 뜨는 **8자리 코드 복사** (예: `ABCD-1234`)
- Enter 누르면 브라우저 열림 → 코드 붙여넣기 → **Authorize**
- 터미널에 "Logged in" 메시지 뜨면 성공

> ⚠️ logicalbeat/stockprompt 에 collaborator로 초대되어 있어야 합니다. 초대 이메일이 안 왔으면 엘비에게 문의.

---

## 6️⃣ stockprompt 받기

> ⚠️ **반드시 한 줄씩 따로 실행**. 4줄을 한꺼번에 복사해서 붙여넣으면 git clone이 username 묻는 자리에 다음 명령이 입력됩니다.

먼저 홈 폴더로:

```
cd ~
```

clone (이 명령 끝나길 기다리세요. 인증 프롬프트가 뜨면 5️⃣ 안 한 것 → `gh auth login` 다시 하세요. 명령어를 거기 타이핑하지 말 것):

```
git clone https://github.com/logicalbeat/stockprompt.git
```

폴더로 이동:

```
cd stockprompt
```

설치 스크립트 (5분 정도):

```
./setup.sh
```

끝나면 "설치 완료!" 메시지.

---

## 7️⃣ API 키 발급 (셋 다 무료, 모두 필수)

stockprompt가 데이터 가져오려면 세 곳 계정·키가 필요해요. 모두 무료, 가입 5~10분.

### a) DART OpenAPI 키 (재무·공시 데이터)

1. https://opendart.fss.or.kr/ 접속 → 회원가입
2. 로그인 → "인증키 신청/관리" → 신청 → 즉시 발급
3. 발급된 키 복사

### b) KRX 회원 (시세·종목 마스터·시총 데이터)

1. https://data.krx.co.kr/ 접속 → 회원가입
2. **로그인할 때 쓰는 ID/비밀번호 그대로 기억** (KRX 사이트에서 한 번 직접 로그인 테스트해보면 확실)
3. ID는 보통 이메일이 아니라 가입 시 정한 영문 사용자명

### c) 네이버 검색 API 키 (뉴스 데이터 — 종목 뉴스·테마 발굴)

1. https://developers.naver.com/apps/#/register 접속 → **네이버 계정으로 로그인**
2. **애플리케이션 등록**:
   - 애플리케이션 이름: 아무거나 (예: `stockprompt`)
   - 사용 API: **검색** 선택
   - 환경 추가 → **WEB 설정** → 서비스 URL은 `http://localhost` 입력 (아무거나 OK)
3. 등록하면 나오는 **Client ID** 와 **Client Secret** 복사
4. 할당량은 키당 약 25,000회/일 — 각자 자기 키를 발급하세요 (DART·KRX와 동일)

### d) `.env` 파일에 다 입력

터미널에서:

```
nano .env
```

다음 다섯 줄에 각각 값 채우기:

```
DART_API_KEY=<위에서 발급받은 DART 키>
KRX_ID=<KRX 사용자 ID>
KRX_PW=<KRX 비밀번호>
NAVER_CLIENT_ID=<네이버 Client ID>
NAVER_CLIENT_SECRET=<네이버 Client Secret>
```

`Ctrl + O` → Enter → `Ctrl + X`로 저장.

---

## 8️⃣ AI 도구에 stockprompt 폴더 추가

여기서부터는 GUI. 터미널 안 써도 됩니다. 4️⃣에서 설치한 도구에 따라 분기:

### A) Claude Desktop 사용자

1. Claude Desktop 앱 열기
2. **좌측 사이드바 상단** → "+" 버튼 또는 폴더 추가 메뉴
3. `~/stockprompt` 폴더 선택
4. (권한 요청 뜨면) 허용

→ Claude Desktop이 해당 폴더를 작업 디렉토리로 인식.

### B) Codex 사용자

1. ChatGPT 데스크탑 앱 또는 https://chatgpt.com/codex 열기
2. **Codex 환경**에서 폴더 추가 또는 작업 영역 선택
3. `~/stockprompt` 폴더 지정
4. (권한 요청 뜨면) 허용

→ Codex가 해당 폴더의 `AGENTS.md`를 인식해서 자연어 워크플로 활성화. (`AGENTS.md`는 stockprompt가 sp skill sync로 자동 유지하는 카탈로그라 별도 설정 불필요.)

> 💡 **둘 다 설치한 경우**: 같은 폴더를 둘 다에 추가해도 됨. 워크플로는 동일.

---

## 9️⃣ 첫 분석 실행

선택한 도구(Claude Desktop 또는 Codex)의 stockprompt 폴더 채팅창에 자연어로:

```
삼성전자 한 줄 평가
삼성전자 밸류에이션
SK하이닉스 추세 분석
원익IPS 데이터 검증
삼성전자 공시 호재 악재
```

처음 한 번은 데이터 받느라 1-2분 걸리고, 이후엔 즉시 동작.

> Claude Desktop과 Codex 모두 같은 자연어 인터페이스. Claude Desktop은 SKILL.md 구조 매칭(~100%), Codex는 AGENTS.md 컨텍스트 추론(~95%). 가끔 Codex가 한 흐름으로 안 가면 "sp prompt valuation 005930 실행해서 분석해줘" 같이 명시하면 100%.

---

## 🆕 본인이 새 프롬프트 만들고 친구들과 공유하기

자연어 4개로 끝납니다 — Git·Python·Jinja2 일절 안 씁니다.

```
1) "프롬프트 추가해줘"      ← 새 프롬프트 만들기
2) "데이터 검증해줘"        ← 점검
3) "친구들과 공유해줘"      ← GitHub에 push (시크릿 자동 차단)
4) "업데이트해줘"           ← 친구가 푸시한 것 받기
```

자세한 가이드: **[PROMPT_GUIDE.md](PROMPT_GUIDE.md)** (5분 시작 + 폴더 구조 + 트러블슈팅).

---

## 다음에 다시 쓸 때

Claude Desktop 또는 Codex 앱 열고 → 좌측에서 **stockprompt 폴더 선택** → 채팅창에 자연어 입력. 끝.

업데이트 받고 싶을 때:
```
업데이트해줘
```

→ 자동으로 git pull + skill sync.

---

## 막히면

- 데이터가 이상해 보이면: `데이터 검증` 자연어로 호출 → 자동 진단
- 한 번에 안 잡히면: 직접 명령어 `sp prompt valuation 005930` 같이 명시
- 그 외: 카톡으로 물어보세요 😊

---

## 부록 — 고급 사용자용 (터미널 CLI)

GUI 대신 터미널에서 직접 `claude` 명령 쓰고 싶다면:

```
brew install node
npm install -g @anthropic-ai/claude-code
claude   # 처음에 브라우저 로그인
```

그 다음은 터미널에서 `cd ~/stockprompt && claude` 만 하면 동일하게 동작. Claude Desktop과 같은 백엔드라 기능 차이는 없음.
