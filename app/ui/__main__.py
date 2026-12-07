"""Live dashboard server (stdlib only): `uv run python -m app.ui [--port 8765] [--open]`.

GET /                     the page (app/ui/static/)
GET /skill-ui/...         the design system's fonts, tokens and logo
GET /api/runs             run folders, newest first
GET /api/stream?run=ID    Server-Sent Events: every line of every events.jsonl in the run,
                          as {"file": "calls/supplier_d/events.jsonl", "ev": {...}}.
                          Without `run` it follows the newest run and switches when a new
                          one appears (event "run").
"""

from __future__ import annotations

import argparse
import contextlib
import json
import mimetypes
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from app.paths import ROOT, RUNS_DIR

STATIC = Path(__file__).resolve().parent / "static"
SKILL_UI = ROOT / ".claude" / "skills" / "skill-ui"
POLL_SECONDS = 0.25


def list_runs() -> list[str]:
    if not RUNS_DIR.exists():
        return []
    return sorted((p.name for p in RUNS_DIR.iterdir() if p.is_dir()), reverse=True)


def latest_run() -> str | None:
    runs = list_runs()
    return runs[0] if runs else None


def _safe(base: Path, rel: str) -> Path | None:
    """`base/rel` if it stays inside `base` and is a file."""
    path = (base / rel).resolve()
    return path if path.is_relative_to(base.resolve()) and path.is_file() else None


class RunTail:
    """Reads new complete lines from every events.jsonl under one run folder."""

    def __init__(self, run: str) -> None:
        self.dir = RUNS_DIR / run
        self.offsets: dict[Path, int] = {}

    def new_events(self) -> list[dict[str, object]]:
        out: list[dict[str, object]] = []
        if not self.dir.is_dir():
            return out
        # The run's own log first, then the calls, so graph progress leads.
        files = sorted(self.dir.rglob("events.jsonl"), key=lambda p: (len(p.parts), str(p)))
        for path in files:
            start = self.offsets.get(path, 0)
            with path.open("rb") as f:
                f.seek(start)
                chunk = f.read()
            end = chunk.rfind(b"\n") + 1  # leave a half-written last line for the next poll
            if end == 0:
                continue
            self.offsets[path] = start + end
            rel = str(path.relative_to(self.dir))
            for line in chunk[:end].decode("utf-8", "replace").splitlines():
                if line.strip():
                    try:
                        out.append({"file": rel, "ev": json.loads(line)})
                    except json.JSONDecodeError:
                        continue
        return out


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - stdlib name
        pass  # quiet: SSE keeps one request open per tab

    def do_GET(self) -> None:  # noqa: N802 - stdlib name
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if url.path == "/api/runs":
            self._json({"runs": list_runs()})
        elif url.path == "/api/stream":
            self._stream(query.get("run", [None])[0])
        elif url.path.startswith("/skill-ui/"):
            rel = url.path.removeprefix("/skill-ui/")
            allowed = rel.startswith(("assets/", "references/"))
            self._file(_safe(SKILL_UI, rel) if allowed else None)
        else:
            self._file(_safe(STATIC, url.path.lstrip("/") or "index.html"))

    def _json(self, data: object) -> None:
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path | None) -> None:
        if path is None:
            self.send_error(404)
            return
        body = path.read_bytes()
        self.send_response(200)
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _send(self, event: str, data: object) -> None:
        self.wfile.write(f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n".encode())
        self.wfile.flush()

    def _stream(self, run: str | None) -> None:
        follow = run is None
        current = run or latest_run()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        tail: RunTail | None = None
        last_ping = time.monotonic()
        try:
            while True:
                if follow and (newest := latest_run()) != current:
                    current, tail = newest, None
                if current and tail is None:
                    tail = RunTail(current)
                    self._send("run", {"run": current, "follow": follow})
                if tail:
                    for item in tail.new_events():
                        self._send("ev", item)
                if time.monotonic() - last_ping > 15:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    last_ping = time.monotonic()
                time.sleep(POLL_SECONDS)
        except (BrokenPipeError, ConnectionResetError):
            return


def main() -> None:
    parser = argparse.ArgumentParser(description="Live dashboard for the procurement agent")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="open it in the browser")
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.daemon_threads = True
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Dashboard on {url}  (follows the newest run in {RUNS_DIR.relative_to(ROOT)}/)")
    if args.open:
        webbrowser.open(url)
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()


if __name__ == "__main__":
    main()
