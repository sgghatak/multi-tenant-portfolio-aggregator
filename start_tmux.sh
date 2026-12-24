#!/bin/bash
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tmux kill-session -t portfolio 2>/dev/null
tmux new-session -d -s portfolio "cd \"$REPO_DIR\" && .venv/bin/python -m uvicorn api:app --host 0.0.0.0 --port 8000"
echo "Started uvicorn in tmux session portfolio"
