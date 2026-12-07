#!/usr/bin/env python3
"""Lightweight HTTP status and control server for the AirPrint add-on."""

from __future__ import annotations

import json
import os
import signal
import subprocess
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

STATUS_FILE = Path(os.environ.get("AIRPRINT_STATUS_FILE", "/srv/status.json"))
QUEUES_FILE = Path(os.environ.get("AIRPRINT_QUEUES_FILE", "/tmp/airprint-queues"))
MONITOR_PID_FILE = Path(os.environ.get("AIRPRINT_MONITOR_PID_FILE", "/run/airprint-monitor.pid"))
TEST_PAGE_FILE = Path(os.environ.get("AIRPRINT_TEST_PAGE_FILE", "/usr/share/cups/data/testprint"))
PORT = int(os.environ.get("AIRPRINT_PORT", "8099"))


def load_queues(queues_file: Path = QUEUES_FILE) -> dict[str, dict[str, str]]:
    """Return configured CUPS queues keyed by queue id from /tmp/airprint-queues."""
    queues: dict[str, dict[str, str]] = {}
    if not queues_file.exists():
        return queues

    for raw_line in queues_file.read_text(encoding="utf-8", errors="replace").splitlines():
        if not raw_line.strip():
            continue
        parts = raw_line.split("\t")
        queue_id = parts[0].strip()
        if not queue_id:
            continue
        queues[queue_id] = {
            "id": queue_id,
            "device": parts[1] if len(parts) > 1 else "",
            "label": parts[2] if len(parts) > 2 else "",
            "location": parts[3] if len(parts) > 3 else "",
            "driver": parts[4] if len(parts) > 4 else "",
        }
    return queues


def trigger_test_page(
    queue_id: str,
    queues_file: Path = QUEUES_FILE,
    test_page_file: Path = TEST_PAGE_FILE,
) -> tuple[int, dict]:
    """Submit a CUPS test page for an allowlisted queue."""
    queues = load_queues(queues_file)
    queue = queues.get(queue_id)
    if queue is None:
        return HTTPStatus.NOT_FOUND, {"ok": False, "error": f"Unknown printer queue: {queue_id}"}
    if not queue.get("driver"):
        return HTTPStatus.CONFLICT, {
            "ok": False,
            "error": f"Printer queue '{queue_id}' has no driver configured",
        }

    try:
        if test_page_file.exists():
            result = subprocess.run(
                ["lp", "-d", queue_id, "-t", "AirPrint Test Page", str(test_page_file)],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        else:
            result = subprocess.run(
                ["lp", "-d", queue_id, "-t", "AirPrint Test Page"],
                input="AirPrint for Home Assistant - Test Page\n",
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
    except (OSError, subprocess.SubprocessError) as err:
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(err)}

    if result.returncode != 0:
        err = (result.stderr or result.stdout or "lp failed").strip()
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": err}

    return HTTPStatus.OK, {"ok": True, "queue": queue_id}


def trigger_cancel_jobs(queue_id: str, queues_file: Path = QUEUES_FILE) -> tuple[int, dict]:
    """Cancel all queued jobs for an allowlisted queue."""
    queues = load_queues(queues_file)
    if queue_id not in queues:
        return HTTPStatus.NOT_FOUND, {"ok": False, "error": f"Unknown printer queue: {queue_id}"}

    try:
        result = subprocess.run(
            ["cancel", "-a", queue_id],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as err:
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(err)}

    if result.returncode != 0:
        err = (result.stderr or result.stdout or "cancel failed").strip()
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": err}

    return HTTPStatus.OK, {"ok": True, "queue": queue_id}


def trigger_refresh(pid_file: Path = MONITOR_PID_FILE) -> tuple[int, dict]:
    """Wake monitor.sh via SIGUSR1 to run an immediate status poll."""
    if not pid_file.exists():
        return HTTPStatus.OK, {"ok": True, "signaled": False}

    try:
        pid = int(pid_file.read_text(encoding="utf-8").strip())
        os.kill(pid, signal.SIGUSR1)
    except (OSError, ValueError) as err:
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(err)}

    return HTTPStatus.OK, {"ok": True, "signaled": True}


class AirPrintHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/status.json", "/"):
            if not STATUS_FILE.exists():
                self._send_json(HTTPStatus.OK, {"printers": [], "discovered": [], "slug": ""})
                return
            body = STATUS_FILE.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path.rstrip("/")
        if path == "/refresh":
            status, payload = trigger_refresh()
            self._send_json(status, payload)
            return

        parts = [unquote(part) for part in path.lstrip("/").split("/")]
        if len(parts) == 3 and parts[0] == "printers":
            queue_id, action = parts[1], parts[2]
            if action == "test-page":
                status, payload = trigger_test_page(queue_id)
                self._send_json(status, payload)
                return
            if action == "cancel-jobs":
                status, payload = trigger_cancel_jobs(queue_id)
                self._send_json(status, payload)
                return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", PORT), AirPrintHandler)
    server.serve_forever()


if __name__ == "__main__":
    main()
