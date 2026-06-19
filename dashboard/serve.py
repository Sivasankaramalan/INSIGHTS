#!/usr/bin/env python3
"""
INSIGHTS — Unified Dashboard Server
=====================================
Serves all three INSIGHTS pillars from a single server on port 9090:
  - /                  → Hub page (tabs) embedding full UIs in /views/
  - /views/<file>.html → Full-page HTML for each pillar (see views/)
  - /api/metrics       → AI usage metrics
  - /api/evals         → Quality evaluation results
  - /api/attribution   → AI code attribution data
  - /api/attribution/latest → Most recent commit
  - POST /api/metrics/ingest     → Ingest new metrics entry
  - POST /api/attribution/ingest → Ingest new attribution record
  - GET  /api/org/attribution     → Gated org aggregate (INSIGHTS_ORG_READ_ENABLE + bearer token)
  - GET  /api/health             → SLO fields: ingest times, record counts, attribution schema info

Usage:
    python INSIGHTS/dashboard/serve.py
    python INSIGHTS/dashboard/serve.py --port 9090 --open

Environment:
    INSIGHTS_PORT              — port (default: 9090)
    INSIGHTS_BASE_DIR          — path to INSIGHTS root (auto-detected)
    METRICS_DATA_DIR           — override metrics data directory
    INSIGHTS_EVAL_RESULTS_DIR  — override eval results directory
    INSIGHTS_ATTRIBUTION_DIR   — primary attribution data directory
    INSIGHTS_ATTRIBUTION_EXTRA — optional comma-separated extra directories;
                                 records merged; duplicate commit_sha: later path wins
"""

import argparse
import json
import os
import sys
import webbrowser
from datetime import datetime, timezone, date as _date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote

# ── Paths ──────────────────────────────────────────────────────────────────────
_INSIGHTS_BASE = Path(os.environ.get(
    "INSIGHTS_BASE_DIR", str(Path(__file__).resolve().parent.parent)
))
DASHBOARD_DIR    = _INSIGHTS_BASE / "dashboard"
VIEWS_DIR        = DASHBOARD_DIR / "views"

# Only these HTML files are served under /views/ (path traversal safe).
_ALLOWED_VIEWS = frozenset({
    "ai-metrics-collector.html",
    "ai-quality-evaluator.html",
    "ai-code-attribution.html",
})

METRICS_DATA     = Path(os.environ.get("METRICS_DATA_DIR",         str(_INSIGHTS_BASE / "metrics" / "data")))
EVAL_RESULTS     = Path(os.environ.get("INSIGHTS_EVAL_RESULTS_DIR", str(_INSIGHTS_BASE / "quality" / "results")))
ATTRIBUTION_DATA = Path(os.environ.get("INSIGHTS_ATTRIBUTION_DIR",  str(_INSIGHTS_BASE / "attribution" / "data")))
DEFAULT_PORT     = int(os.environ.get("INSIGHTS_PORT", "9090"))
# Written on successful POST /ingest; used for /api/health SLO-style fields.
INGEST_STATE_FILE = Path(os.environ.get(
    "INSIGHTS_INGEST_STATE_FILE", str(_INSIGHTS_BASE / "dashboard" / "ingest_state.json")))


def _attribution_data_dirs() -> list[Path]:
    """Primary dir plus optional INSIGHTS_ATTRIBUTION_EXTRA (comma-separated)."""
    extra = os.environ.get("INSIGHTS_ATTRIBUTION_EXTRA", "")
    out = [ATTRIBUTION_DATA]
    for p in extra.split(","):
        p = p.strip()
        if p:
            out.append(Path(p).expanduser().resolve())
    return out


# ── Metrics helpers ────────────────────────────────────────────────────────────

