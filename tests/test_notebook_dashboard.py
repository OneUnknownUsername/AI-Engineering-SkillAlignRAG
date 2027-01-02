"""The dashboard inside JupyterLab: the pipe to the backend, and the page shown in the notebook.
The pipeline stages are replaced by a stand-in, so no models or GPU are needed."""
import asyncio
import base64
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from src.common import ROOT
from src.dashboard import notebook_dashboard, notebook_session
from src.dashboard.accounts import STAFF_ROLE, AccountStore
from src.dashboard.app import create_app
from src.dashboard.notebook_dashboard import Backend, Replies
from src.dashboard.pipe_backend import PipeBackend, serve
from src.dashboard.workspace import Workspace
from tests.test_dashboard_uploads import fake_pipeline, make_sources


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


class PipeBackendTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        data, outputs, reference = make_sources(tmp)
        self.workspace = Workspace.create(tmp / "workspace", data, outputs, reference, runner=fake_pipeline()).open()
        accounts = AccountStore(tmp / "accounts.json")
        accounts.add("staff1", "staff password", [STAFF_ROLE])
        accounts.add("viewer1", "viewer password", [])
        self.backend = PipeBackend(create_app(None, accounts, workspace=self.workspace))
        self.loop = asyncio.new_event_loop()
        self.addCleanup(self.loop.close)

    def ask(self, path, method="GET", body=None, **message):
        if body is not None:
            message |= {"type": "application/json", "data": b64(json.dumps(body).encode())}
        reply = self.loop.run_until_complete(self.backend.handle({"id": "1", "path": path, "method": method, **message}))
        return reply["status"], json.loads(reply["body"])

    def sign_in(self, name="staff1", password="staff password"):
        return self.ask("/api/sign-in", "POST", {"username": name, "password": password})[0]

    def form(self, content):
        parts = [("course", b"SAIA2143"), ("level", b"Taught"), ("declaration", b"true")]
        body = b"".join(b'--X\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (k.encode(), v) for k, v in parts)
        return body + b'--X\r\nContent-Disposition: form-data; name="files"; filename="new.pdf"\r\n\r\n' + content + b"\r\n--X--\r\n"

    def test_every_request_still_needs_sign_in(self):
        self.assertEqual(self.ask("/api/overview")[0], 401)
        self.assertEqual(self.sign_in(password="wrong password"), 401)
        self.assertEqual(self.sign_in(), 200)
        self.assertEqual(self.ask("/api/overview")[0], 200)
        self.ask("/api/sign-out", "POST")
        self.assertEqual(self.ask("/api/overview")[0], 401)

    def test_an_upload_sent_in_parts_arrives_whole(self):
        self.sign_in()
        content = bytes(range(256)) * 40
        body, step = self.form(content), 3000
        for part in range(0, len(body), step):
            status, _ = self.ask(None, transfer="t", part=part // step, data=b64(body[part:part + step]))
            self.assertEqual(status, 200)
        status, job = self.ask("/api/uploads", "POST", type="multipart/form-data; boundary=X", transfer="t")
        self.assertEqual((status, job["state"]), (200, "queued"))
        self.assertEqual((self.workspace.path / "incoming" / job["id"] / "new.pdf").read_bytes(), content)
        self.assertEqual(self.backend.transfers, {})

    def test_only_approved_staff_can_upload(self):
        self.sign_in("viewer1", "viewer password")
        status, _ = self.ask("/api/uploads", "POST", type="multipart/form-data; boundary=X", data=b64(self.form(b"%PDF")))
        self.assertEqual((status, self.workspace.jobs()), (403, []))

    def test_missing_parts_and_other_paths_are_refused(self):
        self.assertEqual(self.ask(None, transfer="t", part=1, data="AAAA")[0], 413)
        self.assertEqual(self.ask("/api/uploads", "POST", transfer="t")[0], 500)
        self.assertEqual(self.ask("http://example.com/api/me")[0], 404)

    def test_requests_are_answered_line_by_line(self):
        sink = io.StringIO()
        serve(self.backend, ['{"id": "a", "path": "/api/health"}\n', "\n", '{"id": "b", "path": "/api/me"}\n'], sink)
        deadline = time.time() + 10
        while sink.getvalue().count("\n") < 3 and time.time() < deadline:
            time.sleep(0.02)
        replies = [json.loads(line) for line in sink.getvalue().splitlines()]
        self.assertEqual(replies[0], {"ready": True})
        self.assertEqual({r["id"]: r["status"] for r in replies[1:]}, {"a": 200, "b": 401})


class RepliesTest(unittest.TestCase):
    def ask(self, replies, page, *ids):
        return [m["id"] for m in replies.incoming(json.dumps({"client": page, "pending": [{"id": i} for i in ids]}))]

    def test_a_repeated_request_is_passed_on_once_and_its_reply_kept_until_read(self):
        replies = Replies()
        self.assertEqual(self.ask(replies, "p", "1"), ["1"])
        self.assertEqual(self.ask(replies, "p", "1", "2"), ["2"])
        replies.add({"id": "1", "status": 200})
        self.assertEqual(self.ask(replies, "p", "1", "2"), [])
        self.assertEqual(json.loads(replies.text()), [{"id": "1", "status": 200}])
        self.ask(replies, "p", "2")
        self.assertEqual(json.loads(replies.text()), [])

    def test_two_views_do_not_drop_each_others_replies(self):
        replies = Replies()
        self.ask(replies, "p", "p1")
        replies.add({"id": "p1"})
        self.ask(replies, "q", "q1")
        self.assertEqual(json.loads(replies.text()), [{"id": "p1"}])


class PageAndProcessTest(unittest.TestCase):
    def test_the_page_is_one_document_with_the_bridge_first(self):
        dist = Path(tempfile.mkdtemp())
        (dist / "assets").mkdir()
        (dist / "assets" / "a.js").write_text('const x = "</script>\\n";')
        (dist / "assets" / "a.css").write_text("body { color: red }")
        (dist / "index.html").write_text('<html><head><script type="module" crossorigin src="/assets/a.js"></script>'
                                         '<link rel="stylesheet" crossorigin href="/assets/a.css"></head><body></body></html>')
        page = notebook_dashboard.page(dist)
        self.assertNotIn("/assets/", page)
        self.assertIn("body { color: red }", page)
        self.assertIn('const x = "<\\/script>\\n";', page)
        self.assertLess(page.index("window.fetch ="), page.index("const x"))

    def test_missing_pages_and_account_are_reported(self):
        missing = Path(tempfile.mkdtemp()) / "nothing"
        checks = {what: ready for what, ready, _ in notebook_dashboard.check_setup(dist=missing, accounts=missing)}
        self.assertFalse(checks["Dashboard pages"] or checks["Dashboard account"])

    def test_a_backend_that_cannot_start_gives_its_reason(self):
        log = Path(tempfile.mkdtemp()) / "backend.log"
        with self.assertRaisesRegex(RuntimeError, "no such data"):
            Backend([sys.executable, "-c", "raise SystemExit('no such data')"], dict(os.environ), log)

    def test_no_port_is_opened(self):
        for name in ("pipe_backend.py", "notebook_dashboard.py", "notebook_session.py"):
            source = (ROOT / "src" / "dashboard" / name).read_text(encoding="utf-8")
            self.assertNotRegex(source, r"uvicorn|import socket|\.bind\(|\.listen\(")


@unittest.skipUnless(importlib.util.find_spec("ipywidgets"), "ipywidgets is not installed")
class ReopenTest(unittest.TestCase):
    def test_opening_again_gives_new_widgets_on_the_same_backend(self):
        command = [sys.executable, "-c", "import sys\nprint('{\"ready\": true}', flush=True)\nsys.stdin.read()"]
        backend = Backend(command, dict(os.environ), Path(tempfile.mkdtemp()) / "backend.log")
        self.addCleanup(backend.stop)

        async def reopen():
            first = notebook_dashboard.NotebookDashboard(backend, "<p></p>")
            with mock.patch.object(notebook_dashboard, "_current", first), \
                    mock.patch.object(notebook_dashboard, "page", lambda: "<p></p>"):
                return first, notebook_dashboard.open_dashboard(), notebook_dashboard._current
        first, panel, second = asyncio.run(reopen())
        self.assertIsNot(panel, first.panel)
        self.assertIs(second.panel, panel)
        self.assertIs(second.backend, backend)
        self.assertIsNone(backend.process.poll())


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.data = self.tmp / "jupyter-data"
        self.data.mkdir()
        self.display = self.tmp / "conda" / "share" / "jupyter" / notebook_session.DISPLAY
        self.display.mkdir(parents=True)
        (self.display / "package.json").write_text("{}")

    def test_the_kernel_and_the_display_package_are_added_and_can_be_added_again(self):
        for _ in range(2):
            notebook_session.install(Path("/conda/bin/python"), self.display, [self.data])
        kernel = json.loads((self.data / "kernels" / "skillalign" / "kernel.json").read_text())
        self.assertEqual(Path(kernel["argv"][0]), Path("/conda/bin/python"))
        self.assertTrue((self.data / notebook_session.DISPLAY / "package.json").is_file())

    def prepare(self, has_widgets, found):
        with mock.patch.object(notebook_session.importlib.util, "find_spec", lambda name: has_widgets or None), \
                mock.patch.object(notebook_session, "widget_python", lambda pattern: found), \
                mock.patch.object(notebook_session, "jupyter_folders", lambda: [self.data]), \
                contextlib.redirect_stdout(io.StringIO()) as shown:
            return notebook_session.prepare(), shown.getvalue()

    def test_a_kernel_with_widgets_needs_no_setup(self):
        self.assertEqual(self.prepare(True, None), (True, ""))
        self.assertEqual(list(self.data.iterdir()), [])

    def test_a_kernel_without_widgets_is_set_up_or_the_reason_is_given(self):
        ready, shown = self.prepare(False, (Path("/conda/bin/python"), self.display))
        self.assertFalse(ready)
        self.assertIn("choose 'SkillAlign Dashboard'", shown)
        ready, shown = self.prepare(False, None)
        self.assertFalse(ready)
        self.assertIn("PROBLEM", shown)


if __name__ == "__main__":
    unittest.main()
