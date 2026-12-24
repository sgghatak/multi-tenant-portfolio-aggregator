#!/usr/bin/env bash
set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$DIR"

export PATH="$HOME/.local/bin:$PATH"

echo "=========================================================="
echo "🚀 Starting GenAI Portfolio Intelligence Dashboard"
echo "=========================================================="

# Check virtual environment
if [ ! -d ".venv" ]; then
    echo "Creating Python virtual environment..."
    uv venv --python 3.12
    uv pip install -r requirements.txt fastapi "uvicorn[standard]"
fi

# Build frontend if dist doesn't exist
if [ ! -d "frontend/dist" ]; then
    echo "Building React frontend..."
    cd frontend
    npm run build
    cd ..
fi

echo "Starting FastAPI + React Unified Server on http://0.0.0.0:8000"
echo "If connected via VS Code Remote SSH, open http://localhost:8000 in your browser."
echo "=========================================================="

exec .venv/bin/python -m uvicorn api:app --host 0.0.0.0 --port 8000 --reload
