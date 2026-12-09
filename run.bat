@echo off
REM ===========================================================================
REM  Run the catalog builder (Windows cmd or PowerShell: .\run.bat -v)
REM  Passes every argument through to the CLI, e.g.:
REM      run.bat --demo --tag demo-20 --limit 5
REM      run.bat --tag yourtag-20 --limit 50 -v
REM ===========================================================================
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" run.py %*
    goto :done
)

echo [WARN] .venv not found - run setup.bat first for an isolated install.
where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found on PATH.
    echo         Install Python 3.9+ from https://www.python.org/downloads/
    exit /b 1
)
python run.py %*

:done
set EXITCODE=%ERRORLEVEL%
if not "%EXITCODE%"=="0" (
    echo.
    echo [exit code %EXITCODE%]
)
exit /b %EXITCODE%
