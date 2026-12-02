#!/usr/bin/env sh
# Starts the MCP server and the web app in the background and prints the URLs.
set -e
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
  echo "[start] First run: creating the virtual environment..."
  python3 -m venv .venv
  .venv/bin/python -m pip install -q --upgrade pip
  .venv/bin/python -m pip install -q -e ".[dev]"
fi
[ -f .env ] || cp .env.example .env

WEB_PORT=$(.venv/bin/python -c "from concierge import config as c; print(c.settings()['web_port'])")
MCP_PORT=$(.venv/bin/python -c "from concierge import config as c; print(c.settings()['mcp_port'])")
mkdir -p logs data

listening() { .venv/bin/python -c "import socket,sys; s=socket.socket(); sys.exit(0 if s.connect_ex(('127.0.0.1', $1))==0 else 1)"; }

if listening "$MCP_PORT"; then echo "[start] MCP server already running."; else
  nohup .venv/bin/python -m concierge.mcp_server >logs/mcp-server.out.log 2>&1 &
  echo $! > data/mcp.pid
fi
if listening "$WEB_PORT"; then echo "[start] Web app already running."; else
  nohup .venv/bin/python -m concierge.web >logs/web.out.log 2>&1 &
  echo $! > data/web.pid
fi

i=0
until listening "$WEB_PORT"; do
  i=$((i+1)); [ "$i" -ge 30 ] && { echo "[start] Web app did not start. See logs/."; exit 1; }
  sleep 1
done

echo ""
echo " Sunrise Hostel Concierge is running."
echo "   Guest app  : http://127.0.0.1:$WEB_PORT"
echo "   Staff page : http://127.0.0.1:$WEB_PORT/staff"
echo "   MCP server : http://127.0.0.1:$MCP_PORT/mcp"
echo " Run ./stop.sh to stop it."
