"""
INSIGHTS — AI Metrics Collector | Dashboard Server
====================================================
Standalone HTTP server for the AI Agent Metrics dashboard.
Works with ANY project — point DATA_DIR to your metrics folder.

Usage:
    python INSIGHTS/metrics/server/serve_metrics.py
    python INSIGHTS/metrics/server/serve_metrics.py --port 9091
    python INSIGHTS/metrics/server/serve_metrics.py --data-dir /path/to/metrics
    python INSIGHTS/metrics/server/serve_metrics.py --open

Environment:
    METRICS_PORT         — port (default: 9091)
    METRICS_DATA_DIR     — directory containing ai_usage_metrics_*.json
    INSIGHTS_EVAL_RESULTS_DIR — path to quality eval results (default: INSIGHTS/quality/results/)
"""

import argparse
import json
import os
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

# ── Paths ──────────────────────────────────────────────────────────────────────
_INSIGHTS_BASE = Path(os.environ.get("INSIGHTS_BASE_DIR",
                      str(Path(__file__).resolve().parent.parent.parent)))

ROOT = Path(__file__).parent.parent
DATA_DIR = Path(os.environ.get("METRICS_DATA_DIR", str(ROOT / "data")))
DASHBOARD_DIR = ROOT / "dashboard"
EVAL_RESULTS_DIR = Path(os.environ.get(
    "INSIGHTS_EVAL_RESULTS_DIR",
    str(_INSIGHTS_BASE / "quality" / "results")
))


def load_metrics(data_dir: Path, last_n: int = 50) -> list:
    if not data_dir.exists():
        return []
    files = sorted(data_dir.glob("ai_usage_metrics_*.json"),
                   key=lambda f: f.stat().st_mtime, reverse=True)[:last_n]
    all_entries = []
    for f in files:
        try:
            data = json.loads(f.read_text())
            report_meta = data.get("report_metadata", {})
            log = data.get("usage_log", [])
            for entry in log:
                entry["_source_file"] = f.name
                entry["_report_date"] = report_meta.get("report_date",
                                        data.get("date", f.stem.replace("ai_usage_metrics_", "")))
                entry["_repository"] = report_meta.get("repository", data.get("repository", ""))
                entry["_team"] = report_meta.get("team", data.get("team", ""))
            all_entries.extend(log)
        except Exception:
            continue
    return all_entries


def load_raw_reports(data_dir: Path, last_n: int = 50) -> list:
    if not data_dir.exists():
        return []
    files = sorted(data_dir.glob("ai_usage_metrics_*.json"),
                   key=lambda f: f.stat().st_mtime, reverse=True)[:last_n]
    reports = []
    for f in files:
        try:
            data = json.loads(f.read_text())
            meta = data.get("report_metadata", {})
            summary = data.get("summary", {})
            reports.append({
                "file": f.name,
                "date": meta.get("report_date", data.get("date", "")),
                "team": meta.get("team", data.get("team", "")),
                "repository": meta.get("repository", ""),
                "sessions": summary.get("total_sessions", len(data.get("usage_log", []))),
                "time_saved_mins": summary.get("total_time_saved_mins", 0),
                "tokens": summary.get("total_tokens_consumed", 0),
                "loc": summary.get("total_lines_modified", 0),
            })
        except Exception:
            continue
    return reports


def load_eval_results(eval_dir: Path = EVAL_RESULTS_DIR) -> dict:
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


