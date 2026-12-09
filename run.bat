@echo off
REM ===========================================================================
REM  Run the catalog builder (Windows cmd or PowerShell: .\run.bat -v)
REM  Passes every argument through to the CLI, e.g.:
REM      run.bat --demo --tag demo-20 --limit 5
REM      run.bat --tag yourtag-20 --limit 50 -v
REM
REM  Self-healing: if the virtualenv or its packages are missing, this script
REM  creates/installs them automatically, so "No module named 'bs4'" cannot
REM  happen when you launch through run.bat.
REM ===========================================================================
setlocal
cd /d "%~dp0"

REM ---- 1. Which Python? Prefer the project virtualenv. ----------------------
set "PY=.venv\Scripts\python.exe"

if not exist "%PY%" (
    echo [setup] First run - creating the virtualenv ...
    where python >nul 2>nul
    if errorlevel 1 (
        echo.
        echo [ERROR] Python was not found on PATH.
        echo         Install Python 3.9+ from https://www.python.org/downloads/
        echo         and tick "Add python.exe to PATH" in the installer.
        exit /b 1
    )
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Could not create .venv - see the message above.
        exit /b 1
    )
)

REM ---- 2. Are the dependencies actually installed? -------------------------
REM A marker file records a successful install; if it is missing (fresh
REM extract, or a previous failure) we install once before running.
set "READY=.venv\.deps-installed"
if not exist "%READY%" (
    echo [setup] Installing dependencies - this runs once ...
    "%PY%" -m pip install --upgrade pip --quiet
    "%PY%" -m pip install -r requirements.txt --quiet
    if errorlevel 1 (
        echo.
        echo [ERROR] Dependency install failed. Check your internet connection
        echo         or proxy, then run setup.bat for the verbose output.
        exit /b 1
    )
    echo installed> "%READY%"
)

REM ---- 3. Run. ------------------------------------------------------------
"%PY%" run.py %*
set EXITCODE=%ERRORLEVEL%

REM A dependency problem shows up as exit code 3 from the CLI's import guard;
REM clear the marker so the next run repairs the environment automatically.
if "%EXITCODE%"=="3" (
    if exist "%READY%" del "%READY%" >nul 2>nul
    echo.
    echo [setup] Python packages look incomplete - run run.bat again to reinstall.
)

if not "%EXITCODE%"=="0" (
    echo.
    echo [exit code %EXITCODE%]
)
exit /b %EXITCODE%
