@echo off
title YouTube Downloader Premium
echo Starting YouTube Downloader...

:: Check if the app runs successfully
python main.py

:: If it crashes (e.g., missing module), this part will catch it
if %ERRORLEVEL% neq 0 (
    echo.
    echo [ERROR] The program failed to start.
    echo It seems some required modules are missing. Installing them now...
    python -m pip install -r requirements.txt
    echo.
    echo Try starting the program again...
    python main.py
    pause
)