def build_dashboard_data(data_dir: Path) -> dict:
    entries = load_metrics(data_dir)
    reports = load_raw_reports(data_dir)

    if not entries:
        return {"entries": [], "by_model": {}, "by_action": {}, "by_complexity": {},
                "by_mode": {}, "by_repository": {}, "by_team": {}, "by_date": {},
                "totals": {}, "reports": reports, "trend": [], "latest_entry": None}

    def _tk(e):
        return e.get("tokens_consumed") or e.get("tokens", {})

    by_model = {}
    for e in entries:
        tk = _tk(e)
        model = tk.get("model", "unknown")
        if model not in by_model:
            by_model[model] = {"input": 0, "output": 0, "total": 0, "count": 0,
                               "time_saved_mins": 0, "ai_mins": 0, "manual_mins": 0}
        by_model[model]["input"] += tk.get("input_tokens", tk.get("input", 0))
        by_model[model]["output"] += tk.get("output_tokens", tk.get("output", 0))
        by_model[model]["total"] += tk.get("total_tokens", tk.get("total", 0))
        by_model[model]["count"] += 1
        by_model[model]["time_saved_mins"] += e.get("time_saved_mins", 0)
        by_model[model]["ai_mins"] += e.get("ai_actual_mins", 0)
        by_model[model]["manual_mins"] += e.get("manual_estimate_mins", 0)

    by_action = {}
    for e in entries:
        action = e.get("action", "unknown")
        tk = _tk(e)
        if action not in by_action:
            by_action[action] = {"input": 0, "output": 0, "total": 0, "count": 0,
                                 "ai_mins": 0, "manual_mins": 0, "time_saved_mins": 0}
        by_action[action]["input"] += tk.get("input_tokens", tk.get("input", 0))
        by_action[action]["output"] += tk.get("output_tokens", tk.get("output", 0))
        by_action[action]["total"] += tk.get("total_tokens", tk.get("total", 0))
        by_action[action]["count"] += 1
        by_action[action]["ai_mins"] += e.get("ai_actual_mins", 0)
        by_action[action]["manual_mins"] += e.get("manual_estimate_mins", 0)
        by_action[action]["time_saved_mins"] += e.get("time_saved_mins", 0)

    by_complexity = {}
    for e in entries:
        tier = e.get("complexity_tier", e.get("complexity", "medium"))
        if tier not in by_complexity:
            by_complexity[tier] = {"count": 0, "time_saved_mins": 0, "total_tokens": 0}
        by_complexity[tier]["count"] += 1
        by_complexity[tier]["time_saved_mins"] += e.get("time_saved_mins", 0)
        tk = _tk(e)
        by_complexity[tier]["total_tokens"] += tk.get("total_tokens", tk.get("total", 0))

    by_mode = {}
    for e in entries:
        mode = e.get("mode", "unknown")
        tk = _tk(e)
        if mode not in by_mode:
            by_mode[mode] = {"count": 0, "total_tokens": 0, "time_saved_mins": 0,
                             "ai_mins": 0, "manual_mins": 0}
        by_mode[mode]["count"] += 1
        by_mode[mode]["total_tokens"] += tk.get("total_tokens", tk.get("total", 0))
        by_mode[mode]["time_saved_mins"] += e.get("time_saved_mins", 0)
        by_mode[mode]["ai_mins"] += e.get("ai_actual_mins", 0)
        by_mode[mode]["manual_mins"] += e.get("manual_estimate_mins", 0)

    by_repository = {}
    for e in entries:
        repo = e.get("_repository", "") or "unspecified"
        if repo not in by_repository:
            by_repository[repo] = {"count": 0, "time_saved_mins": 0, "total_tokens": 0}
        by_repository[repo]["count"] += 1
        by_repository[repo]["time_saved_mins"] += e.get("time_saved_mins", 0)
        by_repository[repo]["total_tokens"] += _tk(e).get("total_tokens", _tk(e).get("total", 0))

    by_team = {}
    for e in entries:
        team = e.get("_team", "") or "unspecified"
        if team not in by_team:
            by_team[team] = {"count": 0, "time_saved_mins": 0, "total_tokens": 0}
        by_team[team]["count"] += 1
        by_team[team]["time_saved_mins"] += e.get("time_saved_mins", 0)
        by_team[team]["total_tokens"] += _tk(e).get("total_tokens", _tk(e).get("total", 0))

    by_date = {}
    for e in entries:
        date = e.get("date", e.get("_report_date", "unknown"))
        if date not in by_date:
            by_date[date] = {"count": 0, "time_saved_mins": 0, "total_tokens": 0,
                             "ai_mins": 0, "manual_mins": 0}
        by_date[date]["count"] += 1
        by_date[date]["time_saved_mins"] += e.get("time_saved_mins", 0)
        by_date[date]["ai_mins"] += e.get("ai_actual_mins", 0)
        by_date[date]["manual_mins"] += e.get("manual_estimate_mins", 0)
        by_date[date]["total_tokens"] += _tk(e).get("total_tokens", _tk(e).get("total", 0))

    trend = sorted(
        [{"date": d, **v} for d, v in by_date.items()],
        key=lambda x: x["date"]
    )[-14:]

    totals = {
        "total_tokens": sum(_tk(e).get("total_tokens", _tk(e).get("total", 0)) for e in entries),
        "total_input": sum(_tk(e).get("input_tokens", _tk(e).get("input", 0)) for e in entries),
        "total_output": sum(_tk(e).get("output_tokens", _tk(e).get("output", 0)) for e in entries),
        "total_entries": len(entries),
        "total_time_saved_mins": sum(e.get("time_saved_mins", 0) for e in entries),
        "total_ai_mins": sum(e.get("ai_actual_mins", 0) for e in entries),
        "total_manual_mins": sum(e.get("manual_estimate_mins", 0) for e in entries),
        "total_loc_added": sum(
            (e.get("lines_of_code_modified") or e.get("loc", {})).get("additions", 0)
            for e in entries),
        "unique_models": len(by_model),
        "unique_actions": len(by_action),
        "unique_repos": len([r for r in by_repository if r != "unspecified"]),
        "unique_teams": len([t for t in by_team if t != "unspecified"]),
    }
    totals["estimated_cost_usd"] = round(
        (totals["total_input"] / 1000 * 0.003) +
        (totals["total_output"] / 1000 * 0.015), 2)
    totals["manual_cost_saved_usd"] = round(totals["total_time_saved_mins"] / 60 * 100, 2)

    latest_entry = None
    if entries:
        latest_entry = max(entries, key=lambda e: (
            e.get("date") or e.get("_report_date", "0000-00-00"),
            e.get("time", "00:00")
        ))

    return {
        "entries": entries[:100], "by_model": by_model, "by_action": by_action,
        "by_complexity": by_complexity, "by_mode": by_mode, "by_repository": by_repository,
        "by_team": by_team, "by_date": by_date, "totals": totals, "reports": reports,
        "trend": trend, "latest_entry": latest_entry,
    }


