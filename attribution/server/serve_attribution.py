"""
AI Code Attribution — Dashboard Server
=========================================
Zero-dependency HTTP server (stdlib only).
Serves the attribution dashboard at http://localhost:9092

Set INSIGHTS_ATTRIBUTION_DIR (default: attribution/data) and optional
INSIGHTS_ATTRIBUTION_EXTRA (comma-separated) to merge records; duplicate
commit_sha values use the file from the later directory in the list.

Endpoints:
  GET  /                           → dashboard HTML
  GET  /api/attribution            → aggregated attribution data (all commits)
  GET  /api/attribution/latest     → most recent commit attribution record
  POST /api/attribution/ingest     → accept a new attribution record (JSON body)

Usage:
    python serve_attribution.py [--port 9092] [--open]
"""

import argparse
import json
import os
import sys
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

# ── Paths ──────────────────────────────────────────────────────────────────────
ROOT          = Path(__file__).resolve().parent.parent  # INSIGHTS/attribution
DATA_DIR      = Path(os.environ.get("INSIGHTS_ATTRIBUTION_DIR", str(ROOT / "data")))
DASHBOARD_DIR = ROOT / "dashboard"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_PORT  = int(os.environ.get("ATTRIBUTION_PORT", 9092))


# ── Data loading ───────────────────────────────────────────────────────────────

def _data_dirs() -> list[Path]:
    """INSIGHTS_ATTRIBUTION_DIR plus optional INSIGHTS_ATTRIBUTION_EXTRA (comma-separated)."""
    extra = os.environ.get("INSIGHTS_ATTRIBUTION_EXTRA", "")
    out = [DATA_DIR]
    for p in extra.split(","):
        p = p.strip()
        if p:
            out.append(Path(p).expanduser().resolve())
    return out


def load_all_records() -> list[dict]:
    """Load attribution_<sha>.json from all configured dirs, dedup by commit_sha (later dir wins)."""
    by_sha: dict = {}
    for d in _data_dirs():
        if not d.exists():
            continue
        for f in d.glob("attribution_*.json"):
            try:
                r = json.loads(f.read_text())
            except (json.JSONDecodeError, OSError):
                continue
            sha = (r.get("commit_sha") or "").strip()
            if not sha:
                by_sha[f"__noid_{id(r)}"] = r
            else:
                by_sha[sha] = r
    return sorted(by_sha.values(), key=lambda r: r.get("timestamp", ""), reverse=True)


