"""The narration must not leave long silences, whatever the voice and the lesson plan do."""

import sys
from pathlib import Path

import numpy as np
import pytest

from videogen import timeline
from videogen.lesson import load_lesson

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import itertools

from voice_shared import RUN_ON, SENTENCE_GAP, set_pauses

RATE = 24000


def speech(*parts):
    """Noise for words and silence between them: ("word.", seconds of silence after, wanted pause)."""
    chance = np.random.default_rng(1)
    pieces, words, marks, clock = [], [], [], 0
    for text, silence, pause in parts:
        pieces += [chance.normal(0, 0.2, RATE // 2), np.zeros(int(silence * RATE))]
        words.append({"text": text, "pause_after": pause})
        marks.append((clock, clock + RATE // 2))
        clock += RATE // 2 + int(silence * RATE)
    return np.concatenate(pieces), words, marks


@pytest.mark.parametrize(
    ("text", "natural", "pause", "expected"),
    [
        ("One.", 1.4, 0, SENTENCE_GAP),  # a long silence is cut
        ("One.", 0.2, 0, 0.2),  # a short one is left alone
        ("One.", 0.8, 0.5, 0.5),  # a marked pause counts the silence already there
        ("one", 0.0, 0.25, 0.25),  # and is made when there is none
        ("one", 0.3, 0, 0.3),  # nothing changes inside a phrase
    ],
)
def test_silence_between_words(text, natural, pause, expected):
    audio, words, marks = speech((text, natural, pause), ("Two.", 0, 0))
    changed, timed = set_pauses(audio, words, marks, RATE)
    assert timed[1]["start"] - timed[0]["end"] == pytest.approx(expected, abs=0.03)
    assert len(changed) / RATE == pytest.approx(1 + expected, abs=0.03)


def test_a_stop_inside_a_sentence_is_shortened_when_the_talk_runs_on():
    audio, words, marks = speech(("one", 0.4, 0), ("day", 0.05, 0), ('ends."', 0.6, 0), ("Two.", 0, 0))
    _, timed = set_pauses(audio, words, marks, RATE, runs_on=True)
    gaps = [after["start"] - before["end"] for before, after in itertools.pairwise(timed)]
    assert gaps == pytest.approx([RUN_ON, 0.05, SENTENCE_GAP], abs=0.03)


def test_no_long_wait_between_lines_or_steps():
    lesson = load_lesson(ROOT / "lessons" / "moon_phases" / "lesson.json")
    for language in lesson.languages:
        spoken = {}
        for step in lesson.steps:
            for line in step.lines:
                words = [{"text": word.text, "start": 0.06, "end": 1.88} for word in line.words(language)]
                spoken[line.id] = {"wav": "", "duration": 2.0, "words": words}
        steps = timeline.build(lesson, language, spoken, "")
        ends = [
            (step["start"] + line["end"] - 0.12, step["wait"], line is step["lines"][-1])
            for step in steps
            for line in step["lines"]
        ]
        starts = [step["start"] + line["start"] + 0.06 for step in steps for line in step["lines"]]
        for (end, wait, last), start in zip(ends, starts[1:]):
            assert 0.2 < start - end - (wait if last else 0) < 0.75
