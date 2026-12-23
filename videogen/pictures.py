"""Asks Blender for the 3D pictures a lesson needs. Each set is rendered once and kept."""

import hashlib
import json
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

from videogen import settings
from videogen.catalog import TEMPLATES
from videogen.lesson import Lesson

SETS = {
    "town": {"size": 1920, "samples": 40, "frames": [0]},
    "student": {"size": 720, "samples": 20, "frames": list(range(0, 181, 3))},
}


def _command(script: Path, job: Path) -> list[str]:
    python = os.environ.get("VIDEOGEN_BLENDER_PYTHON")  # a Python with the bpy package, used on servers
    if python:
        return [python, str(script), "--", str(job)]
    blender = settings.program("blender")
    return [blender, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", str(job)]


def make(lesson: Lesson, folder: Path, report: Callable[[str], None] = print) -> Path:
    script = settings.TOOLS / "blender" / "render_assets.py"
    needed = sorted(set().union(*(TEMPLATES[step.template].assets for step in lesson.steps)))
    for name in needed:
        job = {"set": name, "out": str(folder / name), **SETS[name]}
        key = hashlib.sha256(script.read_bytes() + json.dumps(SETS[name]).encode()).hexdigest()[:16]
        mark = folder / name / "finished.txt"
        if mark.exists() and mark.read_text() == key:
            continue
        report(f"Blender is drawing: {name}")
        folder.joinpath(name).mkdir(parents=True, exist_ok=True)
        order = folder / f"{name}.json"
        order.write_text(json.dumps(job), encoding="utf-8")
        done = subprocess.run(_command(script, order), capture_output=True, text=True, encoding="utf-8", errors="replace")
        files = [folder / name / f"{number:03d}.png" for number in SETS[name]["frames"]]
        if done.returncode or not all(file.exists() for file in files):
            last = (done.stderr or done.stdout).strip().splitlines()[-1:] or ["no message"]
            raise RuntimeError(f"Blender could not draw '{name}': {last[0]}")
        mark.write_text(key)
    return folder
