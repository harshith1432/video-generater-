import json
from pathlib import Path

import pytest

from videogen import made

SCENE = """from manim import *
class Lesson(Scene):
    def construct(self):
        a = Text("Two apples").shift(LEFT * 3)
        self.play(FadeIn(a), run_time=2)
        self.wait(3)
        # beat 1
        b = Square().shift(RIGHT * 3)
        self.play(FadeIn(b), run_time=1)
        self.wait(2)
"""


def step(code_name="s01", **changes):
    return {
        "id": code_name, "template": "made", "theme": "nature", "language": "kn", "duration": 4.0,
        "params": {"points": {}, "words": {"kn": {"Two apples": "ಎರಡು ಸೇಬು"}}},
        "beats": [{"cue": "b1", "time": 2.5, "zoom": True}],
    } | changes  # fmt: skip


def test_dangerous_code_is_refused():
    for line in ("import os", "open('x')", "().__class__", "np.load('x')", "from manim import os", "config.renderer"):
        with pytest.raises(made.NotSafe):
            made.check_code(f"from manim import *\n{line}\nclass A(Scene):\n    pass")
    assert made.check_code(SCENE) == "Lesson"


def test_beats_are_marked_only_when_all_are_there():
    assert "self._beat(1)" in made.mark_beats(SCENE, 1)
    assert made.mark_beats(SCENE, 2) == SCENE


def test_pauses_are_cut_before_movements():
    parts = [{"moving": 2.0, "still": 3.0}, {"moving": 4.0, "still": 1.0}]
    first, second = made.fit(parts, [3.05], 5.1)
    assert first["moving"] == 1 and first["still"] == pytest.approx(1 / 3)
    assert second["moving"] == pytest.approx(0.5) and second["still"] == 0


def test_the_change_lands_on_its_word(tmp_path):
    import cv2
    import numpy as np

    steps, said = [step()], []
    made.draw(steps, {"s01": SCENE}, (426, 240), tmp_path, said.append)
    assert not said
    video, frames = cv2.VideoCapture(steps[0]["clip"]), []
    while (got := video.read())[0]:
        frames.append(got[1].astype(int))
    assert len(frames) == pytest.approx(120, abs=1)
    right = [np.abs(frame[:, 260:] - frames[0][:, 260:]).max() for frame in frames]
    start = next(index for index, change in enumerate(right) if change > 25)
    assert 70 <= start <= 78  # the word starts at frame 75
    places = json.loads(Path(steps[0]["clip"]).with_suffix(".json").read_text())["places"]
    assert places["b1"][0] == pytest.approx(3, abs=0.1)


@pytest.mark.parametrize(
    ("end", "stays"),
    [
        ("self.play(FadeOut(a), FadeOut(b))", True),
        ("self.play(FadeOut(a))\n        self.play(FadeOut(b))\n        self.wait(1)", True),
        ("self.play(*[FadeOut(mob) for mob in self.mobjects])", True),
        ("# beat 2\n        self.play(FadeOut(a), FadeOut(b))", False),  # the lesson asked for it
    ],
)
def test_the_picture_stays_until_the_voice_ends(tmp_path, end, stays):
    import cv2

    beats = [{"cue": "b1", "time": 1.5}, {"cue": "b2", "time": 3.0}][: 1 + ("beat 2" in end)]
    steps, said = [step(beats=beats)], []
    made.draw(steps, {"s01": f"{SCENE}        {end}\n"}, (426, 240), tmp_path, said.append)
    assert not said
    video, frames = cv2.VideoCapture(steps[0]["clip"]), []
    while (got := video.read())[0]:
        frames.append(got[1].astype(int))
    assert len(frames) == pytest.approx(120, abs=1)
    middle, last = (frame[60:180].max() - frame[60:180].min() for frame in (frames[80], frames[-1]))
    assert middle > 100 and (last > 100) == stays


def test_broken_code_falls_back_to_words(tmp_path):
    steps, said = [step(), step("s02")], []
    made.draw(steps, {"s01": SCENE.replace("FadeIn(b)", "FadeIn(c)")}, (426, 240), tmp_path, said.append)
    assert [s["template"] for s in steps] == ["ideas", "ideas"]
    assert len(said) == 2


def test_the_first_card_does_not_wait_for_its_beat():
    from videogen.visuals.general import arrival_times

    beats = [{"time": 4.0}, {"time": 6.0}]
    assert arrival_times(1, {"beats": beats}) == [0.3]
    assert arrival_times(2, {"beats": beats}) == [0.3, 6.0]
    three = arrival_times(3, {"beats": beats, "speech_end": 10.0})
    assert three[:2] == [0.3, 6.0] and 6.0 < three[2] < 10.0
