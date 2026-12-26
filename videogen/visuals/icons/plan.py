"""The plan of a scene: which place, which things and which moments. The model chooses these, and board.py places and draws them. No Manim here.

A request (kit_prompt.request) cuts the teacher's words into numbered parts. The model answers with one picture for each part, as JSON.
read(text) gives the pictures, problems(...) says in words what the model has to do better, and to_code(...) writes the short scene that the checker and the app run.
"""
import difflib
import json
import pprint
import re

try:
    from .names import COLOUR_WORDS, NAMES, known, words_of
except ImportError:
    from names import COLOUR_WORDS, NAMES, known, words_of

PLACES = ["office", "classroom", "home", "shop", "lab", "field", "farm", "village", "garden", "forest", "park", "lake", "river", "street", "city", "desert", "sea", "beach", "night", "space", "hospital", "bank", "market", "kitchen"]
KINDS = ["story", "cards", "flow", "steps", "compare", "bars", "screen", "board", "big", "same"]
MARKS = {"right": "check mark", "wrong": "cross mark", "question": "question mark", "danger": "warning", "idea": "light bulb", "locked": "lock", "fire": "fire", "money": "coin"}
DOES = ["shakes", "jumps", "turns", "grows", "shrinks", "falls", "goes to the next", "leads to the next"]
MOST = {"story": 5, "cards": 6, "flow": 5, "steps": 5, "compare": 2, "bars": 5, "screen": 2, "board": 2, "big": 1}
PART = re.compile(r"^(\d+) \((start|beat \d+)\): (.*)$", re.M)
SPEED = 14.0  # letters that a voice speaks in a second


def _text(most): return {"type": "string", "maxLength": most}


THING = {"type": "object", "required": ["thing"], "additionalProperties": False, "properties": {
    "thing": {"type": "string", "minLength": 2, "maxLength": 30}, "name": _text(28), "note": _text(44), "says": _text(60), "on": _text(30), "many": {"type": "integer", "minimum": 1, "maximum": 20}, "value": {"type": "number"},
    "mark": {"type": "string", "enum": list(MARKS)}, "does": {"type": "string", "enum": DOES}}}  # fmt: skip
PICTURE = {"type": "object", "required": ["part", "sees", "kind", "things"], "additionalProperties": False, "properties": {
    "part": {"type": "integer", "minimum": 1, "maximum": 8}, "sees": {"type": "string", "minLength": 8, "maxLength": 120}, "kind": {"type": "string", "enum": KINDS}, "place": {"type": "string", "enum": PLACES},
    "things": {"type": "array", "items": THING, "maxItems": 6}, "lines": {"type": "array", "items": _text(46), "maxItems": 5}, "title": _text(36), "remember": _text(56)}}  # fmt: skip


def schema(count):
    """For a server that can hold a model to a form. count: the number of parts."""
    return {"type": "object", "required": ["pictures"], "additionalProperties": False, "properties": {"pictures": {"type": "array", "items": PICTURE, "minItems": count, "maxItems": count}}}


def parts(request):
    """[(number, beat, words)] of a request. The start is beat 0."""
    return [(int(n), 0 if b == "start" else int(b[5:]), said) for n, b, said in PART.findall(request)]


def picture_name(asked):
    """The drawing for a name, also for "the young farmer", "red apple" or "a bag of rice". None if there is none."""
    words = [w for w in words_of(asked) if w not in ("a", "an", "the", "his", "her", "some", "my", "our")]
    if not words: return None
    if found := known(words): return found
    plain = [w for w in words if w not in COLOUR_WORDS] or words
    if "of" in plain: plain = plain[: plain.index("of")]  # a cup of tea is a cup
    for i in range(len(plain)):  # the last words say what it is: young farmer, metal door
        if found := known(plain[i:]): return found
    return None


def _word(x, most): return " ".join(str(x if x is not None else "").split())[:most].strip()


def read(text):
    """The pictures of an answer, tidy and without anything that board.py does not know. Empty if it is no plan."""
    found = re.search(r"\{.*\}", re.sub(r"^```\w*|```$", "", text.strip(), flags=re.M), re.S)
    try: given = json.loads(found[0])["pictures"] if found else []
    except (ValueError, KeyError, TypeError): return []
    out = []
    for x in given if isinstance(given, list) else []:
        if not isinstance(x, dict): continue
        kind = x.get("kind") if x.get("kind") in KINDS else "story"
        p = {"part": x.get("part") if isinstance(x.get("part"), int) else len(out) + 1, "sees": _word(x.get("sees"), 120), "kind": kind, "things": []}
        for t in x.get("things") or []:
            t = {"thing": t} if isinstance(t, str) else t
            if not isinstance(t, dict) or not _word(t.get("thing"), 30): continue
            new = {"thing": _word(t["thing"], 30)} | {k: v for k, n in (("name", 28), ("note", 44), ("says", 60), ("on", 30)) if (v := _word(t.get(k), n))}
            if isinstance(t.get("many"), int) and 1 < t["many"] <= 20: new["many"] = t["many"]
            if isinstance(t.get("value"), (int, float)) and not isinstance(t["value"], bool): new["value"] = t["value"]
            if t.get("mark") in MARKS: new["mark"] = t["mark"]
            if t.get("does") in DOES: new["does"] = t["does"]
            p["things"].append(new)
        lines = [str(v).rstrip()[:46] for v in x.get("lines") or [] if str(v).strip()][:5]
        if lines and kind in ("screen", "board"): p["lines"] = lines
        if kind == "story" and x.get("place") in PLACES: p["place"] = x["place"]
        for k, n in (("title", 36), ("remember", 56)):
            if v := _word(x.get(k), n): p[k] = v
        out.append(p)
    return out