class MetricsHandler(BaseHTTPRequestHandler):
    data_dir = DATA_DIR

    def log_message(self, fmt, *args):
        if args and str(args[1]) not in ("200", "304"):
            sys.stderr.write(f"[insights:metrics] {fmt % args}\n")

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/metrics":
            data = build_dashboard_data(self.data_dir)
            self._respond(200, "application/json",
                          json.dumps(data, default=str).encode(),
                          extra_headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "no-cache"})

        elif path == "/api/evals":
            data = load_eval_results()
            self._respond(200, "application/json",
                          json.dumps(data, default=str).encode(),
                          extra_headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "no-cache"})

        elif path == "/api/metrics/raw":
            params = parse_qs(parsed.query)
            filename = params.get("file", [None])[0]
            if filename and not ("/" in filename or "\\" in filename):
                fpath = self.data_dir / filename
                if fpath.exists():
                    self._respond(200, "application/json", fpath.read_bytes(),
                                  extra_headers={"Access-Control-Allow-Origin": "*"})
                    return
            self._respond(404, "text/plain", b"File not found")

        elif path in ("/", "/index.html"):
            html_file = DASHBOARD_DIR / "index.html"
            body = html_file.read_bytes() if html_file.exists() else b"<h1>dashboard/index.html not found</h1>"
            self._respond(200, "text/html; charset=utf-8", body)

        else:
            self._respond(404, "text/plain", b"Not found")

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/metrics/ingest":
            content_length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(content_length)
            try:
                payload = json.loads(raw)
            except Exception as exc:
                self._respond(400, "application/json",
                              json.dumps({"error": f"Invalid JSON: {exc}"}).encode())
                return

            from datetime import date as _date
            today = _date.today().isoformat()
            target = self.data_dir / f"ai_usage_metrics_{today}.json"

            existing = json.loads(target.read_text()) if target.exists() else {
                "report_metadata": {"report_date": today, "period_start": today,
                                    "period_end": today, "version": "1.1.0"},
                "usage_log": [],
            }

            if "usage_log" in payload:
                existing["usage_log"].extend(payload["usage_log"])
            else:
                existing["usage_log"].append(payload)

            log = existing["usage_log"]
            existing["summary"] = {
                "total_sessions": len(log),
                "total_time_saved_mins": sum(e.get("time_saved_mins", 0) for e in log),
                "total_tokens_consumed": sum(
                    (e.get("tokens_consumed") or e.get("tokens", {})).get("total_tokens",
                     (e.get("tokens_consumed") or e.get("tokens", {})).get("total", 0))
                    for e in log),
            }

            target.write_text(json.dumps(existing, indent=2, default=str))
            self._respond(200, "application/json",
                          json.dumps({"status": "ok", "file": target.name,
                                      "entries": len(log)}).encode(),
                          extra_headers={"Access-Control-Allow-Origin": "*"})
        else:
            self._respond(404, "text/plain", b"Not found")

    def _respond(self, code, content_type, body, extra_headers=None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description="INSIGHTS Metrics Dashboard Server")
    parser.add_argument("--port", type=int, default=int(os.getenv("METRICS_PORT", "9091")))
    parser.add_argument("--data-dir", type=str, default=os.getenv("METRICS_DATA_DIR", str(DATA_DIR)))
    parser.add_argument("--open", action="store_true", dest="open_browser")
    args = parser.parse_args()

    resolved_data = Path(args.data_dir).resolve()
    MetricsHandler.data_dir = resolved_data
    resolved_data.mkdir(parents=True, exist_ok=True)

    server = HTTPServer(("0.0.0.0", args.port), MetricsHandler)
    url = f"http://localhost:{args.port}"
    print(f"[insights:metrics] Dashboard → {url}")
    print(f"[insights:metrics] Data dir  : {resolved_data}")
    print(f"[insights:metrics] API       : {url}/api/metrics")
    print(f"[insights:metrics] Eval API  : {url}/api/evals")
    print(f"[insights:metrics] Ingest    : POST {url}/api/metrics/ingest")

    if args.open_browser:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[insights:metrics] Shutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
