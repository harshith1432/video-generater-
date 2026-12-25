"""Ready-made drawings: a script names them, the video model asks for them, and the app draws them."""

import json
from pathlib import Path

import pytest

from videogen import made, script
from videogen.visuals.icons import names

SCENE = """from manim import *
class Lesson(Scene):
    def construct(self):
        jar = Icon("jar").shift(LEFT * 3)
        self.play(FadeIn(jar))
        # beat 1
        strange = Icon("zorblax machine").shift(RIGHT * 3)
        self.play(FadeIn(strange))
"""


@pytest.mark.parametrize(
    ("text", "expected", "listed"),
    [
        ("An icon: jar stands on a shelf.", 'An Icon("jar") stands on a shelf.', ["jar"]),
        ("An icon: jar and another icon: jar.", 'An Icon("jar") and another Icon("jar").', ["jar"]),
        ("An icon: jar and another icon: ball.", 'An Icon("jar") and another Icon("ball").', ["jar", "ball"]),
        ("An icon: red car drives.", 'An Icon("red car") drives.', ["red car"]),
        ("An icon: orange car drives.", 'An Icon("orange car") drives.', ["orange car"]),  # an orange is a fruit too
        ("An icon: orange falls.", 'An Icon("orange") falls.', ["orange"]),
        ("An icon: zorblax appears.", 'An Icon("zorblax") appears.', ["zorblax"]),
    ],
)
def test_icon_words_become_calls(text, expected, listed):
    first, hint = names.ready(text).split("\n")
    assert first == expected
    assert hint.startswith("Ready-made drawings you can use: " + ", ".join(f'Icon("{name}")' for name in listed) + ". ")
    assert names.ready(names.ready(text)) == names.ready(text)


def test_a_request_without_things_stays_as_it_is():
    assert names.ready("Two lines cross.") == "Two lines cross."


def test_a_script_asks_the_video_model_for_drawings():
    sample = json.loads((Path(__file__).parent / "data/python_data_types.json").read_text(encoding="utf-8"))
    sample["scenes"][0]["show"] = "An icon: jar stands on the left."
    request = script.to_lesson(sample, "a")["steps"][0]["params"]["request"]
    assert 'An Icon("jar") stands on the left.' in request and "icon:" not in request
    assert "# beat 1" in request


def test_every_name_has_a_drawing_and_the_licence_is_there():
    from videogen.visuals.icons import icons

    for name in set(names.NAMES.values()):
        assert name in icons.OWN or (icons.HERE / "svg" / f"{name.replace(' ', '_')}.svg").exists(), name
    assert "MIT License" in (icons.HERE / "LICENSE-FluentEmoji.txt").read_text(encoding="utf-8")
    assert set(icons.COLOURS) == names.COLOUR_WORDS


def test_an_unknown_name_gives_a_box_with_its_name():
    from videogen.visuals.icons.icons import Icon

    strange = Icon("zorblax machine")
    assert strange.icon is None and strange.asked == "zorblax machine"
    assert len(strange.submobjects) == 2 and strange.width > 1.5  # the box and the words
    assert Icon("red car").icon == "car" and Icon("jar", height=1).height == pytest.approx(1)


def test_programs_that_draw_the_same_thing_at_once_do_not_share_a_file(monkeypatch):
    """Manim writes a changed copy beside the picture and deletes it again, so each drawing needs its own folder."""
    from videogen.visuals.icons import icons

    folders, read = [], icons.m.SVGMobject

    def watched(path, *args, **kwargs):
        folders.append(Path(path).parent)
        return read(path, *args, **kwargs)

    monkeypatch.setattr(icons.m, "SVGMobject", watched)
    icons._kept.pop("plant", None)
    icons.drawing("plant")
    icons._kept.pop("plant", None)
    icons.drawing("plant")
    assert len(set(folders)) == 2 and icons.HERE / "svg" not in folders
    assert not any(folder.exists() for folder in folders)


def test_a_scene_with_drawings_is_drawn(tmp_path):
    step = {
        "id": "s01", "template": "made", "theme": "nature", "language": "en", "duration": 3.0, "params": {"points": {}},
        "beats": [{"cue": "b1", "time": 1.5, "zoom": False}],
    }  # fmt: skip
    said = []
    made.draw([step], {"s01": SCENE}, (426, 240), tmp_path, said.append)
    assert not said and Path(step["clip"]).exists()
