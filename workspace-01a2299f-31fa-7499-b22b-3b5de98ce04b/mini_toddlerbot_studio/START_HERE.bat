@echo off
title Mini-ToddlerBot MuJoCo ML Studio
cd /d "%~dp0"

echo ==============================================================
echo   Starting Mini-ToddlerBot MuJoCo ML Studio...
echo ==============================================================

:: Automatically use Miniconda "toddlerbot" env if installed, else fallback to python
if exist "%USERPROFILE%\miniconda3\envs\toddlerbot\python.exe" (
    echo [OK] Using Miniconda environment: toddlerbot
    "%USERPROFILE%\miniconda3\envs\toddlerbot\python.exe" launcher.py
) else if exist "%USERPROFILE%\anaconda3\envs\toddlerbot\python.exe" (
    echo [OK] Using Anaconda environment: toddlerbot
    "%USERPROFILE%\anaconda3\envs\toddlerbot\python.exe" launcher.py
) else (
    echo [INFO] Using system Python
    python launcher.py
)

pause
