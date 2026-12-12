@echo off
setlocal
cd /d "%~dp0"
title Sunday

if not exist ".venv\Scripts\python.exe" (
    echo First-time setup: creating virtual environment...
    py -3.11 -m venv .venv 2>nul || py -3.10 -m venv .venv 2>nul || py -3.12 -m venv .venv
    if errorlevel 1 (
        echo Could not create a virtual environment. Install Python 3.10 to 3.12 and try again.
        pause
        exit /b 1
    )
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

if not exist ".env" copy ".env.example" ".env" >nul

if not exist "voices\en_US-lessac-medium.onnx" (
    echo Downloading Piper voice...
    ".venv\Scripts\python.exe" -m piper.download_voices --data-dir voices en_US-lessac-medium
)

findstr /r /c:"^OPENROUTER_API_KEY=[^ ]" ".env" >nul
if errorlevel 1 (
    echo.
    echo WARNING: OPENROUTER_API_KEY is empty in .env. Sunday will start but cannot answer chat questions.
    echo Opening .env so you can paste your key. Save it, then close Notepad.
    notepad ".env"
)

echo Starting Sunday...
".venv\Scripts\python.exe" gui.py
if errorlevel 1 (
    echo.
    echo Sunday exited with an error.
    pause
)
endlocal
