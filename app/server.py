"""Stdlib-only web UI + JSON API for the live demo (no FastAPI needed).

Run: python3 -m app.server [port]   (default 8765)
API: POST /api/brief {question} · POST /api/approve {run_id} ·
     GET /api/export/<run_id> (403 until approved)
"""
from __future__ import annotations
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .pipeline import load_brief, run_brief, set_status, Brief
from .claims import Claim
from .verifier import Verdict

STATIC = Path(__file__).resolve().parent.parent / "static" / "index.html"
_briefs: dict[str, Brief] = {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # keep demo console clean
        pass

    def _json(self, code: int, payload: dict):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = STATIC.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path.startswith("/api/export/"):
            run_id = self.path.rsplit("/", 1)[1]
            brief = _briefs.get(run_id)
            if brief is None:
                return self._json(404, {"error": "unknown run"})
            try:
                md = brief.export_markdown()
            except PermissionError as exc:
                return self._json(403, {"error": str(exc)})
            body = md.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header("Content-Disposition",
                             f'attachment; filename="buktibrief-{run_id}.md"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            return self._json(400, {"error": "bad json"})
        if self.path == "/api/brief":
            question = str(payload.get("question") or "").strip()
            if not question:
                return self._json(400, {"error": "question required"})
            brief = run_brief(question)
            _briefs[brief.run_id] = brief
            return self._json(200, brief.to_dict())
        if self.path == "/api/approve":
            run_id = str(payload.get("run_id") or "")
            brief = _briefs.get(run_id)
            if brief is None:
                return self._json(404, {"error": "unknown run"})
            brief.status = "approved"
            brief.save()
            return self._json(200, {"run_id": run_id, "status": "approved"})
        return self._json(404, {"error": "not found"})


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f"BuktiBrief demo UI: http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
