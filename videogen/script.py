"""Turns a script from our script model (format "script-1") into a lesson plan the app can make."""

import json
import re
from pathlib import Path

from videogen import layouts, theme
from videogen.lesson import Lesson, MarkError, parse_marks
from videogen.settings import LANGUAGE_NAMES
from videogen.visuals.icons import kit_prompt
from videogen.visuals.icons.names import ready

LANGUAGES = ("en", "hi", "kn")
NOTHING = {"", "none", "no", "empty", "or empty", "null", "nothing", "false", "n/a", "-"}  # how a model says "no zoom"
FALSE = re.compile(r"The (?:sum|formula) is wrong|The reader found something false")  # as the script model writes it down


def is_script(path: Path) -> bool:
    return json.loads(path.read_text(encoding="utf-8")).get("format") == "script-1"


def spoken_scenes(script: dict) -> tuple[list[str], list[dict]]:
    """The languages of a script, and the scenes that can be spoken in all of them.

    A language that has lines in fewer scenes than the best one is left out. When even the best one has a silent scene,
    that scene is left out, so that one bad answer of the model does not cost the whole lesson.
    """
    count = {code: sum(can_be_spoken(scene, code) for scene in script["scenes"]) for code in LANGUAGES}
    most = max(count.values(), default=0)
    if not most:
        raise ValueError("No scene of this script has spoken lines.")
    languages = [code for code in LANGUAGES if count[code] == most]
    scenes = [scene for scene in script["scenes"] if all(can_be_spoken(scene, code) for code in languages)]
    if not scenes:  # the languages miss different scenes
        languages = languages[:1]
        scenes = [scene for scene in script["scenes"] if can_be_spoken(scene, languages[0])]
    return languages, scenes


def cues_of(scene: dict, code: str) -> list[str]:
    return [cue for line in scene["say"][code] for word in parse_marks(line["say"]) for cue in word.cues]


def can_be_spoken(scene: dict, code: str) -> bool:
    try:
        cues_of(scene, code)
    except (KeyError, MarkError):
        return False
    return bool(scene["say"][code])


def matched(scene: dict, languages: list[str]) -> dict:
    """The scene with only the changes that have their place in the words of every language, counted again from 1."""
    told = [cues_of(scene, code) for code in languages]
    beats = scene.get("beats", [])
    kept = [index for index in range(1, len(beats) + 1) if all(f"b{index}" in cues for cues in told)]
    new = {f"b{old}": f"{{b{index}}}" for index, old in enumerate(kept, 1)}

    def lines(code: str) -> list[dict]:
        left = dict(new)  # a cue that comes twice counts the first time
        return [
            line | {"say": re.sub(r"\{(\w+)\}", lambda cue: left.pop(cue[1], ""), line["say"])} for line in scene["say"][code]
        ]

    return scene | {"beats": [beats[index - 1] for index in kept], "say": {code: lines(code) for code in languages}}


def to_check(script: dict) -> list[str]:
    """What a person should look at: scenes that were left out, and the faults the script model found in its own work."""
    languages, kept = spoken_scenes(script)
    notes = [f"The plan: {fault}" for fault in script.get("plan_faults") or []]
    told = {code for scene in script["scenes"] for code, lines in scene["say"].items() if lines}
    notes += [
        f"{LANGUAGE_NAMES[code]} is left out, because scenes are missing" for code in LANGUAGES if code in told - set(languages)
    ]
    for number, scene in enumerate(script["scenes"], 1):
        if scene not in kept:
            notes.append(f"Scene {number} is left out, because it cannot be spoken: {scene.get('tell') or scene.get('role', '')}")
            continue
        lost = len(scene.get("beats", [])) - len(matched(scene, languages)["beats"])
        if lost:
            notes.append(f"Scene {number}: {lost} of its changes have no place in the words, so they are left out")
        for code, faults in (scene.get("needs_a_look") or {}).items():
            if code in languages and faults:
                notes.append(f"Scene {number}, {LANGUAGE_NAMES[code]}: {'; '.join(map(str, faults))}")
    return notes


def said_wrong(script: dict) -> list[str]:
    """What the script model or its second reading found to be false in the spoken words. No video is made from such a script."""
    languages, kept = spoken_scenes(script)
    return [
        f"Scene {number}, {LANGUAGE_NAMES[code]}: {fault}"
        for number, scene in enumerate(script["scenes"], 1) if scene in kept
        for code, faults in (scene.get("needs_a_look") or {}).items() if code in languages
        for fault in map(str, faults) if FALSE.match(fault)
    ]  # fmt: skip


