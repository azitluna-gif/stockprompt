# 🚀 StockPrompt 통합 설치 및 실사용 가이드 (QUICK_GUIDE)

이 가이드는 프로그래밍 경험이 없는 일반 투자자부터 비개발자, 그리고 다양한 AI 도구 환경(Claude Desktop, OpenAI Codex 등)을 사용하는 모든 사용자가 **순서대로 따라 하기만 하면 30분 만에 주식 분석 비서를 완성할 수 있도록** 작성된 통합 매뉴얼입니다.

---

## 📌 [개념 이해] 주식 분석 엔진 'StockPrompt'
* **데이터 + 프롬프트 엔진**: StockPrompt는 단순히 AI가 투자 결론을 내리는 도구가 아닙니다. 한국거래소(KRX)의 주가 시세/시가총액 데이터와 금융감독원 전자공시시스템(DART)의 5개년 재무 데이터를 로컬 PC에 완벽하게 수집한 뒤, AI 모델이 가장 정밀하게 분석할 수 있는 마크다운 형태의 '컨텍스트 구조화 프롬프트'를 빌드해 주는 핵심 엔진입니다.
* **정확한 연동 흐름**: `KRX/DART 데이터 수집` ➡️ `stockprompt 구조화 프롬프트 생성` ➡️ `LLM(Claude/Codex 등) 분석 및 리포트 작성` ➡️ `Notion 페이지 자동 백업 및 재검증`

---

## 🗺️ 1단계. 설치 전 준비물 및 계정 준비 (무료 API)

프로그램을 구동하기 전, 데이터를 수집할 외부 API 계정과 협업용 도구를 무료로 발급받고 준비해야 합니다.

