"""Prepares a JupyterLab session to show the dashboard notebooks. Uses only the standard library.

On the university cluster, JupyterLab's own Python has no ipywidgets and its pages cannot display
widgets, but the Anaconda installation there has both parts. `prepare` makes them available to this
session by adding a kernel entry and copying Anaconda's display package into the session's Jupyter
data folder. It downloads nothing, opens no port and is safe to repeat. The folder is usually
temporary, so a new session needs it again.
"""
from __future__ import annotations

import glob
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

KERNEL, KERNEL_TITLE = "skillalign", "SkillAlign Dashboard"
DISPLAY = Path("labextensions") / "@jupyter-widgets" / "jupyterlab-manager"
ANACONDA = "/opt/anaconda/*/bin/python"


def jupyter_folders() -> list[Path]:
    """The Jupyter data folders of this session that can be written to."""
    found = []
    try:
        listing = subprocess.run(["jupyter", "kernelspec", "list", "--json"], capture_output=True, text=True, timeout=120).stdout
        found = [Path(s["resource_dir"]).parent.parent for s in json.loads(listing)["kernelspecs"].values()]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        pass
    if os.environ.get("JUPYTER_DATA_DIR"):
        found.append(Path(os.environ["JUPYTER_DATA_DIR"]))
    return [p for p in dict.fromkeys(found) if p.is_dir() and os.access(p, os.W_OK)]


def widget_python(pattern: str = ANACONDA) -> tuple[Path, Path] | None:
    """(Python, display package) of the newest installation that has everything the notebooks need."""
    for python in sorted(map(Path, glob.glob(pattern)), reverse=True):
        display = python.parent.parent / "share" / "jupyter" / DISPLAY
        if (display / "package.json").is_file() and not subprocess.run(
                [str(python), "-c", "import ipykernel, ipywidgets"], capture_output=True).returncode:
            return python, display
    return None


def install(python: Path, display: Path, folders: list[Path]) -> None:
    for folder in folders:
        kernel = folder / "kernels" / KERNEL
        kernel.mkdir(parents=True, exist_ok=True)
        (kernel / "kernel.json").write_text(json.dumps({
            "argv": [str(python), "-m", "ipykernel_launcher", "-f", "{connection_file}"],
            "display_name": KERNEL_TITLE, "language": "python"}), encoding="utf-8")
        shutil.copytree(display, folder / DISPLAY, dirs_exist_ok=True)


def prepare(pattern: str = ANACONDA) -> bool:
    """True when this kernel can show the dashboard; otherwise sets the session up and says what to do next."""
    if importlib.util.find_spec("ipywidgets") is not None:
        return True
    found, folders = widget_python(pattern), jupyter_folders()
    if not found or not folders:
        print("PROBLEM  This kernel has no ipywidgets, and the session could not be set up automatically: "
              + (f"no suitable Python matches {pattern}." if not found else "no Jupyter data folder can be written to."))
        return False
    install(*found, folders)
    print(f"This JupyterLab session is now set up. Next:\n"
          f"  1. Save the notebook (Ctrl+S) and reload the browser page.\n"
          f"  2. Click the kernel name at the top right and choose {KERNEL_TITLE!r}.\n"
          f"  3. Run this cell again.")
    return False
