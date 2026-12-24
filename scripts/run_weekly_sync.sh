#!/usr/bin/env bash
set -e

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_FILE="$REPO_DIR/data/weekly_sync.log"

mkdir -p "$REPO_DIR/data"
echo "================================================================================" >> "$LOG_FILE"
echo "[$(date -u)] Starting Weekly Portfolio Sync..." >> "$LOG_FILE"
echo "================================================================================" >> "$LOG_FILE"

cd "$REPO_DIR"

# Execute sync script inside the running container with unbuffered stdout/stderr
docker exec -i portfolio-aggregator-app python -u scripts/weekly_portfolio_sync.py "$@" >> "$LOG_FILE" 2>&1

# Gracefully restart the web application container to immediately refresh all in-memory caches
echo "[$(date -u)] Refreshing web application container..." >> "$LOG_FILE"
docker restart portfolio-aggregator-app >> "$LOG_FILE" 2>&1

echo "[$(date -u)] Weekly Portfolio Sync execution completed." >> "$LOG_FILE"
