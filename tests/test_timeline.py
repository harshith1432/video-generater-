import itertools
from pathlib import Path

import pytest

from videogen import subtitles, timeline
from videogen.lesson import load_lesson
from videogen.voice import guess, line_jobs

LESSON = Path(__file__).parent.parent / "lessons" / "moon_phases" / "lesson.json"


@pytest.fixture(params=["en", "kn"])
def made(request, tmp_path):
    lesson = load_lesson(LESSON)
    spoken = {job["id"]: guess(job, tmp_path) for job in line_jobs(lesson, request.param)}
    return lesson, request.param, timeline.build(lesson, request.param, spoken, "")


def test_steps_follow_each_other_on_whole_frames(made):
    _, _, steps = made
    clock = 0.0
    for step in steps:
        assert step["start"] == pytest.approx(clock, abs=1e-4)
        assert step["frames"] == pytest.approx(step["duration"] * timeline.FPS)
        clock += step["duration"]


def test_cues_fire_when_their_word_starts(made):
    lesson, language, steps = made
    for plan, step in zip(lesson.steps, steps, strict=True):
        for line, timed in zip(plan.lines, step["lines"], strict=True):
            for word, said in zip(line.words(language), timed["words"], strict=True):
                for cue in word.cues:
                    assert step["cues"][cue] == said["start"]


def test_question_leaves_time_to_think(made):
    step = next(step for step in made[2] if step["template"] == "question")
    assert step["duration"] - step["speech_end"] >= step["wait"] > 0


def test_subtitles_are_complete_ordered_and_readable(made):
    lesson, language, steps = made
    other = "kn" if language == "en" else "en"
    for items, code in ((subtitles.spoken(steps), language), (subtitles.translated(lesson, steps, other), other)):
        for one, two in itertools.pairwise(items):
            assert one["start"] < one["end"] <= two["start"]
        assert all(len(item["text"].split("\n")) <= 2 for item in items)
        assert all(subtitles.sized(row) <= 46 for item in items for row in item["text"].split("\n"))
        said = " ".join(item["text"].replace("\n", " ") for item in items)
        assert said == " ".join(line.subtitle(code) for step in lesson.steps for line in step.lines)


def test_srt_format(tmp_path):
    file = tmp_path / "a.srt"
    subtitles.write_srt([{"start": 1.5, "end": 3723.042, "text": "ಚಂದ್ರ"}], file)
    assert file.read_text(encoding="utf-8") == "1\n00:00:01,500 --> 01:02:03,042\nಚಂದ್ರ\n"


def test_a_question_gets_a_longer_pause():
    assert timeline.line_gap(0.35, "why?") == timeline.line_gap(0.35, 'why?"') == timeline.THINK
    assert timeline.line_gap(0.35, "so.") < 0.45
