@echo off
setlocal EnableDelayedExpansion

:: ──────────────────────────────────────────────────
::  val.cmd - Stock Valuation Report Generator
::
::  Usage:
::    val 000660              (SK Hynix)
::    val 005930              (Samsung Electronics)
::    val 000660 -o D:\out.md (custom output path)
:: ──────────────────────────────────────────────────

:: -- Config --
set "PROJECT_ROOT=%~dp0"
:: Remove trailing backslash if exists
if "%PROJECT_ROOT:~-1%"=="\" set "PROJECT_ROOT=%PROJECT_ROOT:~0,-1%"
set "VENV_PYTHON=%PROJECT_ROOT%\.venv\Scripts\python.exe"
set "SP_CMD=%PROJECT_ROOT%\.venv\Scripts\sp.exe"
set "REPORT_SCRIPT=%PROJECT_ROOT%\scripts\generate_report.py"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

if "%~1"=="" (
    "%VENV_PYTHON%" "%PROJECT_ROOT%\scripts\interactive_val.py"
    exit /b 0
) else (
    set "TICKER=%~1"
)

:: -- Validate 6-digit ticker --
echo !TICKER!| findstr /r "^[0-9][0-9][0-9][0-9][0-9][0-9]$" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Ticker must be 6 digits: !TICKER!
    pause
    exit /b 1
)



:: -- Check venv --
if not exist "%VENV_PYTHON%" (
    echo [ERROR] Virtual env not found: %VENV_PYTHON%
    echo         Check PROJECT_ROOT: %PROJECT_ROOT%
    pause
    exit /b 1
)

:: -- Output path --
set "OUTPUT_ARG="
if "%~2"=="-o" if not "%~3"=="" (
    set "OUTPUT_ARG=--output %~3"
)

echo.
echo ========================================================
echo  [val] Valuation Report Generator
echo  Ticker: !TICKER!
echo ========================================================
echo.

:: -- Step 1: Fetch data (sp fetch all) --
echo [1/2] Fetching data... (sp fetch all !TICKER!)
echo.
"%SP_CMD%" fetch all !TICKER!

if errorlevel 1 (
    echo.
    echo [WARN] Some fetch errors. Attempting report with cached data...
    echo.
)

:: -- Step 2: Generate report --
echo.
echo [2/2] Generating valuation report...
echo.

"%VENV_PYTHON%" "%REPORT_SCRIPT%" !TICKER! %OUTPUT_ARG%

if errorlevel 1 (
    echo.
    echo [ERROR] Report generation failed.
    pause
    exit /b 1
)

:: -- Step 3: Find and open the report --
set "REPORT_DIR=%PROJECT_ROOT%\reports"
set "FOUND_FILE="

for /f "delims=" %%F in ('dir /b /o-d "%REPORT_DIR%\*!TICKER!*.md" 2^>nul') do (
    if not defined FOUND_FILE (
        set "FOUND_FILE=%REPORT_DIR%\%%F"
    )
)

:: Override with -o path if specified
if not "%~3"=="" (
    set "FOUND_FILE=%~3"
)

if defined FOUND_FILE (
    echo.
    echo ========================================================
    echo  DONE!
    echo  Report: !FOUND_FILE!
    echo ========================================================
    echo.
    echo Opening in Notepad...
    start "" notepad "!FOUND_FILE!"
) else (
    echo.
    echo DONE! Check the reports folder: %REPORT_DIR%
    pause
)

endlocal

