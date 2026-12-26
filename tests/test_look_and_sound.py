import itertools

import numpy as np
import pytest

from videogen import sounds, theme, timeline
from videogen.lesson import Step
from videogen.visuals.stage import plan_shots


@pytest.mark.parametrize("name", theme.themes())
def test_every_theme_is_easy_to_read(name):
    look = theme.get(name)
    for ground in look.background:
        assert theme.contrast(look.text, ground) >= 7
        assert all(theme.contrast(color, ground) >= 3 for color in (*look.accents, look.highlight))


def test_theme_follows_the_subject():
    assert theme.for_subject("Photosynthesis in plants") == "nature"
    assert theme.for_subject("The solar system and the Moon") == "night_sky"


def test_loudest_moment_of_a_sound_is_on_the_change():
    step = {"start": 10.0, "duration": 6.0, "sounds": [{"time": 2.0, "sound": "whoosh"}, {"time": 5.0, "sound": "ding"}]}
    track = sounds.track([step])
    assert len(track) == 16 * sounds.RATE
    loud = np.convolve(np.abs(track[: 14 * sounds.RATE]), np.ones(240) / 240, mode="same")
    assert np.argmax(loud) / sounds.RATE == pytest.approx(12.0, abs=0.02)
    assert np.abs(track).max() < 10 ** (-18 / 20)


def test_sounds_do_not_crowd_the_voice():
    events = [{"time": float(t), "sound": "pop"} for t in range(40)]
    assert len(sounds.chosen([{"start": 0.0, "sounds": events}])) == sounds.MOST_PER_MINUTE


def shots(beats, places, duration=10.0):
    return plan_shots({"beats": beats, "duration": duration}, places, theme.get("nature"))


def test_zoom_arrives_with_its_word_and_stays_inside():
    (shot,) = shots([{"cue": "b1", "time": 4.0, "zoom": True}], {"b1": (6.0, 3.0, 2.0, 1.0)})
    assert shot["start"] + shot["in"] == pytest.approx(4.0)
    assert shot["x"] + 7.11 / shot["scale"] <= 7.12
    assert not shots([{"cue": "b1", "time": 4.0, "zoom": True}], {"b1": (0, 0, 14, 7)})  # it fills the picture already
    assert not shots([{"cue": "b1", "time": 4.0, "zoom": False}], {"b1": (0, 0, 2, 1)})


def test_the_last_change_can_be_seen():
    step = Step.model_validate(
        {
            "id": "a", "idea": "x", "template": "made", "own_lines": True,
            "beats": [{"cue": "b1", "zoom": True}], "lines": [{"id": "l", "say": {"en": "So it is {b1}joined"}}],
        }
    )  # fmt: skip
    words = [{"start": 0.1 + 0.3 * n, "end": 0.35 + 0.3 * n} for n in range(4)]
    made = timeline.build_step(step, "en", {"l": {"wav": "", "duration": 1.4, "words": words}})
    left = made["duration"] - made["beats"][0]["time"]
    assert 1.4 < left <= 2.0


def test_a_scene_can_have_its_own_look():
    from videogen.lesson import Lesson

    lines = [{"id": "l", "say": {"en": "So it is"}}]
    plan = {
        "format": 1, "id": "a", "level": "", "languages": ["en"], "title": {"en": "A"}, "goal": {"en": "A"}, "theme": "technology",
        "steps": [
            {"id": "one", "idea": "x", "template": "made", "params": {"request": "", "points": {}}, "theme": "alarm", "lines": lines},
            {"id": "two", "idea": "x", "template": "made", "params": {"request": "", "points": {}}, "lines": [lines[0] | {"id": "m"}]},
        ],
    }  # fmt: skip
    words = [{"start": 0.1 + 0.3 * n, "end": 0.35 + 0.3 * n} for n in range(3)]
    spoken = {name: {"wav": "", "duration": 1.1, "words": words} for name in ("l", "m")}
    assert [step["theme"] for step in timeline.build(Lesson.model_validate(plan), "en", spoken, "")] == ["alarm", "technology"]
    plan["steps"][0]["theme"] = "no such look"
    with pytest.raises(ValueError, match="no such look"):
        Lesson.model_validate(plan)


def test_every_scene_gets_a_fitting_look():
    jobs = ["hook", "explain", "explain", "explain", "example", "question", "mistake", "recap"]
    looks = theme.for_scenes([(job, "") for job in jobs])
    assert all(theme.get(look).motif == "plain" for look in looks)
    assert all(one != two for one, two in itertools.pairwise(looks))
    assert looks[6] == "alarm" and looks.count("alarm") == 1
    assert theme.for_scenes([("explain", "The Moon at night"), ("explain", "Leaves of a plant")]) == ["lights_out", "fresh"]
    assert theme.for_scenes([("a job nobody knows", "")])
