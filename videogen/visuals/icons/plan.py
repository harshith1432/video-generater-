"""The plan of a scene: which place, which things and which moments. The model chooses these, and board.py places and draws them. No Manim here.

A request (kit_prompt.request) cuts the teacher's words into numbered parts. The model answers with one picture for each part, as JSON.
read(text) gives the pictures, problems(...) says in words what the model has to do better, and to_code(...) writes the short scene that the checker and the app run.
"""
import difflib
import json
import pprint
import re

try:
    from .names import COLOUR_WORDS, NAMES, known, mentioned, words_of
except ImportError:
    from names import COLOUR_WORDS, NAMES, known, mentioned, words_of

PLACES = ["office", "classroom", "home", "shop", "lab", "field", "farm", "village", "garden", "forest", "park", "lake", "river", "street", "city", "desert", "sea", "beach", "night", "space", "hospital", "bank", "market", "kitchen"]
KINDS = ["story", "cards", "flow", "steps", "compare", "bars", "screen", "board", "big", "same"]
MARKS = {"right": "check mark", "wrong": "cross mark", "question": "question mark", "danger": "warning", "idea": "light bulb", "locked": "lock", "fire": "fire", "money": "coin"}
DOES = ["shakes", "jumps", "turns", "grows", "shrinks", "falls", "disappears", "goes to the next", "leads to the next"]
MOST = {"story": 5, "cards": 6, "flow": 5, "steps": 5, "compare": 2, "bars": 5, "screen": 2, "board": 2, "big": 1}
PEOPLE = {
    "baby", "boy", "child", "elder", "girl", "old man", "old woman", "man", "woman", "person", "person walking", "person running", "artist", "astronaut", "cook", "detective", "doctor", "engineer", "factory worker", "farmer", "firefighter", "judge", "office worker",
    "person bowing", "person raising hand", "person saying no", "person saying yes", "person shrugging", "pilot", "police officer", "programmer", "scientist", "security guard", "singer", "student", "teacher", "thief", "worker"}  # fmt: skip
EXACT = {"fingerprint", "memory chip", "network", "web link", "error message", "deleted folder", "barrier tape", "unplugged cable", "hash code", "photo", "river bank", "blank book", "data table", "sun rays", "chat message", "database", "locked file", "hard disk", "network cable", "eye wash station"}  # a label with one of these names gets this drawing
SCREENS = {"computer", "laptop", "code", "computer switched off"}  # the screen itself
ROOM = {"school": "classroom", "class": "classroom", "kitchen": "kitchen", "cook": "kitchen", "shopkeeper": "shop", "customer": "shop", "house": "village", "farmer": "farm", "road": "street", "car": "street", "computer": "office", "scientist": "lab", "doctor": "hospital", "ship": "sea", "planet": "space", "star": "space", "tree": "park"}
VAGUE = {"station", "tablet", "card", "match", "nail", "palm", "nut", "pole", "plug", "press", "stick", "band", "bolt", "bulb", "chart", "case", "chip", "cell", "mouse", "seal", "bat", "bar", "block", "branch", "trunk", "crane", "drive", "disk", "board", "scale", "ring", "spring"}  # an eye wash station is no railway station
COMPUTER = re.compile(r"\b(computers?|laptops?|coding|coder|programs?|programmers?|programming|python|pandas|software|apps?|websites?|web|internet|online|e-?mails?|passwords?|digital|files?|cyber\w*|hack\w*|malware|ransomware|algorithms?|scripts?|terminal|keyboard|phones?|logs?|hash\w*|servers?|databases?|variables?|typed|\w+Error|DataFrame|screens? (shows?|says))\b|\w\(\)|\w{2,}_\w{2,}", re.I)  # only then a computer screen is the thing itself
CLICK = re.compile(r"\b(click\w*|keyboards?|memory chip|hard disk|computers?|laptops?|screens?|cursor|links?|website|email|digital)\b", re.I); PULL = re.compile(r"\b(pull\w*|unplug\w*|disconnect\w*|cuts?|cutting|isolat\w*)\b", re.I); OFF = re.compile(r"\b(turn\w* off|switch\w* off|shut\w* down|goes (dark|black|off)|(dark|black) screen)\b", re.I)
BROKEN = re.compile(r"\b(broken|cracked|ruined|torn|tangled|burnt|burning|flooded|collapsed|rotten|leaking|wilted|crumbling|damaged)\b", re.I)  # a drawing shows its thing whole
PART = re.compile(r"^(\d+) \((start|beat \d+)\): (.*)$", re.M)
SPEED = 14.0  # letters that a voice speaks in a second


