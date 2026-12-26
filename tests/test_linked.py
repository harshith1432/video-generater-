"""The three models linked together, with small stand-ins for the models."""

import json
import os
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
SCRIPT_MODEL = f"""import pathlib, shutil, sys
pathlib.Path("videos").mkdir(exist_ok=True)
shutil.copy({str(SAMPLE)!r}, "videos/lesson_1.json")
with open("runs.txt", "a") as f: f.write(" ".join(sys.argv[sys.argv.index("--languages") + 1:]) + ";")
with open("adapters.txt", "a") as f: f.write(pathlib.Path(sys.argv[sys.argv.index("--adapter") + 1]).parent.name + ";")
"""
VIDEO_MODEL = f"""import argparse, json, pathlib
ap = argparse.ArgumentParser()
for name in ("--app-python", "--base", "--adapter", "--data", "--out", "--mode", "--fonts"): ap.add_argument(name)
ap.add_argument("--fixer", action="store_true")
o = ap.parse_args(); out = pathlib.Path(o.out)
rows = [json.loads(x) for x in open(o.data, encoding="utf-8")]
code = {SCENE!r}
good = [dict(id=r["id"], code=code) for r in rows]
result = [dict(id=r["id"], ok=n != 1, faults=["overlap"] if n == 2 else []) for n, r in enumerate(rows)]
(out / "final.jsonl").write_text("\\n".join(map(json.dumps, good)))
(out / "final_results.jsonl").write_text("\\n".join(map(json.dumps, result)))
(out / "mode.txt").write_text(o.mode)
(out / "fixer.txt").write_text(" ".join([str(o.fixer), pathlib.Path(o.fonts).name]))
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
    assert next(models.glob("work/lesson_1/video_model_*/fixer.txt")).read_text() == "True fonts"
    linked.prepare(text)
    assert (models / "script_model/runs.txt").read_text() == "en;"  # finished work is not done twice
    assert len(list(models.glob("work/lesson_1/video_model_*"))) == 1
    (models / "model/scripts/layout.py").write_text("GAP = 0.1", encoding="utf-8")
    linked.prepare(text)
    assert len(list(models.glob("work/lesson_1/video_model_*"))) == 2  # a new checker looks at the scenes again


def test_newest_adapter(models):
    (models / "model/runs/v10/best").mkdir(parents=True)
    (models / "model/runs/v10/best/adapter_model.safetensors").touch()
    assert linked.newest_adapter(models / "model", ("best", "last")).parts[-2:] == ("v10", "best")
    again = models / "model/runs/v10q/last"  # a second try of version 10, with less memory
    again.mkdir(parents=True)
    (again / "adapter_model.safetensors").touch()
    os.utime(again / "adapter_model.safetensors", (4e9, 4e9))
    assert linked.newest_adapter(models / "model", ("best", "last")) == again
    assert linked.version(again.parent) == 10 and linked.version(Path("runs/v1_memtest")) == 0


def test_the_script_model_that_won_is_used(models):
    folder = models / "script_model"
    winner = folder / "runs/v1_gemma/best"
    winner.mkdir(parents=True)
    (winner / "adapter_model.safetensors").touch()
    text = models / "lesson.txt"
    text.write_text("Every value in Python has a type.", encoding="utf-8")
    linked.prepare(text)  # nobody has compared them yet: the newest version
    (folder / "runs/best.txt").write_text("v1_gemma\n", encoding="utf-8-sig")  # as Windows may save it
    linked.prepare(text)
    assert (folder / "adapters.txt").read_text() == "v2;v1_gemma;"
    for name in ("v7", "", "../../elsewhere"):  # not on this PC, or not a name
        (folder / "runs/best.txt").write_text(name, encoding="utf-8")
        assert linked.best_script_model(folder).parent.name == "v2"


def test_only_learned_languages_are_asked_for(models):
    text = models / "lesson.txt"
    text.write_text("Every value in Python has a type.", encoding="utf-8")
    with pytest.raises(ValueError, match="not learned to write हिन्दी"):
        linked.prepare(text, languages=["hi"])
    data = models / "script_model/runs/v2/data"
    data.mkdir()
    rows = [{"task": "write", "lang": "en"}, {"task": "write", "lang": "hi"}, {"task": "story", "lang": "kn"}]
    (data / "train.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    linked.prepare(text)
    linked.prepare(text, languages=["hi"])
    assert (models / "script_model/runs.txt").read_text() == "en hi;hi;"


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


@pytest.fixture
def sample():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def test_the_word_empty_is_not_a_zoom(sample):
    for beat, zoom in zip(sample["scenes"][0]["beats"], ("empty", "the red jar")):
        beat["zoom"] = zoom
    assert [beat["zoom"] for beat in script.to_lesson(sample, "a")["steps"][0]["beats"]] == [False, True]


def test_a_silent_scene_does_not_stop_the_lesson(sample, models):
    sample["scenes"][1]["say"] = {"en": [], "hi": [], "kn": []}
    sample["scenes"][2]["needs_a_look"] = {"en": ["a number is not in the lesson"]}
    file, said = models / "silent.json", []
    file.write_text(json.dumps(sample), encoding="utf-8")
    plan = script.load(linked.prepare(file, said.append)[0].parent.parent.parent / "silent.json")
    assert [step.id for step in plan.steps] == ["s01", "s03", "s04"]
    notes = [line for line in said if line.startswith(linked.CHECK)]
    assert "Scene 2 is left out" in notes[0] and "Scene 3, English: a number is not in the lesson" in notes[1]


@pytest.mark.parametrize(
    "fault", ["The sum is wrong: 'one plus one is three', but it is 2", "The reader found something false: Milk is black."]
)
def test_no_video_is_made_from_a_false_sentence(sample, models, fault):
    sample["scenes"][2]["needs_a_look"] = {"en": ["It has a long sentence", fault]}
    file = models / "false.json"
    file.write_text(json.dumps(sample), encoding="utf-8")
    with pytest.raises(RuntimeError, match="No video was made") as told:
        linked.prepare(file)
    assert (
        f"Scene 3, English: {fault}" in str(told.value)
        and "false.json" in str(told.value)
        and "long sentence" not in str(told.value)
    )
    assert not (models / "lessons").exists()
    sample["scenes"][2]["needs_a_look"] = {"en": ["It has a long sentence"]}
    file.write_text(json.dumps(sample), encoding="utf-8")
    assert len(linked.prepare(file)) == 1


def test_a_script_is_written_again_when_the_check_of_the_sums_gets_better(models):
    text = models / "lesson.txt"
    text.write_text("Data types", encoding="utf-8")
    runs = lambda: (models / "script_model" / "runs.txt").read_text().count(";")
    linked.write_scripts(text, print)
    linked.write_scripts(text, print)
    assert runs() == 1
    (models / "script_model" / "scripts" / "sums.py").write_text("better = True")
    linked.write_scripts(text, print)
    assert runs() == 2


READER = """import json, pathlib, sys
files = [pathlib.Path(x) for x in sys.argv[1:sys.argv.index("--model")]]
with open("read.txt", "a") as f: f.write(" ".join(x.name for x in files) + ";")
if pathlib.Path("broken").exists(): sys.exit("the card is full")
for file in files:
    script = json.loads(file.read_text(encoding="utf-8"))
    file.with_suffix(".first.json").write_text(json.dumps(script), encoding="utf-8")
    script["read_over"] = [{"verdict": "use the new"}, {"verdict": "keep the old"}]
    script["scenes"][1]["needs_a_look"] = {"en": ["The reader is not sure that this is true: Milk is white."]}
    file.write_text(json.dumps(script), encoding="utf-8")
