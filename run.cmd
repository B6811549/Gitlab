@echo off
rem Start the Lab 04 simulator on http://127.0.0.1:5000
rem Usage:  run.cmd            (or)  run.cmd 5001
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "PORT=%~1"
if "%PORT%"=="" set "PORT=5000"

rem --- Python ---------------------------------------------------------------
rem Prefer the py launcher, then a real interpreter under %LOCALAPPDATA%.
rem The WindowsApps "python.exe" is an execution-alias stub and is skipped.
set "PYEXE="
set "PYARGS="
where py >nul 2>nul
if not errorlevel 1 (
    py -3 --version >nul 2>nul
    if not errorlevel 1 (
        set "PYEXE=py"
        set "PYARGS=-3"
    )
)
if not defined PYEXE (
    for %%v in (313 312 311 310) do (
        if not defined PYEXE (
            if exist "%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe" (
                set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe"
            )
        )
    )
)
if not defined PYEXE (
    python --version >nul 2>nul
    if not errorlevel 1 set "PYEXE=python"
)
if not defined PYEXE (
    echo Python 3.10+ was not found. Install it or add python.exe to PATH.
    exit /b 1
)

rem --- ngspice --------------------------------------------------------------
if not defined NGSPICE_BIN (
    for /f "delims=" %%i in ('where ngspice_con.exe 2^>nul') do (
        if not defined NGSPICE_BIN set "NGSPICE_BIN=%%i"
    )
    if not defined NGSPICE_BIN (
        for /f "delims=" %%i in ('dir /b /s "%LOCALAPPDATA%\ngspice\ngspice_con.exe" 2^>nul') do (
            if not defined NGSPICE_BIN set "NGSPICE_BIN=%%i"
        )
    )
)

echo Python : %PYEXE% %PYARGS%
if defined NGSPICE_BIN (
    echo ngspice: %NGSPICE_BIN%
) else (
    echo ngspice: not found - the UI will refuse to simulate
)
echo Open   : http://127.0.0.1:%PORT%/
echo.

"%PYEXE%" %PYARGS% -m flask --app app run --port %PORT% --host 127.0.0.1
