"""
INSIGHTS — AI Code Attribution | Git Utilities
================================================
Shared helpers used by commit_analyzer.py and the CI workflow.
No external dependencies — stdlib only.

REPO_ROOT is auto-detected from the git repo that INSIGHTS is installed in,
or can be overridden via the INSIGHTS_REPO_ROOT environment variable.
"""

import difflib
import hashlib
import os
import re
import subprocess
from pathlib import Path

# After whitespace/case fold, if equal → count as AI-commited (trivial user edit on AI line).
# If not equal but high similarity → AI modified (user changed logic/wording of an AI line).
# Below → human.
_DEFAULT_SIM_HYBRID_FLOOR: float = 0.55


def get_hybrid_floor() -> float:
    """
    Return the SequenceMatcher ratio floor for classifying a line as AI modified (hybrid).
    Override with INSIGHTS_ATTRIBUTION_HYBRID_FLOOR (e.g. 0.55, 0.6).
    """
    raw = os.environ.get("INSIGHTS_ATTRIBUTION_HYBRID_FLOOR", "").strip()
    if not raw:
        return _DEFAULT_SIM_HYBRID_FLOOR
    try:
        v = float(raw)
        if 0.0 <= v <= 1.0:
            return v
    except ValueError:
        pass
    return _DEFAULT_SIM_HYBRID_FLOOR


def _detect_repo_root() -> Path:
    """Auto-detect the git repo root, or fall back to INSIGHTS_REPO_ROOT env var."""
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
    # Final fallback: walk up until we find a .git dir
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / ".git").exists():
            return parent
    return here.parent.parent.parent.parent  # INSIGHTS/attribution/analyzer → INSIGHTS/../


REPO_ROOT = _detect_repo_root()


