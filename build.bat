@echo off
setlocal
cd /d "%~dp0"

set "PYTHON_CMD=py -3.12"
where py >nul 2>nul
if errorlevel 1 (
    if exist "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" (
        set "PYTHON_CMD=%LOCALAPPDATA%\Programs\Python\Launcher\py.exe -3.12"
    ) else (
        set "PYTHON_CMD=python"
    )
)
%PYTHON_CMD% --version
if errorlevel 1 (
    echo Python 3.12 is required.
    exit /b 1
)

if exist "%ProgramFiles%\nodejs\node.exe" set "PATH=%ProgramFiles%\nodejs;%PATH%"
where npm >nul 2>nul
if errorlevel 1 (
    echo Node.js and npm are required to build the bundled scoreboard overlay.
    exit /b 1
)

call npm ci
if errorlevel 1 exit /b 1
call npm run build
if errorlevel 1 exit /b 1

%PYTHON_CMD% -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
%PYTHON_CMD% -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name PyramidScoreboard ^
    --distpath build\release ^
    --workpath build\pyinstaller-work ^
    --specpath build ^
    --add-data "%CD%\dist;web" ^
    --collect-submodules uvicorn ^
    --collect-submodules websockets ^
    main.py
if errorlevel 1 exit /b 1

echo.
echo Build complete: build\release\PyramidScoreboard.exe
endlocal
