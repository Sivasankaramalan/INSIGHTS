#!/usr/bin/env bash
# INSIGHTS — Attribution Hook Installer
# Usage: bash INSIGHTS/attribution/hooks/install_hooks.sh
#
# What it does:
#   1. Symlinks INSIGHTS/attribution/hooks/pre-push  → .git/hooks/pre-push
#   2. Symlinks INSIGHTS/attribution/hooks/pre-commit → .git/hooks/pre-commit
#   3. Adds .ai-logs/ to .gitignore if not already present
#   4. Creates INSIGHTS/attribution/data/ directory

set -euo pipefail

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"
if [ -z "$REPO_ROOT" ]; then
  echo "ERROR: Must be run from inside a git repository."
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOOKS_DIR="$SCRIPT_DIR"
GIT_HOOKS_DIR="${REPO_ROOT}/.git/hooks"
GITIGNORE="${REPO_ROOT}/.gitignore"

# Locate INSIGHTS base (two levels up from hooks/)
INSIGHTS_BASE="$(dirname "$(dirname "$HOOKS_DIR")")"
DATA_DIR="${INSIGHTS_BASE}/attribution/data"
LOG_DIR="${REPO_ROOT}/.ai-logs"

echo ""
echo "┌─ INSIGHTS — Attribution Hook Installer ───────────────────────────┐"
echo ""

install_hook() {
  local HOOK_NAME="$1"
  local HOOK_SRC="${HOOKS_DIR}/${HOOK_NAME}"
  local HOOK_DEST="${GIT_HOOKS_DIR}/${HOOK_NAME}"

  if [ ! -f "$HOOK_SRC" ]; then
    echo "  SKIP: ${HOOK_NAME} source not found at ${HOOK_SRC}"
    return
  fi

  chmod +x "$HOOK_SRC"

  if [ -L "$HOOK_DEST" ]; then
    echo "  ✓ ${HOOK_NAME} already installed (symlink exists)"
  elif [ -f "$HOOK_DEST" ]; then
    echo "  ⚠ ${HOOK_NAME} exists (not a symlink) — backing up to ${HOOK_NAME}.bak"
    mv "$HOOK_DEST" "${HOOK_DEST}.bak"
    ln -s "$HOOK_SRC" "$HOOK_DEST"
    echo "  ✓ Installed: ${HOOK_SRC} → ${HOOK_DEST}"
  else
    ln -s "$HOOK_SRC" "$HOOK_DEST"
    echo "  ✓ Installed: ${HOOK_SRC} → ${HOOK_DEST}"
  fi
}

install_hook "pre-commit"
install_hook "pre-push"

GITIGNORE_ENTRY=".ai-logs/"
if [ -f "$GITIGNORE" ] && grep -qF "$GITIGNORE_ENTRY" "$GITIGNORE"; then
  echo "  ✓ .gitignore already contains ${GITIGNORE_ENTRY}"
else
  echo "" >> "$GITIGNORE"
  echo "# INSIGHTS Attribution — local AI logs (not committed)" >> "$GITIGNORE"
  echo "$GITIGNORE_ENTRY" >> "$GITIGNORE"
  echo "  ✓ Added ${GITIGNORE_ENTRY} to .gitignore"
fi

mkdir -p "$DATA_DIR"
echo "  ✓ Created: INSIGHTS/attribution/data/"

mkdir -p "$LOG_DIR"
echo "  ✓ Created: .ai-logs/"

echo ""
echo "  Installation complete."
echo ""
echo "  How it works (fully automatic from now on):"
echo "  1. git commit  → pre-commit hook captures staged diff to .insights/ai-logs/ (read attribution/ORG_WIDE.md)"
echo "  2. git push    → pre-push runs the analyzer; trust staged logs only if INSIGHTS_ATTRIBUTION_TRUST_STAGED_LOG=1"
echo ""
echo "  Optional — override AI agent/model via env vars:"
echo "       export AI_AGENT=claude-code"
echo "       export AI_MODEL='Claude Sonnet 4.6'"
echo ""
echo "  View the attribution dashboard:"
echo "       python INSIGHTS/dashboard/serve.py --open"
echo ""
echo "└────────────────────────────────────────────────────────────────────┘"
