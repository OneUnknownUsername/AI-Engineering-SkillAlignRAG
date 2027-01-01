"""Live upload demo inside JupyterLab (notebooks/upload_demo.ipynb).

The same upload job as the dashboard (src.dashboard.workspace), with an Upload button in a notebook
instead of a web page, so it opens no port. The notebook runs on JupyterLab's own Python, which needs
only ipywidgets; the job's stages run in the project's .venv, on the GPU of this session.

The demo has its own workspace, so uploads never change data/courses, the saved reference run or the
dashboard's workspace. Everything is shown in widgets, so course text is not saved in the notebook.
"""
from __future__ import annotations

import asyncio
import getpass
import importlib.util
import json
import os
import subprocess
from html import escape
from pathlib import Path
from time import monotonic
from typing import Callable

from src.common import COURSES, ROOT
from src.config import AuditConfig
from src.dashboard.data import LEVEL_ORDER
from src.dashboard.workspace import ACCEPTED, COPIED_OUTPUTS, DEFAULT_REFERENCE, UploadError, Workspace

DEMO_WORKSPACE = ROOT / "outputs" / "dashboard" / "demo_workspace"
DROP_FOLDER = ROOT / "outputs" / "dashboard" / "demo_uploads"  # Git-ignored, like all of outputs/.
MIN_FREE_GB = 35  # Qwen2.5-14B in 16-bit precision, the verifier and working space.
LEVEL_LABELS = {"CLO": "CLO (course information)", "Taught": "Taught (lecture slides)", "Assessed": "Assessed (assessments)"}
STAGES = ("Saving the files", "Reading the documents", "Updating the search indexes", "Re-auditing the affected cells")
COLOURS = {"Supported": "#1a7f37", "Not Found": "#57606a", "Insufficient Evidence": "#9a6700", "Generation Error": "#cf222e"}
DECLARATION = "I confirm these files are approved course materials and contain no student submissions."


# ---------- running the stages ----------

def project_python(root: Path = ROOT) -> Path:
    return root / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")


def missing_models(env: dict) -> list[str]:
    cache = model_cache(env)
    return [m for m in (AuditConfig.llm_model, AuditConfig.nli_model)
            if not any((cache / f"models--{m.replace('/', '--')}" / "snapshots").glob("*/config.json"))]


def stage_environment(hf_home: str | None = None) -> dict:
    """The notebook's environment, without the plotting setting that only its own Python understands.
    Without `hf_home`, the home folder's model cache is used if only that one holds the models."""
    env = {k: v for k, v in os.environ.items() if k != "MPLBACKEND"}
    home = Path.home() / ".cache" / "huggingface"
    if not hf_home and missing_models(env) and not missing_models({"HF_HOME": str(home)}):
        hf_home = str(home)
    if hf_home:
        env.pop("TRANSFORMERS_CACHE", None)  # It would take precedence over HF_HOME.
        env["HF_HOME"] = str(Path(hf_home).expanduser())
    return env


def make_runner(python: Path, env: dict) -> Callable:
    def run(module_args: list[str], log: Path) -> None:
        with Path(log).open("a", encoding="utf-8") as handle:
            handle.write(f"\n$ python -m {' '.join(module_args)}\n")
            handle.flush()
            result = subprocess.run([str(python), "-m", *module_args], cwd=ROOT, env=env, stdout=handle, stderr=subprocess.STDOUT)
        if result.returncode:
            lines = Path(log).read_text(encoding="utf-8", errors="replace").strip().splitlines()
            raise RuntimeError(f"{module_args[0]} failed: {lines[-1].strip()[:300]} (full log: {log})")
    return run


# ---------- checks before the demo ----------

def model_cache(env: dict) -> Path:
    """Where the re-audit looks for the models, as in AuditConfig.model_options."""
    if env.get("TRANSFORMERS_CACHE"):
        return Path(env["TRANSFORMERS_CACHE"])
    return Path(env["HF_HOME"]) / "hub" if env.get("HF_HOME") else Path.home() / ".cache" / "huggingface" / "hub"


