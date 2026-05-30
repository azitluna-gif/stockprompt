# stockprompt 빠른 시작 — Windows 🪟

완전 처음이라도 따라하면 됩니다. 약 40분.

---

## 1️⃣ Python 3.13 설치

1. https://www.python.org/downloads/ 접속
2. 노란 "Download Python 3.13.x" 버튼 클릭
3. 받은 인스톨러 실행
4. ⚠️ **반드시 "Add Python to PATH" 체크박스 클릭** (제일 중요!)
5. "Install Now" 클릭

---

## 2️⃣ Git 설치

1. https://git-scm.com/download/win 접속 → 자동 다운로드
2. 인스톨러 실행 → 다음 다음 다음... 기본값으로 계속 클릭 → 완료

---

## 3️⃣ Node.js 설치 (Claude Code 용)

1. https://nodejs.org 접속
2. 왼쪽 초록 "LTS" 버튼 클릭 → 다운로드
3. 인스톨러 실행 → 다음 다음... 완료

---

## 4️⃣ PowerShell 열기

`Win + R` → `powershell` 입력 → Enter

파란 창이 뜨면 OK.

---

## 5️⃣ PowerShell 실행 정책 풀기 (한 번만)

다음 한 줄 복사 → 붙여넣기 → Enter:

```
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

"Y" 누르고 Enter.

---

## 6️⃣ Claude Code CLI 설치

```
npm install -g @anthropic-ai/claude-code
```

설치 끝나면 로그인 (Claude Pro/Max 구독 계정으로):

```
claude
```

브라우저 자동으로 열려서 로그인. 끝나면 `Ctrl + C`로 종료.

---

## 7️⃣ GitHub 로그인 (Private repo 접근용)

stockprompt는 private repo라 GitHub 계정 인증이 필요해요.

GitHub CLI는 Node.js 설치 시 함께 자주 설치되지만, 없으면:

```
winget install --id GitHub.cli
```

브라우저로 자동 로그인:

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

## 8️⃣ stockprompt 받기

> ⚠️ **반드시 한 줄씩 따로 실행**. 4줄을 한꺼번에 복사해서 붙여넣으면 git clone이 username 묻는 자리에 다음 명령이 입력됩니다.

먼저 홈 폴더로:

```
cd ~
```

clone (이 명령 끝나길 기다리세요. 인증 프롬프트가 뜨면 7️⃣ 안 한 것 → `gh auth login` 다시 하세요. 명령어를 거기 타이핑하지 말 것):

```
git clone https://github.com/logicalbeat/stockprompt.git
```

폴더로 이동:

```
cd stockprompt
```

설치 스크립트 (5분 정도):

```
.\setup.ps1
```

끝나면 "설치 완료!" 메시지.

---

## 9️⃣ API 키 발급 (둘 다 무료, 둘 다 필수)

stockprompt가 데이터 가져오려면 두 곳 계정·키가 필요해요. 둘 다 무료, 가입 5분.

### a) DART OpenAPI 키 (재무·공시 데이터)

1. https://opendart.fss.or.kr/ 접속 → 회원가입
2. 로그인 → "인증키 신청/관리" → 신청 → 즉시 발급
3. 발급된 키 복사

### b) KRX 회원 (시세·종목 마스터·시총 데이터)

1. https://global.krx.co.kr/ 접속 → 회원가입
2. **로그인할 때 쓰는 ID/비밀번호 그대로 기억** (KRX 사이트에서 한 번 직접 로그인 테스트해보면 확실)
3. ID는 보통 이메일이 아니라 가입 시 정한 영문 사용자명

### c) `.env` 파일에 다 입력

PowerShell에서:

```
notepad .env
```

메모장에서 다음 세 줄에 각각 값 채우기:

```
DART_API_KEY=<위에서 발급받은 DART 키>
KRX_ID=<KRX 사용자 ID>
KRX_PW=<KRX 비밀번호>
```

`Ctrl + S` → 메모장 닫기.

> ⚠️ KRX는 단일 종목 시세만이면 이론상 없어도 동작하지만, 종목명↔코드 자동 매핑·시총·스크리닝이 다 막혀서 실사용 시 사실상 필수입니다.

---

## 🔟 첫 분석 실행

```
.\.venv\Scripts\Activate.ps1
claude
```

Claude Code가 뜨면 자연어로:

```
> 삼성전자 한 줄 평가
> 삼성전자 밸류에이션
> SK하이닉스 추세 분석
```

처음 한 번은 데이터 받느라 1-2분 걸리고, 이후엔 즉시 동작.

---

## 다음에 다시 쓸 때

PowerShell 열고:

```
cd ~\stockprompt
.\.venv\Scripts\Activate.ps1
claude
```

이 3줄이면 끝.

---

## 막히면

| 증상 | 해결 |
|---|---|
| `python: 명령을 찾을 수 없음` | 1️⃣단계에서 "Add to PATH" 체크 안 함. Python 재설치 |
| `이 시스템에서 스크립트를 실행할 수 없음` | 5️⃣단계 다시 실행 |
| 한글이 깨져 보임 (CMD) | `chcp 65001` 입력 후 다시 |
| 그 외 | README.md 트러블슈팅 섹션 또는 카톡으로 물어보세요 😊 |