def run_git(args: list[str], cwd: Path | None = None) -> str:
    """Run a git command.  Returns stdout.  Raises RuntimeError on failure."""
    result = subprocess.run(
        ["git"] + args,
        cwd=cwd or REPO_ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{result.stderr.strip()}")
    return result.stdout


def get_head_sha(short: bool = True) -> str:
    args = ["rev-parse"] + (["--short"] if short else []) + ["HEAD"]
    try:
        return run_git(args).strip()
    except RuntimeError:
        return "no-commits"


def get_commit_author() -> tuple[str, str]:
    """Return (name, email) of the HEAD commit author."""
    try:
        name  = run_git(["log", "-1", "--format=%an"]).strip()
        email = run_git(["log", "-1", "--format=%ae"]).strip()
        return name, email
    except RuntimeError:
        return "unknown", "unknown"


def get_current_branch() -> str:
    try:
        return run_git(["rev-parse", "--abbrev-ref", "HEAD"]).strip()
    except RuntimeError:
        return "unknown"


def get_commit_message() -> str:
    try:
        return run_git(["log", "-1", "--format=%s"]).strip()
    except RuntimeError:
        return ""


def get_diff(base: str = "HEAD~1", head: str = "HEAD") -> str:
    """
    Return the unified diff between two git refs.
    Falls back to diffing all tracked files vs the index when only one commit exists.
    """
    try:
        return run_git(["diff", base, head])
    except RuntimeError:
        try:
            empty = run_git(["hash-object", "-t", "tree", "/dev/null"]).strip()
            return run_git(["diff", empty, "HEAD"])
        except RuntimeError:
            return ""


def get_pushed_files(base: str = "HEAD~1", head: str = "HEAD") -> list[str]:
    """Return the list of files changed between two refs."""
    try:
        out = run_git(["diff", "--name-only", base, head])
        return [f.strip() for f in out.splitlines() if f.strip()]
    except RuntimeError:
        return []


def _norm_trivial(s: str) -> str:
    """Collapse inner whitespace, strip, casefold — 'same' code after trivial edits only."""
    return re.sub(r"\s+", " ", s.strip()).casefold()


def content_hash(lines: list[str]) -> str:
    """Deterministic hash of a set of lines (for fuzzy matching)."""
    joined = "\n".join(l.rstrip() for l in lines)
    return hashlib.sha1(joined.encode()).hexdigest()[:16]


def parse_unified_diff(diff_text: str) -> list[dict]:
    """
    Parse a unified diff string into per-file hunk records.

    Returns a list of dicts:
    {
        "path": str,
        "is_new_file": bool,
        "is_deleted_file": bool,
        "hunks": [{"new_start", "new_count", "lines_added", "lines_removed", "content_hash"}],
        "total_lines_added": int,
        "total_lines_removed": int,
    }
    """
    files: list[dict] = []
    current_file: dict | None = None
    current_hunk: dict | None = None

    def _flush_hunk():
        nonlocal current_hunk
        if current_hunk and current_file is not None:
            current_hunk["content_hash"] = content_hash(current_hunk["lines_added"])
            current_file["hunks"].append(current_hunk)
            current_hunk = None

    def _flush_file():
        nonlocal current_file
        _flush_hunk()
        if current_file is not None:
            if current_file["path"]:
                files.append(current_file)
            current_file = None

    for raw in diff_text.splitlines():
        if raw.startswith("diff --git "):
            _flush_file()
            current_file = {
                "path": "", "is_new_file": False, "is_deleted_file": False,
                "hunks": [], "total_lines_added": 0, "total_lines_removed": 0,
            }
        elif current_file is None:
            continue
        elif raw.startswith("+++ b/"):
            current_file["path"] = raw[6:]
        elif raw.startswith("+++ /dev/null"):
            current_file["is_deleted_file"] = True
        elif raw.startswith("--- /dev/null"):
            current_file["is_new_file"] = True
        elif raw.startswith("new file mode"):
            current_file["is_new_file"] = True
        elif raw.startswith("deleted file mode"):
            current_file["is_deleted_file"] = True
        else:
            m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", raw)
            if m:
                _flush_hunk()
                current_hunk = {
                    "new_start": int(m.group(1)),
                    "new_count": int(m.group(2) or 1),
                    "lines_added": [], "lines_removed": [], "content_hash": "",
                }
            elif current_hunk is not None:
                if raw.startswith("+") and not raw.startswith("+++"):
                    current_hunk["lines_added"].append(raw[1:])
                    current_file["total_lines_added"] += 1
                elif raw.startswith("-") and not raw.startswith("---"):
                    current_hunk["lines_removed"].append(raw[1:])
                    current_file["total_lines_removed"] += 1

    _flush_file()
    return files


def match_ai_lines(
    committed_file: dict,
    ai_log_files: list[dict],
) -> dict:
    """
    Compare a committed file's diff hunks against all AI-log entries for that path.

    Classification of added (+) lines:
      - "ai_committed" : line matches an AI log line, or the same after trivial edits only
        (whitespace + casefold) — e.g. capitalization, spacing
      - "ai_modified"  : line is clearly similar but not trivially equal (SequenceMatcher
        score ≥ get_hybrid_floor()) — e.g. user reworded / changed logic vs the AI line
      - "human_added"  : low similarity to any AI +line for this file

    Classification of deleted (-) lines:
      - "ai_deleted"   : removed line matches an AI log entry
      - "human_deleted": removed line has no AI log match

    AI suggestion fate:
      - "ai_discarded" : lines in AI logs for this file that were never committed

    Returns a dict with all counters plus ai_pct and backward-compat aliases.
    """
    exact_ai_lines:      set[str] = set()
    all_ai_log_lines:    list[str] = []

    for log_file in ai_log_files:
        for hunk in log_file.get("hunks", []):
            for line in hunk.get("lines_added", []):
                exact_ai_lines.add(line)
                all_ai_log_lines.append(line)

    ai_committed_count = 0
    ai_modified_count  = 0
    human_added_count  = 0
    committed_exact:      set[str] = set()
    n_commit_for_discard: set[str] = set()

    def _best_similarity(committed: str) -> float:
        cn = _norm_trivial(committed)
        if not all_ai_log_lines and not cn:
            return 0.0
        best = 0.0
        for a in all_ai_log_lines:
            an = _norm_trivial(a)
            if cn == an:
                return 1.0
            if not cn and not an:
                return 1.0
            r = difflib.SequenceMatcher(None, cn, an, autojunk=False).ratio()
            if r > best:
                best = r
        return best

    sim_floor = get_hybrid_floor()

    for hunk in committed_file.get("hunks", []):
        for line in hunk.get("lines_added", []):
            committed_exact.add(line)
            n_commit_for_discard.add(_norm_trivial(line))
            if line in exact_ai_lines:
                ai_committed_count += 1
            else:
                trivial_match = any(_norm_trivial(line) == _norm_trivial(a) for a in all_ai_log_lines)
                if trivial_match:
                    # Same logical line; only case / whitespace / formatting (not hybrid).
                    ai_committed_count += 1
                else:
                    r = _best_similarity(line)
                    if r >= sim_floor:
                        ai_modified_count += 1
                    else:
                        human_added_count += 1

    ai_deleted_count    = 0
    human_deleted_count = 0

    for hunk in committed_file.get("hunks", []):
        for line in hunk.get("lines_removed", []):
            if line in exact_ai_lines:
                ai_deleted_count += 1
            elif any(_norm_trivial(line) == _norm_trivial(a) for a in all_ai_log_lines):
                ai_deleted_count += 1
            else:
                r = _best_similarity(line)
                if r >= sim_floor:
                    ai_deleted_count += 1
                else:
                    human_deleted_count += 1

    ai_discarded_count = 0
    for line in all_ai_log_lines:
        n_ai = _norm_trivial(line)
        if n_ai in n_commit_for_discard or line in committed_exact:
            continue
        if _norm_trivial(line) in n_commit_for_discard:
            continue
        ai_discarded_count += 1

    total_added   = ai_committed_count + ai_modified_count + human_added_count
    total_deleted = ai_deleted_count + human_deleted_count
    ai_pct = round(
        (ai_committed_count + ai_modified_count * 0.5) / total_added * 100, 1
    ) if total_added > 0 else 0.0

    return {
        "ai_committed":   ai_committed_count,
        "ai_modified":    ai_modified_count,
        "human_added":    human_added_count,
        "ai_deleted":     ai_deleted_count,
        "human_deleted":  human_deleted_count,
        "ai_discarded":   ai_discarded_count,
        "total_added":    total_added,
        "total_deleted":  total_deleted,
        "ai_pct":         ai_pct,
        # Backward-compat aliases
        "ai_lines":              ai_committed_count,
        "hybrid_lines":          ai_modified_count,
        "human_lines":           human_added_count,
        "total_lines_committed": total_added,
    }
