# stockprompt 자동 설치 스크립트 (Windows PowerShell).
#
# 실행: .\setup.ps1
# 한 번에 처리: venv 생성 → 의존성 설치 → SQLite 스키마 초기화 → .env 템플릿 복사.
# 이미 설치된 항목은 건너뜁니다.
#
# 실행 정책 오류 시 (처음 한 번만):
#   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned

$ErrorActionPreference = "Stop"

# 스크립트 위치로 이동
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

Write-Host "stockprompt 설치 시작" -ForegroundColor Cyan
Write-Host "작업 디렉토리: $ScriptDir"
Write-Host ""

# --- 1. Python 확인 ---
$PythonBin = $null

# Windows 'py' launcher 우선 시도 (Python.org 설치 시 기본)
$pyVersions = @("3.13", "3.12", "3.11")
foreach ($ver in $pyVersions) {
    try {
        $result = & py "-$ver" --version 2>$null
        if ($LASTEXITCODE -eq 0) {
            $PythonBin = "py -$ver"
            Write-Host "✓ Python $ver 발견 (py launcher)" -ForegroundColor Green
            break
        }
    } catch {}
}

# py launcher 없으면 python 직접 시도
if (-not $PythonBin) {
    try {
        $v = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
        if ($v -in @("3.13", "3.12", "3.11")) {
            $PythonBin = "python"
            Write-Host "✓ Python $v 발견 (python)" -ForegroundColor Green
        }
    } catch {}
}

if (-not $PythonBin) {
    Write-Host "✗ Python 3.11 이상이 필요합니다." -ForegroundColor Red
    Write-Host "  https://www.python.org/downloads/ 에서 설치 (설치 시 'Add Python to PATH' 체크)"
    exit 1
}

# --- 2. 가상환경 ---
if (Test-Path ".venv") {
    Write-Host "! .venv 이미 존재 — 재사용" -ForegroundColor Yellow
} else {
    Write-Host "가상환경 생성 중..."
    Invoke-Expression "$PythonBin -m venv .venv"
    Write-Host "✓ .venv 생성" -ForegroundColor Green
}

# --- 3. 의존성 설치 ---
Write-Host "의존성 설치 중 (수 분 걸릴 수 있음)..."
& .\.venv\Scripts\pip.exe install --quiet --upgrade pip
& .\.venv\Scripts\pip.exe install --quiet -e ".[dev,viz]"
Write-Host "✓ 의존성 설치 완료" -ForegroundColor Green

# --- 4. .env 템플릿 ---
if (Test-Path ".env") {
    Write-Host "! .env 이미 존재 — 건드리지 않음" -ForegroundColor Yellow
} else {
    Copy-Item .env.example .env
    Write-Host "✓ .env 생성 (.env.example 복사) — DART_API_KEY 와 KRX_ID/PW 입력 필요" -ForegroundColor Green
}

# --- 5. SQLite 스키마 ---
Write-Host "SQLite 스키마 초기화 중..."
try {
    & .\.venv\Scripts\sp.exe db init | Out-Null
} catch {}
Write-Host "✓ DB 초기화" -ForegroundColor Green

# --- 6. 동작 확인 ---
try {
    & .\.venv\Scripts\sp.exe --help | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "✓ sp 명령어 동작 확인" -ForegroundColor Green
    } else {
        throw "sp exit code $LASTEXITCODE"
    }
} catch {
    Write-Host "✗ sp 명령어 동작 실패 — pip install 로그 확인 필요" -ForegroundColor Red
    exit 1
}

# --- 7. Claude Code skill 동기화 ---
Write-Host "Claude Code skill 동기화 중..."
try {
    & .\.venv\Scripts\sp.exe skill sync | Out-Null
} catch {}
Write-Host "✓ sp-* skill 준비됨 (Claude Code에서 자연어로 호출 가능)" -ForegroundColor Green

# --- 8. git post-merge hook (협업 시 git pull 후 자동 sync) ---
if (Test-Path ".git") {
    $hookPath = ".git/hooks/post-merge"
    # single-quoted here-string: $ 변수 expansion 없음 → bash 스크립트를 그대로 둘 수 있음
    $hookContent = @'
#!/usr/bin/env bash
# stockprompt: git pull 후 자동으로 sp skill sync 실행 (setup.ps1이 설치)
ROOT="$(git rev-parse --show-toplevel)"
if [ -x "$ROOT/.venv/Scripts/sp.exe" ]; then
    "$ROOT/.venv/Scripts/sp.exe" skill sync >/dev/null 2>&1 || true
elif [ -x "$ROOT/.venv/bin/sp" ]; then
    "$ROOT/.venv/bin/sp" skill sync >/dev/null 2>&1 || true
fi
'@
    Set-Content -Path $hookPath -Value $hookContent -Encoding UTF8
    Write-Host "✓ git post-merge hook 설치 (git pull 후 skill 자동 갱신)" -ForegroundColor Green
}

Write-Host ""
Write-Host "설치 완료!" -ForegroundColor Cyan
Write-Host ""
Write-Host "다음 단계:"
Write-Host "  1. .env 파일을 메모장으로 열고 API 키 입력:"
Write-Host "       notepad .env"
Write-Host "       - DART_API_KEY (필수): https://opendart.fss.or.kr/ 에서 무료 발급"
Write-Host "       - KRX_ID/PW (선택): https://global.krx.co.kr/ 회원가입"
Write-Host ""
Write-Host "  2. 가상환경 활성화 (PowerShell 창마다):"
Write-Host "       .\.venv\Scripts\Activate.ps1"
Write-Host ""
Write-Host "  3. 첫 데이터 받기 (삼성전자 예시):"
Write-Host "       sp fetch all 005930"
Write-Host ""
Write-Host "  4. 프롬프트 생성:"
Write-Host "       sp prompt sample 005930"
Write-Host "       sp prompt list"
Write-Host ""
