#!/usr/bin/env sh
# Stops the web app and the MCP server started by start.sh.
cd "$(dirname "$0")"
found=0
for name in web mcp; do
  if [ -f "data/$name.pid" ]; then
    pid=$(cat "data/$name.pid")
    if kill "$pid" 2>/dev/null; then echo "[stop] Stopped $name ($pid)."; found=1; fi
    rm -f "data/$name.pid"
  fi
done
[ "$found" -eq 0 ] && echo "[stop] Nothing was running."
exit 0
