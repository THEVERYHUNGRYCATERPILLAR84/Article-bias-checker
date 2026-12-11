#!/usr/bin/env python3
"""VerityLens HTTP Server — serves the REST API and interactive JavaScript dashboard.

Zero external dependencies: runs on Python 3.9+ using the standard library.
Automatically binds to 0.0.0.0:$PORT when deployed on cloud platforms like Render.

Usage:
    python3 server.py [--host 127.0.0.1] [--port 8000]
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import signal
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from analyzer.pipeline import analyze_article, compare_articles
from analyzer.samples import SAMPLE_ARTICLES
from analyzer.scraper import fetch_article_from_url

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
MAX_BODY_BYTES = 2_000_000  # 2 MB safety limit


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    """Multi-threaded HTTP server with fast port reuse and daemon worker threads."""

    allow_reuse_address = True
    daemon_threads = True


class VerityLensHandler(BaseHTTPRequestHandler):
    """Handles JSON API requests under /api/* and serves static assets from /static."""

    server_version = "VerityLens/1.0"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        sys.stderr.write(f"[VerityLens] {self.address_string()} - {format % args}\n")
        sys.stderr.flush()

    def _send_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK, head_only: bool = False) -> None:
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self._send_security_headers()
        self.end_headers()
        if not head_only:
            self.wfile.write(encoded)

    def _read_json_body(self) -> dict[str, Any]:
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError as err:
            raise ValueError("Invalid Content-Length header.") from err

        if length <= 0:
            raise ValueError("Request body is empty.")
        if length > MAX_BODY_BYTES:
            raise ValueError("Request body exceeds maximum size limit (2 MB).")

        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as err:
            raise ValueError(f"Malformed JSON payload: {err}") from err

        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object.")
        return data

    def _serve_static(self, req_path: str, head_only: bool = False) -> None:
        if req_path in ("", "/"):
            rel_path = "index.html"
        else:
            rel_path = req_path.lstrip("/")

        target = (STATIC_DIR / rel_path).resolve()
        # Prevent directory traversal outside STATIC_DIR
        try:
            target.relative_to(STATIC_DIR.resolve())
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN, "Forbidden")
            return

        if not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return

        mime, _ = mimetypes.guess_type(str(target))
        content_type = mime or "application/octet-stream"
        if content_type.startswith(("text/", "application/javascript", "application/json")):
            content_type = f"{content_type}; charset=utf-8"

        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=300" if rel_path != "index.html" else "no-cache")
        self._send_security_headers()
        self.end_headers()
        if not head_only:
            self.wfile.write(data)

    def _handle_read(self, head_only: bool = False) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/health":
            self._send_json({"status": "ok", "service": "VerityLens"}, head_only=head_only)
            return

        if path == "/api/samples":
            self._send_json({"samples": SAMPLE_ARTICLES}, head_only=head_only)
            return

        self._serve_static(path, head_only=head_only)

    def do_GET(self) -> None:  # noqa: N802
        self._handle_read(head_only=False)

    def do_HEAD(self) -> None:  # noqa: N802
        self._handle_read(head_only=True)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            payload = self._read_json_body()
        except ValueError as err:
            self._send_json({"error": str(err)}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/analyze":
            text = str(payload.get("text", "")).strip()
            title = str(payload.get("title", "")).strip()
            if not text:
                self._send_json({"error": "Please provide article text to analyze."}, status=HTTPStatus.BAD_REQUEST)
                return
            result = analyze_article(text=text, title=title)
            self._send_json(result)
            return

        if path == "/api/compare":
            text_a = str(payload.get("text_a", "")).strip()
            text_b = str(payload.get("text_b", "")).strip()
            title_a = str(payload.get("title_a", "Article A")).strip() or "Article A"
            title_b = str(payload.get("title_b", "Article B")).strip() or "Article B"
            if not text_a or not text_b:
                self._send_json(
                    {"error": "Please provide text for both Article A and Article B."},
                    status=HTTPStatus.BAD_REQUEST,
                )
                return
            result = compare_articles(text_a=text_a, text_b=text_b, title_a=title_a, title_b=title_b)
            self._send_json(result)
            return

        if path == "/api/fetch-url":
            url = str(payload.get("url", "")).strip()
            if not url:
                self._send_json({"error": "Please enter a URL to fetch."}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                extracted = fetch_article_from_url(url)
            except ValueError as err:
                self._send_json({"error": str(err)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json(extracted)
            return

        self._send_json({"error": f"Unknown endpoint: {path}"}, status=HTTPStatus.NOT_FOUND)


def resolve_bind_config(cli_host: str | None = None, cli_port: int | None = None) -> tuple[str, int]:
    """Resolve bind host and port from CLI args, Render/cloud env vars, or local defaults."""
    env_port = os.environ.get("PORT")
    env_host = os.environ.get("HOST")
    is_cloud = bool(os.environ.get("RENDER") or env_port)

    host = cli_host or env_host or ("0.0.0.0" if is_cloud else "127.0.0.1")
    port = cli_port if cli_port is not None else int(env_port or "8000")
    return host, port


def create_server(host: str = "127.0.0.1", port: int = 8000) -> ReusableThreadingHTTPServer:
    """Create and return a configured VerityLens HTTP server instance."""
    return ReusableThreadingHTTPServer((host, port), VerityLensHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the VerityLens News Bias & Readability Analyzer server.")
    parser.add_argument("--host", default=None, help="Bind address (default: 0.0.0.0 on Render, 127.0.0.1 locally)")
    parser.add_argument("--port", type=int, default=None, help="Port number (default: $PORT or 8000)")
    args = parser.parse_args()

    host, port = resolve_bind_config(args.host, args.port)
    httpd = create_server(host, port)

    def _graceful_shutdown(signum: int, _frame: Any) -> None:
        print(f"\nReceived signal {signum}; shutting down VerityLens...", flush=True)
        threading.Thread(target=httpd.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _graceful_shutdown)

    print(f"\n  VerityLens is listening on http://{host}:{port}", flush=True)
    if host == "0.0.0.0":
        print("  Running in cloud/public bind mode.", flush=True)
    else:
        print("  Press Ctrl+C to stop.\n", flush=True)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down VerityLens...", flush=True)
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
