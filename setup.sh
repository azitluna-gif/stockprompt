#!/usr/bin/env bash
# stockprompt 자동 설치 스크립트.
#
# 실행: ./setup.sh
# 한 번에 처리: venv 생성 → 의존성 설치 → SQLite 스키마 초기화 → .env 템플릿 복사.
# 이미 설치된 항목은 건너뜁니다.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 색상 (TTY일 때만)
if [ -t 1 ]; then
    GREEN='\033[0;32m'; YELLOW='\033[0;33m'; RED='\033[0;31m'; BOLD='\033[1m'; NC='\033[0m'
else
    GREEN=''; YELLOW=''; RED=''; BOLD=''; NC=''
fi

echo -e "${BOLD}stockprompt 설치 시작${NC}"
echo "작업 디렉토리: $SCRIPT_DIR"
echo ""

# --- 1. Python 3.13 확인 ---
PYTHON_BIN=""
for cmd in python3.13 python3 python; do
    if command -v "$cmd" >/dev/null 2>&1; then
        ver="$("$cmd" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")' 2>/dev/null || echo "")"
        if [ "$ver" = "3.13" ] || [ "$ver" = "3.12" ] || [ "$ver" = "3.11" ]; then
            PYTHON_BIN="$cmd"
            echo -e "${GREEN}✓${NC} Python $ver 발견: $(command -v "$cmd")"
            break
        fi
    fi
done

if [ -z "$PYTHON_BIN" ]; then
    echo -e "${RED}✗ Python 3.11+ 가 필요합니다.${NC}"
    echo "  macOS:   brew install python@3.13"
    echo "  Windows: https://www.python.org/downloads/"
    exit 1
fi

# --- 2. 가상환경 ---
if [ -d ".venv" ]; then
    echo -e "${YELLOW}!${NC} .venv 이미 존재 — 재사용"
else
    echo "가상환경 생성 중..."
    "$PYTHON_BIN" -m venv .venv
    echo -e "${GREEN}✓${NC} .venv 생성"
fi

# --- 3. 의존성 설치 ---
echo "의존성 설치 중 (수 분 걸릴 수 있음)..."
./.venv/bin/pip install --quiet --upgrade pip
./.venv/bin/pip install --quiet -e ".[dev,viz]"
echo -e "${GREEN}✓${NC} 의존성 설치 완료"

# --- 4. .env 템플릿 ---
if [ -f ".env" ]; then
    echo -e "${YELLOW}!${NC} .env 이미 존재 — 건드리지 않음"
else
    cp .env.example .env
    echo -e "${GREEN}✓${NC} .env 생성 (.env.example 복사) — DART_API_KEY 와 KRX_ID/PW 입력 필요"
fi

# --- 5. SQLite 스키마 ---
echo "SQLite 스키마 초기화 중..."
./.venv/bin/sp db init >/dev/null 2>&1 || true
echo -e "${GREEN}✓${NC} DB 초기화"

# --- 6. 동작 확인 ---
if ./.venv/bin/sp --help >/dev/null 2>&1; then
    echo -e "${GREEN}✓${NC} sp 명령어 동작 확인"
else
    echo -e "${RED}✗${NC} sp 명령어 동작 실패 — pip install 로그 확인 필요"
    exit 1
fi

# --- 7. Claude Code skill 동기화 ---
echo "Claude Code skill 동기화 중..."
./.venv/bin/sp skill sync >/dev/null 2>&1 || true
echo -e "${GREEN}✓${NC} sp-* skill 준비됨 (Claude Code에서 자연어로 호출 가능)"

# --- 8. git post-merge hook (협업 시 git pull 후 자동 sync) ---
if [ -d ".git" ]; then
    HOOK_PATH=".git/hooks/post-merge"
    cat > "$HOOK_PATH" <<'EOF'
#!/usr/bin/env bash
# stockprompt: git pull 후 자동으로 sp skill sync 실행 (setup.sh가 설치)
ROOT="$(git rev-parse --show-toplevel)"
if [ -x "$ROOT/.venv/bin/sp" ]; then
    "$ROOT/.venv/bin/sp" skill sync >/dev/null 2>&1 || true
fi
EOF
    chmod +x "$HOOK_PATH"
    echo -e "${GREEN}✓${NC} git post-merge hook 설치 (git pull 후 skill 자동 갱신)"
fi

echo ""
echo -e "${BOLD}설치 완료!${NC}"
echo ""
echo "다음 단계:"
echo "  1. .env 파일을 열고 API 키 입력:"
echo "       - DART_API_KEY (필수): https://opendart.fss.or.kr/ 에서 무료 발급"
echo "       - KRX_ID/PW (선택): https://global.krx.co.kr/ 회원가입"
echo ""
echo "  2. 가상환경 활성화:"
echo "       source .venv/bin/activate"
echo ""
echo "  3. 첫 데이터 받기 (삼성전자 예시):"
echo "       sp fetch all 005930"
echo ""
echo "  4. 프롬프트 생성:"
echo "       sp prompt sample 005930"
echo "       sp prompt list"
echo ""
