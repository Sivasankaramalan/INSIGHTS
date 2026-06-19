"""
INSIGHTS — AI Code Attribution | Interceptor
=============================================
Captures exactly which lines the AI agent just wrote by running `git diff`.
Called automatically by the pre-commit hook.

Usage:
    python log_ai_changes.py --session-id <uuid> --model "Claude Sonnet 4.6"
        --agent copilot --notes "Added auth fixtures"

Output:
    <INSIGHTS_AI_LOGS_DIR>/<YYYY-MM-DD>/<session_id>.json
    Default logs dir: <repo>/.insights/ai-logs/ (see attribution/ORG_WIDE.md)
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path


def _detect_repo_root() -> Path:
    env_root = os.environ.get("INSIGHTS_REPO_ROOT")
    if env_root:
        return Path(env_root).resolve()
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, cwd=Path(__file__).parent,
        )
        if result.returncode == 0:
            return Path(result.stdout.strip())
    except FileNotFoundError:
        pass
    for parent in Path(__file__).resolve().parents:
        if (parent / ".git").exists():
            return parent
    return Path.cwd()


REPO_ROOT  = _detect_repo_root()
# Org-wide: commit session JSON under .insights/ai-logs/ (overridable)
_DEFAULT_LOGS = REPO_ROOT / ".insights" / "ai-logs"
LOGS_DIR   = Path(os.environ.get("INSIGHTS_AI_LOGS_DIR", str(_DEFAULT_LOGS)))
DATE_TODAY = datetime.now().strftime("%Y-%m-%d")


def _run_git(args: list[str]) -> str:
    result = subprocess.run(["git"] + args, cwd=REPO_ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{result.stderr.strip()}")
    return result.stdout


def _get_repo_name() -> str:
    try:
        remote = _run_git(["remote", "get-url", "origin"]).strip()
        match = re.search(r"[:/]([^/]+/[^/]+?)(?:\.git)?$", remote)
        if match:
            return match.group(1)
    except RuntimeError:
        pass
    return REPO_ROOT.name


def _get_current_branch() -> str:
    try:
        return _run_git(["rev-parse", "--abbrev-ref", "HEAD"]).strip()
    except RuntimeError:
        return "unknown"


def _get_head_sha() -> str:
    try:
        return _run_git(["rev-parse", "HEAD"]).strip()[:12]
    except RuntimeError:
        return "no-commits"


def _content_hash(lines: list[str]) -> str:
    return hashlib.sha1("\n".join(l.rstrip() for l in lines).encode()).hexdigest()[:16]


def parse_unified_diff(diff_text: str) -> list[dict]:
    files: list[dict] = []
    cur_file: dict | None = None
    cur_hunk: dict | None = None

    for raw in diff_text.splitlines():
        if raw.startswith("diff --git "):
            if cur_file is not None:
                if cur_hunk:
                    cur_hunk["content_hash"] = _content_hash(cur_hunk["lines_added"])
                    cur_file["hunks"].append(cur_hunk)
                    cur_hunk = None
                files.append(cur_file)
            cur_file = {"path": "", "is_new_file": False, "is_deleted_file": False,
                        "hunks": [], "total_lines_added": 0, "total_lines_removed": 0}
            continue
        if cur_file is None:
            continue
        if raw.startswith("+++ b/"):
            cur_file["path"] = raw[6:]
        elif raw.startswith("+++ /dev/null"):
            cur_file["is_deleted_file"] = True
        elif raw.startswith("--- /dev/null") or raw.startswith("new file mode"):
            cur_file["is_new_file"] = True
        elif raw.startswith("deleted file mode"):
            cur_file["is_deleted_file"] = True
        else:
            m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", raw)
            if m:
                if cur_hunk:
                    cur_hunk["content_hash"] = _content_hash(cur_hunk["lines_added"])
                    cur_file["hunks"].append(cur_hunk)
                cur_hunk = {"new_start": int(m.group(1)), "new_count": int(m.group(2) or 1),
                            "lines_added": [], "lines_removed": [], "content_hash": ""}
            elif cur_hunk is not None:
                if raw.startswith("+") and not raw.startswith("+++"):
                    cur_hunk["lines_added"].append(raw[1:])
                    cur_file["total_lines_added"] += 1
                elif raw.startswith("-") and not raw.startswith("---"):
                    cur_hunk["lines_removed"].append(raw[1:])
                    cur_file["total_lines_removed"] += 1

    if cur_file is not None:
        if cur_hunk:
            cur_hunk["content_hash"] = _content_hash(cur_hunk["lines_added"])
            cur_file["hunks"].append(cur_hunk)
        files.append(cur_file)
    return [f for f in files if f["path"]]


def capture_ai_changes(session_id, model, agent_name, repo, notes, diff_staged):
    diff_text = _run_git(["diff", "--cached", "HEAD"]) if diff_staged else _run_git(["diff", "HEAD"])
    if not diff_text.strip():
        diff_text = _run_git(["diff", "--cached", "HEAD"])
    if not diff_text.strip():
        print("[insights:attribution] No git diff detected.", file=sys.stderr)
        return {}
    files = parse_unified_diff(diff_text)
    if not files:
        print("[insights:attribution] Diff produced no parseable hunks.", file=sys.stderr)
        return {}
    return {
        "session_id": session_id, "timestamp": datetime.now(timezone.utc).isoformat(),
        "date": DATE_TODAY, "model": model, "agent_name": agent_name,
        "repo": repo or _get_repo_name(), "branch": _get_current_branch(),
        "base_sha": _get_head_sha(), "notes": notes,
        # Staged-snapshot: same content as the commit, so line-matching would always
        # claim 100% AI. commit_analyzer ignores this unless
        # INSIGHTS_ATTRIBUTION_TRUST_STAGED_LOG=1.
        "staged_log": True,
        "summary": {"files_changed": len(files),
                    "total_lines_added": sum(f["total_lines_added"] for f in files),
                    "total_lines_removed": sum(f["total_lines_removed"] for f in files)},
        "files": files,
    }


def write_log(record: dict, session_id: str) -> Path:
    log_dir = LOGS_DIR / DATE_TODAY
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{session_id}.json"
    log_path.write_text(json.dumps(record, indent=2))
    return log_path


def main() -> int:
    parser = argparse.ArgumentParser(description="[INSIGHTS] Log AI code changes for attribution.")
    parser.add_argument("--session-id",  default=str(uuid.uuid4()))
    parser.add_argument("--model",       default=os.environ.get("AI_MODEL", "Claude Sonnet 4.6"))
    parser.add_argument("--agent",       default=os.environ.get("AI_AGENT", "copilot"))
    parser.add_argument("--repo",        default=None)
    parser.add_argument("--notes",       default="")
    parser.add_argument("--staged-only", action="store_true")
    parser.add_argument("--dry-run",     action="store_true")
    args = parser.parse_args()

    try:
        record = capture_ai_changes(args.session_id, args.model, args.agent,
                                    args.repo, args.notes, args.staged_only)
    except RuntimeError as e:
        print(f"[insights:attribution] ERROR: {e}", file=sys.stderr)
        return 1

    if not record:
        return 0
    if args.dry_run:
        print(json.dumps(record, indent=2))
        return 0

    log_path = write_log(record, args.session_id)
    s = record["summary"]
    print(f"[insights:attribution] Session: {record['session_id']}")
    print(f"[insights:attribution] Model  : {record['model']}  Agent: {record['agent_name']}")
    print(f"[insights:attribution] Files  : {s['files_changed']}  +{s['total_lines_added']} -{s['total_lines_removed']}")
    print(f"[insights:attribution] Log    : {log_path.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