def to_lesson(script: dict, name: str, level: str = "") -> dict:
    languages, scenes = spoken_scenes(script)
    titles = {code: script.get("titles", {}).get(code) or script["title"] for code in languages}
    look = script.get("theme") if script.get("theme") in theme.themes() else None
    look = look or theme.for_subject(" ".join([script["title"], script.get("big_question", "")]))
    identity = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "lesson"
    question = {code: script.get("big_questions", {}).get(code, "") for code in languages}
    steps = [
        to_step(matched(scene, languages), number, languages, script["title"])
        for number, scene in enumerate(script["scenes"], 1)
        if scene in scenes
    ]
    looks = theme.for_scenes([(scene.get("role", ""), f"{scene.get('tell', '')} {scene.get('show', '')}") for scene in scenes])
    for step, fitting in zip(steps, looks):
        step["theme"] = step["theme"] or fitting
    shown = [step for step in steps if step["template"] == "made"]
    for step, scene in zip(shown, [scene for scene in scenes if scene.get("role") != "recap"]):  # for when it cannot be drawn
        layout = layouts.plan(scene, script.get("mistake"))
        if layout and layouts.choose(layout, step["params"]["points"][languages[0]], languages[0]) != "cards":
            step["params"] |= {"otherwise": "layout", "layout": layout}
    if scenes[0].get("role") == "hook":  # when the first scene cannot be drawn, show the title
        steps[0]["params"] |= {"otherwise": "opening", "title": titles, "question": question}
    return {
        "format": 1, "id": identity, "level": level, "languages": languages, "theme": look, "title": titles,
        "goal": {code: script.get("big_question") or titles[code] for code in languages}, "steps": steps,
    }  # fmt: skip


def to_step(scene: dict, number: int, languages: list[str], title: str = "") -> dict:
    identity = f"s{number:02d}"
    beats = [
        {
            "cue": f"b{index}",
            "change": beat.get("change", ""),
            "zoom": str(beat.get("zoom") or "").strip(" .").lower() not in NOTHING,
            "sound": beat.get("sound") or "none",
        }
        for index, beat in enumerate(scene.get("beats", []), 1)
    ]
    lines = [
        {"id": f"{identity}_{code}_{index}", "delivery": line["delivery"], "say": {code: line["say"]}}
        for code in languages
        for index, line in enumerate(scene["say"][code], 1)
    ]
    points = {
        code: [str(p) for p in scene.get("on_screen", {}).get(code, [])] or [main_words(scene["say"][code])] for code in languages
    }
    return {
        "id": identity, "idea": scene.get("tell") or scene.get("role", "scene"),
        "template": "ideas" if scene.get("role") == "recap" else "made",
        "params": {"request": request(scene), "spoken_request": kit_prompt.request(scene, title), "points": points, "words": translations(scene, languages)},
        "visual_note": scene.get("show", ""),
        "theme": scene["theme"] if scene.get("theme") in theme.themes() else "",
        "beats": beats, "own_lines": True, "lines": lines,
    }  # fmt: skip


def translations(scene: dict, languages: list[str]) -> dict[str, dict[str, str]]:
    """The English on-screen words and what other languages show in their place."""
    shown = scene.get("on_screen", {})
    english = [str(words) for words in shown.get("en", [])]
    return {
        code: dict(zip(english, map(str, shown[code])))
        for code in languages
        if code != "en" and len(shown.get(code, [])) == len(english) > 0
    }


def main_words(lines: list[dict]) -> str:
    """The stressed words of a scene, for a picture without any text of its own."""
    found = re.findall(r"\*([^*]+)\*", " ".join(line["say"] for line in lines))
    text = " · ".join(re.sub(r"\{\w+\}|\|", "", part).strip(" .,?!।") for part in found[:3])
    return text or " ".join(re.sub(r"\{\w+\}|[*|]", "", lines[0]["say"]).split()[:6])


def request(scene: dict) -> str:
    """What the video model is asked to draw."""
    parts = [f"Create a Manim scene. {scene.get('show', '').strip()}"]
    beats = scene.get("beats", [])
    if beats:
        parts.append("Then show these changes, in this order:")
        parts += [f"{index}. {beat.get('change', '').strip()}" for index, beat in enumerate(beats, 1)]
        parts.append(
            "Directly before the code of each change, put a comment line with its number, like `# beat 1`. "
            "Keep the scene short, keep every object inside the frame, and leave space between texts."
        )
    words = scene.get("on_screen", {}).get("en", [])
    if words:
        parts.append(f"Text on the screen: {'; '.join(map(str, words))}.")
    return ready("\n".join(parts))


def load(path: Path) -> Lesson:
    return Lesson.model_validate(to_lesson(json.loads(path.read_text(encoding="utf-8")), path.stem))


def write_lesson(source: Path, lessons: Path) -> Path:
    """Save the lesson plan of a script in the lessons folder."""
    lesson = load(source)
    target = lessons / lesson.id / "lesson.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(lesson.model_dump_json(indent=1, exclude_defaults=True), encoding="utf-8")
    return target
