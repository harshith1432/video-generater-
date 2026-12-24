"""Two builds of one lesson once mixed their sound files, and the video was reported as fine."""

import json
import wave

import pytest

from videogen import assemble
from videogen.build import only_build
from videogen.voice import whole


def sound(path, seconds: float, said: float | None = None):
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, 24000, 0, "NONE", ""))
        file.writeframes(bytes(2 * round(seconds * 24000)))
    path.with_suffix(".json").write_text(json.dumps({"duration": said or seconds, "words": []}), encoding="utf-8")
    return path


def test_a_second_build_of_the_same_lesson_is_refused(tmp_path):
    with only_build(tmp_path / "moon"):
        with pytest.raises(RuntimeError, match="already being made"), only_build(tmp_path / "moon"):
            pass
        with only_build(tmp_path / "ice"):
            pass
    with only_build(tmp_path / "moon"):
        pass


def test_a_sound_that_does_not_fit_its_times_is_not_used(tmp_path):
    assert whole(sound(tmp_path / "a.wav", 2.0))
    assert not whole(sound(tmp_path / "b.wav", 3.5, said=2.0))
    assert not whole(tmp_path / "c.wav")


def test_a_line_that_runs_into_the_next_one_stops_the_video(tmp_path):
    one, two = sound(tmp_path / "a.wav", 2.0), sound(tmp_path / "b.wav", 1.0)
    lines = [{"id": "s1_1", "wav": str(one), "start": 0.3}, {"id": "s1_2", "wav": str(two), "start": 2.5}]
    step = {"start": 0.0, "duration": 4.0, "lines": lines}
    assemble.narration([step], tmp_path / "all.wav")
    lines[1]["start"] = 1.8
    with pytest.raises(RuntimeError, match="s1_1 runs into the next line"):
        assemble.narration([step], tmp_path / "all.wav")
