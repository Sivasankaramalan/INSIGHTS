#!/usr/bin/env bash
# INSIGHTS — One-Command Setup
# Usage: bash INSIGHTS/scripts/setup.sh
# Run from your project root.

set -euo pipefail

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSIGHTS_BASE="$(dirname "$SCRIPT_DIR")"

echo ""
echo "┌── INSIGHTS Setup ──────────────────────────────────────────────────┐"
echo "│  Installing all INSIGHTS components for this project               │"
echo "└────────────────────────────────────────────────────────────────────┘"
echo ""

# 1. Install git hooks
echo "── Step 1: Installing git hooks ──"
bash "${INSIGHTS_BASE}/attribution/hooks/install_hooks.sh"

# 2. Create .env.insights if not present
ENV_FILE="${REPO_ROOT}/.env.insights"
if [ ! -f "$ENV_FILE" ]; then
  cat > "$ENV_FILE" << 'ENVEOF'
# INSIGHTS Environment Variables
# Copy relevant vars to your shell profile or .env file

INSIGHTS_BASE_DIR=./INSIGHTS
INSIGHTS_PROJECT_NAME=MyProject
INSIGHTS_AI_LOGS_DIR=.ai-logs
INSIGHTS_REPO_ROOT=.

AI_AGENT=copilot      # copilot | claude-code | cursor | gemini
AI_MODEL=Claude Sonnet 4.6

METRICS_PORT=9090
EVAL_THRESHOLD=0.7

# LLM Judge (for quality evaluation)
# ANTHROPIC_API_KEY=sk-ant-...
# OPENAI_API_KEY=sk-...
ENVEOF
  echo "  ✓ Created .env.insights (customize and source it)"
else
  echo "  ✓ .env.insights already exists"
fi

# 3. Add .env.insights to .gitignore
GITIGNORE="${REPO_ROOT}/.gitignore"
if [ -f "$GITIGNORE" ] && grep -qF ".env.insights" "$GITIGNORE"; then
  echo "  ✓ .gitignore already contains .env.insights"
else
  echo "" >> "$GITIGNORE"
  echo "# INSIGHTS local env" >> "$GITIGNORE"
  echo ".env.insights" >> "$GITIGNORE"
  echo "  ✓ Added .env.insights to .gitignore"
fi

# 4. Install Python deps if pip available
if command -v pip3 &>/dev/null; then
  echo ""
  echo "── Step 2: Checking Python dependencies ──"
  pip3 install -q requests 2>/dev/null && echo "  ✓ requests installed (for metrics ingest)"
  echo "  ⚠ For quality evaluation, run:"
  echo "      pip install -r INSIGHTS/quality/requirements.txt"
else
  echo "  ⚠ pip not found — install manually:"
  echo "      pip install -r INSIGHTS/quality/requirements.txt"
fi

echo ""
echo "── Setup complete! ──────────────────────────────────────────────────"
echo ""
echo "  Next steps:"
echo "  1. Edit .env.insights with your project name and API keys"
echo "  2. Start the dashboard:"
echo "       python INSIGHTS/dashboard/serve.py --open"
echo ""
echo "  Quick test:"
echo "       curl http://localhost:9090/api/health"
echo ""
