"""The large flat shapes that the video model can use from version 3 on."""

import json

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


def test_the_request_cuts_the_words_into_parts():
    from videogen.visuals.icons.kit_prompt import request

    lines = [
        {"say": "A *farmer* looks at the wide river. He waits there for the first rain. {b1} The sun shines on a brick wall."}
    ]
    asked = request({"tell": "Water", "say": {"en": lines}, "on_screen": {"en": ["River", "Tiny blue dots"]}}, "The water cycle")
    assert asked.startswith("Plan the pictures of one scene of a lesson. The lesson: The water cycle.")
    assert (
        "\n1 (start): A farmer looks at the wide river.\n2 (start): He waits there for the first rain.\n3 (beat 1): The sun"
        in asked
    )
    assert asked.endswith("Words that may be labels: River")  # a label that only describes a drawing is left out


def test_the_request_takes_things_and_the_place_from_the_plan_but_no_boxes():
    from videogen.visuals.icons.kit_prompt import request

    scene = {
        "tell": "Clues",
        "show": "place: office. On the left stands icon: detective. A blue rectangle labelled Wall.",
        "beats": [{"change": "icon: red envelope comes in. icon: lock comes in."}],
        "say": {"en": [{"say": "Asha looks closely. {b1} She is careful."}]},
    }
    asked = request(scene)
    assert "The place: office\nThe script asks for: detective, envelope, lock" in asked
    assert "rectangle" not in asked and "wall" not in asked


def test_a_scene_never_has_more_than_eight_parts():
    from videogen.visuals.icons.kit_prompt import cut_all

    said = ["One short sentence stands here. " * 6, "Another sentence that is spoken. " * 6, "Last words."]
    found = cut_all([words.strip() for words in said])
    assert len(found) == 8 and [beat for beat, _ in found] == sorted(beat for beat, _ in found)
    assert " ".join(words for _, words in found) == " ".join(words.strip() for words in said)


ASKED = "Plan the pictures of one scene of a lesson.\nThe teacher says:\n1 (start): A boy has bread.\n2 (beat 1): It gets old.\n3 (beat 2): Two ways."
PICTURES = [
    {"part": 1, "sees": "a boy", "kind": "story", "place": "kitchen", "things": [{"thing": "young boy", "name": "Ravi"}, {"thing": "table"}, {"thing": "bread", "on": "table"}]},
    {"part": 2, "sees": "old bread", "kind": "story", "place": "kitchen", "things": [{"thing": "table"}, {"thing": "bread", "on": "table", "mark": "wrong"}, {"thing": "flux capacitor"}]},
    {"part": 3, "sees": "two ways", "kind": "compare", "things": [{"thing": "table", "name": "Warm"}, {"thing": "fridge", "name": "Cold", "mark": "right"}]},
]  # fmt: skip


def test_a_plan_becomes_a_scene(tmp_path):
    from videogen.visuals.icons import plan

    pictures = plan.read("```json\n" + plan.compact(PICTURES) + "\n```")
    assert pictures == PICTURES
    assert [problem for problem in plan.problems(pictures, ASKED)] == [
        'Part 2: there is no drawing "flux capacitor". Choose another thing from the list.'
    ]
    code = plan.to_code(pictures, ASKED)
    assert "flux" not in code and "# beat 1: old bread" in code
    step = {"id": "s", "template": "made", "theme": "daylight", "language": "en", "duration": 7.0, "params": {}}
    step["beats"] = [{"time": 2.5}, {"time": 5.0}]
    said = []
    made.draw([step], {"s": code}, (426, 240), tmp_path, said.append)
    assert not said and step["clip"]


def test_a_screen_says_what_its_computer_was_called():
    from videogen.visuals.icons import plan

    given = [
        {
            "part": 1,
            "sees": "code",
            "kind": "screen",
            "things": [{"thing": "computer", "name": "Python"}, {"thing": "code", "name": "print(5)"}, {"thing": "boy"}],
        }
    ]
    assert plan.read(plan.compact(given))[0] == {
        "part": 1,
        "sees": "code",
        "kind": "screen",
        "things": [{"thing": "boy"}],
        "lines": ["print(5)"],
    }


