"""The large flat shapes that the video model can use from version 3 on."""

import pytest

from videogen import made

HEAD = "from manim import *\nclass A(Scene):\n    def construct(self):\n"
SCENES = {
    "lanes": 'x = Lanes([("Farmer", "farmer", [("Sows", "seedling")]), ("Shop", "shop", [("Sells", "coin")])]); self.play(Arrive(x)); self.play(Arrive(x.cards[0][0]))',
    "choices": 'p = Place("street"); self.play(Arrive(p, p.put("car", -3))); c = Choices(["Run", "Wait"]); self.play(Arrive(c)); self.play(c.right(1))',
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