def aggregate(records: list[dict]) -> dict:
    """Build the dashboard data payload from all records."""
    if not records:
        return {"records": [], "summary": {}, "by_author": {}, "trend": [], "by_file": {}}

    total_ai = total_hybrid = total_human = 0
    total_ai_discarded = total_ai_deleted = total_human_deleted = 0
    by_author: dict[str, dict] = {}
    by_file:   dict[str, dict] = {}
    trend_map: dict[str, dict] = {}

    for r in records:
        s = r.get("summary", {})
        ai           = s.get("ai_lines",      s.get("ai_committed", 0))
        hybrid       = s.get("hybrid_lines",  s.get("ai_modified", 0))
        human        = s.get("human_lines",   s.get("human_added", 0))
        ai_discarded = s.get("ai_discarded",  0)
        ai_deleted   = s.get("ai_deleted",    0)
        hum_deleted  = s.get("human_deleted", 0)
        total_ai            += ai
        total_hybrid        += hybrid
        total_human         += human
        total_ai_discarded  += ai_discarded
        total_ai_deleted    += ai_deleted
        total_human_deleted += hum_deleted

        # By author
        email = r.get("author", {}).get("email", "unknown")
        name  = r.get("author", {}).get("name", "unknown")
        if email not in by_author:
            by_author[email] = {"name": name, "email": email, "commits": 0,
                                "ai_lines": 0, "hybrid_lines": 0, "human_lines": 0,
                                "ai_discarded": 0, "ai_deleted": 0, "human_deleted": 0,
                                "ai_pct": 0.0}
        by_author[email]["commits"]       += 1
        by_author[email]["ai_lines"]      += ai
        by_author[email]["hybrid_lines"]  += hybrid
        by_author[email]["human_lines"]   += human
        by_author[email]["ai_discarded"]  += ai_discarded
        by_author[email]["ai_deleted"]    += ai_deleted
        by_author[email]["human_deleted"] += hum_deleted

        # By file (top files with most AI lines across all commits)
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

        # Trend (daily)
        date = r.get("date", r.get("timestamp", "")[:10])
        if date not in trend_map:
            trend_map[date] = {"date": date, "ai_lines": 0, "human_lines": 0,
                               "commits": 0, "ai_pct": 0.0}
        trend_map[date]["ai_lines"]     += ai + hybrid
        trend_map[date]["human_lines"]  += human
        trend_map[date]["commits"]       += 1

    # Compute per-author ai_pct
    for a in by_author.values():
        t = a["ai_lines"] + a["hybrid_lines"] + a["human_lines"]
        a["ai_pct"] = round((a["ai_lines"] + a["hybrid_lines"] * 0.5) / t * 100, 1) if t else 0.0

    # Compute per-file ai_pct
    for f in by_file.values():
        t = f["ai_lines"] + f["hybrid_lines"] + f["human_lines"]
        f["ai_pct"] = round((f["ai_lines"] + f["hybrid_lines"] * 0.5) / t * 100, 1) if t else 0.0

    # Compute trend daily ai_pct
    trend = []
    for d in sorted(trend_map):
        entry = trend_map[d]
        t = entry["ai_lines"] + entry["human_lines"]
        entry["ai_pct"] = round(entry["ai_lines"] / t * 100, 1) if t else 0.0
        trend.append(entry)

    total_committed = total_ai + total_hybrid + total_human
    overall_ai_pct  = round(
        (total_ai + total_hybrid * 0.5) / total_committed * 100, 1
    ) if total_committed > 0 else 0.0

    ai_suggested    = total_ai + total_hybrid + total_ai_discarded
    acceptance_rate = round(total_ai / ai_suggested * 100, 1) if ai_suggested > 0 else 0.0

    # Top files by AI lines
    top_files = sorted(by_file.values(), key=lambda x: -(x["ai_lines"] + x["hybrid_lines"]))[:20]

    return {
        "summary": {
            "total_commits":       len(records),
            "total_ai_lines":      total_ai,
            "total_hybrid_lines":  total_hybrid,
            "total_human_lines":   total_human,
            "total_ai_discarded":  total_ai_discarded,
            "total_ai_deleted":    total_ai_deleted,
            "total_human_deleted": total_human_deleted,
            "total_lines":         total_committed,
            "overall_ai_pct":      overall_ai_pct,
            "ai_acceptance_rate":  acceptance_rate,
            "last_updated":        datetime.now().isoformat(),
        },
        "by_author":    list(by_author.values()),
        "top_files":    top_files,
        "trend":        trend,
        "records":      records,       # full commit list
    }


# ── Request handler ────────────────────────────────────────────────────────────

class AttributionHandler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        pass   # suppress default HTTP log noise

    def _send(self, status: int, body: str, content_type: str = "application/json"):
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(encoded)

    def _send_json(self, status: int, data: dict):
        self._send(status, json.dumps(data, indent=2))

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path.rstrip("/") or "/"

        if path == "/":
            html_file = DASHBOARD_DIR / "index.html"
            if html_file.exists():
                self._send(200, html_file.read_text(), "text/html")
            else:
                self._send(404, json.dumps({"error": "dashboard not found"}))

        elif path == "/api/attribution":
            records = load_all_records()
            self._send_json(200, aggregate(records))

        elif path == "/api/attribution/latest":
            records = load_all_records()
            if records:
                self._send_json(200, records[0])
            else:
                self._send_json(200, {})

        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path

        if path == "/api/attribution/ingest":
            length = int(self.headers.get("Content-Length", 0))
            if length == 0:
                self._send_json(400, {"error": "empty body"})
                return
            try:
                payload = json.loads(self.rfile.read(length))
            except json.JSONDecodeError as e:
                self._send_json(400, {"error": f"invalid JSON: {e}"})
                return

            sha = payload.get("commit_sha", "unknown")
            out = DATA_DIR / f"attribution_{sha}.json"
            out.write_text(json.dumps(payload, indent=2))
            self._send_json(200, {"status": "ok", "file": out.name})
        else:
            self._send_json(404, {"error": "not found"})


