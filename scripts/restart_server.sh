#!/bin/bash
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
pkill -f "uvicorn api:app"
sleep 1
cd "$REPO_DIR" || exit 1
nohup .venv/bin/python3 -m uvicorn api:app --host 0.0.0.0 --port 8000 > /tmp/uvicorn.log 2>&1 &
echo $! > /tmp/uvicorn.pid
echo "Restarted uvicorn on PID $!"
sleep 2
ps aux | grep uvicorn | grep -v grep
