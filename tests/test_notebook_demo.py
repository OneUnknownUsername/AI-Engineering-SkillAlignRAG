"""The JupyterLab upload demo. The pipeline stages are replaced by a stand-in, so no models or GPU are needed.
The panel tests need ipywidgets, which JupyterLab provides; they are skipped where it is not installed."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.common import ROOT
from src.config import AuditConfig
from src.dashboard import notebook_demo
from src.dashboard.workspace import COPIED_OUTPUTS, Workspace
from tests.test_dashboard_uploads import QUOTE, fake_pipeline, make_sources

HAS_WIDGETS = importlib.util.find_spec("ipywidgets") is not None
COURSE = "SAIA2143"


class SetupCheckTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.reference = self.root / "run" / "results.json"
        for path in (self.root / "data" / "courses", self.root / "outputs" / "models", self.reference.parent,
                     *(self.root / "outputs" / name for name in COPIED_OUTPUTS)):
            path.mkdir(parents=True)
        self.reference.write_text("{}")
        python = notebook_demo.project_python(self.root)
        python.parent.mkdir(parents=True)
        python.write_text("")
        self.hf_home = self.root / "hf"
        for model in (AuditConfig.llm_model, AuditConfig.nli_model):
            snapshot = self.hf_home / "hub" / f"models--{model.replace('/', '--')}" / "snapshots" / "abc"
            snapshot.mkdir(parents=True)
            (snapshot / "config.json").write_text("{}")

    def check(self, gpu=lambda python, env: ("B200", 45.0), hf_home=None):
        found = notebook_demo.check_setup(str(hf_home or self.hf_home), self.root, self.reference, gpu)
        return {what: (ready, detail) for what, ready, detail in found}

    def test_a_complete_setup_is_ready(self):
        checks = self.check()
        checks.pop("Upload button")  # Depends on the environment running the tests.
        self.assertTrue(all(ready for ready, _ in checks.values()), checks)

    def test_each_missing_part_is_named(self):
        (self.root / "outputs" / "indexes").rmdir()
        ready, detail = self.check()["Course files and saved results"]
        self.assertFalse(ready)
        self.assertIn("indexes", detail)
        ready, detail = self.check(hf_home=self.root / "elsewhere")["Downloaded models"]
        self.assertFalse(ready)
        self.assertIn("HF_HOME", detail)

    def test_no_gpu_or_a_busy_gpu_is_a_problem(self):
        def none(python, env):
            raise RuntimeError("no GPU found")
        self.assertFalse(self.check(gpu=none)["GPU"][0])
        ready, detail = self.check(gpu=lambda python, env: ("B200", 12.0))["GPU"]
        self.assertFalse(ready)
        self.assertIn("Shut down other notebooks", detail)

    def test_the_stage_environment(self):
        with mock.patch.dict(os.environ, {"MPLBACKEND": "inline", "TRANSFORMERS_CACHE": "/old", "HF_HOME": "/other"}):
            env = notebook_demo.stage_environment("/models")
            self.assertEqual(notebook_demo.model_cache(env), Path(env["HF_HOME"]) / "hub")
            self.assertNotIn("MPLBACKEND", env)
            self.assertNotIn("TRANSFORMERS_CACHE", env)
            self.assertEqual(notebook_demo.stage_environment()["TRANSFORMERS_CACHE"], "/old")

    def test_models_in_the_home_folder_are_found_when_hf_home_lacks_them(self):
        home = self.root / "home"
        (home / ".cache").mkdir(parents=True)
        self.hf_home.rename(home / ".cache" / "huggingface")
        with mock.patch.dict(os.environ, {"HF_HOME": str(self.root / "scratch")}), \
                mock.patch.object(Path, "home", lambda: home):
            os.environ.pop("TRANSFORMERS_CACHE", None)
            self.assertEqual(notebook_demo.missing_models(notebook_demo.stage_environment()), [])

    def test_the_runner_uses_the_given_python_and_reports_failures(self):
        log = self.root / "job.log"
        run = notebook_demo.make_runner(Path(sys.executable), notebook_demo.stage_environment())
        run(["src.dashboard.reaudit", "--help"], log)
        self.assertIn("--course", log.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(RuntimeError, "src.dashboard.reaudit failed: .*required"):
            run(["src.dashboard.reaudit"], log)


@unittest.skipUnless(HAS_WIDGETS, "ipywidgets is not installed")
class PanelTest(unittest.TestCase):
    def make(self, runner=None):
        self.tmp = Path(tempfile.mkdtemp())
        self.data, outputs, reference = make_sources(self.tmp)

        def fresh():
            return Workspace.create(self.tmp / "workspace", self.data, outputs, reference, runner=runner or fake_pipeline()).open()
        demo = notebook_demo.UploadDemo(fresh(), reset=fresh)
        demo.course.value = COURSE
        return demo

    def submit(self, demo, name="new.pdf", content=b"%PDF new"):
        demo.declared.value = True
        return demo.submit([(name, content)])

    def test_an_upload_shows_progress_then_the_new_results(self):
        demo = self.make()
        self.assertTrue(self.submit(demo))
        self.assertTrue(demo.button.disabled)
        self.assertIn("<i>Pending</i>", demo.results.value)
        demo.workspace.process_next()
        demo.refresh()
        self.assertFalse(demo.button.disabled)
        self.assertIn("Finished", demo.progress.value)
        self.assertEqual(demo.results.value.count("(changed)"), 2)
        self.assertIn(QUOTE, demo.results.value)
        original = next((self.data / "courses").glob(COURSE + "*")) / "02_Lecture_Slides_Taught"
        self.assertEqual([p.name for p in original.iterdir()], ["week1.pdf"])

    def test_the_confirmation_and_the_formats_are_checked(self):
        demo = self.make()
        self.assertFalse(demo.submit([("new.pdf", b"%PDF")]))
        self.assertIn("confirmation box", demo.message.value)
        self.assertFalse(self.submit(demo, "notes.txt"))
        self.assertIn("Unsupported format", demo.message.value)
        self.assertEqual(demo.workspace.jobs(), [])

    def test_only_one_upload_at_a_time_and_each_needs_a_new_confirmation(self):
        demo = self.make()
        self.submit(demo)
        self.assertFalse(demo.declared.value)
        self.assertFalse(self.submit(demo, "second.pdf"))
        self.assertIn("still being processed", demo.message.value)

    def test_a_failed_stage_is_shown(self):
        demo = self.make(fake_pipeline(fail_at="src.dashboard.reaudit"))
        self.submit(demo)
        demo.workspace.process_next()
        demo.refresh()
        self.assertIn("Update failed", demo.progress.value)
        self.assertNotIn("(changed)", demo.results.value)
        self.assertFalse(demo.button.disabled)

    def test_files_already_on_the_server(self):
        demo = self.make()
        demo.upload_path(self.tmp / "absent.pdf")
        self.assertIn("File not found", demo.message.value)
        (self.tmp / "large.pdf").write_bytes(b"%PDF large")
        demo.declared.value = True
        demo.upload_path(self.tmp / "large.pdf")
        self.assertEqual(demo.job()["files"][0]["name"], "large.pdf")

    def test_opening_the_demo_again_keeps_the_running_upload(self):
        demo = self.make()
        self.submit(demo)
        again = demo.reopened()
        self.assertIsNot(again.panel, demo.panel)
        self.assertEqual((again.job_id, again.course.value, again.button.disabled), (demo.job_id, COURSE, True))
        again.workspace.process_next()
        again.refresh()
        self.assertEqual(again.results.value.count("(changed)"), 2)

    def test_start_again_discards_the_uploads(self):
        demo = self.make()
        self.submit(demo)
        demo.reset()
        self.assertIsNotNone(demo.job_id)  # Refused while an upload is running.
        demo.workspace.process_next()
        demo.reset()
        self.assertEqual((demo.job_id, demo.workspace.jobs(), demo.results.value), (None, [], ""))

    def test_file_names_and_page_text_cannot_add_html(self):
        job = {"files": [{"name": "<img src=x>.pdf", "outcome": "failed", "reason": "<script>"}]}
        shown = notebook_demo.files_html(job)
        self.assertNotIn("<img", shown)
        self.assertNotIn("<script", shown)
        page = notebook_demo.quote_html({"text": "a <b>big</b> claim", "highlight": [2, 12], "quote": "x"})
        self.assertIn("<mark>&lt;b&gt;big&lt;/b&gt;</mark>", page)
        self.assertNotIn("<b>", page)


class NotebookFileTest(unittest.TestCase):
    def test_the_committed_notebooks_have_no_outputs(self):
        for name in ("upload_demo.ipynb", "dashboard.ipynb"):
            notebook = json.loads((ROOT / "notebooks" / name).read_text(encoding="utf-8"))
            code = [c for c in notebook["cells"] if c["cell_type"] == "code"]
            self.assertTrue(code)
            self.assertTrue(all(not c["outputs"] and c["execution_count"] is None for c in code))
            self.assertNotIn("widgets", notebook["metadata"])


if __name__ == "__main__":
    unittest.main()