def _load_metrics_entries(data_dir: Path, last_n: int = 50) -> list:
    if not data_dir.exists():
        return []
    files = sorted(data_dir.glob("ai_usage_metrics_*.json"),
                   key=lambda f: f.stat().st_mtime, reverse=True)[:last_n]
    all_entries = []
    for f in files:
        try:
            data = json.loads(f.read_text())
            meta = data.get("report_metadata", {})
            for entry in data.get("usage_log", []):
                entry["_source_file"] = f.name
                entry["_report_date"] = meta.get("report_date", f.stem.replace("ai_usage_metrics_", ""))
                entry["_repository"]  = meta.get("repository", "")
                entry["_team"]        = meta.get("team", "")
            all_entries.extend(data.get("usage_log", []))
        except Exception:
            continue
    return all_entries


def _build_metrics_payload(data_dir: Path) -> dict:
    entries = _load_metrics_entries(data_dir)
    if not entries:
        return {"entries": [], "by_model": {}, "by_action": {}, "by_complexity": {},
                "by_mode": {}, "by_repository": {}, "by_team": {}, "by_date": {},
                "totals": {}, "reports": [], "trend": [], "latest_entry": None}

    def _tk(e):
        return e.get("tokens_consumed") or e.get("tokens", {})

    by_model, by_action, by_date = {}, {}, {}
    for e in entries:
        tk = _tk(e)
        model  = tk.get("model", "unknown")
        action = e.get("action", "unknown")
        date   = e.get("date", e.get("_report_date", "unknown"))

        for d, key, extras in [(by_model, model, {}), (by_action, action, {})]:
            if key not in d:
                d[key] = {"input": 0, "output": 0, "total": 0, "count": 0,
                           "time_saved_mins": 0, "ai_mins": 0, "manual_mins": 0, **extras}
            d[key]["input"]  += tk.get("input_tokens", tk.get("input", 0))
            d[key]["output"] += tk.get("output_tokens", tk.get("output", 0))
            d[key]["total"]  += tk.get("total_tokens", tk.get("total", 0))
            d[key]["count"]  += 1
            d[key]["time_saved_mins"] += e.get("time_saved_mins", 0)
            d[key]["ai_mins"]         += e.get("ai_actual_mins", 0)
            d[key]["manual_mins"]     += e.get("manual_estimate_mins", 0)

        if date not in by_date:
            by_date[date] = {"count": 0, "time_saved_mins": 0, "total_tokens": 0,
                              "ai_mins": 0, "manual_mins": 0}
        by_date[date]["count"]          += 1
        by_date[date]["time_saved_mins"] += e.get("time_saved_mins", 0)
        by_date[date]["ai_mins"]         += e.get("ai_actual_mins", 0)
        by_date[date]["manual_mins"]     += e.get("manual_estimate_mins", 0)
        by_date[date]["total_tokens"]    += tk.get("total_tokens", tk.get("total", 0))

    trend = sorted([{"date": d, **v} for d, v in by_date.items()],
                   key=lambda x: x["date"])[-14:]

    totals = {
        "total_tokens":        sum(_tk(e).get("total_tokens", _tk(e).get("total", 0)) for e in entries),
        "total_input":         sum(_tk(e).get("input_tokens", _tk(e).get("input", 0)) for e in entries),
        "total_output":        sum(_tk(e).get("output_tokens", _tk(e).get("output", 0)) for e in entries),
        "total_entries":       len(entries),
        "total_time_saved_mins": sum(e.get("time_saved_mins", 0) for e in entries),
        "total_ai_mins":       sum(e.get("ai_actual_mins", 0) for e in entries),
        "total_manual_mins":   sum(e.get("manual_estimate_mins", 0) for e in entries),
        "unique_models":       len(by_model),
        "unique_actions":      len(by_action),
    }
    totals["estimated_cost_usd"]    = round((totals["total_input"] / 1000 * 0.003) + (totals["total_output"] / 1000 * 0.015), 2)
    totals["manual_cost_saved_usd"] = round(totals["total_time_saved_mins"] / 60 * 100, 2)

    return {"entries": entries[:100], "by_model": by_model, "by_action": by_action,
            "by_date": by_date, "totals": totals, "trend": trend,
            "latest_entry": max(entries, key=lambda e: (e.get("date", ""), e.get("time", ""))) if entries else None}


