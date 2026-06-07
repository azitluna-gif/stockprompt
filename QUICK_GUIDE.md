# 🚀 StockPrompt 완전 통합 시작 가이드 (QUICK_GUIDE)

이 가이드는 프로그래밍 경험이 전혀 없는 비개발자부터 일반 투자자, 그리고 다양한 환경(Windows, macOS, Linux)의 사용자 모두가 **순서대로 따라 하기만 하면 30분 만에 주식 분석 비서를 완성할 수 있도록** 작성된 통합 안내서입니다.

까만 터미널 창(명령 프롬프트/PowerShell/터미널)을 조금 사용해야 하지만, 회색 박스 안의 코드를 **그대로 복사하고 붙여넣기만 하면** 모든 설치가 완료됩니다.

---

## 📌 설치 요약 로드맵
1. **[Step 1] API 키 발급 및 계정 준비 (무료, 공시/시세 데이터 확보)**
2. **[Step 2] 내 운영체제(OS)에 맞는 필수 도구 설치**
3. **[Step 3] StockPrompt 다운로드 및 로컬 환경 설정**
4. **[Step 4] Claude Desktop 앱 연동**
5. **[Step 5] 첫 분석 테스트 실행**
6. **[Step 6] 자연어로 분석 프롬프트 추가 및 친구들과 공유하기**

---

## Step 1. API 키 발급 및 계정 준비 (공통)

프로그램을 구동하기 전 데이터를 가져올 외부 계정을 무료로 발급받아야 합니다.

