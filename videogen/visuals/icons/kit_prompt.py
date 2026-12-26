"""What the video model is asked from version 3 on: the job of the scene and the teacher's own words. The model decides by itself what the picture shows."""
import re
from pathlib import Path

try:
    from .names import asked, fitting, known, uncoloured, words_of
except ImportError:
    from names import asked, fitting, known, uncoloured, words_of

GUIDE = (Path(__file__).resolve().parent / "kit_guide.txt").read_text(encoding="utf-8").strip()
MARK = re.compile(r"\{b(\d+)\}")
DRAWN = re.compile(r"\b(dots?|circles?|rectangles?|squares?|box(es)?|arrows?|shapes?|check ?marks?|X|(red|blue|green|yellow|white|black|orange) (line|label)s?)\b")
PLACE = re.compile(r"\bplace: *([A-Za-z]+(?: [A-Za-z]+)?)")
SMALL = re.compile(r"\{[^}]*\}|\*|\|+")  # marks for the voice


def plain(text):
    return " ".join(SMALL.sub(" ", text).replace(" ,", ",").split()).replace(" .", ".").replace(" ?", "?").replace(" !", "!")


def parts(lines):
    """The spoken words, cut where a change begins: [words before beat 1, words from beat 1 on, ...]."""
    text = " ".join(x["say"] for x in lines); cuts = [(m.start(), m.end(), int(m[1])) for m in MARK.finditer(text)]
    if [c[2] for c in cuts] != list(range(1, len(cuts) + 1)): return None  # marks missing or out of order
    ends = [c[0] for c in cuts] + [len(text)]; starts = [0] + [c[1] for c in cuts]
    return [plain(text[a:b]) for a, b in zip(starts, ends)]


def for_the_screen(words):
    """Without words that describe a drawing, such as 'Red X' or 'Tiny blue dots': the drawing itself is up to the model."""
    return [str(x) for x in words if str(x).strip() and not DRAWN.search(str(x))]


def planned(text):
    """The pictures that the plan of a scene names as "icon: detective". Its shapes are left out: this model shows things as themselves."""
    return [name for name in (known(uncoloured(words_of(x))) for _, x in asked(text)) if name]


def request(scene, title=""):
    said = parts(scene.get("say", {}).get("en") or [])
    if not said or not any(said): return ""
    rows = ["Draw one scene of a lesson. " + (f"The lesson: {title}. " if title else "") + f"Its job: {scene.get('role', 'explain')}. Its idea: {scene.get('tell', '').strip()}", "The teacher says:", f"at the start: {said[0] or '(nothing yet)'}"]
    rows += [f"beat {n}: {x}" for n, x in enumerate(said[1:], 1)]
    plan = [str(scene.get("show", "")), *(str(b.get("change", "") if isinstance(b, dict) else b) for b in scene.get("beats") or [])]; plan += [""] * len(said)
    pictures = [(name, list(dict.fromkeys(planned(p) + fitting(x)))[:6]) for name, x, p in zip(["at the start", *(f"beat {n}" for n in range(1, len(said)))], said, plan)]
    place = PLACE.search(plan[0])
    if place: rows.append(f"The place: {place[1].strip()}")
    if any(p for _, p in pictures): rows.append("Pictures that may fit: " + "; ".join(f"{name}: {', '.join(p)}" for name, p in pictures if p))
    words = for_the_screen(scene.get("on_screen", {}).get("en", []))
    if words: rows.append(f"Words for the screen: {'; '.join(map(str, words))}")
    return "\n".join(rows)