# ── Quality helpers ────────────────────────────────────────────────────────────

def _load_eval_results(eval_dir: Path) -> dict:
    if not eval_dir.exists():
        return {}
    files = sorted(eval_dir.glob("eval_results_*.json"),
                   key=lambda f: f.stat().st_mtime, reverse=True)
    if not files:
        return {}
    try:
        return json.loads(files[0].read_text())
    except Exception:
        return {}


# ── Attribution helpers ────────────────────────────────────────────────────────

def _load_attribution_records(data_dir: Path) -> list:
    records = []
    if not data_dir.exists():
        return records
    for f in data_dir.glob("attribution_*.json"):
        try:
            records.append(json.loads(f.read_text()))
        except Exception:
            pass
    return sorted(records, key=lambda r: r.get("timestamp", ""), reverse=True)


def _read_ingest_state() -> dict:
    if not INGEST_STATE_FILE.is_file():
        return {}
    try:
        return json.loads(INGEST_STATE_FILE.read_text())
    except Exception:
        return {}


def _write_ingest_state(**updates) -> None:
    st = _read_ingest_state()
    st.update(updates)
    st["state_updated_utc"] = datetime.now(timezone.utc).isoformat()
    INGEST_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    INGEST_STATE_FILE.write_text(json.dumps(st, indent=2, default=str))


def _attribution_schema_health(records: list) -> dict:
    seen = set()
    legacy = 0
    newest: dict = {}
    for r in records:
        v = r.get("attribution_schema_version")
        if v:
            seen.add(v)
        else:
            legacy += 1
    if records:
        newest = records[0]
    return {
        "schema_versions_present": sorted(seen) if seen else ["(none — pre-schema records)"],
        "records_missing_schema": legacy,
        "newest_record": {
            "commit_sha": newest.get("commit_sha") if newest else None,
            "attribution_schema_version": newest.get("attribution_schema_version") if newest else None,
            "methodology_excerpt": (
                (lambda t: t[:400] + "…" if len(t) > 400 else t)
                ((newest.get("attribution_methodology") or {}).get("how_calculated", ""))
            ) if newest else None,
        } if records else None,
    }


def _load_merged_attribution_records() -> list:
    """Union of all configured dirs, deduplicated by commit_sha (later dir wins on collision)."""
    by_sha: dict = {}
    for d in _attribution_data_dirs():
        for r in _load_attribution_records(d):
            sha = (r.get("commit_sha") or "").strip()
            if not sha:
                by_sha[f"__noid_{id(r)}"] = r
            else:
                by_sha[sha] = r
    return sorted(by_sha.values(), key=lambda r: r.get("timestamp", ""), reverse=True)