### 1. DART OpenAPI 인증키 발급 (재무/공시 데이터)
1. [OpenDART 홈페이지](https://opendart.fss.or.kr/)에 접속하여 회원가입을 진행합니다. (DART 메인 사이트와 구분하세요.)
2. 로그인 후 상단 메뉴의 **[인증키 신청/관리]** ➡️ **[인증키 신청]**을 클릭해 신청하면 즉시 무료 발급됩니다.
3. 발급된 32자리 알파벳/숫자 혼합 인증키를 복사해 둡니다.

### 2. KRX Data Marketplace 계정 준비 (시가총액/종목/시세 데이터)
1. [KRX Data Marketplace](https://data.krx.co.kr/)에 접속하여 회원가입을 진행합니다.
2. 회원가입 후 **마이페이지에서 API 인증키를 신청**합니다.
3. 인증키 신청 후 반드시 **[서비스 이용]** 메뉴에서 데이터별 활용신청을 별도로 완료해야 합니다. (**필수 신청**: 지수, 주식/종목, ETF. 기간은 12개월로 설정).
4. 회원가입 시 설정한 **사용자 ID(이메일 주소가 아닌 가입 시 입력한 영문 사용자명)**와 비밀번호를 기억해 둡니다.

### 3. GitHub 회원가입 및 협업 초대 수락
1. [GitHub 홈페이지](https://github.com/)에 가입하고 본인의 Username(사용자 이름)을 확인합니다.
2. 관리자에게 Username을 전달하고 `logicalbeat/stockprompt` 비공개 저장소(Private Repo) 협업 초대 이메일을 수락합니다. (반드시 브라우저에서 github.com에 로그인한 상태로 초대장 수락 버튼인 `Accept invitation`을 눌러야 합니다.)

### 4. 🚨 중요: 보안 가이드 및 공유 금지 정보
* **공유 금지**: GitHub 비밀번호, AI 계정 비밀번호, DART/KRX API Key 원문, 주소값이 채워진 `.env` 파일은 절대 카카오톡, 노션, 스크린샷 등 외부 공유 채널에 올리지 마십시오.
* AI 에이전트(Codex 등)에 지시할 때도 `"API 키 값 자체는 화면에 절대 출력하지 말고, 환경변수 존재 여부와 항목명만 마스킹하여 확인해줘"`라고 명시해야 안전합니다.

---

## 💻 2단계. 운영체제(OS)별 필수 도구 설치

자신의 컴퓨터 운영체제(Windows, macOS, Linux) 중 **해당하는 가이드 하나만** 선택해 진행하세요.

### 🪟 Case A: Windows 사용자 가이드
1. **명령 프롬프트(CMD) 열기**: 화면 하단 검색창에 `cmd`를 입력하고 **[명령 프롬프트]**를 실행합니다.
2. **Python 및 Git 설치**: 까만 명령 프롬프트 창에 아래 명령을 복사·붙여넣고 `Enter`를 누릅니다.
```cmd
winget install Python.Python.3.13 Git.Git
```

설치 과정 중 동의 메시지가 나타나면 `Y`를 누르고 진행합니다. 설치가 끝나면 창을 닫습니다.
3. **PowerShell 실행 정책 완화**: 검색창에 `powershell`을 검색한 뒤 반드시 [관리자 권한으로 실행]을 누릅니다. 파란 창이 뜨면 다음 명령어를 입력하고 승인(`Y`)합니다.

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

이 작업을 해주어야 시스템 내부 자동화 스크립트(`.\setup.ps1`)가 차단 없이 정상 구동됩니다.

### 🍎 Case B: macOS 사용자 가이드

1. **터미널 열기**: `Command + Space`를 눌러 Spotlight를 띄우고 `터미널`을 검색해 실행합니다.
2. **Homebrew 설치**: 터미널에 아래 한 줄을 복사하여 붙여넣고 `Enter`를 누른 뒤 Mac 비밀번호를 입력합니다.
```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

설치 완료 후 화면 맨 밑 안내 코드 두 줄(`echo ...` 및 `eval ...`)을 터미널에 한 번 더 복사하여 실행해 경로를 연결합니다.
3. **필수 패키지 설치**: 터미널에 다음 명령어를 입력해 필요한 도구들을 일괄 설치합니다.
```bash
brew install git python@3.13 gh
```

### 🐧 Case C: Linux 사용자 가이드 (Debian/Ubuntu)

1. **터미널 실행** 후 아래 명령어를 입력하여 최신 패키지 리스트를 갱신하고 필수 도구를 설치합니다.
```bash
sudo apt update
sudo apt install -y git python3.13 python3.13-venv python3-pip
```

2. **GitHub CLI(gh) 설치**: 공식 레포지토리를 추가해 설치를 완료합니다.
```bash
curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg | sudo dd of=/usr/share/keyrings/githubcli-archive-keyring.gpg \
&& sudo chmod go+r /usr/share/keyrings/githubcli-archive-keyring.gpg \
&& echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" | sudo tee /etc/apt/sources.list.d/github-cli.list > /dev/null \
&& sudo apt update \
&& sudo apt install gh -y
```

---

## 🛠️ 3단계. 프로젝트 복제 및 환경 변수 구성

### 1. GitHub CLI 로그인 인증 (공통)

터미널(또는 PowerShell)에서 다음 명령을 실행하고 안내에 따라 브라우저 인증을 완료합니다.

```bash
gh auth login
```

* **선택 흐름**: `GitHub.com` ➡️ `HTTPS` ➡️ `Login with a web browser` ➡️ 화면에 출력된 8자리 일회용 코드를 복사한 뒤 브라우저 창이 열리면 붙여넣고 `Authorize`를 누릅니다.

### 2. 프로젝트 다운로드 및 자동 설치 스크립트 실행

⚠️ **주의**: 아래 명령어들은 반드시 **한 줄씩 개별적으로 실행**하세요.

#### 🪟 Windows (PowerShell에서 진행)

```powershell
cd ~
git clone https://github.com/logicalbeat/stockprompt.git
cd stockprompt
.\setup.ps1
```

#### 🍎 macOS / 🐧 Linux (터미널에서 진행)

```bash
cd ~
git clone https://github.com/logicalbeat/stockprompt.git
cd stockprompt
./setup.sh
```

*가상환경(`.venv`) 빌드, 의존성 패키지 설치, SQLite 데이터베이스 스키마 초기화가 자동으로 수행됩니다.*

### 3. API 키 설정 (`.env` 파일 작성)

설치가 끝나면 발급받은 비밀키 정보를 시스템 환경변수로 등록해주어야 합니다.

* **Windows**: PowerShell에 `notepad .env`를 입력하여 메모장을 엽니다.
* **macOS / Linux**: 터미널에 `nano .env`를 입력하여 텍스트 편집기를 엽니다.

열린 창에 아래 형식을 복사한 후, 꺾쇠(`< >`) 기호를 지우고 본인의 API 키와 가입 정보를 정확하게 채워 넣습니다.

```ini
DART_API_KEY=<발급받은_오픈dart_인증키_32자리>
KRX_ID=<KRX_영문_사용자_ID>
KRX_PW=<KRX_비밀번호>
```

* **저장 후 닫기**: Windows 메모장은 `Ctrl + S` 저장 후 닫기, macOS nano 편집기는 `Ctrl + O` ➡️ `Enter` ➡️ `Ctrl + X`로 빠져나옵니다.

---

## 🤖 4단계. AI 도구별 연동 및 배포 매뉴얼

StockPrompt는 모델 중립적으로 설계되어 사용자의 작업 환경에 맞춰 유연하게 연동할 수 있습니다.

### 🟢 Case 1. Claude Desktop 앱 연동 (권장)

1. **Claude Desktop 앱**을 실행한 후 좌측 사이드바 상단에서 **[📁 폴더 선택...]** (또는 `+` 버튼)을 누릅니다.
2. 내 컴퓨터 홈 디렉터리에 생성된 `stockprompt` 폴더를 통째로 지정합니다.
3. **[워크스페이스 신뢰]** 및 로컬 접근 권한 팝업을 모두 허용해 줍니다.
4. 이제 채팅창에 `"삼성전자 밸류에이션"`, `"데이터 검증"` 등의 자연어를 입력하면 시스템 스킬(`sp-*`)이 연동되어 자동으로 동작합니다.

### 🔵 Case 2. OpenAI Codex 앱 연동 및 자동 설치 매뉴얼

컴퓨터가 낯선 사용자나 OpenAI Codex 앱 단독 환경에서 툴킷을 세팅하고 실행하려는 경우, 아래 절차에 따라 가상환경 및 한글 인코딩 명령어를 캡슐화하여 지시해야 오류가 나지 않습니다.

1. **사전 준비**: 바탕화면에 임시로 `api.txt` 파일을 만들고 아래 내용을 채워 넣습니다.
```text
DART_API_KEY=본인의DART키
KRX_ID=본인의KRX아이디
KRX_PW=본인의KRX비밀번호
```

2. **인증 및 초기 설정**: ChatGPT 계정으로 로그인된 **OpenAI Codex 앱**을 켜고, 첫 메시지로 한국어 출력을 고정하는 아래 프롬프트를 전송합니다.
> 앞으로 모든 답변은 한국어로 해줘. 설명도 한국어로 하고, 명령어 결과 요약도 한국어로 정리해줘. 단, 코드/명령어/파일명은 원문 그대로 유지해줘.

3. **설치 명령 전송**: 새 채팅 세션을 열고 바탕화면의 `api.txt` 파일을 채팅창에 드래그 앤 드롭으로 첨부한 뒤, 아래 **[Codex 전용 통합 설치 프롬프트]** 블록 전체를 복사하여 명령어로 보냅니다.

#### 📝 [Codex 전용 통합 설치 프롬프트]

```text
GitHub 저장소 https://github.com/logicalbeat/stockprompt.git 를 내 로컬 PC에 설치해줘.

[보안 및 실행 제약 사항]
- 보안을 위해 전달한 API 키 값 자체를 대화창에 날것으로 절대 출력하지 말고, 환경변수 존재 여부와 항목명만 마스킹하여 확인해줘.
- BUY/SELL 같은 직접적인 투자 판단이나 리딩 표현은 배제하고, 철저히 데이터 설치/검증/조회 텍스트 출력까지만 수행해줘.
- PowerShell 환경에서 `sp` 명령어는 시스템 기본 별칭(Alias)과 충돌하므로, 모든 도구 실행은 반드시 `& .\.venv\Scripts\sp.exe <명령어>` 형태의 절대 경로형식으로 수행해줘.
- 터미널 한글 깨짐 및 인코딩 오류 방지를 위해 실행 직전에 항상 `$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'` 세션 환경 변수를 선언한 뒤 실행해줘.

[작성 작업 순서]
1. 로컬 작업 폴더를 사용자 홈 아래 `C:\Users\사용자명\stockprompt` 또는 `Documents\stockprompt` 경로로 정하고 이동해.
2. 지정한 저장소를 클론(Clone)해.
3. 내 컴퓨터의 Python 버전을 확인한 뒤 가상환경(.venv)을 생성해.
4. 가상환경 내부 pip를 최신화하고 패키지를 개발 및 시각화 옵션을 포함하여 설치해 (`pip install -e .[dev,viz]`).
5. `.env.example` 파일을 복사하여 새로운 `.env` 파일을 생성해.
6. 첨부한 `api.txt` 파일 속 매핑 데이터를 읽어 `.env` 환경 설정 파일의 DART_API_KEY, KRX_ID, KRX_PW 항목에 올바르게 삽입해줘.
7. 아래 명령 조합을 순차 실행하여 툴킷 정상 작동 여부를 완전 검증해줘.
   $env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
   & .\.venv\Scripts\sp.exe --help
   & .\.venv\Scripts\sp.exe prompt list
   & .\.venv\Scripts\sp.exe prompt sample 005930

8. 최종 실행 완료 후 아래 항목들을 요약 보고해줘.
   - 가상환경 설치 성공 여부
   - 로컬 레포지토리 저장 경로 및 생성된 `.env` 파일의 위치
   - 환경 변수 세팅 확인 항목 목록 (값은 마스킹 처리)
   - 성공한 검증 명령어 내용과 출력된 텍스트 결과 요약
```

---

## 🚀 5단계. 첫 분석 테스트 및 실사용 검증

설치와 AI 연동이 정상적으로 마무리되었다면 아래 최종 확인 메시지를 보내 실사용 테스트를 진행합니다.

* **Claude Desktop / Codex 공통 검증 프롬프트**:
> 스탁 설치가 제대로 되었는지 최종 확인해줘. 삼성전자 005930 종목으로 샘플 데이터 조회를 해보고, 투자 매수/매도 판단 표현은 생략한 채 데이터 조회 성공 여부, 사용한 정확한 터미널 명령, 생성된 캐시 파일 및 리포트 위치만 한국어로 일목요연하게 정리해줘.

* **정상 동작 확인 기준**: AI 에이전트가 데이터 로컬 수집 명령을 실행하여 삼성전자의 5개년 분기/연간 재무비율 데이터와 가격 데이터를 캐싱하고, 빌드된 마크다운 보고서 경로를 정상 출력하면 기본 설치가 완료된 것입니다. 최초 조회 시에는 OpenDART 고유번호 매핑 및 데이터 다운로드로 인해 1~2분 정도 소요될 수 있습니다.

---

## 🔄 6단계. 자연어 명령어로 협업 및 관리하기

팀 단위로 커스텀 분석 프롬프트를 공유하거나 로컬 환경을 유지보수할 때, 가상환경 작동 처리가 캡슐화되어 내장된 **4가지 핵심 자연어 명령어**를 사용하면 복잡한 Git 명령어 없이 대화만으로 관리가 가능합니다.

| 자연어 입력 명령 | 연동 동작 및 설명 |
| --- | --- |
| **`"프롬프트 추가해줘"`** | 배당수익률 비교 등 신규 주식 분석용 마크다운 템플릿(*.md.j2)을 위저드(마법사) 형태로 자동 생성합니다. |
| **`"데이터 검증해줘"`** | 로컬 환경의 정합성 상태, API 키 만료 여부, SQLite DB 무결성을 한 번에 체크합니다. |
| **`"친구들과 공유해줘"`** | 로컬에서 수정한 프롬프트 소스 중 API 비밀키나 개인 로그 노출 여부를 자동 스크리닝하여 안전하게 차단한 뒤 GitHub 원격 저장소에 푸시(Push)합니다. |
| **`"업데이트해줘"`** | 다른 팀원이 새로 작성하여 공유해 둔 최신 분석 프롬프트 양식을 원격 서버에서 자동으로 내려받고 동기화(`git pull` 및 `sp skill sync`)합니다. |

---

## 🛟 트러블슈팅 및 예외 대응

* **Q. `python` 또는 `pip` 명령어를 찾을 수 없다고 출력됩니다 (Windows)**
* **원인**: 파이썬 설치 시 인스톨러 창 하단에 있는 "Add Python to PATH" 설정을 누르지 않고 환경 변수 등록을 누락한 경우입니다. 파이썬 설치 프로그램을 다시 실행해 **Modify**를 누르거나 재설치하여 해당 체크박스를 반드시 활성화해 주세요.

* **Q. 터미널 출력 창에서 한글 깨짐이나 글자 무너짐 현상이 발생합니다**
* **원인**: Windows 기본 명령 프롬프트(CMD) 세션 인코딩이 구형 MS949 방식으로 세팅되어 주식 관련 텍스트 데이터를 처리하지 못하는 오류입니다. CMD 창에 `chcp 65001` 명령어를 입력하고 실행하여 강제로 UTF-8 인코딩 코드를 활성화한 뒤 사용하거나 PowerShell을 이용하세요.

* **Q. `To try the Codex app, download here` 라는 문구만 반복됩니다**
* **원인**: 현재 실행 앱 단계가 아닌 브라우저 웹 안내 화면 화면에 머물러 있는 상태입니다. Windows 시작 메뉴 검색창에서 설치된 "Codex" 로컬 앱을 직접 실행하고 대화를 시작해야 PC 내부 인프라에 접근이 가능합니다.

* **Q. 새 프롬프트를 추가했으나 AI가 자연어로 해당 기능을 알아채지 못합니다**
* **원인**: AI 도구 세션이 이전에 열려 있어 동적 스킬 맵 변경 사안이 즉시 갱신되지 않은 경우입니다. 앱을 재시작하거나 채팅창에 수동으로 `sp skill sync` 명령어를 지시하여 동기화 단계를 다시 진행해 주면 정상 정합됩니다.