"""


def test_scripts_are_read_a_second_time(models):
    folder, text, said = models / "script_model", models / "lesson.txt", []
    text.write_text("Data types", encoding="utf-8")
    (folder / "scripts/read_over.py").write_text(READER, encoding="utf-8")
    (folder / "scripts/polish.py").write_text("an older reading", encoding="utf-8")
    (folder / "gguf").mkdir()
    (folder / "gguf/gemma-4-26B_q4_0-it.gguf").touch()
    assert linked.second_reader(folder) is None
    linked.write_scripts(text, said.append)
    assert not (folder / "read.txt").exists()
    (folder / "scripts/polish.py").write_text("def each_by_itself(): ...", encoding="utf-8")
    (folder / "broken").touch()
    with pytest.raises(RuntimeError, match="The second reading stopped: the card is full"):
        linked.write_scripts(text, said.append)
    (folder / "broken").unlink()
    lessons = linked.prepare(text, said.append)
    assert (folder / "runs.txt").read_text().count(";") == 2  # the script is not written again after the stop
    assert (folder / "read.txt").read_text() == "lesson_1.json;" * 2
    assert "The second reading corrected 1 sentences" in said
    assert [lesson.parent.name for lesson in lessons] == ["lesson_1"]  # the first version is not a lesson
    assert any(note.startswith(linked.CHECK) and "not sure" in note for note in said)
    linked.prepare(text)
    assert (folder / "read.txt").read_text().count(";") == 2


def test_a_language_with_missing_scenes_is_left_out(sample):
    sample["scenes"][1]["say"]["kn"] = []
    assert script.to_lesson(sample, "a")["languages"] == ["en", "hi"]
    assert any("ಕನ್ನಡ is left out" in note for note in script.to_check(sample))


def test_a_change_without_a_place_in_the_words_is_left_out(sample):
    scene = sample["scenes"][0]
    for lines in scene["say"].values():
        lines[0]["say"] = lines[0]["say"].replace("{b1}", "")
        lines[1]["say"] += " {b2}*Yes*."
    lesson = script.Lesson.model_validate(script.to_lesson(sample, "a"))
    assert [beat.change for beat in lesson.steps[0].beats] == ["A question mark appears over the jars."]
    assert "1 of its changes" in script.to_check(sample)[0]


def test_a_scene_keeps_the_background_of_the_lesson():
    code = "class A(Scene):\n    def construct(self):\n        self.camera.background_color = BLUE\n        x = f(self.camera.background_color)\n"
    kept = linked.keep_ground(code)
    assert "background_color = BLUE" not in kept and "x = f(self.camera.background_color)" in kept
    compile(kept, "a", "exec")


def test_the_video_model_of_version_3_gets_the_words_of_the_teacher(models, sample):
    file = models / "a.json"
    file.write_text(json.dumps(sample), encoding="utf-8")
    params = script.to_lesson(sample, "a")["steps"][0]["params"]
    assert "(beat 1): terrible!" in params["spoken_request"] and "{b1}" not in params["spoken_request"]
    for run, wanted in (("v2", "Create a Manim scene."), ("v3", "Plan the pictures of one scene of a lesson.")):
        weights = models / "model" / "runs" / run / "last" / linked.WEIGHTS
        weights.parent.mkdir(parents=True, exist_ok=True)
        weights.write_text("x", encoding="utf-8")
        linked.prepare(file)
        newest = max((models / "work").rglob("requests.jsonl"), key=lambda path: path.stat().st_mtime_ns)
        assert json.loads(newest.read_text(encoding="utf-8").splitlines()[0])["request"].startswith(wanted)