def _aggregate_attribution(records: list) -> dict:
    if not records:
        return {"records": [], "summary": {}, "by_author": {}, "trend": [], "by_file": {}}
    total_ai = total_hybrid = total_human = 0
    by_author: dict = {}
    by_file:   dict = {}
    trend_map: dict = {}

    total_ai_disc = total_ai_del = total_human_del = 0
    for r in records:
        s = r.get("summary", {})
        ai     = s.get("ai_lines", s.get("ai_committed", 0))
        hybrid = s.get("hybrid_lines", s.get("ai_modified", 0))
        human  = s.get("human_lines", s.get("human_added", 0))
        total_ai += ai; total_hybrid += hybrid; total_human += human
        total_ai_disc += s.get("ai_discarded", 0)
        total_ai_del  += s.get("ai_deleted", 0)
        total_human_del += s.get("human_deleted", 0)

        email = r.get("author", {}).get("email", "unknown")
        name  = r.get("author", {}).get("name",  "unknown")
        if email not in by_author:
            by_author[email] = {
                "name": name, "email": email, "commits": 0,
                "ai_lines": 0, "hybrid_lines": 0, "human_lines": 0, "ai_pct": 0.0,
                "human_deleted": 0, "ai_deleted": 0, "ai_discarded": 0,
            }
        by_author[email]["commits"]      += 1
        by_author[email]["ai_lines"]     += ai
        by_author[email]["hybrid_lines"] += hybrid
        by_author[email]["human_lines"]  += human
        by_author[email]["human_deleted"] += s.get("human_deleted", 0)
        by_author[email]["ai_deleted"]     += s.get("ai_deleted", 0)
        by_author[email]["ai_discarded"]  += s.get("ai_discarded", 0)

        for f in r.get("files", []):
            path = f.get("path", "")
            if not path:
                continue
            if path not in by_file:
                by_file[path] = {"path": path, "ai_lines": 0, "hybrid_lines": 0,
                                 "human_lines": 0, "commits": 0}
            by_file[path]["ai_lines"]     += f.get("ai_lines", 0)
            by_file[path]["hybrid_lines"] += f.get("hybrid_lines", 0)
            by_file[path]["human_lines"]  += f.get("human_lines", 0)
            by_file[path]["commits"]      += 1

        date = r.get("date", r.get("timestamp", "")[:10])
        if date not in trend_map:
            trend_map[date] = {"date": date, "ai_lines": 0, "human_lines": 0, "commits": 0}
        trend_map[date]["ai_lines"]    += ai + hybrid
        trend_map[date]["human_lines"] += human
        trend_map[date]["commits"]     += 1

    for a in by_author.values():
        t = a["ai_lines"] + a["hybrid_lines"] + a["human_lines"]
        a["ai_pct"] = round((a["ai_lines"] + a["hybrid_lines"] * 0.5) / t * 100, 1) if t else 0.0

    for f in by_file.values():
        t = f["ai_lines"] + f["hybrid_lines"] + f["human_lines"]
        f["ai_pct"] = round((f["ai_lines"] + f["hybrid_lines"] * 0.5) / t * 100, 1) if t else 0.0

    trend = sorted(trend_map.values(), key=lambda x: x["date"])
    for d in trend:
        t = d["ai_lines"] + d["human_lines"]
        d["ai_pct"] = round(d["ai_lines"] / t * 100, 1) if t else 0.0

    total_committed = total_ai + total_hybrid + total_human
    overall_ai_pct  = round((total_ai + total_hybrid * 0.5) / total_committed * 100, 1) if total_committed > 0 else 0.0
    suggested = total_ai + total_hybrid + total_ai_disc
    ai_acceptance = (
        round(100.0 * total_ai / suggested, 1) if suggested > 0 else 0.0
    )

    return {
        "summary": {
            "total_commits":     len(records),
            "total_ai_lines":    total_ai,
            "total_hybrid_lines": total_hybrid,
            "total_human_lines": total_human,
            "total_lines":       total_committed,
            "total_ai_discarded": total_ai_disc,
            "total_ai_deleted":   total_ai_del,
            "total_human_deleted": total_human_del,
            "overall_ai_pct":     overall_ai_pct,
            "ai_acceptance_rate": ai_acceptance,
            "last_updated":       datetime.now().isoformat(),
        },
        "by_author": list(by_author.values()),
        "top_files":  sorted(by_file.values(), key=lambda x: -(x["ai_lines"] + x["hybrid_lines"]))[:20],
        "trend":      trend,
        "records":    records,
    }


def _stamp_external_attribution_ingest(payload: dict) -> None:
    """If client POSTs a record without local analyzer run, add minimal audit fields."""
    if payload.get("attribution_schema_version"):
        return
    if payload.get("attribution_methodology", {}).get("ingest_stamped_by_server"):
        return
    now = datetime.now(timezone.utc).isoformat()
    m = {
        "how_calculated": (
            "This JSON was received via POST /api/attribution/ingest without a prior in-repo "
            "commit_analyzer run. The server did not re-execute the matcher. "
            "Re-run the analyzer in CI or pre-push to attach full methodology."
        ),
        "ingest_stamped_by_server": True,
        "ingest_stamped_at_utc": now,
    }
    payload["attribution_schema_version"] = "ingest-unspecified"
    payload["attribution_methodology"] = {**payload.get("attribution_methodology", {}), **m}