def gpu_memory(python: Path, env: dict) -> tuple[str, float]:
    code = ("import json, torch; free, total = torch.cuda.mem_get_info(0); "
            "print(json.dumps([torch.cuda.get_device_name(0), free / 1e9]))")
    result = subprocess.run([str(python), "-c", code], env=env, capture_output=True, text=True, timeout=300)
    if result.returncode:
        raise RuntimeError((result.stderr.strip().splitlines() or ["no GPU found"])[-1])
    name, free = json.loads(result.stdout.strip().splitlines()[-1])
    return name, free


def check_setup(hf_home: str | None = None, root: Path = ROOT, reference: Path = DEFAULT_REFERENCE,
                gpu: Callable = gpu_memory, models_loaded: bool = False) -> list[tuple[str, bool, str]]:
    """(what, ready, detail) for everything an upload needs. Reads only; changes nothing.
    With `models_loaded`, this notebook already holds the GPU memory, so its free space is not checked."""
    env, python = stage_environment(hf_home), project_python(root)
    checks = [("Upload button", importlib.util.find_spec("ipywidgets") is not None, "ipywidgets in this kernel"),
              ("Project environment", python.exists(), str(python))]
    missing = [str(p) for p in (root / "data" / "courses", *(root / "outputs" / n for n in COPIED_OUTPUTS),
                                root / "outputs" / "models", reference) if not p.exists()]
    checks.append(("Course files and saved results", not missing, "missing: " + ", ".join(missing) if missing else "found"))
    cache, absent = model_cache(env), missing_models(env)
    checks.append(("Downloaded models", not absent, f"not in {cache}: {', '.join(absent)}. Set HF_HOME in the first cell."
                   if absent else str(cache)))
    if models_loaded:
        return [*checks, ("GPU", True, "in use by this notebook's dashboard")]
    try:
        name, free = gpu(python, env)
        enough = free >= MIN_FREE_GB
        checks.append(("GPU", enough, f"{name}, {free:.0f} GB free" + ("" if enough else
                       f"; about {MIN_FREE_GB} GB is needed. Shut down other notebooks that use the GPU.")))
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        checks.append(("GPU", False, f"{error}. Start JupyterLab in a GPU session."))
    return checks


def print_checks(checks: list[tuple[str, bool, str]]) -> bool:
    for what, ready, detail in checks:
        print(f"{'OK     ' if ready else 'PROBLEM'}  {what}: {detail}")
    ready = all(ok for _, ok, _ in checks)
    print("\nReady for an upload." if ready else "\nFix the problems above before uploading.")
    return ready


# ---------- what the panel shows ----------

def badge(status: str | None) -> str:
    return f'<b style="color:{COLOURS.get(status, "#57606a")}">{escape(status or "—")}</b>'


def progress_html(job: dict, seconds: float) -> str:
    if job["state"] == "failed":
        return f'<p style="color:#cf222e"><b>Update failed.</b> {escape(job["error"] or "")}</p>'
    current = len(STAGES) if job["state"] == "completed" else STAGES.index(job["stage"]) if job["stage"] in STAGES else -1
    steps = "".join(f'<li style="{"font-weight:bold" if i == current else "color:#1a7f37" if i < current else "color:#8c959f"}">'
                    f'{"✓ " if i < current else "▶ " if i == current else ""}{escape(stage)}</li>' for i, stage in enumerate(STAGES))
    title = "Finished" if job["state"] == "completed" else "Working"
    return f'<p><b>{title}</b>, {seconds:.0f} s</p><ol style="margin:0">{steps}</ol>'


def files_html(job: dict) -> str:
    rows = "".join(f"<li>{escape(f['name'])}: {escape(f['outcome'])}" + (f", {f['pages']} pages" if f.get("pages") else "")
                   + (", replaced the earlier file" if f.get("replaced") else "")
                   + (f". {escape(f['reason'])}" if f.get("reason") else "") + "</li>" for f in job["files"])
    update = job.get("index_update")
    index = (f"<p>Search index: {len(update['stores_rebuilt'])} of {update['stores_total']} parts rebuilt, "
             f"{update['vectors_computed']} new page vectors.</p>") if update else ""
    return f"<ul>{rows}</ul>{index}"


