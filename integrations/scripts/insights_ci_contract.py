#!/usr/bin/env python3
"""
CI contract summary for INSIGHTS attribution: same env visibility as a local run,
a JSON artifact, and a GitHub Actions job summary. Does not re-run the analyzer.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path


def _safe_rel(p: Path, root: Path) -> str:
    try:
        return str(p.resolve().relative_to(root))
    except ValueError:
        return str(p)


def main() -> int:
    root = Path(os.environ.get("GITHUB_WORKSPACE", os.getcwd())).resolve()
    if (root / "INSIGHTS" / "attribution" / "data").is_dir():
        out_path = root / "INSIGHTS" / "attribution" / "data" / "ci-contract-summary.json"
    else:
        out_path = root / "attribution" / "data" / "ci-contract-summary.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    def _data_mirror() -> Path:
        nested = root / "INSIGHTS" / "attribution" / "data"
        if nested.is_dir():
            return nested
        return root / "attribution" / "data"

    found: list[tuple[float, Path]] = []
    scan_dirs = [root / ".insights" / "attribution" / "records", _data_mirror()]
    for d in scan_dirs:
        if d.is_dir():
            for f in d.glob("attribution_*.json"):
                if f.name == "ci-contract-summary.json":
                    continue
                try:
                    found.append((f.stat().st_mtime, f))
                except OSError:
                    pass
    found.sort(key=lambda x: -x[0])
    latest_path, schema = None, None
    mode = None
    if found:
        latest_path = _safe_rel(found[0][1], root)
        try:
            data = json.loads(found[0][1].read_text())
            schema = data.get("attribution_schema_version")
            am = data.get("attribution_methodology") or {}
            mode = (am.get("run") or {}).get("analysis_mode") or data.get("analysis_mode")
        except Exception as e:  # noqa: BLE001
            schema = f"(read error: {e!s})"
            mode = None

    summary = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "ci_parity": {
            "INSIGHTS_BASE_DIR": os.environ.get("INSIGHTS_BASE_DIR"),
            "INSIGHTS_REPO_ROOT": os.environ.get("INSIGHTS_REPO_ROOT"),
            "INSIGHTS_ATTRIBUTION_RECORDS_DIR": os.environ.get("INSIGHTS_ATTRIBUTION_RECORDS_DIR"),
            "INSIGHTS_ATTRIBUTION_TRUST_STAGED_LOG": os.environ.get("INSIGHTS_ATTRIBUTION_TRUST_STAGED_LOG"),
        },
        "expected_arDirs": {
            "records": str(root / ".insights" / "attribution" / "records"),
            "data_mirror": str(_data_mirror()),
        },
        "latest_attribution_json": latest_path,
        "latest_attribution_schema_version": schema,
        "latest_attribution_mode": mode,
    }
    out_path.write_text(json.dumps(summary, indent=2))
    text = json.dumps(summary, indent=2)
    print(text)

    gss = os.environ.get("GITHUB_STEP_SUMMARY", "")
    if gss:
        p = Path(gss)
        block = f"""## INSIGHTS CI contract

| Field | Value |
|-------|-------|
| **Latest** | `{latest_path or "—"}` |
| **Schema** | `{schema or "—"}` |
| **Mode** | `{mode or "—"}` |
| **Contract JSON** | `{_safe_rel(out_path, root)}` |

`commit_analyzer` in CI should use the same `INSIGHTS_BASE_DIR` / `INSIGHTS_REPO_ROOT` / records dir as your laptop so session logs and diffs line up.
"""
        prev = p.read_text() if p.is_file() else ""
        p.write_text(prev + block)

    return 0


if __name__ == "__main__":
    sys.exit(main())
