"""Chooses a ready layout for a scene that the video model could not draw without faults.

A layout shows the ready-made drawings the script asked for, or the two sides, the sums or the mistake it is about.
When nothing fits, the scene keeps its word cards. visuals/layouts.py draws them. No Manim here.
"""

import re

from videogen.visuals.icons.names import asked, known, uncoloured, words_of

MOST_WORDS, MOST_DRAWINGS = 4, 4
LONGEST = 120  # letters on one side of the mistake
QUOTED = r"(\"[^\"]*\"|(?<!\w)'[^']*'(?!\w))"


def drawings(scene: dict) -> list[str]:
    """The ready-made drawings a scene of a script names, each once. "red car" keeps its colour."""
    text = "\n".join([scene.get("show", ""), *(beat.get("change", "") for beat in scene.get("beats", []))])
    names = [name.lower() for _, name in asked(text) if known(uncoloured(words_of(name)))]
    return list(dict.fromkeys(names))[:MOST_DRAWINGS]


def sides(scene: dict) -> list[str]:
    """The two English texts of a scene that says which one is on the left and which on the right."""
    words, show = [str(w) for w in scene.get("on_screen", {}).get("en", [])], scene.get("show", "").lower()
    if len(words) != 2:
        return []
    plain = re.sub(QUOTED, lambda found: "_" * len(found[0]), show)
    left, right = (re.search(rf"\b{side}\b", plain) for side in ("left", "right"))
    places = [show.find(word.lower()) for word in words]
    if not left or not right or left.start() > right.start() or min(places) < left.start():
        return []
    if places[0] < right.start() < places[1]:
        return words
    return words[::-1] if places[1] < right.start() < places[0] else []


def plan(scene: dict, mistake: dict | None = None) -> dict:
    """What a layout can show of this scene. Empty when only its words are left."""
    found: dict = {"drawings": drawings(scene), "sides": sides(scene)}
    if scene.get("role") == "mistake" and mistake and all(0 < len(mistake.get(k) or "") <= LONGEST for k in ("wrong", "right")):
        found["mistake"] = {"wrong": mistake["wrong"], "right": mistake["right"]}
    if any(map(is_sum, scene.get("on_screen", {}).get("en", []))):
        found["sums"] = True
    return {name: value for name, value in found.items() if value}


def is_sum(text: str) -> bool:
    return bool(re.search(r"[\w)²³°%]\s*[=≈<>≤≥]\s*[-\w(√$₹]", str(text))) and len(str(text)) <= 30


def choose(layout: dict, words: list[str], language: str) -> str:
    """The kind of layout. The mistake and the two sides are only known in English."""
    if "mistake" in layout and language == "en":
        return "mistake"
    if not words or len(words) > MOST_WORDS:
        return "cards"
    if "sums" in layout and not layout.get("drawings") and all(len(w) <= 30 for w in words):
        return "sums"
    if layout.get("drawings"):
        return "named" if language == "en" and pairs(layout["drawings"], words) else "drawings"
    if "sides" in layout and language == "en" and all(len(w) <= 40 for w in words):
        return "sides"
    return "cards"


def opinion(text: str) -> str:
    """The idea itself, without "Students often think that": the cross says already that it is wrong."""
    start = r"^((many|some|most) )?(students|people|children|learners)( \w+)? (think|believe|assume)( that)? |^(thinking|believing|assuming)( that)? "
    idea = re.sub(start, "", text.strip(), flags=re.IGNORECASE)
    return idea[:1].upper() + idea[1:]


def pairs(names: list[str], words: list[str]) -> list[str]:
    """The words in the order of the drawings, when every word names exactly one of them. Else nothing."""
    if len(names) < 2 or len(names) != len(words):
        return []
    fits = [[word for word in words if mentions(word, name)] for name in names]
    return [f[0] for f in fits] if all(len(f) == 1 for f in fits) and len({f[0] for f in fits}) == len(names) else []


def mentions(text: str, name: str) -> bool:
    wanted = " ".join(uncoloured(words_of(name)))
    return bool(re.search(rf"\b{re.escape(wanted)}(s|es)?\b", " ".join(words_of(text))))
