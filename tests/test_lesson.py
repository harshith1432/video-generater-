import json
from pathlib import Path

import pytest

from videogen.lesson import LONG_PAUSE, SHORT_PAUSE, Lesson, MarkError, load_lesson, parse_marks

MOON = Path(__file__).parent.parent / "lessons/moon_phases/lesson.json"


def test_marks_become_stress_pauses_and_cues():
    words = parse_marks("Look. || The Sun lights {lit}*one half*, | always.")
    assert [w.text for w in words] == ["Look.", "The", "Sun", "lights", "one", "half,", "always."]
    assert [w.text for w in words if w.stress] == ["one", "half,"]
    assert words[4].cues == ["lit"]
    assert words[0].pause_after == LONG_PAUSE
    assert words[5].pause_after == SHORT_PAUSE


def test_stress_mark_before_cue_and_kannada_words():
    words = parse_marks("ಹಾಗಾಗಿ *{lit}ಅರ್ಧ ಭಾಗ* ಬೆಳಗಿರುತ್ತದೆ")
    assert [w.stress for w in words] == [False, True, True, False]
    assert words[1].cues == ["lit"]


@pytest.mark.parametrize("bad", ["a *b", "| a", "a {cue}", "{Bad Cue}a", ""])
def test_wrong_marks_are_refused(bad):
    with pytest.raises(MarkError):
        parse_marks(bad)


def test_moon_lesson_is_valid():
    lesson = load_lesson(MOON)
    assert len(lesson.steps) == 14


def test_problems_name_the_step():
    data = json.loads(MOON.read_text(encoding="utf-8"))
    data["steps"][2]["lines"][0]["say"]["en"] = "{wobble}No such cue."
    data["steps"][3]["params"] = {}
    with pytest.raises(ValueError) as error:
        Lesson.model_validate(data)
    assert "moon_lit_half has no cue called wobble" in str(error.value)
    assert "s04: orbit needs the setting" in str(error.value)
