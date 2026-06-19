#!/usr/bin/env python3
"""
INSIGHTS — thin attribution agent (orchestration only)
Delegates to log_ai_changes.py and commit_analyzer.py; does not duplicate diff logic.

  stage    — git add <repo>/.insights (org-wide committable telemetry)
  log      — forward args to log_ai_changes.py
  analyze  — forward args to commit_analyzer.py (e.g. --pre-push, --ci --base HEAD~1 --head HEAD)

From host repo root (where .git lives):
  python INSIGHTS/attribution/agent/run.py stage
  python INSIGHTS/attribution/agent/run.py analyze --ci --base HEAD~1 --head HEAD

Set INSIGHTS_REPO_ROOT to the host repository root if cwd is not the repo.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

_SCRIPT = Path(__file__).resolve()
INSIGHTS_BASE = _SCRIPT.parent.parent.parent
_ANALYZER = INSIGHTS_BASE / "attribution" / "analyzer" / "commit_analyzer.py"
_LOG = INSIGHTS_BASE / "attribution" / "interceptor" / "log_ai_changes.py"
_PYTHON = sys.executable


def _host_repo() -> Path:
    env = os.environ.get("INSIGHTS_REPO_ROOT", "").strip()
    if env:
        return Path(env).resolve()
    r = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True, text=True, cwd=os.getcwd(), check=False,
    )
    if r.returncode == 0 and r.stdout.strip():
        return Path(r.stdout.strip()).resolve()
    return Path.cwd().resolve()


def _env() -> dict:
    e = dict(os.environ)
    e.setdefault("INSIGHTS_BASE_DIR", str(INSIGHTS_BASE))
    e.setdefault("INSIGHTS_REPO_ROOT", str(_host_repo()))
    return e


def cmd_stage() -> int:
    repo = _host_repo()
    mark = repo / ".insights"
    if not mark.is_dir():
        print(f"[insights-agent] No {mark} — nothing to stage.")
        return 0
    r = subprocess.run(["git", "add", str(mark)], cwd=repo, env=_env())
    return r.returncode


def cmd_log(argv: list[str]) -> int:
    r = subprocess.run([_PYTHON, str(_LOG), *argv], env=_env())
    return r.returncode


def cmd_analyze(argv: list[str]) -> int:
    r = subprocess.run([_PYTHON, str(_ANALYZER), *argv], env=_env())
    return r.returncode


def _usage() -> int:
    print(__doc__ or "", file=sys.stderr)
    return 1


def main() -> int:
    argv = sys.argv[1:]
    if not argv:
        return _usage()
    c = argv[0]
    rest = argv[1:]
    if c in ("-h", "--help"):
        return _usage()
    if c == "stage":
        return cmd_stage()
    if c == "log":
        return cmd_log(rest)
    if c == "analyze":
        return cmd_analyze(rest)
    print(f"[insights-agent] Unknown command: {c}", file=sys.stderr)
    return _usage()


if __name__ == "__main__":
    raise SystemExit(main())
