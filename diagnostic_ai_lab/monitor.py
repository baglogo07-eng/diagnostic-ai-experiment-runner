"""Loopback browser monitor with dashboard-only grading review."""
import argparse
import json
import re
import sqlite3
import webbrowser
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from typing import Sequence
from urllib.parse import parse_qs, urlsplit

from .dashboard_data import experiment_ids, summarize_usage
from .grade_review import EXPERIMENT, StaleReview, approved_csv, load_review, save_review
from . import independent_review as blind
from . import diagnostic_accuracy, research_analysis, research_charts
from .progress import Event, journal_directory

ASSETS = {
    "/": ("index.html", "text/html"),
    "/monitor.css": ("monitor.css", "text/css"),
    "/monitor.js": ("monitor.js", "text/javascript"),
}


def read_events(path: Path, offset: int = 0) -> tuple[list[Event], int]:
    events = []
    with path.open("rb") as stream:
        stream.seek(offset)
        while line := stream.readline():
            if not line.endswith(b"\n"):
                break
            events.append(json.loads(line))
            offset = stream.tell()
    return events, offset


def saved_interviews(database: Path, experiment: str | None = None) -> list:
    if not database.is_file():
        return []
    uri = database.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=0.2)) as db:
        if experiment is None:
            return [row[0] for row in db.execute(
                "SELECT DISTINCT experiment_id FROM interviews ORDER BY experiment_id"
            )]
        rows = [json.loads(row[0]) for row in db.execute("""
            SELECT result FROM interviews WHERE experiment_id = ? ORDER BY case_id, provider
        """, (experiment,))]
        if db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'grades'").fetchone():
            grades = {}
            for (result,) in db.execute("""
                SELECT result FROM grades WHERE experiment_id = ?
                ORDER BY graded_at
            """, (experiment,)):
                grade = json.loads(result)
                grades.setdefault((grade["case_id"], grade["provider"]), []).append({
                    "version": grade["version"], "status": grade["status"],
                    "total": grade["total"], "categories": grade["categories"],
                    "diagnosis_status": grade.get("diagnosis_status"), "confidence": grade.get("confidence"),
                    "evaluator_model": (grade.get("evaluator") or {}).get("reported_model"),
                })
            for row in rows:
                row["grades"] = grades.get((row["case_id"], row["model"]["provider"]), [])
        if db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'research_sync_receipts'").fetchone():
            receipts = {}
            for case, provider, kind, count in db.execute("""
                SELECT case_id, provider, record_type, COUNT(DISTINCT record_id)
                FROM research_sync_receipts WHERE experiment_id = ?
                GROUP BY case_id, provider, record_type
            """, (experiment,)):
                receipts.setdefault((case, provider), {})[kind] = count
            for row in rows:
                row["sync_receipts"] = receipts.get((row["case_id"], row["model"]["provider"]), {})
        return rows


DASHBOARD_ASSETS = {
    "/": ("index.html", "text/html"),
    "/manual.js": ("manual.js", "text/javascript"),
    "/runner.js": ("runner.js", "text/javascript"),
    "/grade-review.js": ("grade-review.js", "text/javascript"),
    "/research-analysis.js": ("research-analysis.js", "text/javascript"),
    "/diagnostic-accuracy.js": ("diagnostic-accuracy.js", "text/javascript"),
    "/independent-review.js": ("independent-review.js", "text/javascript"),
    "/dashboard.css": ("dashboard.css", "text/css"),
}


