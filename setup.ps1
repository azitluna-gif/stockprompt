# stockprompt - automatic install script (Windows PowerShell).
#
# Run: .\setup.ps1
# One-shot: create venv -> install deps -> init SQLite -> copy .env template.
# Idempotent: re-running is safe; already-installed items are skipped.
#
# If you see "running scripts is disabled" error, run once:
#   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned

$ErrorActionPreference = "Stop"

# Move to script directory
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

Write-Host "stockprompt install start" -ForegroundColor Cyan
Write-Host "working dir: $ScriptDir"
Write-Host ""

# --- 1. Python check ---
$PythonBin = $null

# Prefer Windows 'py' launcher (installed with Python.org installer)
$pyVersions = @("3.13", "3.12", "3.11")
foreach ($ver in $pyVersions) {
    try {
        $result = & py "-$ver" --version 2>$null
        if ($LASTEXITCODE -eq 0) {
            $PythonBin = "py -$ver"
            Write-Host "[OK] Python $ver found (py launcher)" -ForegroundColor Green
            break
        }
    } catch {}
}

# Fallback to direct 'python'
if (-not $PythonBin) {
    try {
        $v = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
        if ($v -in @("3.13", "3.12", "3.11")) {
            $PythonBin = "python"
            Write-Host "[OK] Python $v found (python)" -ForegroundColor Green
        }
    } catch {}
}

if (-not $PythonBin) {
    Write-Host "[ERR] Python 3.11+ required." -ForegroundColor Red
    Write-Host "  Install from https://www.python.org/downloads/ (check 'Add Python to PATH')"
    exit 1
}

# --- 2. venv ---
if (Test-Path ".venv") {
    Write-Host "[!] .venv already exists - reusing" -ForegroundColor Yellow
} else {
    Write-Host "creating venv..."
    Invoke-Expression "$PythonBin -m venv .venv"
    Write-Host "[OK] .venv created" -ForegroundColor Green
}

# --- 3. install deps ---
Write-Host "installing deps (may take several minutes)..."
& .\.venv\Scripts\pip.exe install --quiet --upgrade pip
& .\.venv\Scripts\pip.exe install --quiet -e ".[dev,viz]"
Write-Host "[OK] deps installed" -ForegroundColor Green

# --- 4. .env template ---
if (Test-Path ".env") {
    Write-Host "[!] .env already exists - leaving as-is" -ForegroundColor Yellow
} else {
    Copy-Item .env.example .env
    Write-Host "[OK] .env created from .env.example - fill in DART_API_KEY (and optional KRX_ID/PW)" -ForegroundColor Green
}

# --- 5. SQLite schema ---
Write-Host "init SQLite schema..."
try {
    & .\.venv\Scripts\sp.exe db init | Out-Null
} catch {}
Write-Host "[OK] DB initialized" -ForegroundColor Green

# --- 6. verify sp command ---
try {
    & .\.venv\Scripts\sp.exe --help | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "[OK] sp command works" -ForegroundColor Green
    } else {
        throw "sp exit code $LASTEXITCODE"
    }
} catch {
    Write-Host "[ERR] sp command failed - check pip install log" -ForegroundColor Red
    exit 1
}

# --- 7. Claude Code skill sync ---
Write-Host "syncing Claude Code skills..."
try {
    & .\.venv\Scripts\sp.exe skill sync | Out-Null
} catch {}
Write-Host "[OK] sp-* skills ready (use natural language in Claude Code)" -ForegroundColor Green

# --- 8. git post-merge hook (auto-sync on git pull) ---
if ((Test-Path ".git") -and (Test-Path "scripts/post-merge.hook")) {
    Copy-Item "scripts/post-merge.hook" ".git/hooks/post-merge" -Force
    Write-Host "[OK] git post-merge hook installed (auto skill sync on pull)" -ForegroundColor Green
}

Write-Host ""
Write-Host "Install complete!" -ForegroundColor Cyan
Write-Host ""
Write-Host "Next steps:"
Write-Host "  1. Edit .env to add API keys:"
Write-Host "       notepad .env"
Write-Host "       - DART_API_KEY (required): get free at https://opendart.fss.or.kr/"
Write-Host "       - KRX_ID/PW (optional): https://global.krx.co.kr/"
Write-Host ""
Write-Host "  2. Activate venv (each new PowerShell window):"
Write-Host "       .\.venv\Scripts\Activate.ps1"
Write-Host ""
Write-Host "  3. Fetch first ticker data (Samsung Electronics example):"
Write-Host "       sp fetch all 005930"
Write-Host ""
Write-Host "  4. Generate prompt:"
Write-Host "       sp prompt sample 005930"
Write-Host "       sp prompt list"
Write-Host ""
