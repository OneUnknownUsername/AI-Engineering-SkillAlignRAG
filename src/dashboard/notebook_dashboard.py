"""The full dashboard inside a JupyterLab notebook (notebooks/dashboard.ipynb), with working uploads.

It uses no proxy, tunnel, port or JupyterLab add-on. The built front end is shown in a frame in the
notebook; its requests are ordinary widget messages (notebook_bridge.js), which this module passes
through a pipe to the backend (pipe_backend.py), a child process using the project's .venv.

The notebook runs on JupyterLab's own Python, which needs only ipywidgets. Uploads change only
outputs/dashboard/notebook_workspace, never data/courses or the saved reference run.
"""
from __future__ import annotations

import asyncio
import json
import re
import subprocess
import threading
from html import escape
from pathlib import Path
from typing import Callable

from src.common import ROOT
from src.dashboard.accounts import DEFAULT_ACCOUNTS
from src.dashboard.notebook_demo import check_setup as check_upload_setup
from src.dashboard.notebook_demo import print_checks, project_python, stage_environment  # noqa: F401 (print_checks is for the notebook)
from src.dashboard.workspace import Workspace

WORKSPACE = ROOT / "outputs" / "dashboard" / "notebook_workspace"
LOG = ROOT / "outputs" / "dashboard" / "notebook_backend.log"
DIST = ROOT / "dashboard" / "dist"
BRIDGE = Path(__file__).with_name("notebook_bridge.js")


def check_setup(hf_home: str | None = None, dist: Path = DIST, accounts: Path = DEFAULT_ACCOUNTS) -> list[tuple[str, bool, str]]:
    """The upload checks, and what the full dashboard needs as well."""
    built, has_accounts = (dist / "index.html").is_file(), accounts.is_file()
    running = _current is not None and _current.backend.process.poll() is None
    return [*check_upload_setup(hf_home, models_loaded=running),
            ("Dashboard pages", built, str(dist) if built else
             f"{dist} is missing. Build it with npm ci and npm run build in dashboard/, or upload the built dist folder."),
            ("Dashboard account", has_accounts, "found" if has_accounts else
             "none yet. Run in a terminal: .venv/bin/python -m src.dashboard.accounts add NAME --role approved_staff")]


def page(dist: Path = DIST) -> str:
    """The built front end as one HTML document, with the bridge first."""
    html = (dist / "index.html").read_text(encoding="utf-8")

    def inline(path: str) -> str:
        return (dist / path.lstrip("/")).read_text(encoding="utf-8")

    def script(code: str) -> str:
        return re.sub(r"</(script)", r"<\\/\1", code, flags=re.I)

    html = re.sub(r'<link rel="stylesheet"[^>]*href="([^"]+)"[^>]*>', lambda m: f"<style>{inline(m[1])}</style>", html)
    # Module scripts run after the page is parsed; an inline one keeps that behaviour.
    html = re.sub(r'<script type="module"[^>]*src="([^"]+)"[^>]*></script>',
                  lambda m: f'<script type="module">{script(inline(m[1]))}</script>', html)
    return html.replace("<head>", f"<head><script>{script(BRIDGE.read_text(encoding='utf-8'))}</script>", 1)