def make_server(database: Path, port: int, *, dashboard: bool = False) -> ThreadingHTTPServer:
    directory = journal_directory(database)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def respond(self, status: int, data: bytes, content_type: str, filename: str | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(data)

        def json_response(self, data: object, status: int = 200) -> None:
            self.respond(status, json.dumps(data).encode(), "application/json")

        def review_data(self) -> dict:
            return load_review(database, saved_interviews(database, EXPERIMENT))

        def do_POST(self) -> None:
            independent_actions = {"/api/independent-review/init", "/api/independent-review/import",
                                   "/api/independent-review/decision"}
            if not dashboard or self.path not in {"/api/grade-review", "/api/diagnostic-accuracy", *independent_actions}:
                self.send_error(501, "Unsupported method")
                return
            host = f"127.0.0.1:{self.server.server_port}"
            if (self.headers.get("Host") != host or self.headers.get("Origin") != f"http://{host}"
                    or self.headers.get("Sec-Fetch-Site") == "cross-site"):
                self.json_response({"error": "Save reviews from the local dashboard."}, 403)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                maximum = 8_000_000 if self.path == "/api/independent-review/import" else 250_000
                if not 0 < length <= maximum or self.headers.get_content_type() != "application/json":
                    raise ValueError("Expected a JSON review.")
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError("Expected a review object.")
                if self.path == "/api/diagnostic-accuracy":
                    self.json_response({"revision": diagnostic_accuracy.save(
                        database, saved_interviews(database, EXPERIMENT), data)})
                    return
                if self.path in independent_actions:
                    rows = saved_interviews(database, EXPERIMENT)
                    if self.path.endswith("/init"):
                        blind.initialize(database, rows)
                        self.json_response({"initialized": True})
                    elif self.path.endswith("/import"):
                        self.json_response({"imported": blind.import_grades(database, rows, data)})
                    else:
                        self.json_response({"revision": blind.save_decision(database, rows, data)})
                    return
                row = next((row for row in self.review_data()["rows"]
                            if (row["case_id"], row["provider"]) ==
                            (data.get("case_id"), data.get("provider"))), None)
                if row is None:
                    raise ValueError("Choose a saved Round 1 interview.")
                self.json_response({"revision": save_review(database, row, data)})
            except StaleReview as error:
                self.json_response({"error": str(error)}, 409)
            except (ValueError, TypeError) as error:
                self.json_response({"error": str(error)}, 400)
            except (OSError, sqlite3.Error):
                self.json_response({"error": "Could not save the review. Check the database and frozen anchors."}, 503)

        def do_GET(self) -> None:
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.json_response({"error": "Use the monitor's loopback address."}, 403)
                return
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.json_response({"error": "Cross-site access is disabled."}, 403)
                return
            request = urlsplit(self.path)
            query = parse_qs(request.query)
            try:
                if dashboard and request.path in DASHBOARD_ASSETS:
                    name, mime = DASHBOARD_ASSETS[request.path]
                    asset = files("diagnostic_ai_lab").joinpath("dashboard_ui", name)
                    self.respond(200, asset.read_bytes(), mime)
                elif request.path in ASSETS or (dashboard and request.path == "/monitor"):
                    name, mime = ASSETS["/" if request.path == "/monitor" else request.path]
                    asset = files("diagnostic_ai_lab").joinpath("monitor_ui", name)
                    self.respond(200, asset.read_bytes(), mime)
                elif request.path == "/api/runs":
                    runs = []
                    for path in directory.glob("*.jsonl"):
                        with path.open("rb") as stream:
                            line = stream.readline()
                        if line.endswith(b"\n"):
                            event = json.loads(line)
                            runs.append({"id": path.stem, "experiment_id": event["experiment_id"],
                                         "timestamp": event["timestamp"]})
                    runs.sort(key=lambda run: run["timestamp"], reverse=True)
                    self.json_response({"database": database.name, "runs": runs})
                elif request.path == "/api/events":
                    run = query.get("run", [""])[0]
                    offset = int(query.get("offset", ["0"])[0])
                    if not re.fullmatch(r"[0-9a-f]{32}", run) or offset < 0:
                        raise ValueError
                    events, next_offset = read_events(directory / f"{run}.jsonl", offset)
                    self.json_response({"events": events, "offset": next_offset})
                elif dashboard and request.path == "/api/dashboard":
                    ids = experiment_ids(database)
                    selected = query.get("experiment", [ids[0] if ids else None])[0]
                    if selected is not None and selected not in ids:
                        self.json_response({"error": "Experiment not found."}, 404)
                        return
                    rows = saved_interviews(database, selected) if selected else []
                    for row in rows:
                        row["dashboard_usage"] = summarize_usage(row)
                    self.json_response({"experiments": ids, "selected": selected, "interviews": rows})
                elif dashboard and request.path in {"/api/research-analysis", "/api/research-analysis.csv", "/api/research-analysis.svg"}:
                    analysis = research_analysis.load(database, saved_interviews(database, EXPERIMENT))
                    if request.path.endswith(".svg"):
                        name = query.get("chart", [""])[0]
                        if name not in research_charts.CHARTS:
                            raise ValueError("Unknown research chart.")
                        filename = f"research-{name}.svg" if query.get("download") == ["1"] else None
                        self.respond(200, research_charts.chart(name, analysis["datasets"]).encode(),
                                     "image/svg+xml", filename)
                    elif request.path.endswith(".csv"):
                        name = query.get("dataset", [""])[0]
                        if name not in analysis["datasets"]:
                            raise ValueError("Unknown research dataset.")
                        self.respond(200, research_analysis.export_csv(analysis["datasets"][name]).encode(),
                                     "text/csv", f"research-{name}.csv")
                    else:
                        self.json_response(analysis)
                elif dashboard and request.path == "/api/diagnostic-accuracy":
                    self.json_response(diagnostic_accuracy.load(database, saved_interviews(database, EXPERIMENT)))
                elif dashboard and request.path in {"/api/independent-review", "/api/independent-review/export",
                                                    "/api/independent-review/audit"}:
                    case = query.get("case", [None])[0]
                    is_export = request.path.endswith("/export")
                    audit = request.path.endswith("/audit")
                    result = blind.state(database, saved_interviews(database, EXPERIMENT), self.review_data,
                                         case_filter=case, comparison=not is_export)
                    if not result["initialized"] or not (is_export or audit):
                        self.json_response(result)
                    else:
                        content = result["packet"] if is_export else {
                            k: v for k, v in result.items() if k != "packet"
                        }
                        if is_export and query.get("remaining") == ["1"]:
                            imported = {(row["case_id"], row["response_id"]) for row in result["history"]}
                            for packet_case in content["cases"]:
                                packet_case["responses"] = [
                                    row for row in packet_case["responses"]
                                    if (packet_case["case_id"], row["response_id"]) not in imported
                                ]
                            content["cases"] = [row for row in content["cases"] if row["responses"]]
                        name = "claude-blind-grading-packet.json" if is_export else "independent-review-audit.json"
                        self.respond(200, json.dumps(content, indent=2, ensure_ascii=False).encode(),
                                     "application/json", name)
                elif dashboard and request.path in {"/api/grade-review", "/api/grade-review.csv"}:
                    try:
                        review = self.review_data()
                    except (OSError, ValueError):
                        self.json_response({"error": "Round 1 reviews require the 60 saved interviews and verified frozen anchors."}, 404)
                        return
                    if request.path.endswith(".csv"):
                        self.respond(200, approved_csv(review["rows"]).encode(), "text/csv",
                                     "diagnostic-ai-lab-approved-grades.csv")
                    else:
                        self.json_response(review)
                elif request.path == "/api/saved":
                    self.json_response(saved_interviews(database, query.get("experiment", [None])[0]))
                else:
                    self.json_response({"error": "Page not found."}, 404)
            except FileNotFoundError:
                self.json_response({"error": "Run journal is no longer available."}, 404)
            except sqlite3.Error:
                self.json_response({"error": "Saved interviews are unavailable. Try again after the runner finishes."}, 503)
            except (ValueError, OSError):
                self.json_response({"error": "Could not read the requested monitor data."}, 400)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/lab.sqlite3"))
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="Open the browser after binding")
    parser.add_argument("--dashboard", action="store_true", help="Serve the original-design local research dashboard")
    args = parser.parse_args(argv)
    try:
        with make_server(args.db, args.port, dashboard=args.dashboard) as server:
            url = f"http://127.0.0.1:{server.server_port}/"
            label = "Research dashboard" if args.dashboard else "Interview monitor"
            print(f"{label} at {url} for {args.db}", flush=True)
            if args.open:
                webbrowser.open(url)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except (OSError, OverflowError) as error:
        parser.exit(1, f"Could not start the monitor: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