def _text(most): return {"type": "string", "maxLength": most}


THING = {"type": "object", "required": ["thing"], "additionalProperties": False, "properties": {
    "thing": {"type": "string", "minLength": 2, "maxLength": 30}, "name": _text(28), "note": _text(44), "says": _text(60), "on": _text(30), "many": {"type": "integer", "minimum": 1, "maximum": 20}, "value": {"type": "number"},
    "mark": {"type": "string", "enum": list(MARKS)}, "does": {"type": "string", "enum": DOES}}}  # fmt: skip


def _form(kinds, fewest, most, thing="thing", **more):
    """The form of a picture of these kinds. more: what only they need, and always."""
    head = {"part": {"type": "integer", "minimum": 1, "maximum": 8}, "sees": {"type": "string", "minLength": 8, "maxLength": 120}, "kind": {"type": "string", "enum": kinds}}
    tail = {"things": {"type": "array", "items": {"$ref": f"#/$defs/{thing}"}, "minItems": fewest, "maxItems": most}, "title": _text(36), "remember": _text(56)}
    return {"type": "object", "required": ["part", "sees", "kind", *more, "things"], "additionalProperties": False, "properties": head | more | tail}


LINES = {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 46}, "minItems": 1, "maxItems": 5}
FORMS = [_form(["story"], 1, 5, place={"type": "string", "enum": PLACES}), _form(["screen", "board"], 0, 1, lines=LINES), _form(["compare"], 2, 2), _form(["cards", "flow", "steps"], 1, 5), _form(["bars"], 1, 5, "amount"), _form(["big"], 1, 1), _form(["same"], 0, 0)]


def digital(request):
    """Is the scene about computers? Elsewhere a screen would only show words, where the thing itself should be seen."""
    return bool(COMPUTER.search(re.sub(r"^(The script asks for|The place):.*$", "", request, flags=re.M)))


