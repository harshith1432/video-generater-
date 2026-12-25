"""Ready layouts: what the app shows when the video model's scene has faults."""

import pytest

from videogen import layouts, script, timeline, voice
from videogen.lesson import Lesson
from videogen.visuals.layouts import Layout

MISTAKE = {"wrong": "Many students think that the glass bends the straw.", "right": "The light bends. The straw stays straight."}


def scene(show, words, role="explain", changes=("The second one appears.",)):
    say = "First we look, and {b1} then we see the *cup* and the ball."
    return {
        "role": role, "tell": "An idea", "show": show, "beats": [{"change": c, "zoom": "", "sound": "none"} for c in changes],
        "say": {"en": [{"delivery": "explain", "say": say}]}, "on_screen": {"en": words},
    }  # fmt: skip


def lesson(*scenes):
    made = script.to_lesson({"title": "Light", "scenes": list(scenes), "mistake": MISTAKE}, "light")
    Lesson.model_validate(made)
    return made


CASES = {
    "drawings": scene("An icon: cup beside an icon: red ball.", ["Same light", "New path"]),
    "named": scene("An icon: cup beside an icon: ball.", ["A cup", "The ball"]),
    "sums": scene("Two lines of a sum.", ["3 × 3 = 9", "9 + 16 = 25"]),
    "sides": scene("On the left, a box 'Air'. On the right, a box 'Water'.", ["Water", "Air"]),
    "mistake": scene("A straw in a glass.", ["Straw"], "mistake"),
    "cards": scene("A blue box.", ["One", "Two"]),
}


@pytest.mark.parametrize("kind", CASES)
def test_the_layout_fits_the_scene(kind, tmp_path):
    made = lesson(CASES[kind])
    params = made["steps"][0]["params"]
    if kind == "cards":
        assert "layout" not in params and "otherwise" not in params
        return
    assert params["otherwise"] == "layout"
    assert layouts.choose(params["layout"], params["points"]["en"], "en") == kind
    checked = Lesson.model_validate(made)
    (step,) = timeline.build(checked, "en", voice.speak(checked, "en", tmp_path, silent=True), "")
    stage = Layout(step | {"theme": "nature"}, 426, 240)
    end = step["duration"] - 0.5
    assert stage.frame(end).std() > 5
    boxes = [box for _, box in stage.boxes(end)]
    assert len(boxes) == 2
    for x0, y0, x1, y1 in boxes:
        assert x0 > -7 and x1 < 7 and y0 > -4 and y1 < 4
    (a, b) = boxes
    assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


def test_a_word_stands_only_under_the_drawing_it_names():
    assert layouts.pairs(["cup", "red ball"], ["The balls", "One cup"]) == ["One cup", "The balls"]
    assert layouts.pairs(["cup", "ball"], ["Mass", "Volume"]) == []
    assert layouts.pairs(["cup", "ball"], ["A cup and a ball", "A ball"]) == []


def test_sides_follow_the_description():
    assert layouts.sides(CASES["sides"]) == ["Air", "Water"]
    assert layouts.sides(scene("Two boxes, 'Air' and 'Water'.", ["Air", "Water"])) == []


def test_the_wrong_idea_is_said_shortly():
    assert layouts.opinion(MISTAKE["wrong"]) == "The glass bends the straw."
    assert layouts.opinion("Thinking that 3 + 4 is 5.") == "3 + 4 is 5."


def test_another_language_without_the_mistake_shows_its_words(tmp_path):
    both = CASES["mistake"] | {"on_screen": {"en": ["Straw"], "hi": ["नली"]}}
    both["say"] = both["say"] | {"hi": [{"delivery": "explain", "say": "पहले हम {b1} देखते हैं।"}]}
    made = Lesson.model_validate(lesson(both))
    (step,) = timeline.build(made, "hi", voice.speak(made, "hi", tmp_path, silent=True), "")
    assert Layout(step | {"theme": "nature"}, 426, 240).kind == "cards"


def test_an_opening_scene_keeps_its_title():
    made = lesson(CASES["drawings"] | {"role": "hook"}, CASES["cards"])
    assert made["steps"][0]["params"]["otherwise"] == "opening"
