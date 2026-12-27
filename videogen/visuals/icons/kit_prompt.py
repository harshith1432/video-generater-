"""What the video model is asked from version 3 on: the job of the scene and the teacher's own words. The model decides by itself what the picture shows."""
import re
from pathlib import Path

try:
    from .names import asked, known, uncoloured, words_of
except ImportError:
    from names import asked, known, uncoloured, words_of

GUIDE = (Path(__file__).resolve().parent / "plan_guide.txt").read_text(encoding="utf-8").strip()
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


def cut(words, most):
    """A longer text in pieces of one or two sentences, so that the picture changes while the teacher goes on."""
    pieces = [x for x in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9'\"])", words) if x.strip()]
    while len(pieces) > 1 and (len(pieces) > most or min(map(len, pieces)) < 28):
        k = min(range(len(pieces)), key=lambda i: len(pieces[i])); near = [i for i in (k - 1, k + 1) if 0 <= i < len(pieces)]; j = min(near, key=lambda i: len(pieces[i])); a, b = min(j, k), max(j, k)
        pieces[a : b + 1] = [f"{pieces[a]} {pieces[b]}"]
    return pieces


def cut_all(said, most=8):
    """[(beat, words)], at most eight for a scene. Beats never go away; the longest sections get more pieces."""
    full = [(n, x) for n, x in enumerate(said) if x]; share = {n: 1 for n, _ in full}; cuts = {n: cut(x, 9) for n, x in full}
    for _ in range(most - len(full)):
        more = [n for n, x in full if len(cuts[n]) > share[n]]
        if not more: break
        share[max(more, key=lambda n: len(said[n]) / share[n])] += 1
    return [(n, piece) for n, x in full for piece in cut(x, share[n])]


def request(scene, title=""):
    """What the video model is asked. The answer is a plan (plan.py)."""
    said = parts(scene.get("say", {}).get("en") or [])
    if not said or not any(said): return ""
    title = "" if not re.search(r"[A-Za-z]{3}", title) or title.startswith("`") else re.sub(r"\s*\{#[^}]*\}", "", title)
    rows = ["Plan the pictures of one scene of a lesson. " + (f"The lesson: {title}. " if title else "") + f"Its job: {scene.get('role', 'explain')}. Its idea: {scene.get('tell', '').strip()}", "The teacher says:"]
    rows += [f"{k} ({f'beat {n}' if n else 'start'}): {x}" for k, (n, x) in enumerate(cut_all(said), 1)]
    plan = [str(scene.get("show", "")), *(str(b.get("change", "") if isinstance(b, dict) else b) for b in scene.get("beats") or [])]
    if place := PLACE.search(plan[0]): rows.append(f"The place: {place[1].strip()}")
    if things := list(dict.fromkeys(x for p in plan for x in planned(p))): rows.append(f"The script asks for: {', '.join(things[:10])}")
    words = for_the_screen(scene.get("on_screen", {}).get("en", []))
    if words: rows.append(f"Words that may be labels: {'; '.join(map(str, words))}")
    return "\n".join(rows)