def _org_read_authorized(self) -> bool:
    if os.environ.get("INSIGHTS_ORG_READ_ENABLE", "").strip() != "1":
        return False
    token = os.environ.get("INSIGHTS_ORG_API_TOKEN", "")
    if not token:
        return False
    auth = (self.headers.get("Authorization") or "").strip()
    return auth == f"Bearer {token}"


# ── HTTP Handler ───────────────────────────────────────────────────────────────

class InsightsHandler(BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        if args and str(args[1]) not in ("200", "304"):
            sys.stderr.write(f"[insights] {fmt % args}\n")

    def _send(self, code: int, body: bytes, content_type: str = "application/json", extra: dict = None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-cache")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, data):
        self._send(code, json.dumps(data, default=str).encode())

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path.rstrip("/") or "/"

        if path in ("/", "/index.html"):
            html = DASHBOARD_DIR / "index.html"
            if html.exists():
                self._send(200, html.read_bytes(), "text/html; charset=utf-8")
            else:
                self._json(404, {"error": "Unified dashboard not found. Run: python INSIGHTS/dashboard/build.py"})

        elif path.startswith("/views/"):
            name = unquote(path[len("/views/") :].lstrip("/"))
            if name not in _ALLOWED_VIEWS:
                self._json(404, {"error": "not found"})
                return
            fhtml = VIEWS_DIR / name
            if fhtml.is_file():
                self._send(200, fhtml.read_bytes(), "text/html; charset=utf-8")
            else:
                self._json(404, {"error": "not found"})

        elif path == "/api/metrics":
            self._json(200, _build_metrics_payload(METRICS_DATA))

        elif path == "/api/evals":
            self._json(200, _load_eval_results(EVAL_RESULTS))

        elif path == "/api/attribution":
            records = _load_merged_attribution_records()
            self._json(200, _aggregate_attribution(records))

        elif path == "/api/attribution/latest":
            records = _load_merged_attribution_records()
            self._json(200, records[0] if records else {})

        elif path == "/api/org/attribution":
            # Optional: same body as /api/attribution when org hub enables bearer access.
            if not _org_read_authorized(self):
                self._json(403, {
                    "error": "forbidden",
                    "hint": "Set INSIGHTS_ORG_READ_ENABLE=1 and pass Authorization: Bearer <INSIGHTS_ORG_API_TOKEN>, "
                            "or use GET /api/attribution locally without auth.",
                })
                return
            records = _load_merged_attribution_records()
            self._json(200, {
                "source": "org_read",
                "consent": "PII in records only where clients attached ingest_metadata; see INSIGHTS-TRUST-AND-OPERATIONS.md",
                "aggregate": _aggregate_attribution(records),
            })

        elif path == "/api/health":
            records     = _load_merged_attribution_records()
            ingest_st   = _read_ingest_state()
            schema_h    = _attribution_schema_health(records)
            mcount = len(list(METRICS_DATA.glob("ai_usage_metrics_*.json")))
            ecount = len(list(EVAL_RESULTS.glob("eval_results_*.json")))
            acount = len(records)
            self._json(200, {
                "status": "ok",
                "version":  "1",
                "metrics_file_count": mcount,
                "eval_file_count": ecount,
                "attribution_record_count": acount,
                "metrics_files": mcount,
                "attribution_files": acount,
                "eval_files": ecount,
                "last_metrics_ingest_utc":  ingest_st.get("last_metrics_ingest_utc"),
                "last_attribution_ingest_utc": ingest_st.get("last_attribution_ingest_utc"),
                "ingest_state_path":     str(INGEST_STATE_FILE),
                "ingest_state_updated_utc": ingest_st.get("state_updated_utc"),
                "attribution": schema_h,
                "org_read_enabled": os.environ.get("INSIGHTS_ORG_READ_ENABLE", "").strip() == "1",
                "timestamp_utc":       datetime.now(timezone.utc).isoformat(),
                "timestamp":           datetime.now().isoformat(),
            })

        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        content_length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(content_length)
        try:
            payload = json.loads(raw)
        except Exception as e:
            self._json(400, {"error": f"Invalid JSON: {e}"})
            return

        if path == "/api/metrics/ingest":
            today  = _date.today().isoformat()
            target = METRICS_DATA / f"ai_usage_metrics_{today}.json"
            existing = json.loads(target.read_text()) if target.exists() else {
                "report_metadata": {"report_date": today, "period_start": today,
                                    "period_end": today, "version": "1.1.0"},
                "usage_log": [],
            }
            imm = (payload.get("ingest_metadata") or {}) if isinstance(payload, dict) else {}
            if "usage_log" in payload and isinstance(payload, dict):
                ulog = list(payload.get("usage_log", []))
                for e in ulog:
                    if imm and isinstance(e, dict):
                        e["ingest_metadata"] = {**e.get("ingest_metadata", {}), **imm}
                existing["usage_log"].extend(ulog)
            else:
                row = payload
                if imm and isinstance(row, dict):
                    row = {**row, "ingest_metadata": {**row.get("ingest_metadata", {}), **imm}}
                if isinstance(row, dict):
                    existing["usage_log"].append(row)
            log = existing["usage_log"]
            existing["summary"] = {
                "total_sessions": len(log),
                "total_time_saved_mins": sum(e.get("time_saved_mins", 0) for e in log),
                "total_tokens_consumed": sum(
                    (e.get("tokens_consumed") or {}).get("total_tokens", 0) for e in log),
            }
            METRICS_DATA.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(existing, indent=2, default=str))
            _write_ingest_state(
                last_metrics_ingest_utc=datetime.now(timezone.utc).isoformat()
            )
            self._json(200, {"status": "ok", "file": target.name, "entries": len(log)})

        elif path == "/api/attribution/ingest":
            sha = payload.get("commit_sha", "unknown")
            imm = payload.pop("ingest_metadata", None) if isinstance(payload, dict) else None
            if imm and isinstance(payload, dict):
                payload["ingest_metadata"] = imm
            if isinstance(payload, dict):
                _stamp_external_attribution_ingest(payload)
            out = ATTRIBUTION_DATA / f"attribution_{sha}.json"
            ATTRIBUTION_DATA.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(payload, indent=2))
            _write_ingest_state(
                last_attribution_ingest_utc=datetime.now(timezone.utc).isoformat()
            )
            self._json(200, {"status": "ok", "file": out.name})

        else:
            self._json(404, {"error": "not found"})


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="INSIGHTS Unified Dashboard Server")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--open", action="store_true", help="Open browser after starting")
    args = parser.parse_args()

    server = HTTPServer(("0.0.0.0", args.port), InsightsHandler)
    url    = f"http://localhost:{args.port}"

    print(f"[insights] Hub (iframes)  → {url}")
    print(f"[insights] View pages     : {url}/views/ai-metrics-collector.html (and quality, attribution)")
    print(f"[insights] Metrics API    : {url}/api/metrics")
    print(f"[insights] Quality API    : {url}/api/evals")
    print(f"[insights] Attribution API: {url}/api/attribution")
    print(f"[insights] Health         : {url}/api/health")
    print()
    print(f"[insights] Metrics data   : {METRICS_DATA}")
    print(f"[insights] Eval results   : {EVAL_RESULTS}")
    _extra = os.environ.get("INSIGHTS_ATTRIBUTION_EXTRA", "").strip()
    print(f"[insights] Attribution    : {ATTRIBUTION_DATA}" + (f" + EXTRAS={_extra!r}" if _extra else ""))

    if args.open:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[insights] Server stopped.")


if __name__ == "__main__":
    main()
