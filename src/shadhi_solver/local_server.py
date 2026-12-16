import json
import mimetypes
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from pydantic import ValidationError

from .handler import (
    CORS_HEADERS,
    lambda_handler,
    optimize_seating_handler,
    validate_and_normalize_handler,
)

def get_base_dir() -> Path:
    """Return PyInstaller _MEIPASS bundle dir when frozen, or repository root."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[2]


REPO_ROOT = get_base_dir()
DIST_DIR = (REPO_ROOT / "frontend" / "dist").resolve()

MISSING_BUILD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Shaadi Seating Solver — Frontend Build Required</title>
  <style>
    body { font-family: system-ui, sans-serif; background: #FAF6F0; color: #1F2937; margin: 0; padding: 3rem; }
    .card { max-width: 640px; margin: 0 auto; background: #FFFDF9; border: 2px solid #C59B27; border-radius: 12px; padding: 2rem; }
    h1 { color: #6B1D2F; margin-top: 0; }
    pre { background: #1F2937; color: #FAF6F0; padding: 1rem; border-radius: 8px; overflow-x: auto; }
  </style>
</head>
<body>
  <div class="card">
    <h1>Frontend Build Not Found</h1>
    <p>The compiled React SPA was not found in <code>frontend/dist/</code>.</p>
    <p>Build the frontend first by running:</p>
    <pre>cd frontend &amp;&amp; npm install &amp;&amp; npm run build</pre>
    <p>Backend API routes (<code>GET /health</code> and <code>POST /solve</code>) remain active on this server.</p>
  </div>
</body>
</html>
"""

EXTRA_MIME_TYPES = {
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}


def _guess_content_type(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    if suffix in EXTRA_MIME_TYPES:
        return EXTRA_MIME_TYPES[suffix]
    guessed, _ = mimetypes.guess_type(str(file_path))
    return guessed or "application/octet-stream"


class LocalLambdaHandler(BaseHTTPRequestHandler):
    def _send_json(self, status_code: int, payload: dict | str) -> None:
        body_text = payload if isinstance(payload, str) else json.dumps(payload)
        body_bytes = body_text.encode("utf-8")
        self.send_response(status_code)
        for k, v in CORS_HEADERS.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body_bytes)))
        self.end_headers()
        self.wfile.write(body_bytes)

    def _send_bytes(self, status_code: int, content_type: str, data: bytes) -> None:
        self.send_response(status_code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self) -> None:
        res = lambda_handler({"requestContext": {"http": {"method": "OPTIONS"}}})
        self._send_json(res["statusCode"], res["body"])

    def do_GET(self) -> None:
        req_path = unquote(urlparse(self.path).path)

        if req_path == "/health" or req_path.endswith("/health"):
            res = lambda_handler(
                {"requestContext": {"http": {"method": "GET"}}, "rawPath": "/health"}
            )
            self._send_json(res["statusCode"], res["body"])
            return

        index_file = DIST_DIR / "index.html"
        if not index_file.exists():
            self._send_bytes(200, "text/html; charset=utf-8", MISSING_BUILD_HTML.encode("utf-8"))
            return

        rel_path = req_path.lstrip("/")
        if rel_path:
            candidate = (DIST_DIR / rel_path).resolve()
            if candidate.is_relative_to(DIST_DIR) and candidate.is_file():
                self._send_bytes(200, _guess_content_type(candidate), candidate.read_bytes())
                return

        # SPA fallback to compiled index.html
        self._send_bytes(200, "text/html; charset=utf-8", index_file.read_bytes())

    def do_POST(self) -> None:
        req_path = unquote(urlparse(self.path).path)
        if req_path != "/solve" and not req_path.endswith("/solve"):
            self._send_json(404, {"error": f"Route POST {req_path} not found"})
            return

        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8") if length > 0 else ""
        if not body:
            self._send_json(400, {"error": "Request body is required"})
            return

        event = {
            "requestContext": {"http": {"method": "POST"}},
            "rawPath": req_path,
            "body": body,
        }

        try:
            validated = validate_and_normalize_handler(event)
            result = optimize_seating_handler(validated)
            self._send_json(200, result)
        except ValidationError as exc:
            errors = exc.errors()
            if errors and errors[0].get("type") == "json_invalid":
                self._send_json(400, {"error": "Malformed JSON payload", "details": errors})
            else:
                self._send_json(422, {"error": "Invalid request payload", "details": errors})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception as exc:
            self._send_json(500, {"error": f"Internal solver error: {exc}"})

    def log_message(self, format: str, *args) -> None:
        pass


if __name__ == "__main__":
    server = HTTPServer(("127.0.0.1", 8000), LocalLambdaHandler)
    print("Shaadi Seating Solver running at http://127.0.0.1:8000 (Ctrl+C to stop)")
    server.serve_forever()
