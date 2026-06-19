"""
INSIGHTS — AI Code Attribution | Commit Analyzer
=================================================
Two modes:

  --pre-push  (called by the local git pre-push hook)
  --ci        (called by GitHub Actions ai-attribution.yml)
  --report    (print latest attribution report)

Usage:
    python commit_analyzer.py --pre-push
    python commit_analyzer.py --ci
    python commit_analyzer.py --ci --base HEAD~2 --head HEAD
    python commit_analyzer.py --report
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from git_utils import (
    get_head_sha, get_commit_author, get_current_branch,
    get_commit_message, get_diff, get_pushed_files,
    parse_unified_diff, match_ai_lines, get_hybrid_floor, REPO_ROOT,
)

# ── Paths ──────────────────────────────────────────────────────────────────────
# Session logs: default <host-repo>/.insights/ai-logs/ (committable, CI-visible)
_DEFAULT_AI_LOGS = REPO_ROOT / ".insights" / "ai-logs"
AI_LOGS_DIR = Path(os.environ.get("INSIGHTS_AI_LOGS_DIR", str(_DEFAULT_AI_LOGS)))
_LEGACY_AI_LOGS = REPO_ROOT / ".ai-logs"

# Data dir: INSIGHTS/attribution/data/ wherever INSIGHTS lives (local dashboard mirror)
_INSIGHTS_BASE = Path(os.environ.get("INSIGHTS_BASE_DIR",
                      str(Path(__file__).resolve().parent.parent.parent)))
DATA_DIR = _INSIGHTS_BASE / "attribution" / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
# Authoritative committed records: <host-repo>/.insights/attribution/records/
REPO_ATTRIBUTION_DIR = Path(os.environ.get(
    "INSIGHTS_ATTRIBUTION_RECORDS_DIR", str(REPO_ROOT / ".insights" / "attribution" / "records")))

# Versioning: every `attribution_*.json` should include this + `attribution_methodology` for audit.
ATTRIBUTION_SCHEMA_VERSION = "1.0.0"
_TOOL_NAME = "commit_analyzer"


def _tool_version() -> str:
    v = os.environ.get("INSIGHTS_ATTRIBUTION_TOOL_VERSION", "").strip()
    return v if v else ATTRIBUTION_SCHEMA_VERSION


def build_attribution_methodology(mode: str) -> dict:
    """
    Reproducibility metadata: how the numbers were produced (env + matcher + policy).
    Written into every saved attribution record.
    """
    trust = os.environ.get("INSIGHTS_ATTRIBUTION_TRUST_STAGED_LOG", "1").strip() == "1"
    floor = get_hybrid_floor()
    log_dir = str(AI_LOGS_DIR)
    leg = str(_LEGACY_AI_LOGS)
    hybrid_raw = os.environ.get("INSIGHTS_ATTRIBUTION_HYBRID_FLOOR", "").strip()
    how = (
        f"INSIGHTS attribution record schema {ATTRIBUTION_SCHEMA_VERSION} ({_TOOL_NAME} {_tool_version()}). "
        f"Analysis mode: {mode}. "
        f"The Git unified diff of the commit is compared to per-session JSON under {log_dir} "
        f"and, when paths differ, legacy {leg}. "
        f"TRUST_STAGED_LOG is {'1 (on)' if trust else '0 (off)'}; when on, pre-commit session snapshots join line matching. "
        "For each added line: exact or trivial (whitespace + casefold) match to an AI log line → AI-committed; "
        f"else if best SequenceMatcher ratio to any AI +line ≥ {floor} → AI-modified (hybrid); else human. "
        "Discarded and deletion lines per git_utils rules. "
        f"hybrid_floor default 0.55, override with INSIGHTS_ATTRIBUTION_HYBRID_FLOOR (current effective: {floor}, env raw: {hybrid_raw!r} or default). "
        "Overall file/repo AI % uses hybrid at half weight. This is a heuristic for trends and team norms, not legal forensics."
    )
    return {
        "how_calculated": how,
        "tool": {"name": _TOOL_NAME, "version": _tool_version()},
        "matcher": {
            "id": "trivial_plus_hybrid_similarity",
            "hybrid_similarity_floor": floor,
        },
        "session_policy": {
            "trust_staged_log": trust,
        },
        "env_at_analysis": {
            "INSIGHTS_ATTRIBUTION_TRUST_STAGED_LOG": os.environ.get("INSIGHTS_ATTRIBUTION_TRUST_STAGED_LOG", "1"),
            "INSIGHTS_ATTRIBUTION_HYBRID_FLOOR": hybrid_raw or None,
            "INSIGHTS_AI_LOGS_DIR": log_dir,
            "INSIGHTS_ATTRIBUTION_RECORDS_DIR": str(REPO_ATTRIBUTION_DIR),
            "INSIGHTS_BASE_DIR": str(_INSIGHTS_BASE),
            "INSIGHTS_REPO_ROOT": os.environ.get("INSIGHTS_REPO_ROOT", str(REPO_ROOT)),
        },
        "run": {
            "analysis_mode": mode,
        },
    }


def attach_methodology_top_level(record: dict, mode: str) -> None:
    record["attribution_schema_version"] = ATTRIBUTION_SCHEMA_VERSION
    record["attribution_methodology"] = build_attribution_methodology(mode)


# ── Load AI logs ───────────────────────────────────────────────────────────────

def _load_logs_from_dir(base: Path, since_date: str | None) -> list[dict]:
    logs = []
    if not base.exists():
        return logs
    for date_dir in sorted(base.iterdir()):
        if not date_dir.is_dir():
            continue
        if since_date and date_dir.name < since_date:
            continue
        for log_file in date_dir.glob("*.json"):
            try:
                logs.append(json.loads(log_file.read_text()))
            except (json.JSONDecodeError, OSError):
                pass
    return logs


def _session_trusted_for_line_matching(r: dict) -> bool:
    """
    pre-commit `log_ai_changes` dumps the *entire* staged diff. That snapshot always
    matches the commit, so classifying "AI" by line match would mark human-written
    work as 100% AI. Sessions with staged_log=True (or missing, legacy) are
    ignored unless INSIGHTS_ATTRIBUTION_TRUST_STAGED_LOG=1. A record with
    staged_log=False can represent proven agent-only captures (optional future use).
    """
    if r.get("staged_log") is False:
        return True
    # Default 1: use session logs for line-matching (see match_ai_lines trivial vs hybrid).
    # Set to 0 to ignore staged snapshots and classify all +lines as human.
    return os.environ.get("INSIGHTS_ATTRIBUTION_TRUST_STAGED_LOG", "1").strip() == "1"


def load_ai_logs(since_date: str | None = None) -> list[dict]:
    """Merge session logs from INSIGHTS_AI_LOGS_DIR and legacy .ai-logs if present."""
    logs = _load_logs_from_dir(AI_LOGS_DIR, since_date)
    if _LEGACY_AI_LOGS.resolve() != AI_LOGS_DIR.resolve():
        logs.extend(_load_logs_from_dir(_LEGACY_AI_LOGS, since_date))
    return [r for r in logs if _session_trusted_for_line_matching(r)]


def build_ai_file_index(logs: list[dict]) -> dict[str, list[dict]]:
    index: dict[str, list[dict]] = {}
    for log in logs:
        for f in log.get("files", []):
            path = f.get("path", "")
            if path:
                index.setdefault(path, []).append(f)
    return index


# ── Attribution record builder ─────────────────────────────────────────────────

def build_attribution_record(committed_files, ai_file_index, sha, branch,
                              author_name, author_email, commit_message, mode) -> dict:
    per_file = []
    total_ai_committed = total_ai_modified = total_human_added = 0
    total_ai_deleted = total_human_deleted = total_ai_discarded = 0

    for cf in committed_files:
        path = cf.get("path", "")
        ai_logs_for_file = ai_file_index.get(path, [])

        if ai_logs_for_file:
            match = match_ai_lines(cf, ai_logs_for_file)
        else:
            total_added = cf.get("total_lines_added", 0)
            total_deleted = cf.get("total_lines_removed", 0)
            match = {
                "ai_committed": 0, "ai_modified": 0, "human_added": total_added,
                "ai_deleted": 0, "human_deleted": total_deleted, "ai_discarded": 0,
                "total_added": total_added, "total_deleted": total_deleted, "ai_pct": 0.0,
                "ai_lines": 0, "hybrid_lines": 0, "human_lines": total_added,
                "total_lines_committed": total_added,
            }

        total_ai_committed  += match["ai_committed"]
        total_ai_modified   += match["ai_modified"]
        total_human_added   += match["human_added"]
        total_ai_deleted    += match["ai_deleted"]
        total_human_deleted += match["human_deleted"]
        total_ai_discarded  += match["ai_discarded"]

        per_file.append({
            "path": path, "is_new_file": cf.get("is_new_file", False),
            "ai_committed": match["ai_committed"], "ai_modified": match["ai_modified"],
            "human_added": match["human_added"], "ai_deleted": match["ai_deleted"],
            "human_deleted": match["human_deleted"], "ai_discarded": match["ai_discarded"],
            "total_added": match["total_added"], "total_deleted": match["total_deleted"],
            "ai_pct": match["ai_pct"], "tracked": bool(ai_logs_for_file),
            "ai_lines": match["ai_lines"], "hybrid_lines": match["hybrid_lines"],
            "human_lines": match["human_lines"],
            "total_lines_committed": match["total_lines_committed"],
        })

    total_committed = total_ai_committed + total_ai_modified + total_human_added
    overall_ai_pct = round(
        (total_ai_committed + total_ai_modified * 0.5) / total_committed * 100, 1
    ) if total_committed > 0 else 0.0

    out = {
        "commit_sha": sha, "timestamp": datetime.now(timezone.utc).isoformat(),
        "date": datetime.now().strftime("%Y-%m-%d"), "branch": branch,
        "commit_message": commit_message,
        "author": {"name": author_name, "email": author_email},
        "analysis_mode": mode,
        "summary": {
            "total_files": len(per_file),
            "ai_committed": total_ai_committed, "ai_modified": total_ai_modified,
            "human_added": total_human_added, "ai_deleted": total_ai_deleted,
            "human_deleted": total_human_deleted, "ai_discarded": total_ai_discarded,
            "total_lines_added": total_committed,
            "total_lines_deleted": total_ai_deleted + total_human_deleted,
            "overall_ai_pct": overall_ai_pct,
            "total_lines_committed": total_committed,
            "ai_lines": total_ai_committed, "hybrid_lines": total_ai_modified,
            "human_lines": total_human_added,
        },
        "files": per_file,
    }
    attach_methodology_top_level(out, mode)
    return out


# ── Output helpers ─────────────────────────────────────────────────────────────

def save_record(record: dict) -> Path:
    """Write primary to repo .insights/ (git-backed) and mirror to INSIGHTS/ for local tools."""
    sha = record["commit_sha"]
    name = f"attribution_{sha}.json"
    text = json.dumps(record, indent=2)
    REPO_ATTRIBUTION_DIR.mkdir(parents=True, exist_ok=True)
    out = REPO_ATTRIBUTION_DIR / name
    out.write_text(text)
    mirror = DATA_DIR / name
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    mirror.write_text(text)
    return out


def print_summary_table(record: dict):
    s = record["summary"]
    print()
    print("┌─────────────────────────────────────────────────────────────────┐")
    print(f"│  INSIGHTS Attribution — commit {record['commit_sha']:<8}                    │")
    print("├────────────────────────────────┬───────────┬──────────┬─────────┤")
    print("│ File                           │ AI lines  │ Human    │ AI %    │")
    print("├────────────────────────────────┼───────────┼──────────┼─────────┤")
    for f in sorted(record["files"], key=lambda x: -x["ai_pct"]):
        name = f["path"][-30:].ljust(30)
        flag = "?" if not f["tracked"] else " "
        ai   = str(f.get("ai_committed", 0) + f.get("ai_modified", 0)).rjust(5)
        hum  = str(f.get("human_added", 0)).rjust(6)
        pct  = f"{f['ai_pct']:.0f}%".rjust(5)
        print(f"│ {flag}{name} │ {ai}     │ {hum}   │ {pct}   │")
    print("├────────────────────────────────┼───────────┼──────────┼─────────┤")
    ai_total  = s.get("ai_committed", 0) + s.get("ai_modified", 0)
    hum_total = s.get("human_added", 0)
    print(f"│ TOTAL                          │ {str(ai_total).rjust(5)}     │ {str(hum_total).rjust(6)}   │ {str(s['overall_ai_pct']).rjust(4)}%   │")
    print("└────────────────────────────────┴───────────┴──────────┴─────────┘")
    print(f"  Mode: {record['analysis_mode']}  |  Author: {record['author']['name']}")
    print()


def _all_report_paths():
    a = list(REPO_ATTRIBUTION_DIR.glob("attribution_*.json")) if REPO_ATTRIBUTION_DIR.exists() else []
    b = list(DATA_DIR.glob("attribution_*.json"))
    return sorted(a + b, key=lambda p: p.stat().st_mtime)


def print_latest_report():
    reports = _all_report_paths()
    if not reports:
        print("[insights:attribution] No reports found in", REPO_ATTRIBUTION_DIR, "or", DATA_DIR)
        return
    data = json.loads(reports[-1].read_text())
    print_summary_table(data)
    print(f"  Full report: {reports[-1]}")


# ── Main modes ─────────────────────────────────────────────────────────────────

def run_pre_push() -> int:
    print("[insights:attribution] Running pre-push attribution analysis...")
    sha = get_head_sha()
    branch = get_current_branch()
    author_name, author_email = get_commit_author()
    msg = get_commit_message()
    diff_text = get_diff("HEAD~1", "HEAD")
    if not diff_text.strip():
        print("[insights:attribution] Nothing to diff — skipping.")
        return 0
    committed_files = parse_unified_diff(diff_text)
    if not committed_files:
        print("[insights:attribution] No parseable hunks — skipping.")
        return 0
    ai_logs  = load_ai_logs()
    ai_index = build_ai_file_index(ai_logs)
    mode     = "pre-push" if ai_logs else "pre-push-no-logs"
    record = build_attribution_record(committed_files, ai_index, sha, branch,
                                      author_name, author_email, msg, mode)
    out = save_record(record)
    print_summary_table(record)
    print(f"[insights:attribution] Saved → {out.relative_to(REPO_ROOT)}")
    return 0


def run_ci(base: str, head: str) -> int:
    print(f"[insights:attribution] CI mode: diffing {base}..{head}")
    sha = get_head_sha()
    branch = get_current_branch()
    author_name, author_email = get_commit_author()
    msg = get_commit_message()
    existing = REPO_ATTRIBUTION_DIR / f"attribution_{sha}.json"
    if not existing.is_file():
        existing = DATA_DIR / f"attribution_{sha}.json"
    if existing.exists():
        print(f"[insights:attribution] Pre-push record found for {sha} — enriching.")
        record = json.loads(existing.read_text())
        record["analysis_mode"] = "ci-confirmed"
        record["timestamp"] = datetime.now(timezone.utc).isoformat()
        attach_methodology_top_level(record, "ci-confirmed")
        save_record(record)
        print_summary_table(record)
        return 0
    diff_text = get_diff(base, head)
    if not diff_text.strip():
        print("[insights:attribution] No diff detected.")
        return 0
    committed_files = parse_unified_diff(diff_text)
    ai_logs  = load_ai_logs()
    ai_index = build_ai_file_index(ai_logs)
    mode     = "ci" if ai_logs else "ci-heuristic"
    record = build_attribution_record(committed_files, ai_index, sha, branch,
                                      author_name, author_email, msg, mode)
    out = save_record(record)
    print_summary_table(record)
    try:
        rel = out.relative_to(REPO_ROOT)
    except ValueError:
        rel = out
    print(f"[insights:attribution] Saved → {rel}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="[INSIGHTS] AI vs human code attribution.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--pre-push", action="store_true")
    group.add_argument("--ci",       action="store_true")
    group.add_argument("--report",   action="store_true")
    parser.add_argument("--base", default="HEAD~1")
    parser.add_argument("--head", default="HEAD")
    args = parser.parse_args()

    if args.report:
        print_latest_report()
        return 0
    elif args.pre_push:
        return run_pre_push()
    elif args.ci:
        return run_ci(args.base, args.head)
    return 0


if __name__ == "__main__":
    sys.exit(main())
