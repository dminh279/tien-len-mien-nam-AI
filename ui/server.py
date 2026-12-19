"""A small local web server for the browser interface, using only the standard library.

Run from the repository root:

    python -m ui                       # opens http://127.0.0.1:8765/ in your browser
    python -m ui --port 9000 --no-browser

It listens on 127.0.0.1 only, so other computers cannot reach it. It serves the
three files in ``ui/static`` and four JSON endpoints from ``ui/game_api.py``:

* ``POST /api/settings``  default rules and the wording of each rule switch
* ``POST /api/new-game``  start a game from the setup form and the rule settings
* ``POST /api/game``      validate the page's game record, optionally applying one action
* ``POST /api/report``    odds for one of your moves: per category and per opponent

The server keeps no game state: the page sends its game record with every request.
"""

import argparse
import json
import webbrowser
from collections.abc import Sequence
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ui.game_api import game_update, move_report, new_game, settings_info

STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
API_ROUTES = {
    "/api/settings": settings_info,
    "/api/new-game": new_game,
    "/api/game": game_update,
    "/api/report": move_report,
}
MAX_REQUEST_BYTES = 256 * 1024
DEFAULT_PORT = 8765


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "TienLenPairProbability/0.1"

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path not in STATIC_FILES:  # only these files are served, so no path tricks are possible
            self._send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)
            return
        name, content_type = STATIC_FILES[path]
        self._send(HTTPStatus.OK, (STATIC_DIR / name).read_bytes(), content_type)

    def do_POST(self) -> None:
        # Read the body before replying: closing a socket that still holds unread
        # data makes Windows reset the connection, and the client loses the reply.
        body = self._read_body()
        handler = API_ROUTES.get(self.path)
        if handler is None:
            self._send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)
            return
        if body is None:
            self._send_json({"ok": False, "error": "missing or oversized request body"}, HTTPStatus.BAD_REQUEST)
            return
        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json({"ok": False, "error": "the request body is not valid JSON"}, HTTPStatus.BAD_REQUEST)
            return
        self._send_json(handler(payload))

    def _read_body(self) -> bytes | None:
        """The request body, or None if it is missing or larger than MAX_REQUEST_BYTES."""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None
        if not 0 < length <= MAX_REQUEST_BYTES:
            self.close_connection = True
            return None
        return self.rfile.read(length)

    def log_message(self, format: str, *args: object) -> None:
        pass  # keep the console quiet; the page reports errors itself

    def _send_json(self, data: object, status: HTTPStatus = HTTPStatus.OK) -> None:
        self._send(status, json.dumps(data).encode("utf-8"), "application/json")

    def _send(self, status: HTTPStatus, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def make_server(port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    """Create (but do not start) the server on 127.0.0.1. Port 0 picks any free port."""
    return ThreadingHTTPServer(("127.0.0.1", port), RequestHandler)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Browser interface for the Tien Len game tracker and odds.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"port to listen on (default {DEFAULT_PORT})")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    args = parser.parse_args(argv)

    try:
        server = make_server(args.port)
    except OSError as error:
        print(f"Could not listen on port {args.port} ({error}). Try another one with --port.")
        return 1
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"Tien Len tracker is running at {url}  (press Ctrl+C to stop)")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        server.server_close()
    return 0