def screens(count):
    """How many pictures of a scene may be screens or blackboards."""
    return max(1, -(-count // 3))


def schema(count, request=""):
    """For a server that can hold a model to a form. count: the number of parts."""
    forms = [_form(["board"], 0, 1, lines=LINES) if f["properties"]["kind"]["enum"][0] == "screen" and request and not digital(request) else f for f in FORMS]
    return {"type": "object", "required": ["pictures"], "additionalProperties": False, "properties": {"pictures": {"type": "array", "items": {"anyOf": forms}, "minItems": count, "maxItems": count}},
            "$defs": {"thing": THING, "amount": THING | {"required": ["thing", "value"]}}}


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
        if i and i == len(plain) - 1 and plain[i].rstrip("s") in VAGUE: return None
        if found := known(plain[i:]): return found
    return None


def _meant(t, sees, things):
    """The same word can mean two things, and a thing can be switched off, locked or gone: then another drawing shows it."""
    drawn = picture_name(t["thing"]); called = f"{t.get('name', '')} {t.get('note', '')}"; near = f"{sees} {called} {' '.join(str(x) for x in things)}"
    if drawn in ("web link", "web page") and re.search(r"\b(attack|threat|malware|virus)", called, re.I): return {"thing": "virus"}
    if drawn == "mouse" and CLICK.search(near): return {"thing": "mouse pointer"}
    if drawn in ("wire", "network cable") and PULL.search(near) and CLICK.search(near + " computer" * ("network" in near.lower())): return {"thing": "unplugged cable"}
    if drawn == "worker" and COMPUTER.search(near): return {"thing": "office worker"}  # the other one builds houses
    if drawn == "wire" and re.search(r"\bnetwork|internet\b", near, re.I): return {"thing": "network cable"}
    if drawn in ("computer", "laptop") and OFF.search(f"{sees} {called}"): return {"thing": "computer switched off", "does": None}
    if drawn in ("folder", "file cabinet") and LESS.search(called): return {"thing": "deleted folder"}
    if drawn == "paper" and (t.get("mark") == "locked" or re.search(r"\b(locked|encrypted)\b", called, re.I)): return {"thing": "locked file", "mark": None}
    if drawn in ("memory chip", "paper", "binary code", "code", "footprints", "footprint", "photo", "database", "data table") and re.search(r"\b(wiped|lost|gone|erased|deleted|destroyed)\b", called, re.I): return {"does": "disappears"}
    return {}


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
            named = known([w for w in words_of(new.get("name", "")) if w not in ("the", "a", "an")]) if new.get("name", "").lower() != "data" else None; drawn = picture_name(new["thing"])
            if named and named != drawn and (named in EXACT or (named in PEOPLE and drawn in PEOPLE)): new["thing"] = named  # "man", named Farmer: there is a farmer
            meant = _meant(new, p["sees"], [v.get("thing", "") if isinstance(v, dict) else v for v in x.get("things") or []]); p["things"].append({k: v for k, v in (new | meant).items() if v is not None})
        names = [picture_name(t["thing"]) for t in p["things"]]
        if "plant" in names and not {"stove", "cook", "steam", "fire"} & set(names): p["things"] = [t for t in p["things"] if picture_name(t["thing"]) != "pot"]  # that pot is for cooking, and the plant has its own
        if kind == "flow" and len(names) > 2: p["things"] = [t for t in p["things"] if picture_name(t["thing"]) != "arrow" or t.get("name")]  # a flow has its arrows already
        lines = [str(v).rstrip()[:46] for v in x.get("lines") or [] if str(v).strip()][:5]
        if kind in ("screen", "board"):
            shown = [t for t in p["things"] if picture_name(t["thing"]) in SCREENS] if kind == "screen" else []  # the screen is drawn anyway: what they are called stands on it
            if not lines:
                typed = [t for t in shown if picture_name(t["thing"]) == "code" and t.get("name")] or shown; lines = [v[:46] for t in typed for v in (t.get("name"), t.get("note")) if v][:4]
            if lines: p["lines"] = lines
            p["things"] = [t for t in p["things"] if t not in shown]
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
    shown = [p["part"] for p in pictures if p["kind"] in ("screen", "board")]; flat = [p["part"] for p in pictures if p["kind"] == "screen"]
    if flat and not digital(request): bad.append(f"Part {', '.join(map(str, flat))}: the teacher does not speak of a computer, so a screen with words shows nothing. Show the thing itself, in a story.")
    elif len(shown) > screens(len(pictures)): bad.append(f"Parts {', '.join(map(str, shown))} are screens or boards. At most {screens(len(pictures))} of them may be one. In the others show the people and things that the teacher speaks of.")
    for p in pictures:
        at = f"Part {p['part']}: "
        for t in p["things"]:
            if not picture_name(t["thing"]):
                close = near(t["thing"]); bad.append(f'{at}there is no drawing "{t["thing"]}". Choose another thing from the list' + (f", perhaps {' or '.join(close)}." if close else "."))
            elif (state := BROKEN.search(t["thing"])) and not known(words_of(t["thing"])): bad.append(f'{at}the drawing of "{t["thing"]}" is not {state[0].lower()}, it shows the whole {picture_name(t["thing"])}. Show in another way what happened, with things that have a drawing.')
        if p["kind"] == "same": continue
        n = len(p["things"])
        if p["kind"] in ("screen", "board"):
            if not p.get("lines"): bad.append(f"{at}a {p['kind']} needs lines, the code or the words that stand on it.")
        elif not n: bad.append(f"{at}it has no things.")
        if p["kind"] in ("cards", "flow", "steps", "bars", "compare") and n == 1 and not _grows(pictures, p): bad.append(f"{at}{p['kind']} needs two or more things. For one thing use story or big.")
        if p["kind"] == "bars" and any("value" not in t for t in p["things"]): bad.append(f"{at}every thing of bars needs its value, a number.")
        if p["kind"] == "compare" and n == 2 and picture_name(p["things"][0]["thing"]) == picture_name(p["things"][1]["thing"]) and not different(p["things"]): bad.append(f"{at}both sides show the same drawing. Show the difference with another drawing, or with many.")
        if n > MOST.get(p["kind"], 6): bad.append(f"{at}at most {MOST[p['kind']]} things fit into {p['kind']}.")
    return bad


SMALLER = re.compile(r"\b(small|little|less|few|weak|tiny|short|low|slow|minor)", re.I); LARGER = re.compile(r"\b(big|large|huge|more|many|strong|great|tall|long|high|fast|major|massive)", re.I); LESS = re.compile(r"\b(without|no|not|empty|gone|lost|missing|blank|deleted|wiped)\b", re.I)


def different(two):
    """How the same drawing on both sides of a comparison differs: (size, how clear) for each. None if it does not."""
    said = [f"{t.get('name', '')} {t.get('note', '')}" for t in two]; looks = []
    for k in (0, 1):
        size = 0.55 if SMALLER.search(said[k]) or (LARGER.search(said[1 - k]) and not LARGER.search(said[k])) else 1.0
        looks.append((size, 0.3 if LESS.search(said[k]) and not LESS.search(said[1 - k]) else 1.0))
    return looks if looks[0] != looks[1] else [(1.0, 1.0)] * 2 if two[0].get("many", 1) != two[1].get("many", 1) else None


def where(sees, things):
    """A place for a story whose plan names none."""
    said = " ".join([sees, *things]).lower()
    if {"sun", "cloud", "moon", "sun behind cloud", "rain", "rain cloud", "rainbow"} & set(things): said += " park"
    return next((p for p in PLACES if re.search(rf"\b{p}\b", said)), None) or next((p for w, p in ROOM.items() if re.search(rf"\b{w}s?\b", said)), None)


def _grows(pictures, p):
    """One thing now, and more things of the same kind in the next picture: they come one after the other."""
    i = pictures.index(p); return i + 1 < len(pictures) and pictures[i + 1]["kind"] == p["kind"] and len(pictures[i + 1]["things"]) > 1


def mended(pictures, request):
    """A plan that can always be drawn: what has no drawing is left out, and what does not fit its kind gets another kind."""
    given = {p["part"]: p for p in reversed(pictures)}; out = []; place = "office"; computers = digital(request)
    for n, _, said in parts(request):
        locked = re.search(r"\b(locked|locks|encrypt\w*)\b", said, re.I)
        p = dict(given.get(n) or {"part": n, "sees": "", "kind": "same", "things": []}); p["things"] = [dict(t, thing=name) for t in p["things"] if (name := picture_name(t["thing"]))][: MOST.get(p["kind"], 6)]
        if locked: p["things"] = [{k: v for k, v in t.items() if k != "does"} | {"thing": "locked file"} if t["thing"] == "paper" and t.get("does") == "disappears" else t for t in p["things"]]  # it is still there
        if not p["things"] and p["kind"] not in ("screen", "board", "same"): p |= {"kind": "story", "things": [{"thing": x} for x in mentioned(f"{p['sees']}. {said}", 3)]}  # what the sentence names, sooner than the last picture again
        count = len(p["things"])
        if p["kind"] in ("screen", "board") and not p.get("lines"): p["kind"] = "story"
        if p["kind"] == "screen" and not computers and count: p["kind"] = "story"
        if p["kind"] == "bars" and any("value" not in t for t in p["things"]): p["kind"] = "cards"
        if p["kind"] in ("cards", "flow", "steps", "bars", "compare") and count == 1 and not _grows(pictures, given[n]): p["kind"] = "story"
        if p["kind"] not in ("screen", "board", "same") and not count: p["kind"] = "same"
        if p["kind"] == "same" and not out: p = {"part": n, "sees": "", "kind": "story", "things": [{"thing": "teacher"}]}
        if p["kind"] == "story": place = p.setdefault("place", where(p["sees"], [t["thing"] for t in p["things"]]) or place)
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
