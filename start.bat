@echo off
rem Starts the MCP server and the web app in the background, opens the browser, then closes.
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto :have_venv
echo [start] First run: creating the virtual environment...
python -m venv .venv >nul 2>&1 || python -m virtualenv -q .venv
if not exist ".venv\Scripts\python.exe" goto :venv_failed
echo [start] Installing dependencies (one time, about a minute)...
".venv\Scripts\python.exe" -m pip install -q --upgrade pip
".venv\Scripts\python.exe" -m pip install -q -e .[dev]
if errorlevel 1 goto :deps_failed

:have_venv
if not exist ".env" copy /y ".env.example" ".env" >nul

rem The venv path is relative to this folder, so it needs no quotes inside for /f.
for /f "usebackq delims=" %%p in (`.venv\Scripts\python.exe -c "from concierge import config as c; print(c.settings()['web_port'])"`) do set "WEB_PORT=%%p"
for /f "usebackq delims=" %%p in (`.venv\Scripts\python.exe -c "from concierge import config as c; print(c.settings()['mcp_port'])"`) do set "MCP_PORT=%%p"
if "%WEB_PORT%"=="" goto :config_failed

set "URL=http://127.0.0.1:%WEB_PORT%"

netstat -ano | findstr /r /c:"127.0.0.1:%MCP_PORT% .*LISTENING" >nul
if errorlevel 1 (
    start "dg-sunrise-mcp" ".venv\Scripts\pythonw.exe" -m concierge.mcp_server
) else (
    echo [start] MCP server already running on port %MCP_PORT%.
)

netstat -ano | findstr /r /c:"127.0.0.1:%WEB_PORT% .*LISTENING" >nul
if errorlevel 1 (
    start "Sunrise Concierge" ".venv\Scripts\pythonw.exe" -m concierge.web
) else (
    echo [start] Web app already running on port %WEB_PORT%.
)

set /a TRIES=0
:wait_web
netstat -ano | findstr /r /c:"127.0.0.1:%WEB_PORT% .*LISTENING" >nul
if not errorlevel 1 goto :ready
set /a TRIES+=1
if %TRIES% GEQ 30 goto :not_ready
ping -n 2 127.0.0.1 >nul
goto :wait_web

:ready
start "" "%URL%"
echo.
echo  Sunrise Hostel Concierge is running.
echo    Guest app   : %URL%
echo    Staff page  : %URL%/staff
echo    MCP server  : http://127.0.0.1:%MCP_PORT%/mcp
echo    Logs        : %~dp0logs
echo  Run stop.bat to stop it.
ping -n 4 127.0.0.1 >nul
exit /b 0

:not_ready
echo [start] The web app did not start within 30 seconds. See logs\web.log and logs\web.out.log.
pause
exit /b 1

:venv_failed
echo [start] Could not create the virtual environment. Install Python 3.12 or newer.
pause
exit /b 1

:deps_failed
echo [start] Dependency install failed. See the messages above.
pause
exit /b 1

:config_failed
echo [start] Could not read config\settings.yaml.
pause
exit /b 1
