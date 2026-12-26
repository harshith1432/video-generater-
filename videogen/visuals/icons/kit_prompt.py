"""What the video model is asked from version 3 on: the job of the scene and the teacher's own words. The model decides by itself what the picture shows."""
import re
from pathlib import Path

GUIDE = (Path(__file__).resolve().parent / "kit_guide.txt").read_text(encoding="utf-8").strip()
MARK = re.compile(r"\{b(\d+)\}")
SMALL = re.compile(r"\{[^}]*\}|\*|\|+")  # marks for the voice


def plain(text):
    return " ".join(SMALL.sub(" ", text).replace(" ,", ",").split()).replace(" .", ".").replace(" ?", "?").replace(" !", "!")


def parts(lines):
    """The spoken words, cut where a change begins: [words before beat 1, words from beat 1 on, ...]."""
    text = " ".join(x["say"] for x in lines); cuts = [(m.start(), m.end(), int(m[1])) for m in MARK.finditer(text)]
    if [c[2] for c in cuts] != list(range(1, len(cuts) + 1)): return None  # marks missing or out of order
    ends = [c[0] for c in cuts] + [len(text)]; starts = [0] + [c[1] for c in cuts]
    return [plain(text[a:b]) for a, b in zip(starts, ends)]


def request(scene):
    said = parts(scene.get("say", {}).get("en") or [])
    if not said or not any(said): return ""
    rows = [f"Draw one scene of a lesson. Its job: {scene.get('role', 'explain')}. Its idea: {scene.get('tell', '').strip()}", "The teacher says:", f"at the start: {said[0] or '(nothing yet)'}"]
    rows += [f"beat {n}: {x}" for n, x in enumerate(said[1:], 1)]
    words = scene.get("on_screen", {}).get("en", [])
    if words: rows.append(f"Words for the screen: {'; '.join(map(str, words))}")
    return "\n".join(rows)
