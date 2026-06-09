## Python Google GenAI SDK를 통한 완전 자동화 (고급)
내부 파이썬 코드(src/stockprompt/services/) 및 어댑터를 활용하여, 데이터가 수집되는 즉시 구글 Gemini API를 호출해 자동으로 주식 보고서를 생성하는 파이프라인 구축 방법입니다.

구글 재미나이(Gemini) 모델을 StockPrompt 엔진에 완벽히 연동하여 자동화된 주식 분석 리포트를 생성하려면, 구글 AI 스튜디오(Google AI Studio)에서 무료로 API 키를 발급받아야 합니다.

약 3분 만에 즉시 발급받을 수 있는 단계를 상세히 안내해 드릴게요.

---

## 🗺️ Gemini API 키 즉시 발급 5단계

### 1단계. 구글 AI 스튜디오 접속

* 브라우저를 열고 [Google AI Studio 공식 홈페이지](https://aistudio.google.com/)에 접속합니다.
* 사용 중인 구글(Google) 계정으로 로그인을 진행합니다.

### 2단계. 서비스 약관 동의

* 처음 접속하는 경우, API 사용과 관련된 구글 서비스 약관 및 정책 동의 팝업이 나타납니다.
* 필수 항목들에 체크한 뒤 **[Continue]** 또는 **[동의]** 버튼을 눌러 대시보드로 진입합니다.

### 3단계. API 키 생성 메뉴 진입

* 대시보드 화면 좌측 상단 또는 중앙에 있는 파란색 버튼인 **[Get API key]** (API 키 받기) 메뉴를 클릭합니다.

### 4단계. 프로젝트 설정 및 키 생성

* 화면에 나타난 **[Create API key]** 버튼을 누릅니다.
* **[Create API key in new project]** (새 프로젝트에서 API 키 생성)를 선택하면 구글 클라우드에 자동으로 안전한 분석용 프로젝트가 개설되면서 즉시 API 키가 빌드됩니다.

### 5단계. 키 복사 및 안전한 보관

* `AIzaSy...`로 시작하는 긴 문자열의 API 키가 화면에 나타나면 오른쪽의 **[Copy]** 버튼을 눌러 복사합니다.
* > ⚠️ **주의**: 이 키는 창을 닫으면 다시 확인하기 번거롭고 외부로 유출될 경우 오용될 수 있으므로, 메모장 등에 붙여넣어 개인만 볼 수 있도록 안전하게 보관하세요.



---

## 🛠️ StockPrompt 프로젝트에 즉시 적용하기

복사한 API 키를 StockPrompt 엔진이 바로 읽어 들일 수 있도록 설정 파일에 적용해 줍니다.

프로젝트 폴더 내부에 있는 환경 설정 파일인 **`.env`** 파일을 메모장이나 에디터로 연 후, 기존 DART 및 KRX 설정 줄 맨 밑에 아래 서식을 추가하고 저장해 주면 연동이 완료됩니다.

```ini
# .env 파일 맨 아랫줄에 추가
GEMINI_API_KEY=AIzaSy여기부분에_복사한_실제_API_키를_붙여넣으세요

```

* 
**보안 절대 수칙**: 가이드 문서에 언급된 대로 API Key 원문이 담긴 파일이나 텍스트 화면은 카카오톡, 노션, 인터넷 스크린샷 등 외부 공유 채널에 절대로 노출되지 않도록 주의해 주세요. 환경 변수 세팅이 잘 되었는지 AI 에이전트에게 확인을 요청할 때도 항상 값은 숨기고 항목명만 점검하도록 지시하는 것이 안전합니다.



**StockPrompt** 가상환경 및 스크립트에서 구글 재미나이(Gemini) API를 원활하게 호출할 수 있도록 시스템 환경변수에 `GEMINI_API_KEY`를 등록하는 방법입니다. 본인의 운영체제(OS)에 맞는 가이드를 선택하여 진행해 주세요.

---

## 🪟 Windows (윈도우) 환경 설정 방법

윈도우에서는 GUI(시스템 속성 창)를 이용하거나 **PowerShell 명령**을 통해 간단히 등록할 수 있습니다.

### 방법 A: PowerShell 명령으로 한 번에 등록하기 (추천)

1. 화면 하단 돋보기(검색) 창에 `powershell`을 검색한 뒤 실행합니다.
2. 아래 명령에서 `발급받은_Gemini_API_키` 부분을 실제 본인의 키로 바꾼 후 입력하고 `Enter`를 누릅니다.
```powershell
[Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "발급받은_Gemini_API_키", "User")

```


3. **적용 확인**: 터미널 환경을 완전히 종료한 후 새로 열어 아래 명령을 입력했을 때 키 값이 출력되면 정상 등록된 것입니다.
```powershell
echo $env:GEMINI_API_KEY

```



### 방법 B: 제어판 그래픽 화면(GUI)으로 등록하기

1. 키보드에서 `Win + R` 키를 동시에 눌러 실행 창을 켭니다.
2. `sysdm.cpl`을 입력하고 `Enter`를 누르면 **[시스템 속성]** 창이 열립니다.
3. 상단의 **[고급]** 탭을 클릭한 후, 맨 아래에 있는 **[환경 변수(N)...]** 버튼을 누릅니다.
4. 상단의 **[~에 대한 사용자 변수]** 섹션에서 [새로 만들기(N)...]를 클릭합니다.
5. 변수 정보를 다음과 같이 입력합니다:
* **변수 이름**: `GEMINI_API_KEY`
* **변수 값**: `AIzaSy...` (본인의 실제 Gemini API Key 값 입력)


6. 열려 있는 모든 확인 버튼을 눌러 저장하고 빠져나옵니다.

---

## 🍎 macOS (맥) 환경 설정 방법

Mac에서는 사용 중인 기본 쉘 종류(주로 Zsh)의 설정 파일에 환경변수를 주입해 주어야 합니다.

1. `Command + Space`를 눌러 Spotlight 검색창을 띄우고 `터미널`을 검색해 실행합니다.
2. 본인의 기본 설정 파일(`.zshrc`)에 환경변수 세팅을 한 줄 추가합니다.
```bash
echo 'export GEMINI_API_KEY="발급받은_Gemini_API_키"' >> ~/.zshrc

```


3. 수정된 환경 설정을 현재 터미널 세션에 즉시 반영합니다.
```bash
source ~/.zshrc

```


4. **적용 확인**: 터미널창에 아래 명령을 입력하여 변수가 정상적으로 출력되는지 검증합니다.
```bash
echo $GEMINI_API_KEY

```



---

## 🐧 Linux (리눅스) 환경 설정 방법

Linux 환경(Debian, Ubuntu 등) 역시 사용자의 배포판 쉘 프로필 파일(`.bashrc` 혹은 `.zshrc`)에 환경변수를 영구 등록합니다.

1. 터미널 창을 열고 본인이 사용하는 쉘 환경에 맞춰 아래 명령을 실행합니다 (기본 Bash 쉘 기준).
```bash
echo 'export GEMINI_API_KEY="발급받은_Gemini_API_키"' >> ~/.bashrc

```


2. 변경 사항을 시스템 세션에 적용합니다.
```bash
source ~/.bashrc

```



---

## 💡 StockPrompt 로컬 프로젝트 적용 팁

운영체제 자체의 전역 환경변수로 등록하지 않고, 오직 **StockPrompt 프로젝트 내부에서만** 키를 안전하게 격리하여 사용하고 싶다면 **`.env` 설정 파일**에 직접 기재하는 방식을 병행할 수 있습니다.

프로젝트 루트 폴더에 있는 `.env` 파일을 메모장이나 에디터로 연 후, 기존 DART 및 KRX 설정 줄 밑에 아래 서식을 한 줄 추가해 저장하시면 툴킷 실행 시 자동으로 로드됩니다.

```ini
# .env 파일 내부에 추가
GEMINI_API_KEY=AIzaSyYourGeminiApiKeyHere_ActualValue

```

> 
> **🚨 보안 가이드**: `.env` 파일은 내부적으로 `.gitignore` 처리가 되어있어 GitHub 등 외부 창고로 파일이 유출되지는 않지만 , API Key 원문이 담긴 코드나 텍스트를 캡처하거나 메신저 등으로 팀원들과 공유하지 않도록 각별히 유의해 주세요.
> 
>


📦 필수 라이브러리 설치
Gemini의 최신 프레임워크인 google-genai 라이브러리를 가상환경 내부에서 설치해 줍니다.

Bash
pip install google-genai
📝 파이썬 연동 스크립트 예시 (gemini_analyst.py)
프로젝트 루트 폴더에 아래 스크립트를 작성하여 가상환경에서 실행하면, 주가 및 재무 데이터를 가져오는 로직과 Gemini의 텍스트 생성이 원스톱으로 결합됩니다.

Python
import os
from google import genai
from stockprompt.prompts.registry import PromptRegistry
from stockprompt.prompts.builders import PromptDataContextBuilder

def run_gemini_stock_analysis(ticker_code: str, template_name: str = "valuation"):
    # 1. 구글 API 키 및 StockPrompt 로컬 설정 세팅
    # 시스템 환경변수에 GEMINI_API_KEY가 등록되어 있어야 합니다.
    client = genai.Client()
    
    print(f"🔄 로컬 데이터베이스에서 종목 [{ticker_code}] 컨텍스트 빌드 중...")
    
    # 2. StockPrompt 내부 빌더를 호출하여 구조화된 마크다운 프롬프트 추출
    registry = PromptRegistry()
    builder = PromptDataContextBuilder()
    
    # 로컬 SQLite 및 Parquet 데이터 정합
    context_data = builder.build_context(ticker=ticker_code, needs=["snapshot", "ratios", "dcf"])
    rendered_prompt = registry.render(template_name, context_data)
    
    print("🤖 Google Gemini 모델에게 가치 평가 분석 요청 중...")
    
    # 3. Gemini 최신 모델(gemini-2.5-flash 등)에 컨텍스트 주입 및 호출
    response = client.models.generate_content(
        model='gemini-2.5-flash',
        contents=[
            rendered_prompt,
            "\n\n위의 정량적 재무 및 시세 데이터를 기반으로 정밀한 투자 가치 요약 보고서를 한국어로 작성해줘."
        ]
    )
    
    # 4. 결과 출력 및 파일 저장
    print("\n✨ [Gemini 주식 분석 결과] ✨\n")
    print(response.text)
    
    report_path = f"reports/gemini_{ticker_code}.md"
    os.makedirs("reports", exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(response.text)
    print(f"\n💾 리포트가 성공적으로 저장되었습니다: {report_path}")

if __name__ == "__main__":
    # 가상환경 활성화 상태에서 실행 (예: 삼성전자 분석)
    run_gemini_stock_analysis("005930")
🛟 재미나이(Gemini) 연동 시 주의사항 및 트러블슈팅
Q. 데이터 요약 양이 너무 많아서 글자가 잘립니다.

해결: 프롬프트 템플릿 개수가 많아 컨텍스트가 너무 길어질 경우, 명령어 입력 시 --history-years 3 옵션을 주어 수집 범위를 압축하거나 분기 재무제표 옵션을 조절하여 컨텍스트 토큰 크기를 줄인 뒤 Gemini에 입력하세요.

Q. Gemini API 호출 시 인증 에러가 발생합니다.

해결: 구글 AI 스튜디오에서 발급받은 비밀키가 컴퓨터 환경변수에 정상 주입되었는지 체크하세요. .env 파일에 GEMINI_API_KEY=AIzaSy...를 기입하고 파이썬 실행 스크립트 상단에서 os.environ 호출을 지원하는지 확인해야 정합됩니다.

이와 같이 StockPrompt는 프롬프트와 템플릿 엔진 구조가 완벽히 독립되어 있어, Claude 뿐만 아니라 구글 Gemini의 대규모 컨텍스트 창(Context Window) 성능을 극대화하기에 최적의 궁합을 보여줍니다. 기존 작성된 설치 완본 가이드 파일(QUICK_GUIDE.md)도 로컬에 보관 중이니 언제든 편하게 다운로드하여 활용해 주세요! 😊