### 1. DART OpenAPI 인증키 발급 (재무/공시 데이터)
1. [OpenDART 홈페이지](https://opendart.fss.or.kr/)에 접속하여 회원가입을 진행합니다.
2. 로그인 후 상단 메뉴의 **[인증키 신청/관리]** -> **[인증키 신청]**을 클릭해 신청합니다. (즉시 무료 발급)
3. 발급된 32자리 알파벳/숫자 혼합 인증키를 메모장에 따로 복사해 둡니다.

### 2. KRX Data Marketplace 계정 준비 (시가총액/종목/시세 데이터)
1. [KRX Data Marketplace](https://data.krx.co.kr/)에 접속하여 회원가입을 진행합니다.
2. 회원가입 시 설정한 **사용자 ID(보통 영문명)와 비밀번호**를 기억해 둡니다. (이메일 주소가 아닌 가입 시 입력한 ID여야 합니다.)

### 3. GitHub 회원가입 및 협업 초대 수락
1. [GitHub 홈페이지](https://github.com/)에 가입하고 본인의 **Username(사용자 이름)**을 확인합니다.
2. 관리자(엘비님)에게 Username을 전달하고 `logicalbeat/stockprompt` 비공개 저장소(Private Repo) 협업 초대 메일을 받아 수락합니다.

### 4. Claude Pro 구독 및 Desktop 앱 설치
1. StockPrompt는 Claude의 유료 구독(Pro/Max) 및 API 연동 환경에서 매끄럽게 동작합니다.
2. [Claude.ai 다운로드 페이지](https://claude.ai/download)에서 본인 OS에 맞는 Desktop 앱을 설치하고 로그인해 둡니다.

---

## Step 2. 운영체제(OS)별 필수 도구 설치

자신의 컴퓨터 운영체제(Windows, macOS, Linux) 중 **해당하는 설명 한 가지만** 진행하세요.

---

### 🪟 Case A: Windows 사용자 설치 가이드

1. **명령 프롬프트 열기**
   - 화면 하단 돋보기(검색) 창에 `cmd`를 입력하고 **[명령 프롬프트]** 앱을 실행합니다.
2. **Python 및 Git 설치**
   - 까만 명령 프롬프트 창에 아래 명령을 복사하여 붙여넣고 `Enter`를 누릅니다.
     ```cmd
     winget install Python.Python.3.13 Git.Git
     ```
   - 설치 과정 중 파란 창이나 동의 메시지가 나타나면 키보드 `Y`를 누르고 `Enter`로 진행합니다. 설치 완료 문구가 나타날 때까지 기다린 후 창을 닫습니다.
3. **PowerShell 실행 정책 완화**
   - 돋보기 창에 `powershell`을 검색한 뒤 **[관리자 권한으로 실행]**을 누릅니다.
   - 파란 창이 뜨면 다음 명령어를 입력하고 `Enter`를 누릅니다.
     ```powershell
     Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
     ```
   - 확인 질문이 나오면 `Y`를 입력하고 `Enter`를 눌러 승인합니다. 이 설정을 해두어야 StockPrompt 내부 스크립트(`.\setup.ps1`)가 정상 구동됩니다.

---

### 🍎 Case B: macOS 사용자 설치 가이드

1. **터미널 열기**
   - `⌘ (Command) + Space`를 눌러 Spotlight 검색창을 띄우고 `터미널`을 검색해 실행합니다.
2. **Homebrew 설치 (개발 도구 매니저)**
   - 터미널에 아래 한 줄을 복사하여 붙여넣고 `Enter`를 누릅니다. Mac 비밀번호를 요구하면 입력합니다. (비밀번호 입력 시 화면에 타이핑 흔적이 보이지 않아도 정상입니다.)
     ```bash
     /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
     ```
   - 설치가 끝난 후 화면 맨 밑에 출력되는 안내 코드 두 줄(`echo ...` 및 `eval ...`)을 터미널에 한 번 더 복사하여 붙여넣어 실행합니다.
3. **Python, Git 및 GitHub CLI 설치**
   - 터미널에 다음 명령어를 입력해 필요한 패키지들을 설치합니다. (약 3~5분 소요)
     ```bash
     brew install git python@3.13 gh
     ```

---

### 🐧 Case C: Linux 사용자 설치 가이드 (Debian / Ubuntu 기준)

1. **터미널 실행**
   - 사용 중인 Linux 배포판의 단축키(예: `Ctrl + Alt + T`)로 터미널을 실행합니다.
2. **패키지 업데이트 및 필수 도구 설치**
   - 아래 명령어를 한 줄씩 입력하여 최신 패키지 리스트를 갱신하고 Python, Git, GitHub CLI를 설치합니다.
     ```bash
     sudo apt update
     sudo apt install -y git python3.13 python3.13-venv python3-pip
     ```
   - GitHub CLI 설치는 배포판 공식 가이드를 참조하거나 아래 명령어로 설치합니다.
     ```bash
     type -p curl >/dev/null || (sudo apt update && sudo apt install curl -y)
     curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg | sudo dd of=/usr/share/keyrings/githubcli-archive-keyring.gpg \
     && sudo chmod go+r /usr/share/keyrings/githubcli-archive-keyring.gpg \
     && echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" | sudo tee /./etc/apt/sources.list.d/github-cli.list > /dev/null \
     && sudo apt update \
     && sudo apt install gh -y
     ```

---

## Step 3. StockPrompt 다운로드 및 로컬 환경 설정

필수 프로그램이 전부 설치되었다면, 이제 GitHub에 있는 프로젝트를 내 컴퓨터로 안전하게 내려받을 차례입니다.

### 1. GitHub CLI 로그인 인증 (공통)
터미널(또는 PowerShell)에서 다음 명령을 실행합니다.
```bash
gh auth login
```
*   **인증 과정 안내**:
    1.  `What account do you want to log into?` -> **GitHub.com** 선택 후 `Enter`
    2.  `What is your preferred protocol for Git operations?` -> **HTTPS** 선택 후 `Enter`
    3.  `How would you like to authenticate GitHub CLI?` -> **Login with a web browser** 선택 후 `Enter`
    4.  화면에 나타나는 **8자리 일회용 코드** (예: `XXXX-XXXX`)를 복사하고 `Enter`를 누릅니다.
    5.  인터넷 브라우저 창이 열리면 복사한 8자리 코드를 붙여넣고 **Authorize** 버튼을 누릅니다.
    6.  터미널에 `Logged in as ...` 메시지가 나타나면 인증 성공입니다.

---

### 2. 프로젝트 복제 및 설치 스크립트 실행

⚠️ **주의**: 아래 명령어들은 반드시 **한 줄씩 개별적으로 복사하여 실행**하세요. 한꺼번에 붙여넣으면 오류가 날 수 있습니다.

#### 🪟 Windows (PowerShell에서 진행)
```powershell
cd ~
git clone https://github.com/logicalbeat/stockprompt.git
cd stockprompt
.\setup.ps1
```
설치가 종료되면 화면 하단에 초록색 폰트로 `설치 완료!`가 표시됩니다.

#### 🍎 macOS / 🐧 Linux (터미널에서 진행)
```bash
cd ~
git clone https://github.com/logicalbeat/stockprompt.git
cd stockprompt
./setup.sh
```
스크립트 실행 완료 메시지를 확인합니다.

---

### 3. API 키 입력하기 (`.env` 파일 구성)

설치가 완료되면 데이터 연동용 환경 설정 파일인 `.env`를 만들어 키를 채워 넣어야 합니다.

#### 🪟 Windows (PowerShell)
PowerShell에 아래 명령어를 입력하여 메모장을 엽니다.
```powershell
notepad .env
```

#### 🍎 macOS / 🐧 Linux (터미널)
터미널에 아래 명령어를 입력하여 나노 편집기를 엽니다.
```bash
nano .env
```

편집기 창이 열리면, **아래 예시 형식에 맞춰 Step 1에서 준비한 키와 ID/PW를 작성**합니다. (꺾쇠 `< >` 기호는 제거하고 입력하세요.)
```ini
DART_API_KEY=your_opendart_api_key_32_digits
KRX_ID=your_krx_id
KRX_PW=your_krx_password
```
*   **저장 방법**:
    *   **Windows (메모장)**: `Ctrl + S`를 눌러 저장한 다음 메모장을 닫습니다.
    *   **macOS / Linux (nano)**: 키보드 `Ctrl + O` -> `Enter` (저장) -> `Ctrl + X` (종료)를 순서대로 누릅니다.

---

## Step 4. Claude Desktop 앱 연동하기

설정과 관련된 복잡한 작업은 모두 끝났습니다. 이제 Claude Desktop 앱에 로컬 폴더를 연결해 줍니다.

1. **Claude Desktop** 앱을 실행합니다.
2. 좌측 상단 메뉴 탭 또는 사이드바 상단에서 **[📁 폴더 선택...]** (또는 `+` 버튼)을 누릅니다.
3. 내 컴퓨터의 사용자 홈 경로(`~`) 아래 생성된 `stockprompt` 폴더를 선택합니다.
   - **Windows**: `C:\Users\<본인계정명>\stockprompt`
   - **macOS / Linux**: `~/stockprompt` (또는 `/Users/<본인계정명>/stockprompt`)
4. 화면에 **"이 워크스페이스를 신뢰하시겠습니까?"** 또는 로컬 접근 권한 허용 팝업이 나타나면 **[워크스페이스 신뢰]** (허용)를 선택합니다.

---

## Step 5. 첫 분석 테스트 실행

연동이 제대로 되었는지 확인하기 위해 Claude Desktop 채팅창에 다음 자연어 명령들을 쳐봅니다.

*   **테스트 1: 데이터 무결성 검증**
    - 채팅창에 `데이터 검증`이라고 입력해 봅니다.
    - Claude가 필요한 데이터가 제대로 존재하고 어댑터 및 키 설정이 완료되었는지 체크합니다. 승인 팝업이 뜨면 **[항상 허용]**을 선택해 줍니다.
*   **테스트 2: 기업 밸류에이션 분석**
    - 채팅창에 `삼성전자 밸류에이션` 혹은 `SK하이닉스 밸류에이션`을 칩니다.
    - `stockprompt`가 자동으로 가격 데이터, 연간/분기 재무 데이터를 긁어와 DCF 모델 및 Multiple 밴드를 활용해 밸류에이션 보고서를 뚝딱 구성해 줍니다. (최초 데이터 수집 시 1~2분 소요, 이후 캐싱되어 수초 내 가동)

---

## Step 6. 자연어로 분석 프롬프트 추가 및 친구들과 공유하기

기본 기능 외에 나만의 분석 로직을 추가하거나 변경한 사항을 친구들과 안전하게 깃허브에 공유할 수 있습니다. 

가상환경을 알아서 관리해주는 **4가지 핵심 자연어 명령어**만 사용하면 Git 명령어 한 줄 쓰지 않고 처리가 가능합니다.

| 자연어 명령 | 설명 |
|:---|:---|
| **`"프롬프트 추가해줘"`** | 신규 주식 분석 템플릿(예: 배당수익률 비교 등)을 마법사 형태로 만듭니다. |
| **`"데이터 검증해줘"`** | 로컬 환경 상태, 키 오류, DB 무결성을 일괄 체크합니다. |
| **`"친구들과 공유해줘"`** | 로컬 변경점 중 비밀키나 개인 로그 노출 여부를 자동 차단한 후 GitHub 메인에 푸시합니다. |
| **`"업데이트해줘"`** | 친구가 작성해서 공유해 둔 최신 프롬프트를 내려받고 동기화합니다. |

*   *더욱 상세한 템플릿 제작 및 문법 가이드는 [PROMPT_GUIDE.md](file:///c:/Users/Vince/stockprompt/PROMPT_GUIDE.md)를 참고하세요.*

---

## 🛟 트러블슈팅 (자주 발생하는 문제 해결)

### Q. `python` 혹은 `pip` 명령어를 찾을 수 없다고 나옵니다. (Windows)
*   **원인**: Python 설치 시 "Add Python to PATH" 체크 박스를 누르지 않고 넘겼을 가능성이 높습니다.
*   **해결**: Python 3.13 인스톨러를 다시 다운로드받아 실행한 다음, **Modify** 혹은 재설치 화면 하단에 나오는 **Add Python to PATH**를 반드시 체크하고 재설치하세요.

### Q. 스크립트 실행 정책 차단 에러가 뜹니다. (Windows PowerShell)
*   **원인**: 윈도우 보안 정책에 따라 외부 스크립트 실행 권한이 비활성화된 상태입니다.
*   **해결**: PowerShell을 **[관리자 권한으로]** 다시 실행하고, `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`를 실행하여 권한을 풀어준 뒤 설치 스크립트를 재구동합니다.

### Q. 터미널 출력 화면에서 한글이 깨집니다. (Windows CMD/명령 프롬프트)
*   **원인**: 윈도우 기본 CMD 인코딩이 UTF-8이 아닌 MS949 방식으로 세팅되어 있어서 그렇습니다.
*   **해결**: CMD 창에 `chcp 65001`을 입력하고 `Enter`를 쳐서 인코딩을 강제로 UTF-8로 전환한 후 프로그램을 실행하세요.

### Q. 새 프롬프트를 등록했는데 자연어 인식이 되지 않습니다.
*   **원인**: Claude Desktop 또는 Claude Code가 켜질 때 스킬 맵을 로드하므로 변경 사항이 세션에 즉시 반영되지 않았을 수 있습니다.
*   **해결**: Claude Desktop 앱을 완전히 종료했다가 재시작하거나, 채팅창에 `"sp skill sync"`를 수동으로 입력해 동기화 과정을 다시 밟아 줍니다.

### Q. 노션(Notion)에 분석 결과를 바로 백업하고 싶어요.
*   **해결**: [README.md의 노션 백업 설정 가이드](file:///c:/Users/Vince/stockprompt/README.md#노션-백업-설정-선택)를 참고하여 Notion Integration 토큰을 발급받은 뒤, `claude mcp add`로 Notion MCP를 터미널에 등록해 두면 자연어 `"이거 노션에 저장해줘"`가 활성화됩니다.
