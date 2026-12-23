"""Turns a script from our script model (format "script-1") into a lesson plan the app can make."""

import json
import re
from pathlib import Path

from videogen import theme
from videogen.lesson import Lesson

LANGUAGES = ("en", "hi", "kn")


def is_script(path: Path) -> bool:
    return json.loads(path.read_text(encoding="utf-8")).get("format") == "script-1"


def to_lesson(script: dict, name: str, level: str = "") -> dict:
    languages = [code for code in LANGUAGES if all(scene["say"].get(code) for scene in script["scenes"])]
    if not languages:
        raise ValueError("No language has spoken lines in every scene of this script.")
    titles = {code: script.get("titles", {}).get(code) or script["title"] for code in languages}
    look = script.get("theme") if script.get("theme") in theme.themes() else None
    look = look or theme.for_subject(" ".join([script["title"], script.get("big_question", "")]))
    identity = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "lesson"
    question = {code: script.get("big_questions", {}).get(code, "") for code in languages}
    steps = [to_step(scene, number, languages) for number, scene in enumerate(script["scenes"], 1)]
    if script["scenes"][0].get("role") == "hook":  # when the first scene cannot be drawn, show the title
        steps[0]["params"] |= {"otherwise": "opening", "title": titles, "question": question}
    return {
        "format": 1, "id": identity, "level": level, "languages": languages, "theme": look, "title": titles,
        "goal": {code: script.get("big_question") or titles[code] for code in languages}, "steps": steps,
    }  # fmt: skip


def to_step(scene: dict, number: int, languages: list[str]) -> dict:
    identity = f"s{number:02d}"
    beats = [
        {
            "cue": f"b{index}",
            "change": beat.get("change", ""),
            "zoom": bool(str(beat.get("zoom") or "").strip()) and str(beat["zoom"]).lower() != "none",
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
        "params": {"request": request(scene), "points": points, "words": translations(scene, languages)}, "visual_note": scene.get("show", ""),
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
    return "\n".join(parts)


def load(path: Path) -> Lesson:
    return Lesson.model_validate(to_lesson(json.loads(path.read_text(encoding="utf-8")), path.stem))


def write_lesson(source: Path, lessons: Path) -> Path:
    """Save the lesson plan of a script in the lessons folder."""
    lesson = load(source)
    target = lessons / lesson.id / "lesson.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(lesson.model_dump_json(indent=1, exclude_defaults=True), encoding="utf-8")
    return target
