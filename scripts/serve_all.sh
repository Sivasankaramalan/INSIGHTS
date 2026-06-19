#!/usr/bin/env bash
# INSIGHTS — Start All Dashboards
# Usage: bash INSIGHTS/scripts/serve_all.sh
#
# Starts the unified dashboard server (port 9090) and opens it.
# The unified server serves all 3 pillars from one port.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSIGHTS_BASE="$(dirname "$SCRIPT_DIR")"
PORT="${INSIGHTS_PORT:-9090}"

echo ""
echo "┌── INSIGHTS Dashboard ──────────────────────────────────────────────┐"
echo "│  Starting unified dashboard (all 3 pillars on one port)            │"
echo "└────────────────────────────────────────────────────────────────────┘"
echo ""

PYTHON="$(command -v python3 2>/dev/null || command -v python 2>/dev/null)"
if [ -z "$PYTHON" ]; then
  echo "ERROR: Python not found"
  exit 1
fi

# Kill any existing instance on the port
lsof -ti ":${PORT}" 2>/dev/null | xargs kill -9 2>/dev/null || true
sleep 0.5

echo "  Starting on http://localhost:${PORT}"
echo "  Hub:  Usage metrics | Quality (G-Eval) | Code attribution  (see /views/*.html)"
echo ""
echo "  API endpoints:"
echo "    GET  /api/metrics       — usage metrics"
echo "    GET  /api/evals         — quality scores"
echo "    GET  /api/attribution   — attribution data"
echo "    POST /api/metrics/ingest    — log a session"
echo "    POST /api/attribution/ingest — log a commit"
echo ""
echo "  Press Ctrl+C to stop."
echo ""

INSIGHTS_BASE_DIR="$INSIGHTS_BASE" \
"$PYTHON" "${INSIGHTS_BASE}/dashboard/serve.py" \
  --port "$PORT" \
  --open