def quote_html(source: dict) -> str:
    """The cited page's text, with the verified quote highlighted."""
    text, span = source["text"], source["highlight"]
    if not span:
        return f"<blockquote>{escape(source['quote'])}</blockquote>"
    start, end = span
    return (f'<div style="white-space:pre-wrap;border-left:3px solid #d0d7de;padding-left:8px">{escape(text[:start])}'
            f'<mark>{escape(text[start:end])}</mark>{escape(text[end:])}</div>')


def evidence_html(workspace: Workspace, course: str, skill: str, level: str) -> str:
    cell = workspace.view.cell(course, skill, level)
    if not cell["citation"]:
        return escape(cell["reason"] or cell["note"] or "")
    citation, score = cell["citation"], (cell["nli"] or {}).get("entailment")
    where = f"{Path(citation['source_file']).name}, page {citation['page_or_slide']}"
    score_text = f", verifier score {score:.0%}" if score is not None else ""
    try:
        body = quote_html(workspace.view.source(course, skill, level))
    except LookupError:
        body = f"<blockquote>{escape(citation['quote'])}</blockquote>"
    return f"<details><summary>{escape(where)}{score_text}</summary>{body}</details>"


def results_html(workspace: Workspace, course: str, level: str, before: dict) -> str:
    """One row per skill at the uploaded course and level: the result before, now, and its evidence."""
    rows = []
    for row in workspace.view.rows(course=course):
        skill, now = row["skill_id"], row["levels"][level]
        done = now["state"] == "complete"
        changed = done and before.get(skill) != now["status"]
        state = badge(now["status"]) if done else f"<i>{escape(now['state'].capitalize())}</i>"
        rows.append(f'<tr style="vertical-align:top{";background:#fff8c5;color:#1f2328" if changed else ""}">'
                    f'<td style="padding:4px 10px">{escape(skill)} {escape(row["skill_name"])}</td>'
                    f'<td style="padding:4px 10px">{badge(before.get(skill))}</td>'
                    f'<td style="padding:4px 10px">{state}{" (changed)" if changed else ""}</td>'
                    f'<td style="padding:4px 10px;max-width:560px">{evidence_html(workspace, course, skill, level) if done else ""}</td></tr>')
    return (f"<h3>{escape(course)} {escape(COURSES[course])}: {escape(level)}</h3><table><tr>"
            + "".join(f'<th style="text-align:left;padding:4px 10px">{h}</th>' for h in ("Skill", "Before", "Now", "Evidence"))
            + f"</tr>{''.join(rows)}</table>")


# ---------- the panel ----------

