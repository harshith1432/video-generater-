"""The worker program, without a network and without models."""

import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "worker"))
import makers

import worker


class Erp:
    def __init__(self):
        self.said, self.sent = [], []

    def post(self, path, data=None, lease="", **more):
        self.said.append((path, data))
        return {}

    def send(self, job, number, file):
        self.sent.append(file.read_bytes())


JOB = {"job": 1, "lease": "x", "title": "Straw", "lesson_text": "One sentence.", "language": "en", "voice": "by-lesson", "key": "k" * 64,
       "heartbeat_seconds": 30}  # fmt: skip


def fake_videogen(monkeypatch, tmp_path, script):
    """`uv run ...` becomes a small program that behaves like videogen."""
    file = tmp_path / "fake.py"
    file.write_text(script)
    real = makers.subprocess.Popen
    monkeypatch.setattr(makers, "program", lambda name: name)
    monkeypatch.setattr(
        makers.subprocess, "Popen", lambda command, **more: real([sys.executable, str(file), *command[5:]], **more)
    )
    monkeypatch.setattr(makers, "version", lambda home: "test")


def test_the_real_video_maker_is_called_and_its_words_are_passed_on(monkeypatch, tmp_path):
    fake_videogen(monkeypatch, tmp_path, """
import sys, pathlib
assert "Straw" in pathlib.Path(sys.argv[1]).read_text() and sys.argv[2:4] == ["--language", "en"]
print("Drawing 3 scenes"); print("Please check lesson. Is 9.8 right?")
for n in "ab":
    p = pathlib.Path(sys.argv[1]).parent / (n + "_out.mp4"); p.write_text(n); print(p)
""")  # fmt: skip
    heard = []
    made = makers.videogen(JOB, tmp_path, heard.append, threading.Event(), home=tmp_path, quality="draft")
    assert [file.read_text() for file in made.files] == ["a", "b"] and not made.stand_in
    assert made.notes == ["Please check lesson. Is 9.8 right?"] and "Drawing 3 scenes" in heard


@pytest.mark.parametrize("words,kind", [
    ("The graphics card is busy: 10 MiB is free", makers.Busy), ("The script model is not trained yet on this PC.", makers.NotReady),
    ("Something broke", RuntimeError),
])  # fmt: skip
def test_problems_of_the_video_maker(monkeypatch, tmp_path, words, kind):
    fake_videogen(monkeypatch, tmp_path, f"import sys; print({words!r}, file=sys.stderr); sys.exit(1)")
    with pytest.raises(kind) as problem:
        makers.videogen(JOB, tmp_path, lambda text: None, threading.Event(), home=tmp_path, quality="draft")
    assert type(problem.value) is kind


def test_one_bad_lesson_does_not_stop_the_worker():
    def broken(*args):
        raise RuntimeError("no luck")

    erp = Erp()
    worker.work(erp, JOB, broken)
    assert erp.said == [("jobs/1/fail", {"error": "no luck"})]


def test_the_key_is_never_sent_without_https():
    with pytest.raises(SystemExit):
        worker.Erp("http://erp.example.edu", "key")
    worker.Erp("http://127.0.0.1:8100", "key")
    worker.Erp("https://erp.example.edu", "key")
