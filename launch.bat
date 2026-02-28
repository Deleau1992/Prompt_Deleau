@echo off
setlocal

REM ===== CONFIG =====
set "PROJECT_DIR=C:\ai\promptgenerator"
set "ENTRYPOINT=prompt_v1.py"
set "VENV_DIR=%PROJECT_DIR%\venv"
set "LOG_DIR=%PROJECT_DIR%\logs"
set "LOG_FILE=%LOG_DIR%\run_latest.log"
REM ==================

cd /d "%PROJECT_DIR%"

if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

echo ======================================= > "%LOG_FILE%"
echo PromptGenerator launcher started        >> "%LOG_FILE%"
echo Project: %PROJECT_DIR%                  >> "%LOG_FILE%"
echo ======================================= >> "%LOG_FILE%"

echo.
echo [1/6] Checking Python...
py --version >> "%LOG_FILE%" 2>&1
if errorlevel 1 (
  echo [ERROR] 'py' not found. >> "%LOG_FILE%"
  echo.
  echo ❌ Python launcher 'py' niet gevonden.
  echo Open "%LOG_FILE%" voor details.
  pause
  exit /b 1
)

echo [2/6] Ensuring venv...
if not exist "%VENV_DIR%\Scripts\python.exe" (
  echo Creating venv... >> "%LOG_FILE%"
  py -m venv "%VENV_DIR%" >> "%LOG_FILE%" 2>&1
  if errorlevel 1 (
    echo [ERROR] venv creation failed. >> "%LOG_FILE%"
    echo.
    echo ❌ venv aanmaken faalde. Open "%LOG_FILE%".
    pause
    exit /b 1
  )
)

echo [3/6] Activating venv...
call "%VENV_DIR%\Scripts\activate.bat" >> "%LOG_FILE%" 2>&1
if errorlevel 1 (
  echo [ERROR] venv activation failed. >> "%LOG_FILE%"
  echo.
  echo ❌ venv activeren faalde. Open "%LOG_FILE%".
  pause
  exit /b 1
)

echo [4/6] Upgrading pip...
python -m pip install --upgrade pip >> "%LOG_FILE%" 2>&1

echo [5/6] Installing requirements if present...
if exist "%PROJECT_DIR%\requirements.txt" (
  pip install -r "%PROJECT_DIR%\requirements.txt" >> "%LOG_FILE%" 2>&1
)

echo [6/6] Starting GUI: %ENTRYPOINT%
echo Starting GUI... >> "%LOG_FILE%"
python "%PROJECT_DIR%\%ENTRYPOINT%" >> "%LOG_FILE%" 2>&1

echo.
echo ✅ Klaar (script is afgesloten). Check log: "%LOG_FILE%"
pause
exit /b 0