def compact(pictures):
    """The plan as the model learns to write it."""
    return json.dumps({"pictures": pictures}, ensure_ascii=False)


def near(asked):
    """Names of drawings that look or sound like the one that is missing."""
    words = [w for w in words_of(asked) if len(w) > 2]
    close = [NAMES[x] for w in [" ".join(words), *words] for x in difflib.get_close_matches(w, NAMES, 3, 0.75)]
    return list(dict.fromkeys(close))[:4]


def problems(pictures, request):
    """What is wrong with a plan, in words for the model. Empty: it can be drawn."""
    if not pictures: return ["The answer is not a plan in JSON."]
    wanted = [n for n, _, _ in parts(request)]; bad = []
    if [p["part"] for p in pictures] != wanted: bad.append(f"There must be exactly one picture for each part, {wanted[0]} to {wanted[-1]}, in this order.")
    if pictures[0]["kind"] == "same": bad.append("Part 1 can't be the same as an earlier picture.")
    for p in pictures:
        at = f"Part {p['part']}: "
        for t in p["things"]:
            if not picture_name(t["thing"]):
                close = near(t["thing"]); bad.append(f'{at}there is no drawing "{t["thing"]}". Choose another thing from the list' + (f", perhaps {' or '.join(close)}." if close else "."))
        if p["kind"] == "same": continue
        n = len(p["things"])
        if p["kind"] in ("screen", "board"):
            if not p.get("lines"): bad.append(f"{at}a {p['kind']} needs lines, the code or the words that stand on it.")
        elif not n: bad.append(f"{at}it has no things.")
        if p["kind"] in ("cards", "flow", "steps", "bars", "compare") and n == 1 and not _grows(pictures, p): bad.append(f"{at}{p['kind']} needs two or more things. For one thing use story or big.")
        if p["kind"] == "bars" and any("value" not in t for t in p["things"]): bad.append(f"{at}every thing of bars needs its value, a number.")
        if n > MOST.get(p["kind"], 6): bad.append(f"{at}at most {MOST[p['kind']]} things fit into {p['kind']}.")
    return bad


def _grows(pictures, p):
    """One thing now, and more things of the same kind in the next picture: they come one after the other."""
    i = pictures.index(p); return i + 1 < len(pictures) and pictures[i + 1]["kind"] == p["kind"] and len(pictures[i + 1]["things"]) > 1


def mended(pictures, request):
    """A plan that can always be drawn: what has no drawing is left out, and what does not fit its kind gets another kind."""
    given = {p["part"]: p for p in reversed(pictures)}; out = []; place = "classroom"
    for n, _, said in parts(request):
        p = dict(given.get(n) or {"part": n, "sees": "", "kind": "same", "things": []}); p["things"] = [dict(t, thing=name) for t in p["things"] if (name := picture_name(t["thing"]))][: MOST.get(p["kind"], 6)]
        count = len(p["things"])
        if p["kind"] in ("screen", "board") and not p.get("lines"): p["kind"] = "story"
        if p["kind"] == "bars" and any("value" not in t for t in p["things"]): p["kind"] = "cards"
        if p["kind"] in ("cards", "flow", "steps", "bars", "compare") and count == 1 and not _grows(pictures, given[n]): p["kind"] = "story"
        if p["kind"] not in ("screen", "board", "same") and not count: p["kind"] = "same"
        if p["kind"] == "same" and not out: p = {"part": n, "sees": "", "kind": "story", "things": [{"thing": "teacher"}]}
        if p["kind"] == "story": place = p.setdefault("place", place)
        out.append(p)
    return out


def to_code(pictures, request):
    """The scene as code, for the checker and the app: # beat 1 stands where the app waits for the word."""
    told = parts(request); data = mended(pictures, request); rows = ["from manim import *", "", "", "class Lesson(Scene):", "    def construct(self):", "        film = Film(self, " + pprint.pformat(data, width=150, sort_dicts=False).replace("\n", "\n" + " " * 26) + ")"]
    before = 0
    for k, (n, beat, said) in enumerate(told):
        if k: rows.append(f"        # part {n}")
        for b in range(before + 1, beat + 1): rows.append(f"        # beat {b}: {data[k]['sees']}")
        before = beat; rows.append(f"        film.show({k})")
        if k + 1 < len(told) and told[k + 1][1] == beat: rows.append(f"        film.wait({max(0.3, round(len(said) / SPEED - 1.6, 1))})")
    return "\n".join(rows) + "\n"
