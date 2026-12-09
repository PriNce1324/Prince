@echo off
REM ===========================================================================
REM  One-time setup for Windows (cmd or PowerShell: .\setup.bat)
REM  Creates a virtual environment, installs dependencies, prepares config.yaml
REM ===========================================================================
setlocal
cd /d "%~dp0"

echo.
echo === Amazon Catalog Builder - setup ===
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found on PATH.
    echo         Install Python 3.9+ from https://www.python.org/downloads/
    echo         and tick "Add python.exe to PATH" in the installer.
    goto :fail
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating virtual environment in .venv ...
    python -m venv .venv
    if errorlevel 1 goto :fail
) else (
    echo [1/4] Virtual environment already exists, reusing it.
)

echo [2/4] Upgrading pip ...
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet

echo [3/4] Installing dependencies ...
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet
if errorlevel 1 goto :fail

REM Verify the install really worked (catches closed proxies / partial installs)
".venv\Scripts\python.exe" -c "import bs4, lxml, openpyxl, yaml, requests" >nul 2>nul
if errorlevel 1 (
    echo.
    echo [ERROR] Packages installed but do not import correctly.
    echo         Run this for details:
    echo           .venv\Scripts\python.exe -c "import bs4"
    goto :fail
)
echo installed> ".venv\.deps-installed"

if not exist "config.yaml" (
    echo [4/4] Creating config.yaml from the template ...
    copy /Y "config\config.example.yaml" "config.yaml" >nul
    echo.
    echo       ^>^>^> IMPORTANT: open config.yaml and replace CHANGE-ME-20
    echo           with your Amazon Associates tag, e.g. mytag-20
) else (
    echo [4/4] config.yaml already exists, leaving it untouched.
)

echo.
echo === Setup complete ===
echo.
echo Next steps:
echo   1. Edit config.yaml and set your affiliate_tag
echo   2. Preview the workbook without scraping:
echo        run.bat --demo --tag demo-20 --limit 5
echo   3. Start the real run:
echo        run.bat -v
echo.
goto :eof

:fail
echo.
echo [ERROR] Setup failed. See the message above.
exit /b 1
