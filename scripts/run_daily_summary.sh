#!/usr/bin/env bash
set -e

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_FILE="$REPO_DIR/data/daily_summary.log"

mkdir -p "$REPO_DIR/data"
echo "================================================================================" >> "$LOG_FILE"
echo "[$(date -u)] Starting Daily Morning Portfolio Summary..." >> "$LOG_FILE"
echo "================================================================================" >> "$LOG_FILE"

cd "$REPO_DIR"

# Execute daily summary sweep inside container (zero CAMS wait, fast valuation)
docker exec -i portfolio-aggregator-app python -u scripts/weekly_portfolio_sync.py --skip-trigger --skip-poll --daily "$@" >> "$LOG_FILE" 2>&1

echo "[$(date -u)] Daily Morning Portfolio Summary execution completed." >> "$LOG_FILE"
