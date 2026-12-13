import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from .handler import lambda_handler

FRONTEND_FILE = Path(__file__).resolve().parents[2] / "frontend" / "index.html"


class LocalLambdaHandler(BaseHTTPRequestHandler):
    def _send_lambda_response(self, res: dict) -> None:
        self.send_response(res["statusCode"])
        for k, v in res.get("headers", {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(res["body"].encode("utf-8"))

    def do_OPTIONS(self) -> None:
        self._send_lambda_response(lambda_handler({"requestContext": {"http": {"method": "OPTIONS"}}}))

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html") and FRONTEND_FILE.exists():
            html = FRONTEND_FILE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        self._send_lambda_response(
            lambda_handler({"requestContext": {"http": {"method": "GET"}}, "rawPath": self.path})
        )

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8") if length > 0 else ""
        self._send_lambda_response(
            lambda_handler(
                {
                    "requestContext": {"http": {"method": "POST"}},
                    "rawPath": self.path,
                    "body": body,
                }
            )
        )

    def log_message(self, format: str, *args) -> None:
        pass


if __name__ == "__main__":
    server = HTTPServer(("127.0.0.1", 8000), LocalLambdaHandler)
    print("Shadhi Seating Solver running at http://127.0.0.1:8000 (Ctrl+C to stop)")
    server.serve_forever()
