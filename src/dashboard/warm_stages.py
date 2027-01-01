"""Keeps the models loaded between uploads, so each upload skips most of its start-up time.

Normally each stage of an upload (reading, indexing, re-auditing) is a new program that loads its
libraries and models again. `WarmStages` starts one helper process that loads them once and then
runs the same stage code for every upload. The stages, models and settings are the same, so the
results are too. If the helper cannot start or stops, uploads use the normal way.

The helper holds its GPU memory until the dashboard closes.
"""
from __future__ import annotations

import functools
import json
import os
import subprocess
import sys
import threading
import traceback
from pathlib import Path
from time import perf_counter
from typing import Callable

from src.common import ROOT

STAGES = ("src.pipeline_a_course_ingestion", "src.build_indexes", "src.dashboard.reaudit")


class WarmStages:
    """Runs upload stages in the helper; called as Workspace calls its runner, with (module_args, log)."""

    def __init__(self, python: str | Path, env: dict, log: Path, cold: Callable[[list[str], Path], None],
                 command: list[str] | None = None):
        self.cold, self.lock, self.process, self.ready = cold, threading.Lock(), None, None
        try:
            with Path(log).open("w", encoding="utf-8") as stderr:
                self.process = subprocess.Popen(command or [str(python), "-m", "src.dashboard.warm_stages"], cwd=ROOT,
                                                env={**env, "PYTHONIOENCODING": "utf-8"}, stdin=subprocess.PIPE,
                                                stdout=subprocess.PIPE, stderr=stderr, encoding="utf-8")
        except OSError:
            self.ready = False

    def _ask(self, message: dict | None = None) -> dict | None:
        """The helper's next reply, or None if it has stopped."""
        try:
            if message is not None:
                self.process.stdin.write(json.dumps(message) + "\n")
                self.process.stdin.flush()
            line = self.process.stdout.readline()
            return json.loads(line) if line else None
        except (OSError, ValueError):
            return None

    def __call__(self, module_args: list[str], log: Path) -> None:
        with self.lock:
            if self.ready is None:  # The first upload waits here if the models are still loading.
                self.ready = bool((self._ask() or {}).get("ready"))
            reply = self._ask({"args": module_args, "log": str(log)}) if self.ready else None
            if reply is None:
                self.ready = False
                self.stop()  # Frees its GPU memory before the stage loads the models itself.
        if reply is None:
            self.cold(module_args, log)
        elif reply.get("error"):
            raise RuntimeError(f"{module_args[0]} failed: {reply['error'][:300]} (full log: {log})")

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.kill()
            self.process.wait(timeout=30)


# ---------- the helper process ----------

def load_models() -> tuple:
    """Everything the stages load, in the order a normal re-audit uses: embedding model, verifier, then LLM."""
    from src import build_indexes, pipeline_a_course_ingestion  # noqa: F401 (imported now, so uploads do not wait for it)
    from src.citation_span_verifier import NLIVerifier
    from src.config import AuditConfig
    from src.llm_judgement_service import LLMJudgementService
    # Indexing and retrieval both ask for the embedding model through this name.
    build_indexes.load_model = functools.lru_cache(maxsize=1)(build_indexes.load_model)
    config = AuditConfig(offline=True)
    nli = NLIVerifier(config)
    return nli, LLMJudgementService(config)


def run_stage(module_args: list[str], models: tuple) -> None:
    module, *args = module_args
    if module not in STAGES:
        raise ValueError(f"Unknown stage: {module}")
    sys.argv = [module, *args]
    if module == "src.dashboard.reaudit":
        from src.dashboard import reaudit
        reaudit.main(models)
    elif module == "src.build_indexes":
        from src import build_indexes
        build_indexes.main()
    else:
        from src import pipeline_a_course_ingestion
        pipeline_a_course_ingestion.main()


def serve(source, reply: Callable[[dict], None], models: tuple, run: Callable[[list[str], tuple], None] = run_stage) -> None:
    for line in source:
        message = json.loads(line)
        error = None
        # The stage's own messages go to this upload's log, as they do when it is a separate program.
        kept = os.dup(1), os.dup(2)
        with open(message["log"], "a", encoding="utf-8") as log:
            log.write(f"\n$ python -m {' '.join(message['args'])}   (models already loaded)\n")
            log.flush()
            os.dup2(log.fileno(), 1)
            os.dup2(log.fileno(), 2)
            try:
                run(message["args"], models)
            except SystemExit as stop:
                if stop.code:
                    error = f"stopped with exit code {stop.code}"
            except Exception as problem:
                traceback.print_exc()
                error = f"{type(problem).__name__}: {problem}"
            finally:
                sys.stdout.flush()
                sys.stderr.flush()
                for saved, target in zip(kept, (1, 2)):
                    os.dup2(saved, target)
                    os.close(saved)
        reply({"error": error})


def main() -> None:
    # Keep stdout for replies only, and keep the requests away from programs the stages start.
    sink = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
    os.dup2(2, 1)
    source = open(os.dup(0), encoding="utf-8")
    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)

    def reply(message: dict) -> None:
        sink.write(json.dumps(message) + "\n")
        sink.flush()

    started = perf_counter()
    models = load_models()
    print(f"Models loaded in {perf_counter() - started:.1f} s", file=sys.stderr, flush=True)
    reply({"ready": True})
    serve(source, reply, models)


if __name__ == "__main__":
    main()
