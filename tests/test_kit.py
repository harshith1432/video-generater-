"""The large flat shapes that the video model can use from version 3 on."""

import pytest

from videogen import made

HEAD = "from manim import *\nclass A(Scene):\n    def construct(self):\n"
SCENES = {
    "lanes": 'x = Lanes([("Farmer", "farmer", [("Sows", "seedling")]), ("Shop", "shop", [("Sells", "coin")])]); self.play(Arrive(x)); self.play(Arrive(x.cards[0][0]))',
    "choices": 'p = Place("street"); self.play(Arrive(p, p.put("car", -3))); c = Choices(["Run", "Wait"]); self.play(Arrive(c)); self.play(c.right(1))',
    "sky": 'p = Place("lake"); self.play(Arrive(p, p.put("farmer", -4))); self.play(Arrive(p.sky("cloud", 0), p.sky("bird", 2.5)))',
    "names that Manim lacks": 'a = LabeledBox("Mud", color=BROWN, fill_opacity=1); self.play(Create(a)); self.play(Create(X(a)), Spin(Square(color=LIGHT_GREEN)))',
    "cards": 'self.play(Arrive(Headline("Heat"))); self.play(Arrive(Cards([("Sun", "sun"), ("Fire", "fire", "burns"), "Wood"])))',
}


@pytest.mark.parametrize("name", SCENES)
def test_kit_scenes_are_drawn_in_every_kind_of_look(name, tmp_path):
    import cv2

    code = HEAD + "".join(f"        {part}\n" for part in SCENES[name].split("; ")) + "        self.wait()\n"
    steps = [
        {"id": look, "template": "made", "theme": look, "language": "en", "duration": 5.0, "params": {}, "beats": []}
        for look in ("daylight", "night_fire", "technology")
    ]
    said = []
    made.draw(steps, {step["id"]: code for step in steps}, (854, 480), tmp_path, said.append)
    assert not said
    pictures = []
    for step in steps:
        video = cv2.VideoCapture(step["clip"])
        video.set(cv2.CAP_PROP_POS_FRAMES, int(video.get(cv2.CAP_PROP_FRAME_COUNT) * 0.8))
        pictures.append(video.read()[1])
    white = [int((picture.min(axis=2) > 240).sum()) for picture in pictures]
    if name == "lanes":  # the white card stays in front of its lane
        assert min(white) > 8000


def test_the_request_names_the_pictures_of_each_part():
    from videogen.visuals.icons.kit_prompt import request

    lines = [{"say": "A *farmer* looks at the river. {b1} The sun shines on a brick wall."}]
    asked = request({"tell": "Water", "say": {"en": lines}, "on_screen": {"en": ["River", "Tiny blue dots"]}}, "The water cycle")
    assert asked.startswith("Draw one scene of a lesson. The lesson: The water cycle.")
    assert "at the start: farmer, river; beat 1: sun, wall" in asked
    assert asked.endswith("Words for the screen: River")  # a label that only describes a drawing is left out


def test_the_request_takes_things_and_the_place_from_the_plan_but_no_boxes():
    from videogen.visuals.icons.kit_prompt import request

    scene = {
        "tell": "Clues",
        "show": "place: office. On the left stands icon: detective. A blue rectangle labelled Wall.",
        "beats": [{"change": "icon: red envelope appears."}],
        "say": {"en": [{"say": "Asha looks closely. {b1} She is careful."}]},
    }
    asked = request(scene)
    assert "The place: office\nPictures that may fit: at the start: detective; beat 1: envelope" in asked
    assert "rectangle" not in asked and "wall" not in asked