def test_a_label_finds_the_drawing_it_names():
    from videogen.visuals.icons import plan

    given = [
        {
            "part": 1,
            "sees": "x",
            "kind": "story",
            "things": [
                {"thing": "hand", "name": "Fingerprint"},
                {"thing": "man", "name": "Farmer"},
                {"thing": "dog", "name": "Star"},
            ],
        }
    ]
    assert [t["thing"] for t in plan.read(plan.compact(given))[0]["things"]] == ["fingerprint", "farmer", "dog"]


def test_a_word_with_two_meanings_gets_the_right_drawing():
    from videogen.visuals.icons import plan

    def drawn(sees, **thing):
        return plan.read(plan.compact([{"part": 1, "sees": sees, "kind": "story", "things": [thing]}]))[0]["things"][0]

    assert drawn("A student clicks a link", thing="mouse")["thing"] == "mouse pointer"
    assert drawn("A mouse runs through the kitchen", thing="mouse")["thing"] == "mouse"
    assert drawn("A hand pulls the network cable out of the computer", thing="cable")["thing"] == "unplugged cable"
    assert drawn("The files of the school", thing="file", mark="locked") == {"thing": "locked file"}
    assert drawn("Nothing is left", thing="folder", note="gone forever")["thing"] == "deleted folder"
    assert plan.picture_name("eye wash station") == "eye wash station"
    assert plan.picture_name("space station") is None


def test_a_screen_belongs_to_a_lesson_about_computers():
    from videogen.visuals.icons import plan

    history, python = (
        f"Plan it.\nThe teacher says:\n1 (start): {x}" for x in ("The Ming empire fell.", "Python reads the file.")
    )
    given = [{"part": 1, "sees": "A crown", "kind": "screen", "lines": ["Ming"], "things": [{"thing": "crown"}]}]
    assert "does not speak of a computer" in plan.problems(given, history)[0] and not plan.problems(given, python)
    assert plan.mended(given, history)[0]["kind"] == "story" and plan.mended(given, python)[0]["kind"] == "screen"
    kinds = [
        k
        for form in plan.schema(1, history)["properties"]["pictures"]["items"]["anyOf"]
        for k in form["properties"]["kind"]["enum"]
    ]
    assert "screen" not in kinds and "board" in kinds


def test_no_drawing_stands_in_for_another_thing():
    from videogen.visuals.icons.plan import picture_name, problems, read

    right = {"flower pot": "plant", "broken lock": "unlocked", "pop-up window": "web page", "patient's chart": "clipboard"}
    right |= {"stone tablet": None, "plus sign": "plus", "multiplication": "times sign", "left arrow": "left arrow"}
    assert {x: picture_name(x) for x in right} == right
    request = "Plan it.\nThe teacher says:\n1 (start): He waters the plant near the shield."
    things = [{"thing": "plant"}, {"thing": "pot"}, {"thing": "broken shield"}]
    pictures = read(json.dumps({"pictures": [{"part": 1, "kind": "story", "place": "garden", "things": things}]}))
    assert [t["thing"] for t in pictures[0]["things"]] == ["plant", "broken shield"]
    assert "is not broken" in problems(pictures, request)[0]


def test_both_sides_of_a_comparison_must_differ():
    from videogen.visuals.icons.plan import different

    assert different([{"thing": "fire", "name": "Small fire"}, {"thing": "fire", "name": "Big fire"}]) == [
        (0.55, 1.0),
        (1.0, 1.0),
    ]
    assert different([{"thing": "jar", "name": "Full jar"}, {"thing": "jar", "name": "Empty jar"}])[1] == (1.0, 0.3)
    assert different([{"thing": "book", "name": "List"}, {"thing": "book", "name": "History"}]) is None


@pytest.mark.parametrize("answer", ["", "I can't", '{"pictures": 3}', '{"pictures": ["x"]}', "{broken"])
def test_an_answer_that_is_no_plan_is_refused(answer):
    from videogen.visuals.icons import plan

    assert plan.read(answer) == [] and plan.problems([], ASKED)
