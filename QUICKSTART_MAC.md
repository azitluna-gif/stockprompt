# stockprompt 빠른 시작 — macOS 🍎

완전 처음이라도 따라하면 됩니다. 약 30분.

---

## 1️⃣ 터미널 열기

`⌘ + Space` → "터미널" 검색 → Enter

검은 창이 뜨면 OK.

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
brew install git python@3.13 node
```

설치 5-10분.

---

## 4️⃣ Claude Code CLI 설치

```
npm install -g @anthropic-ai/claude-code
```

그리고 로그인 (Claude Pro/Max 구독 계정으로):

```
claude
```

브라우저 자동으로 열려서 로그인. 끝나면 `Ctrl + C`로 종료.

---

## 5️⃣ stockprompt 받기

```
cd ~
git clone https://github.com/logicalbeat/stockprompt.git
cd stockprompt
./setup.sh
```

5분 정도 걸려요. 끝나면 "설치 완료!" 메시지.

---

## 6️⃣ DART API 키 발급 (무료, 필수)

1. https://opendart.fss.or.kr/ 접속 → 회원가입
2. 로그인 → "인증키 신청/관리" → 신청 → 즉시 발급
3. 발급된 키 복사

터미널에서:

```
nano .env
```

화살표로 `DART_API_KEY=` 줄로 이동 → `=` 뒤에 키 붙여넣기 → `Ctrl + O` → Enter → `Ctrl + X`

(선택) KRX 회원가입 https://global.krx.co.kr/ 하고 같은 방식으로 `KRX_ID`, `KRX_PW` 입력 — 시장 전체 스크리닝 쓸 거면 필요. 단일 종목 분석만 할 거면 안 해도 됨.

---

## 7️⃣ 첫 분석 실행

```
source .venv/bin/activate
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

터미널 열고:

```
cd ~/stockprompt
source .venv/bin/activate
claude
```

이 3줄이면 끝.

---

## 막히면

- README.md 의 "트러블슈팅" 섹션 참고
- 또는 카톡으로 물어보세요 😊
