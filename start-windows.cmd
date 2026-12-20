@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist "venv\Scripts\python.exe" (
    echo Create the project venv first. See the Windows steps in README.md.
    popd
    pause
    exit /b 1
)
set "PYTHONUTF8=1"
"venv\Scripts\python.exe" -m fireplace.web_gui %*
set "result=%errorlevel%"
popd
if not "%result%"=="0" pause
exit /b %result%
