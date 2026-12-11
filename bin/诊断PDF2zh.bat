@echo off
setlocal enabledelayedexpansion
title Zotero PDF2zh Doctor

rem Read-only self check: Python deps, server status, translation env,
rem plugin port, and a real 1-token call to every engine configured
rem in the Zotero plugin. doctor.py uses stdlib only (Python 3.8+).

set "PYCMD="
py -3 -c "import sys; sys.exit(0 if sys.version_info>=(3,8) else 1)" >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3"
if defined PYCMD goto :run
call :try_py "%USERPROFILE%\anaconda3\python.exe"
call :try_py "%USERPROFILE%\miniconda3\python.exe"
call :try_py "%ProgramData%\anaconda3\python.exe"
call :try_py "%ProgramData%\miniconda3\python.exe"
if defined PYCMD goto :run
for %%D in (C D E F) do (
    if not defined PYCMD call :try_py "%%D:\Program Files\Anaconda3\python.exe"
    if not defined PYCMD call :try_py "%%D:\Anaconda3\python.exe"
)
if defined PYCMD goto :run
call :try_py "python"
call :try_py "python3"
if defined PYCMD goto :run
echo [x] No Python 3.8+ found, cannot run the self check.
pause
exit /b 1

:run
%PYCMD% "%~dp0..\scripts\doctor.py" %*
echo.
pause
goto :eof

:try_py
if defined PYCMD goto :eof
if "%~1"=="" goto :eof
if not exist "%~1" goto :eof
"%~1" -c "import sys; sys.exit(0 if sys.version_info>=(3,8) else 1)" >nul 2>nul
if not errorlevel 1 set "PYCMD="%~1""
goto :eof