class Backend:
    """The child process, and the pipe to it. `on_reply` is called from a reading thread."""

    def __init__(self, command: list[str], env: dict, log: Path, on_reply: Callable[[dict], None] = lambda reply: None):
        log.parent.mkdir(parents=True, exist_ok=True)
        self.log, self.on_reply, self.lock = log, on_reply, threading.Lock()
        with log.open("w", encoding="utf-8") as stderr:
            self.process = subprocess.Popen(command, cwd=ROOT, env={**env, "PYTHONIOENCODING": "utf-8"}, stderr=stderr,
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
        if not json.loads(self.process.stdout.readline() or "{}").get("ready"):
            self.process.wait(timeout=10)
            lines = log.read_text(encoding="utf-8", errors="replace").strip().splitlines()
            raise RuntimeError(f"The dashboard backend did not start: {lines[-1] if lines else 'no message'} (full log: {log})")
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        for line in self.process.stdout:
            self.on_reply(json.loads(line))

    def send(self, message: dict) -> bool:
        try:
            with self.lock:
                self.process.stdin.write(json.dumps(message) + "\n")
                self.process.stdin.flush()
            return True
        except (OSError, ValueError):
            return False

    def stop(self) -> None:
        try:
            self.process.stdin.close()
            self.process.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            self.process.kill()


class Replies:
    """Each request is passed on once; its reply is kept until the page stops asking for it."""

    def __init__(self):
        self.seen: dict[str, set[str]] = {}  # page -> ids already passed on
        self.kept: dict[str, tuple[str, dict]] = {}  # id -> (page, reply)
        self.owner: dict[str, str] = {}

    def incoming(self, text: str) -> list[dict]:
        """The requests in this message that have not been passed on yet."""
        if not text:
            return []
        message = json.loads(text)
        page_id, pending = message["client"], message["pending"]
        waiting, seen = {m["id"] for m in pending}, self.seen.setdefault(page_id, set())
        self.kept = {i: entry for i, entry in self.kept.items() if entry[0] != page_id or i in waiting}
        new = [m for m in pending if m["id"] not in seen]
        for m in new:
            seen.add(m["id"])
            self.owner[m["id"]] = page_id
        return new

    def add(self, reply: dict) -> None:
        if reply.get("id") in self.owner:
            self.kept[reply["id"]] = (self.owner.pop(reply["id"]), reply)

    def text(self) -> str:
        return json.dumps([reply for _, reply in self.kept.values()])


class NotebookDashboard:
    """One view of the dashboard. A backend can be given to a new view, which then gets its replies."""

    def __init__(self, backend: Backend, document: str, height: int = 860):
        import ipywidgets as w
        self.replies, self.loop = Replies(), asyncio.get_running_loop()
        hidden = w.Layout(display="none")
        self.request, self.reply = w.Textarea(layout=hidden), w.Textarea(layout=hidden)
        self.request.add_class("skillalign-request")
        self.reply.add_class("skillalign-reply")
        frame = w.HTML('<button type="button" class="jupyter-button skillalign-open" style="margin-bottom:6px;width:auto">'
                       'Open in a new browser tab</button>'
                       f'<iframe title="SkillAlignRAG dashboard" srcdoc="{escape(document)}" '
                       f'style="width:100%;height:{height}px;border:1px solid #d0d7de;border-radius:8px"></iframe>')
        self.panel = w.VBox([self.request, self.reply, frame])
        self.panel.add_class("skillalign-dashboard")
        self.backend = backend
        # Widgets change only on the notebook's own loop, never from the reading thread.
        backend.on_reply = lambda reply: self.loop.call_soon_threadsafe(self._deliver, reply)
        self.request.observe(self._forward, names="value")

    def _forward(self, change: dict) -> None:
        for message in self.replies.incoming(change["new"]):
            if not self.backend.send(message):
                self._deliver({"id": message["id"], "status": 500, "body": json.dumps(
                    {"detail": "The dashboard backend has stopped. Run the notebook cell again."})})

    def _deliver(self, reply: dict) -> None:
        self.replies.add(reply)
        self.reply.value = self.replies.text()

    def close(self) -> None:
        for widget in (self.panel, *self.panel.children):
            widget.close()


def upload_running(workspace: Path = WORKSPACE) -> bool:
    return any(job["state"] in ("queued", "processing") for job in Workspace(workspace).jobs(limit=1000))


_current: NotebookDashboard | None = None


def open_dashboard(hf_home: str | None = None, reset: bool = False, height: int = 860):
    """The dashboard, to show as the last line of a cell. Running the cell again replaces the view but keeps the
    backend, so an upload in progress and the sign-in are not lost. The view must be new: JupyterLab closes the
    channels of widgets made before the page could display them, and those never work again.
    `reset=True` discards the uploads made here and starts again."""
    global _current
    backend = _current.backend if _current and _current.backend.process.poll() is None else None
    if backend and reset:
        if upload_running():
            print("An upload is still being processed, so nothing was reset. Wait for it to finish.")
        else:
            backend.stop()
            backend = None
    if _current:
        _current.close()
    if backend:
        _current = NotebookDashboard(backend, page(), height)
        return _current.panel
    if reset or not (WORKSPACE / "results.json").exists():
        print("Copying the course files and saved results (this can take a few minutes)…")
    command = [str(project_python()), "-m", "src.dashboard.pipe_backend", "--workspace", str(WORKSPACE), *(["--reset"] if reset else [])]
    print("The models are loading in the background. You can sign in now; an upload sent before they are ready waits for them.")
    _current = NotebookDashboard(Backend(command, stage_environment(hf_home), LOG), page(), height)
    return _current.panel