# ── Static export (for CI — no running server needed) ──────────────────────────

def export_static_dashboard(output_path: Path, data_dir: Path | None = None):
    """Generate a self-contained HTML dashboard with data baked in.

    Replaces the fetch('/api/attribution') call in index.html with inline JS
    that returns the current attribution snapshot — no server needed.
    """
    if data_dir is not None:
        records = []
        for f in data_dir.glob("attribution_*.json"):
            try:
                records.append(json.loads(f.read_text()))
            except (json.JSONDecodeError, OSError):
                pass
        records.sort(key=lambda r: r.get("timestamp", ""), reverse=True)
    else:
        records = load_all_records()

    payload = aggregate(records)
    dashboard = DASHBOARD_DIR / "index.html"

    if not dashboard.exists():
        print(f"[attribution] ERROR: dashboard/index.html not found at {dashboard}")
        sys.exit(1)

    html = dashboard.read_text(encoding="utf-8")

    # Inject data as inline JS constant before </head>
    inline = (
        "\n<script>\n"
        "/* ── Baked-in snapshot (generated by serve_attribution.py --export) ── */\n"
        f"window.__ATTRIBUTION_DATA__ = {json.dumps(payload, separators=(',', ':'))};\n"
        "</script>\n"
    )
    html = html.replace("</head>", inline + "</head>", 1)

    # Patch the fetch() call so it resolves immediately with inline data
    fetch_patch = (
        "\n<script>\n"
        "/* ── Patch fetch() to return baked-in data when offline ── */\n"
        "(function(){\n"
        "  const _orig = window.fetch;\n"
        "  window.fetch = function(url, opts) {\n"
        "    const u = String(url).split('?')[0];\n"
        "    if (u.endsWith('/api/attribution') && window.__ATTRIBUTION_DATA__)\n"
        "      return Promise.resolve({ok:true, json:()=>Promise.resolve(window.__ATTRIBUTION_DATA__)});\n"
        "    return _orig ? _orig(url, opts) : Promise.reject(new Error('fetch unavailable'));\n"
        "  };\n"
        "})();\n"
        "</script>\n"
    )
    html = html.replace("</head>", fetch_patch + "</head>", 1)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    print(f"[attribution] Static dashboard exported → {output_path}")


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="AI Code Attribution Dashboard Server")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--open", action="store_true", help="Open browser after starting")
    parser.add_argument(
        "--export", type=str, metavar="OUTPUT_HTML", default=None,
        help="Export a self-contained static HTML dashboard and exit. "
             "Example: --export attribution-dashboard.html",
    )
    parser.add_argument(
        "--data-dir", type=str, default=None,
        help="Path to attribution data directory (default: ai-code-attribution/data/)",
    )
    args = parser.parse_args()

    if args.export:
        d = Path(args.data_dir) if args.data_dir else DATA_DIR
        export_static_dashboard(Path(args.export), d)
        return
    args = parser.parse_args()

    server = HTTPServer(("localhost", args.port), AttributionHandler)
    url    = f"http://localhost:{args.port}"

    print(f"[attribution] AI Code Attribution Dashboard → {url}")
    print(f"[attribution] Data directory : {DATA_DIR}")
    print(f"[attribution] API            : {url}/api/attribution")
    print(f"[attribution] Ingest         : POST {url}/api/attribution/ingest")

    if args.open:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[attribution] Server stopped.")


if __name__ == "__main__":
    main()
