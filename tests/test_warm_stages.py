"""The helper that keeps the models loaded between uploads. Stand-ins replace the models, so no GPU is needed."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.dashboard import warm_stages
from src.dashboard.warm_stages import WarmStages

# A real helper process with stand-in stages: one prints, one fails, one exits and one crashes the process.
HELPER = """
import os, sys
from src.dashboard import warm_stages as w
count = []
def run(args, models):
    count.append(args)
    print("stage output", models, len(count), flush=True)
    if args[0] == "fail": raise ValueError("bad page")
    if args[0] == "exit": sys.exit(3)
    if args[0] == "crash": os._exit(1)
w.load_models = lambda: ("loaded once",)
w.run_stage = run
serve = w.serve
w.serve = lambda source, reply, models: serve(source, reply, models, run)
w.main()
"""


class WarmStagesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.log, self.cold = self.tmp / "job.log", []

    def start(self, code=HELPER):
        stages = WarmStages(sys.executable, dict(os.environ), self.tmp / "helper.log",
                            lambda args, log: self.cold.append(args), command=[sys.executable, "-c", code])
        self.addCleanup(stages.process.stdout.close)
        self.addCleanup(stages.process.stdin.close)
        self.addCleanup(stages.stop)
        return stages

    def test_one_process_runs_every_stage_and_logs_to_the_upload(self):
        stages = self.start()
        pid = stages.process.pid
        stages(["read"], self.log)
        stages(["index"], self.log)
        text = self.log.read_text(encoding="utf-8")
        self.assertIn("$ python -m read", text)
        self.assertIn("stage output ('loaded once',) 2", text)
        self.assertEqual((stages.process.pid, self.cold), (pid, []))

    def test_a_failed_stage_is_reported_and_the_helper_carries_on(self):
        stages = self.start()
        with self.assertRaisesRegex(RuntimeError, "fail failed: ValueError: bad page"):
            stages(["fail"], self.log)
        self.assertIn("Traceback", self.log.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(RuntimeError, "exit code 3"):
            stages(["exit"], self.log)
        stages(["read"], self.log)
        self.assertEqual(self.cold, [])

    def test_a_helper_that_cannot_load_the_models_falls_back(self):
        stages = self.start("raise SystemExit('no GPU')")
        stages(["read"], self.log)
        stages(["index"], self.log)
        self.assertEqual(self.cold, [["read"], ["index"]])

    def test_a_crash_falls_back_for_that_stage_and_later_ones(self):
        stages = self.start()
        stages(["crash"], self.log)
        stages(["read"], self.log)
        self.assertEqual(self.cold, [["crash"], ["read"]])
        self.assertIsNotNone(stages.process.poll())

    def test_stop_ends_the_helper(self):
        stages = self.start()
        stages.stop()
        self.assertIsNotNone(stages.process.poll())

    def test_only_upload_stages_can_run(self):
        with self.assertRaisesRegex(ValueError, "Unknown stage"):
            warm_stages.run_stage(["src.pipeline_b_indsf_skills"], ())

    def test_the_re_audit_gets_the_loaded_models(self):
        with mock.patch("src.dashboard.reaudit.main") as main, mock.patch.object(sys, "argv", ["test"]):
            warm_stages.run_stage(["src.dashboard.reaudit", "--course", "X"], ("nli", "llm"))
            self.assertEqual(sys.argv, ["src.dashboard.reaudit", "--course", "X"])
        main.assert_called_once_with(("nli", "llm"))


if __name__ == "__main__":
    unittest.main()
