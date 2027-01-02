"""The dashboard backend without a web server, for notebooks/dashboard.ipynb.

Reads one JSON request per line on stdin, passes it to the same FastAPI app in this process and
writes one JSON reply per line on stdout. It opens no port and no network connection, and it ends
when the notebook closes stdin. Sign-in, roles and upload checks are those of src.dashboard.app.

Started by src.dashboard.notebook_dashboard with the project's .venv, not by hand.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import sys
import threading
from pathlib import Path

import httpx

from src.common import ROOT
from src.dashboard.accounts import DEFAULT_ACCOUNTS, AccountStore
from src.dashboard.app import create_app
from src.dashboard.warm_stages import WarmStages
from src.dashboard.workspace import DEFAULT_REFERENCE, MAX_BYTES, Workspace, run_stage

MAX_TRANSFER = 2 * MAX_BYTES  # Base64 text of one upload's files.


class PipeBackend:
    def __init__(self, app):
        # One cookie jar: whoever holds the notebook session is the one person using it.
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://notebook",
                                        headers={"Accept-Encoding": "identity"}, timeout=None)
        self.transfers: dict[str, list[str]] = {}  # Parts of a large request body, in order.

    async def handle(self, message: dict) -> dict:
        try:
            return {"id": message["id"], **await self._handle(message)}
        except Exception as error:  # Reported to the page, so one bad request never stops the backend.
            return {"id": message.get("id"), "status": 500, "body": json.dumps({"detail": f"{type(error).__name__}: {error}"})}

    async def _handle(self, message: dict) -> dict:
        if message.get("part") is not None:
            parts = self.transfers.setdefault(message["transfer"], [])
            if message["part"] != len(parts) or sum(map(len, parts)) + len(message["data"]) > MAX_TRANSFER:
                self.transfers.pop(message["transfer"])
                return {"status": 413, "body": json.dumps({"detail": "The upload is too large or was interrupted. Try again."})}
            parts.append(message["data"])
            return {"status": 200, "body": "{}"}
        path = message["path"]
        if not path.startswith("/api/"):
            return {"status": 404, "body": json.dumps({"detail": "Not found."})}
        encoded = self.transfers.pop(message["transfer"]) if message.get("transfer") else [message.get("data") or ""]
        body = b"".join(base64.b64decode(part) for part in encoded)
        headers = {"Content-Type": message["type"]} if message.get("type") else {}
        reply = await self.client.request(message.get("method") or "GET", path, content=body, headers=headers)
        return {"status": reply.status_code, "body": reply.text}


def serve(backend: PipeBackend, source, sink) -> None:
    """Answer requests until `source` closes. Requests run side by side, so a slow one blocks no other."""
    lock, loop = threading.Lock(), asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()

    def write(reply: dict) -> None:
        with lock:
            sink.write(json.dumps(reply) + "\n")
            sink.flush()

    async def answer(line: str) -> None:
        write(await backend.handle(json.loads(line)))

    write({"ready": True})
    for line in source:
        if line.strip():
            asyncio.run_coroutine_threadsafe(answer(line), loop)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()
    # Keep stdout for replies only: anything printed by a library goes to the log instead.
    sink = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", newline="\n")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    source = open(os.dup(sys.stdin.fileno()), encoding="utf-8")
    # The upload stages start other programs, which must not read the requests meant for this one.
    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
    if args.reset or not (args.workspace / "results.json").exists():
        Workspace.create(args.workspace, ROOT / "data", ROOT / "outputs", DEFAULT_REFERENCE)
    # The models load while the user signs in; an upload sent before that waits for them.
    stages = WarmStages(sys.executable, dict(os.environ), args.workspace.parent / "warm_stages.log", run_stage)
    try:
        workspace = Workspace(args.workspace, runner=stages).open()
        workspace.start()
        serve(PipeBackend(create_app(None, AccountStore(DEFAULT_ACCOUNTS), workspace=workspace)), source, sink)
    finally:
        stages.stop()  # Frees the GPU memory before a new backend loads the models.


if __name__ == "__main__":
    main()
