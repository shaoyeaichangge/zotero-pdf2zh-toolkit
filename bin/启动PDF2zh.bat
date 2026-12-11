@echo off
setlocal enabledelayedexpansion
title Zotero PDF2zh Server
set "PORT=8890"

rem ==============================================================
rem  Zotero PDF2zh launcher
rem  1) picks a Python that really has flask / pypdf / toml,
rem     so a wrong "python" first on PATH cannot break startup
rem  2) locates the folder that contains server.py
rem  3) if the port is already busy, opens the monitor page instead
rem     of starting a second instance
rem  Overrides: PDF2ZH_SERVER_DIR  PDF2ZH_PYTHON
rem ==============================================================

call :resolve_server
if not defined SERVER_DIR (
    echo [x] server.py not found.
    echo     set PDF2ZH_SERVER_DIR=D:\zotero-pdf2zh\server
    echo     or put this file next to the zotero-pdf2zh folder
    goto :end
)
echo [i] Server dir: %SERVER_DIR%

netstat -ano | findstr ":%PORT%" | findstr "LISTENING" >nul 2>nul
if not errorlevel 1 (
    echo [i] Port %PORT% is already listening - server is running.
    echo [i] Opening monitor page instead of starting again.
    start "" "http://127.0.0.1:%PORT%/"
    goto :end
)

call :resolve_python
if not defined PYCMD (
    echo [x] No usable Python found ^(needs flask / pypdf / toml^).
    echo     Run this in Anaconda Prompt:
    echo         pip install flask pypdf toml packaging
    echo     Or point it to the interpreter:
    echo         set PDF2ZH_PYTHON=E:\Program Files\Anaconda3\python.exe
    goto :end
)

echo [i] Python: %PYCMD%
echo [i] Monitor: http://127.0.0.1:%PORT%/
echo [i] Keep this window open while translating.
echo.
pushd "%SERVER_DIR%"
%PYCMD% server.py --port %PORT%
set "EXITCODE=%errorlevel%"
popd
echo.
if not "%EXITCODE%"=="0" (
    echo [x] Server exited with code %EXITCODE%
    echo     Run bin\doctor.bat first, then copy this whole window
    echo     into a txt file before asking for help.
) else (
    echo [i] Server stopped.
)

:end
echo.
pause
goto :eof


rem ---------------- locate server dir ----------------
:resolve_server
set "SERVER_DIR="
if defined PDF2ZH_SERVER_DIR if exist "%PDF2ZH_SERVER_DIR%\server.py" set "SERVER_DIR=%PDF2ZH_SERVER_DIR%"
if defined SERVER_DIR goto :eof
if exist "%~dp0..\server\server.py" set "SERVER_DIR=%~dp0..\server"
if defined SERVER_DIR goto :eof
if exist "%~dp0..\..\server\server.py" set "SERVER_DIR=%~dp0..\..\server"
if defined SERVER_DIR goto :eof
for %%D in (C D E F) do (
    if not defined SERVER_DIR if exist "%%D:\zotero-pdf2zh\server\server.py" set "SERVER_DIR=%%D:\zotero-pdf2zh\server"
)
if defined SERVER_DIR goto :eof
for %%D in (C D E F) do (
    if not defined SERVER_DIR if exist "%%D:\Program Files\zotero-pdf2zh\server\server.py" set "SERVER_DIR=%%D:\Program Files\zotero-pdf2zh\server"
)
goto :eof


rem ---------------- pick interpreter ----------------
:resolve_python
set "PYCMD="
if defined PDF2ZH_PYTHON call :try_py "%PDF2ZH_PYTHON%"
if defined PYCMD goto :eof
py -3 -c "import flask,pypdf,toml" >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3"
if defined PYCMD goto :eof
call :try_py "%USERPROFILE%\anaconda3\python.exe"
call :try_py "%USERPROFILE%\miniconda3\python.exe"
call :try_py "%ProgramData%\anaconda3\python.exe"
call :try_py "%ProgramData%\miniconda3\python.exe"
if defined PYCMD goto :eof
for %%D in (C D E F) do (
    if not defined PYCMD call :try_py "%%D:\Program Files\Anaconda3\python.exe"
    if not defined PYCMD call :try_py "%%D:\Program Files\miniconda3\python.exe"
    if not defined PYCMD call :try_py "%%D:\Anaconda3\python.exe"
)
if defined PYCMD goto :eof
call :try_py "python"
call :try_py "python3"
goto :eof

:try_py
if defined PYCMD goto :eof
if "%~1"=="" goto :eof
if not exist "%~1" goto :eof
"%~1" -c "import flask,pypdf,toml" >nul 2>nul
if not errorlevel 1 set "PYCMD="%~1""
goto :eof
