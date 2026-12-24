"""The three models linked together, with small stand-ins for the models."""

import json
import sys
from pathlib import Path

import pytest

from videogen import linked, script, settings

SAMPLE = Path(__file__).parent / "data/python_data_types.json"
SCENE = """from manim import *
class Lesson(Scene):
    def construct(self):
        self.play(FadeIn(Square()))
"""
SCRIPT_MODEL = f"""import pathlib, shutil
pathlib.Path("videos").mkdir(exist_ok=True)
shutil.copy({str(SAMPLE)!r}, "videos/lesson_1.json")
with open("runs.txt", "a") as f: f.write("x")
"""
VIDEO_MODEL = f"""import argparse, json, pathlib
ap = argparse.ArgumentParser()
for name in ("--app-python", "--base", "--adapter", "--data", "--out", "--mode"): ap.add_argument(name)
o = ap.parse_args(); out = pathlib.Path(o.out)
rows = [json.loads(x) for x in open(o.data, encoding="utf-8")]
code = {SCENE!r}
good = [dict(id=r["id"], code=code) for r in rows]
result = [dict(id=r["id"], ok=n != 1, faults=["overlap"] if n == 2 else []) for n, r in enumerate(rows)]
(out / "final.jsonl").write_text("\\n".join(map(json.dumps, good)))
(out / "final_results.jsonl").write_text("\\n".join(map(json.dumps, result)))
(out / "mode.txt").write_text(o.mode)
"""


@pytest.fixture
def models(tmp_path, monkeypatch):
    monkeypatch.setenv("VIDEOGEN_HOME", str(tmp_path))
    monkeypatch.setattr(linked, "check_card", lambda: None)
    monkeypatch.setattr(linked, "model_python", lambda folder: Path(sys.executable))
    for name, file, code in (("script_model", "make_script.py", SCRIPT_MODEL), ("model", "rounds.py", VIDEO_MODEL)):
        (tmp_path / name / "scripts").mkdir(parents=True)
        (tmp_path / name / "scripts" / file).write_text(code, encoding="utf-8")
        for run in ("v1/last", "v2/last"):
            (tmp_path / name / "runs" / run).mkdir(parents=True)
            (tmp_path / name / "runs" / run / "adapter_model.safetensors").touch()
    return tmp_path


def test_text_becomes_a_lesson_with_scenes(models):
    text = models / "my lesson.txt"
    text.write_text("Every value in Python has a type.", encoding="utf-8")
    lessons = linked.prepare(text)
    assert [file.parent.name for file in lessons] == ["lesson_1"]
    codes = json.loads((lessons[0].parent / "scenes.json").read_text(encoding="utf-8"))
    assert list(codes) == ["s01"]  # the second did not run, the third had an overlap, the fourth is a list of points
    assert next(models.glob("work/lesson_1/video_model_*/mode.txt")).read_text() == "repair"
    linked.prepare(text)
    assert (models / "script_model/runs.txt").read_text() == "x"  # finished work is not done twice


def test_newest_adapter(models):
    (models / "model/runs/v10/best").mkdir(parents=True)
    (models / "model/runs/v10/best/adapter_model.safetensors").touch()
    assert linked.newest_adapter(models / "model", ("best", "last")).parts[-2:] == ("v10", "best")


def test_no_script_model_is_said_clearly(tmp_path, monkeypatch):
    monkeypatch.setenv("VIDEOGEN_HOME", str(tmp_path))
    text = tmp_path / "a.txt"
    text.write_text("words", encoding="utf-8")
    with pytest.raises(settings.NotInstalled, match="not trained yet"):
        linked.prepare(text)


def test_script_becomes_a_lesson():
    lesson = script.load(SAMPLE)
    assert lesson.theme == "technology"
    assert lesson.languages == ["en", "hi", "kn"]
    assert [step.template for step in lesson.steps] == ["made", "made", "made", "ideas"]
    first = lesson.steps[0]
    assert first.params["otherwise"] == "opening"
    assert "# beat 1" in first.params["request"]
    assert lesson.steps[1].beats[2].zoom
    assert first.params["words"]["kn"] == {"No labels!": "ಹೆಸರಿಲ್ಲ!"}
