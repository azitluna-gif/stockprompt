# macOS 팁

## direnv — 디렉토리별 자동 venv 활성화

터미널에서 특정 디렉토리로 이동하면 Python 가상환경이 자동으로 활성화/비활성화되도록 설정한다.

### 설치

```bash
brew install direnv
```

### ~/.zshrc에 훅 추가

```bash
echo 'eval "$(direnv hook zsh)"' >> ~/.zshrc
source ~/.zshrc
```

### 프로젝트 디렉토리에 .envrc 생성

`$HOME`은 macOS가 자동으로 현재 사용자 홈 디렉토리로 치환하므로 그대로 복사해서 사용하면 된다.

```bash
echo 'source $HOME/stockprompt/.venv/bin/activate' > ~/stockprompt/.envrc
direnv allow ~/stockprompt
```

### 동작 방식

| 상황 | 결과 |
|---|---|
| `cd ~/stockprompt` | venv 자동 활성화 |
| 디렉토리 이탈 | venv 자동 비활성화 |
| 다른 터미널에서 다른 프로젝트 작업 | 영향 없음 |

> `.envrc`를 수정하면 `direnv allow` 를 다시 실행해야 한다 (보안 정책).

### 제거 방법

```bash
# .envrc 삭제
rm ~/stockprompt/.envrc

# ~/.zshrc에서 direnv 훅 줄 삭제 후
source ~/.zshrc
```