class UploadDemo:
    def __init__(self, workspace: Workspace, reset: Callable[[], Workspace] | None = None):
        import ipywidgets as w
        self.workspace, self.make_fresh = workspace, reset
        self.job_id, self.before, self.started, self.task = None, {}, 0.0, None
        wide = w.Layout(width="520px")
        style = {"description_width": "80px"}
        self.course = w.Dropdown(options=[(f"{c} {t}", c) for c, t in COURSES.items()], description="Course", layout=wide, style=style)
        self.level = w.Dropdown(options=[(LEVEL_LABELS[l], l) for l in LEVEL_ORDER], value="Taught", description="Category",
                                layout=wide, style=style)
        self.files = w.FileUpload(accept=",".join(sorted(ACCEPTED)), multiple=True, description="Choose files")
        self.declared = w.Checkbox(description=DECLARATION, indent=False, layout=w.Layout(width="auto"))
        self.button = w.Button(description="Upload", button_style="primary", icon="upload")
        self.reset_button = w.Button(description="Start again", tooltip="Discard the demo uploads", icon="undo")
        self.message, self.progress, self.results = w.HTML(), w.HTML(), w.HTML()
        self.button.on_click(lambda _: self.submit_selected())
        self.reset_button.on_click(lambda _: self.reset())
        self.panel = w.VBox([self.course, self.level, self.files, self.declared,
                             w.HBox([self.button, self.reset_button]), self.message, self.progress, self.results])

    def job(self) -> dict | None:
        return next((j for j in self.workspace.jobs(limit=1000) if j["id"] == self.job_id), None)

    def busy(self) -> bool:
        job = self.job()
        return bool(job) and job["state"] in ("queued", "processing")

    def say(self, text: str, problem: bool = False) -> None:
        self.message.value = f'<p style="{"color:#cf222e" if problem else ""}">{escape(text)}</p>' if text else ""

    def submit_selected(self) -> None:
        if not self.files.value:
            return self.say("Choose at least one PDF, PPTX or DOCX file.", problem=True)
        if self.submit([(f["name"], bytes(f["content"])) for f in self.files.value]):
            self.files.value = ()

    def upload_path(self, *paths: str | Path) -> None:
        """Upload files already on this server: for a large file, or if the button does not respond."""
        found = [p if p.is_absolute() else DROP_FOLDER / p for p in map(Path, paths)]
        absent = [str(p) for p in found if not p.is_file()]
        if absent:
            return self.say("File not found: " + ", ".join(absent), problem=True)
        self.submit([(p.name, p.read_bytes()) for p in found])

    def submit(self, files: list[tuple[str, bytes]]) -> bool:
        if self.busy():
            self.say("An upload is still being processed. Wait for it to finish.", problem=True)
            return False
        if not self.declared.value:
            self.say("Tick the confirmation box first.", problem=True)
            return False
        course, level = self.course.value, self.level.value
        before = {r["skill_id"]: r["levels"][level]["status"] for r in self.workspace.view.rows(course=course)}
        try:
            job = self.workspace.submit(getpass.getuser(), course, level, files)
        except UploadError as error:
            self.say(f"{error} " + " ".join(f"{f['name']}: {f['reason']}" for f in error.files), problem=True)
            return False
        self.job_id, self.before, self.started = job["id"], before, monotonic()
        self.declared.value = False
        self.say("")
        self.refresh()
        self._follow()
        return True

    def refresh(self) -> None:
        """Show the current job's progress and, when it ends, its results."""
        job = self.job()
        if not job:
            return
        working = job["state"] in ("queued", "processing")
        self.button.disabled = self.reset_button.disabled = working
        self.progress.value = progress_html(job, monotonic() - self.started) + ("" if working else files_html(job))
        with self.workspace.lock:
            self.results.value = results_html(self.workspace, job["course"], job["level"], self.before)

    def _follow(self) -> None:
        async def follow():
            while self.busy():
                self.refresh()
                await asyncio.sleep(1)
            self.refresh()
        try:
            self.task = asyncio.get_running_loop().create_task(follow())
        except RuntimeError:  # No event loop outside a notebook; the caller refreshes.
            self.task = None

    def reopened(self) -> "UploadDemo":
        """The same demo with new widgets: those shown before the page could display widgets stay disconnected."""
        if self.task:
            self.task.cancel()
        demo = UploadDemo(self.workspace, self.make_fresh)
        demo.course.value, demo.level.value = self.course.value, self.level.value
        demo.job_id, demo.before, demo.started = self.job_id, self.before, self.started
        demo.refresh()
        if demo.busy():
            demo._follow()
        self.panel.close()
        return demo

    def reset(self) -> None:
        if self.busy() or not self.make_fresh:
            return
        self.say("Starting again from the saved results…")
        self.workspace = self.make_fresh()
        self.job_id, self.before = None, {}
        self.progress.value = self.results.value = ""
        self.say("Ready. The demo uploads were discarded.")


_current: UploadDemo | None = None


def start(hf_home: str | None = None) -> UploadDemo:
    """The demo for this notebook. Running the cell again shows the same one, so a running upload is kept."""
    global _current
    if _current:
        _current = _current.reopened()
        return _current
    runner = make_runner(project_python(), stage_environment(hf_home))

    def fresh() -> Workspace:
        space = Workspace.create(DEMO_WORKSPACE, ROOT / "data", ROOT / "outputs", DEFAULT_REFERENCE, runner=runner).open()
        space.start()
        return space

    DROP_FOLDER.mkdir(parents=True, exist_ok=True)
    if (DEMO_WORKSPACE / "results.json").exists():
        space = Workspace(DEMO_WORKSPACE, runner=runner).open()
        space.start()
    else:
        print("Copying the course files and saved results for the demo (first time only)…")
        space = fresh()
    _current = UploadDemo(space, reset=fresh)
    return _current
