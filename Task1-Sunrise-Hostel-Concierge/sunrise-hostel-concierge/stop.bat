@echo off
rem Stops the web app and the MCP server by the ports they listen on.
setlocal enabledelayedexpansion
cd /d "%~dp0"

set "WEB_PORT=47812"
set "MCP_PORT=47813"
if exist ".venv\Scripts\python.exe" (
    for /f "usebackq delims=" %%p in (`.venv\Scripts\python.exe -c "from concierge import config as c; print(c.settings()['web_port'])"`) do set "WEB_PORT=%%p"
    for /f "usebackq delims=" %%p in (`.venv\Scripts\python.exe -c "from concierge import config as c; print(c.settings()['mcp_port'])"`) do set "MCP_PORT=%%p"
)

set FOUND=0
for %%P in (%WEB_PORT% %MCP_PORT%) do (
    for /f "tokens=5" %%i in ('netstat -ano ^| findstr /r /c:"127.0.0.1:%%P .*LISTENING"') do (
        taskkill /f /pid %%i >nul 2>&1 && (
            echo [stop] Stopped process %%i on port %%P.
            set FOUND=1
        )
    )
)

ping -n 2 127.0.0.1 >nul
set LEFT=0
for %%P in (%WEB_PORT% %MCP_PORT%) do (
    netstat -ano | findstr /r /c:"127.0.0.1:%%P .*LISTENING" >nul && set LEFT=1
)

if "!FOUND!"=="0" echo [stop] Nothing was running.
if "!LEFT!"=="1" (
    echo [stop] A port is still in use. Run stop.bat again.
    exit /b 1
)
echo [stop] Ports %WEB_PORT% and %MCP_PORT% are free.
exit /b 0
