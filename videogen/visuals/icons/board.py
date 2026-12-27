"""Draws a plan (plan.py): Film(scene, pictures).show(0) brings the first picture, show(1) changes it into the second one, and so on.

Every picture says all that is seen. Things that stay move to their new place, new things come in, and the others leave. Places and sizes are worked out here, so nothing lies on top of something else.
"""
import manim as m
import numpy as np
from manim import DOWN, LEFT, RIGHT, UP

try:
    from . import kit
    from .plan import MARKS, PEOPLE, different
except ImportError:
    import kit
    from plan import MARKS, PEOPLE, different

HEADS = {"baby", "boy", "child", "elder", "girl", "old man", "old woman"}  # these drawings are only a head
STANDING = {"man", "woman", "person", "person walking", "person running"}
LARGE = {
    "airplane", "ambulance", "bank", "bridge", "building", "building construction", "bus", "church", "city", "court", "elephant", "factory", "ferris wheel", "ferry", "fire engine", "forest", "giraffe", "helicopter", "high-speed train", "hindu temple", "hospital", "hotel",
    "house", "house with garden", "houses", "hut", "mosque", "mountain", "palm tree", "pine tree", "post office", "rocket", "school", "ship", "shop", "snowy mountain", "stadium", "stall", "castle", "station", "tractor", "train", "tree", "truck", "volcano", "wall", "bed", "island", "cupboard", "blackboard"}  # fmt: skip
SMALL = {"ant", "apple", "bee", "butterfly", "candle", "coin", "egg", "key", "leaf", "mosquito", "pen", "pencil", "pill", "ring", "seed", "spider", "spoon", "water drop", "drop of blood", "cup", "teacup", "banana", "potato", "tomato", "onion", "lemon", "worm", "snail"}
SKY = {"airplane", "bird", "cloud", "comet", "crescent moon", "dove", "eagle", "first quarter moon", "helicopter", "kite", "last quarter moon", "lightning", "moon", "new moon", "parachute", "planet", "rain", "rain storm", "rainbow", "satellite", "shooting star", "snow cloud",
       "star", "storm", "sun", "sun behind cloud", "sun behind rain cloud", "sun with face", "waning crescent moon", "waning gibbous moon", "waxing crescent moon", "waxing gibbous moon", "wind"}  # fmt: skip
SUNS = {"sun", "sun behind cloud", "sun behind rain cloud", "sun with face", "moon", "crescent moon"}
SHIRTS = ("", "blue", "green", "red", "purple", "orange")
TOP, FLOOR = 3.75, -1.65
CHALK = "#F4F1E4"
DEEP = {"cards": "#3B1745", "flow": "#0C4A44", "bars": "#14284F", "steps": "#3B1745", "board": "#BFE8D3", "screen": "#A6DCF2"}  # what is behind these pictures, whatever the look of the video is
BRIGHT = ("yellow", "sky", "red", "mint", "pink", "orange")


def drawn(name, height, width, copy=0):
    """One drawing, not higher and not wider than this. Heads get a body, and a second man gets another shirt."""
    thing = kit.picture(name, 2.0)
    if name in HEADS:
        shirt = kit.paint(("orange", "red", "green", "purple", "blue")[(sorted(HEADS).index(name) + copy) % 5])
        body = m.VGroup(m.Ellipse(width=2.5, height=2.4), m.Rectangle(width=2.5, height=1.0).shift(DOWN * 0.5)).set_fill(m.ManimColor(shirt), 1).set_stroke(width=0)
        cut = m.Intersection(body[0].copy().shift(DOWN * 0.1), m.Rectangle(width=3, height=1.3).shift(UP * 0.55)).set_fill(m.ManimColor(shirt), 1).set_stroke(width=0)
        thing = m.VGroup(cut.next_to(thing, DOWN, buff=-0.32), thing)
    elif name in STANDING and copy:
        thing.set_color(m.ManimColor(kit.paint(SHIRTS[copy % len(SHIRTS)] or "yellow")))
    return thing.scale(min(height / max(thing.height, 0.01), width / max(thing.width, 0.01)))


def several(name, number, height, width, copy=0):
    """The same thing many times, so that it can be counted. Rows of five from six on."""
    if number < 2: return drawn(name, height, width, copy)
    columns = number if number <= 3 else 2 if number == 4 else 5 if number > 9 else 3
    rows = -(-number // columns); w, h = width / columns, height / rows; side = min(w, h)
    made = m.VGroup(*(drawn(name, side * 0.88, side * 0.88, copy) for _ in range(number)))
    for k, one in enumerate(made):
        row, column = divmod(k, columns); here = min(columns, number - row * columns); one.move_to([(column - (here - 1) / 2) * side, -row * side, 0])
    return made.center()


def bubble(text, x, top, low, width):
    """What somebody says, over the head of who says it. It ends below top."""
    said = kit.words(text, 34, kit.INK, max(1.6, width - 0.5), 1.1); w, h = said.width + 0.5, said.height + 0.42
    y = min(low + 0.3 + h / 2, top - h / 2); at = float(np.clip(x, -kit.WIDTH / 2 + w / 2 + 0.15, kit.WIDTH / 2 - w / 2 - 0.15))
    tail = m.Polygon([x - 0.2, y - h / 2 + 0.05, 0], [x + 0.2, y - h / 2 + 0.05, 0], [x, y - h / 2 - 0.27, 0]).set_fill(m.ManimColor(kit.PAPER), 1).set_stroke(width=0)
    return m.VGroup(tail, kit.block("white", w, h, at, y, 0.18), said.move_to([at, y, 0]))


def badge(mark, x, y, size=0.85):
    """A sign on a white disc: right, wrong, danger."""
    return m.VGroup(m.Circle(radius=size * 0.62).set_fill(m.ManimColor(kit.PAPER), 1).set_stroke(width=0).move_to([x, y, 0]), kit.picture(MARKS[mark], size * 0.75, x, y))


def tag(text, size, x, y, width, height, ink): return kit.words(text, size, ink, width, height).move_to([x, y, 0])


def between(a, b, y):
    """A thick arrow from x = a to x = b."""
    c = b - 0.6
    return m.Polygon(*[[x, y + h, 0] for x, h in ((a, 0.19), (c, 0.19), (c, 0.48), (b, 0), (c, -0.48), (c, -0.19), (a, -0.19))]).set_fill(m.ManimColor(kit.COLOURS["red"]), 1).set_stroke(m.ManimColor(kit.PAPER), 4)


def pill(text, size, x, y, width, height):
    """A label on white, for places where anything may be behind it."""
    said = tag(text, size, x, y, width - 0.3, height - 0.12, kit.INK)
    return m.VGroup(kit.block("white", said.width + 0.3, said.height + 0.16, x, y, 0.1), said)


class Film:
    """The pictures of one scene, one after the other."""

    def __init__(self, scene, pictures):
        self.scene, self.now, self.look, self.place, self.told = scene, {}, {}, None, 0
        self.pictures = [dict(p) for p in pictures]; self.alike(); self.name_all()

    def wait(self, seconds=1.0): self.scene.wait(seconds)

    # --- what belongs together over several pictures -----------------------------------------------------------------------
    def alike(self):
        """The pictures "same" become what they repeat. Rows that only get longer know their full length from the start."""
        for k, p in enumerate(self.pictures):
            if p["kind"] == "same" and k: self.pictures[k] = {**self.pictures[k - 1], "again": True, "sees": p.get("sees", "")}
        names = lambda p: [(t["thing"], t.get("name", "").lower()) for t in p["things"]]
        for k in range(len(self.pictures) - 2, -1, -1):
            p, after = self.pictures[k], self.pictures[k + 1]; full = after.get("full", after["things"]); lines = after.get("all_lines", after.get("lines", []))
            if p["kind"] != after["kind"]: continue
            if p["kind"] in ("cards", "flow", "steps", "compare", "bars") and names(p) == names({"things": full})[: len(p["things"])]:
                p["full"] = full
            if p["kind"] in ("screen", "board") and lines[: len(p.get("lines", []))] == p.get("lines"): p["all_lines"] = lines

    def name_all(self):
        """Every thing keeps its number as long as it is seen, also when it gets its name later."""
        before, number = [], 0
        for p in self.pictures:
            free, here = list(before), []
            for t in p["things"]:
                same = [b for b in free if b["thing"] == t["thing"]]; name = t.get("name", "").lower()
                found = next((b for b in same if b.get("name", "").lower() == name), None) or next((b for b in same if not name or not b.get("name")), None)
                if found: free.remove(found); t["id"], t["copy"] = found["id"], found["copy"]
                else: number += 1; t["id"] = number; t["copy"] = len({b["id"] for b in before + here if b["thing"] == t["thing"]})
                here.append(t)
            before = here

    # --- one picture ---------------------------------------------------------------------------------------------------------
    def build(self, p):
        """{key: (what it looks like, the drawing, how it comes)}"""
        self.parts = {}; self.at = {}; kind = p["kind"]
        self.top = 2.75 if p.get("title") else TOP
        self.low = -2.7 if p.get("remember") else -3.85
        if kind in DEEP: self.put("ground", DEEP[kind], kit.block(DEEP[kind], kit.WIDTH, kit.HEIGHT), "fade")
        getattr(self, "draw_" + kind)(p)
        if p.get("title"): self.put("title", p["title"], m.VGroup(kit.block("dark", kit.WIDTH, 0.95, 0, 3.525), tag(p["title"], 44, 0, 3.5, 12.8, 0.6, kit.PAPER)), "down")
        if p.get("remember"): self.put("remember", p["remember"], kit.Banner(p["remember"]), "up")
        return self.parts

    def put(self, key, look, drawing, coming="grow"):
        layer = {"place": -9, "ground": -9, "panel": 1, "line": 3, "item": 2, "thing": 2, "arrow": 2, "note": 3, "name": 3, "mark": 4, "says": 5, "title": 6, "remember": 6}
        self.parts[key] = (look, drawing.set_z_index(layer[key if isinstance(key, str) else key[0]]), coming)

    def draw_story(self, p):
        place = p.get("place") or "field"
        things = p["things"]; standing = [t for t in things if t.get("on")]; bases = {t["thing"]: t for t in things if not t.get("on")}
        for t in standing:  # what stands on something that is not there stands on the ground
            on = next((b for name, b in bases.items() if t["on"].lower() in (name, b.get("name", "").lower()) or name in t["on"].lower()), None)
            t["under"] = on["id"] if on and on is not t else None
        standing = [t for t in standing if t["under"]]; ground = [t for t in things if t not in standing]; floating = place in ("space", "moon")
        sky = [] if floating else [t for t in ground if t["thing"] in SKY and not t.get("says")]
        if len(sky) == len(ground) and len(ground) > 2: sky = sky[1:]
        ground = [t for t in ground if t not in sky]
        self.put("place", place, kit.Place(place, sun=not any(t["thing"] in SUNS for t in things)), "fade")
        back, soil, _ = kit.PLACES[self.parts["place"][1].kind]; ink, below = kit.ink_on(back), kit.ink_on(back if floating else soil); taken = []
        if ground: self.row(ground, standing, -6.7, 6.7, None if floating else FLOOR, ink, below, taken)
        spots = [0.0, -4.7, 4.7, -2.4, 2.4] if not ground else [-5.0, 0.0, -2.5, 2.5, 5.0, -3.8, 3.8]; high = 2.4 if not ground else 1.45
        for t in sky:
            free = lambda x: min([abs(x - a) - w / 2 for a, w, top in taken if top > 0.8] or [9])
            x = max(spots, key=lambda s: (min(free(s), 1.4), -spots.index(s))); y = self.top - high / 2 - 0.1
            thing = several(t["thing"], t.get("many", 1), high, 2.9, t["copy"]).move_to([x, y, 0]); self.put(("thing", t["id"]), (t["thing"], t.get("many", 1)), thing, "down"); self.at[t["id"]] = thing
            crowded = free(x) < 1.0  # then a sun or a cloud has to do without its name
            if t.get("name") and not crowded: self.put(("name", t["id"]), t["name"], pill(t["name"], 32, x, thing.get_bottom()[1] - 0.34, 2.8, 0.5))
            if t.get("mark") and not crowded: self.put(("mark", t["id"]), t["mark"], badge(t["mark"], x + thing.width / 2 + 0.3, y + 0.1, 0.7))
            taken.append((x, max(thing.width, 2.0), 9))

    def row(self, things, standing, left, right, floor, ink, below, taken):
        """Things beside each other, from left to right. floor None: they float, as in space or beside a screen."""
        gaps = [1.5 if t.get("does") == "leads to the next" and k + 1 < len(things) else 0.25 for k, t in enumerate(things)]; gaps[-1] = 0
        share = [1.5 if t.get("many", 1) > 2 or t["thing"] in LARGE else 0.8 if t["thing"] in STANDING and not t.get("says") else 1.0 for t in things]; unit = min(5.2, (right - left - sum(gaps)) / sum(share)); x = (left + right - unit * sum(share) - sum(gaps)) / 2; names = any(t.get("name") for t in things)
        for k, t in enumerate(things):
            w = unit * share[k]; x += w / 2; name, over = t["thing"], [s for s in standing if s["under"] == t["id"]]
            top = self.top - (1.55 if t.get("says") or any(s.get("says") for s in over) else 0) - (1.0 if t.get("mark") else 0)
            low = floor - 0.08 if floor is not None else self.low + (0.75 if names else 0.2)
            high = (4.4 if name in LARGE else 3.5 if name in PEOPLE else 2.0 if name in SMALL else 2.9) * (1.15 if len(things) == 1 else 1)
            if t.get("many", 1) > 1: high = max(high, 3.4)
            if over: high = min(high, 2.3)
            thing = several(name, t.get("many", 1), min(high, top - low), w * 0.94, t["copy"])
            if floor is not None: thing.move_to([x, 0, 0]).align_to([0, low, 0], DOWN)
            else: thing.move_to([x, (low + top) / 2, 0])
            self.put(("thing", t["id"]), (name, t.get("many", 1)), thing, "right" if name in PEOPLE else "up"); self.at[t["id"]] = thing; summit = thing.get_top()[1]
            if t.get("name"): self.put(("name", t["id"]), t["name"] + below, tag(t["name"], 36, x, (floor - 0.52) if floor is not None else thing.get_bottom()[1] - 0.38, w * 0.96, 0.6, below))
            wide = w * 0.94 / max(1, len(over)); a = x - (len(over) - 1) / 2 * wide
            for s in over:
                room = max(0.7, min(1.7, top - summit)); small = several(s["thing"], s.get("many", 1), room * (1 if s["thing"] not in SMALL else 0.75), wide * 0.92, s["copy"]).move_to([a, 0, 0]).align_to([0, summit - 0.06, 0], DOWN)
                self.put(("thing", s["id"]), (s["thing"], s.get("many", 1)), small, "down"); self.at[s["id"]] = small
                if s.get("name") and small.get_top()[1] + 0.6 < top: self.put(("name", s["id"]), s["name"], pill(s["name"], 30, a, small.get_top()[1] + 0.32, wide * 0.95, 0.5))
                if s.get("says") and not t.get("says"): t = {**t, "says": s["says"]}
                a += wide
            if over: summit = max(self.at[s["id"]].get_top()[1] + (0.6 if s.get("name") else 0) for s in over)
            if t.get("mark"): self.put(("mark", t["id"]), t["mark"], badge(t["mark"], x, summit + 0.6)); summit += 1.1
            if t.get("says"): self.put(("says", t["id"]), t["says"], bubble(t["says"], x, self.top, summit, min(5.0, w * (1.0 if len(things) > 1 else 2)))); summit = 9
            if gaps[k] > 1: self.put(("arrow", t["id"]), k, between(x + w / 2 + 0.12, x + w / 2 + gaps[k] - 0.12, -0.2 if floor is not None else (low + top) / 2), "right")
            taken.append((x, max(w * 0.9 if summit == 9 else thing.width, 0.5), summit)); x += w / 2 + gaps[k]

    def items(self, things, pair=False):
        """What the cards show. The same drawing on both sides of a comparison gets another size, or it is hardly seen."""
        looks = (len(things) == 2 and pair and things[0]["thing"] == things[1]["thing"] and different(things)) or [(1, 1)] * len(things); made = []
        for t, (size, clear) in zip(things, looks):
            d = several(t["thing"], t.get("many", 1), 2.0, 2.8, t["copy"]); d.small = size
            if clear < 1: d.set_opacity(clear)
            made.append((t.get("name") or t["thing"].capitalize(), d, t.get("note")))
        return made

    def row_of(self, p, make, coming, corner=0.45):
        full = p.get("full", p["things"])
        for t in full: t.setdefault("copy", 0)
        parts = make(self.items(full, p["kind"] == "compare")); look = str([(t["thing"], t.get("name"), t.get("note"), t.get("many")) for t in full])
        for k, t in enumerate(p["things"]):
            self.put(("item", p["kind"], k), look, parts[k], coming); self.at[t["id"]] = parts[k]; box = parts[k][0]
            if t.get("mark"): self.put(("mark", t["id"]), t["mark"], badge(t["mark"], box.get_right()[0] - corner, min(self.top, box.get_top()[1]) - corner, 0.75))

    def draw_cards(self, p):
        if p.get("title") or p.get("remember"): return self.row_of(p, lambda x: kit.Cards(x, colors=BRIGHT), "grow")
        self.row_of(p, lambda x: kit.Cards(x, colors=BRIGHT).scale(1.06 if len(x) > 2 else 1.12).move_to([0, 0, 0]), "grow")

    def draw_flow(self, p): self.row_of(p, lambda x: kit.Flow(x, colors=BRIGHT, tall=min(4.6, self.top - self.low - 0.5)).scale_to_fit_width(13.6).move_to([0, (self.top + self.low) / 2, 0]), "right", 0.75)

    def draw_steps(self, p):
        p.pop("remember", None); p.pop("title", None); self.top = TOP; self.row_of(p, lambda x: kit.Steps(x, colors=BRIGHT), "rise", 0.55)

    def draw_compare(self, p):
        p.pop("title", None); self.top = TOP; full = p.get("full", p["things"]); marks = [t.get("mark") for t in full] + [None]
        sides = ["teal" if v == "right" else "red" if v in ("wrong", "danger", "fire") else None for v in marks[:2]]  # green and red only for good and bad
        colours = ("blue", "yellow") if sides == [None, None] else ("teal", "blue") if sides == ["teal", "teal"] else ("red", "purple") if sides == ["red", "red"] else [v or "blue" for v in sides]
        self.row_of(p, lambda x: kit.Split(*(x + [("",)])[:2], colors=colours), "fade", 0.8)

    def draw_big(self, p):
        t = p["things"][0]; colour = kit.paint(("teal", "red", "purple", "blue")[t["id"] % 4]); ink = kit.ink_on(colour); text = t.get("name") or t["thing"].capitalize()
        ground = kit.block(colour, kit.WIDTH, kit.HEIGHT); thing = several(t["thing"], t.get("many", 1), 2.7, 3.0, t["copy"]); disc = m.Circle(radius=2.0).set_fill(m.ManimColor(kit.disc_for(thing, colour)), 1).set_stroke(width=0).move_to([-3.6, 0, 0]); thing.move_to(disc)
        self.put("ground", colour, ground, "fade"); self.put(("thing", t["id"]), (t["thing"], "disc"), m.VGroup(disc, thing)); self.at[t["id"]] = self.parts[("thing", t["id"])][1]
        self.put(("name", t["id"]), text + t.get("note", ""), tag(text, 72, 2.7, 0.5 if t.get("note") else 0, 7.4, 2.2, ink), "left")
        if t.get("note"): self.put(("note", t["id"]), t["note"], kit.words(t["note"], 40, ink, 7.4, 1.1, bold=False).move_to([2.7, -1.35, 0]), "left")
        if t.get("mark"): self.put(("mark", t["id"]), t["mark"], badge(t["mark"], -2.0, 1.6, 1.0))

    def draw_bars(self, p):
        full = p.get("full", p["things"]); n = len(full); w = min(3.0, 12.6 / n); most = max([abs(t.get("value", 0)) for t in full] + [1e-9]); base = -1.55 if not p.get("remember") else -1.05; room = self.top - base - 0.8
        self.put("line", (n, base), m.Line([-w * n / 2 - 0.2, base, 0], [w * n / 2 + 0.2, base, 0]).set_stroke(m.ManimColor(kit.PAPER), 5), "fade"); ink = kit.PAPER
        for k, t in enumerate(p["things"]):
            t.setdefault("copy", 0); x = (k - (n - 1) / 2) * w; h = max(0.06, abs(t.get("value", 0)) / most * room); bar = kit.block(BRIGHT[k % 6], w * 0.62, h, x, base + h / 2); value = f"{t.get('value', 0):g}"
            low = drawn(t["thing"], 0.85, w * 0.7, t["copy"]).move_to([x, base - 0.6, 0]); text = tag(t.get("name") or t["thing"].capitalize(), 30, x, base - 1.35, w * 0.92, 0.45, ink)
            self.put(("item", "bars", k), str((t["thing"], t.get("name"), value, n, most, base, self.top)), m.VGroup(bar, tag(value, 42, x, base + h + 0.38, w * 0.9, 0.5, ink), low, text), "rise"); self.at[t["id"]] = self.parts[("item", "bars", k)][1]

    def draw_board(self, p): self.panel(p, True)

    def draw_screen(self, p): self.panel(p, False)

    def panel(self, p, chalk):
        """Lines on a blackboard or on a computer screen, and up to two things beside it."""
        things = p["things"]; w = 8.4 if things else 12.4; x = -6.9 + w / 2 if things else 0; low = self.low + (0.1 if chalk else 0.75); high = self.top - low; y = (self.top + low) / 2
        if chalk: frame = [kit.block("#B98A52", w, high, x, y, 0.12), kit.block("#1F6B4A", w - 0.35, high - 0.35, x, y, 0.06)]
        else: frame = [kit.block("dark", 1.0, 0.9, x, low - 0.2), kit.block("dark", 3.0, 0.2, x, low - 0.62, 0.1), kit.block("dark", w, high, x, y, 0.16), kit.block(kit.PAPER, w - 0.4, high - 0.4, x, y), kit.block("blue", w - 0.4, 0.45, x, y + high / 2 - 0.42)]
        self.put("panel", (chalk, w, round(high, 1)), m.VGroup(*frame), "up")
        lines = p.get("all_lines", p["lines"]); inner, room = w - 1.1, high - (0.9 if chalk else 1.35); step = min(1.25, room / max(2, len(lines))); ink = CHALK if chalk else kit.INK
        code = not chalk and "Consolas" in m.Text.font_list(); font = {"font": "Consolas"} if code else {}; probe = [m.Text(v.strip() or "-", font_size=46, **font) for v in lines]; letter = m.Text("mm", font_size=46, **font).width / 2
        wide = max(q.width + (len(v) - len(v.lstrip())) * letter for q, v in zip(probe, lines)); size = min(1.6, inner / wide, step * 0.72 / max(q.height for q in probe)); middle = y - (0 if chalk else 0.25)
        for k, v in enumerate(p["lines"]):
            made = m.Text(v.strip(), font_size=46, color=m.ManimColor(ink), **font).scale(size); at = middle + ((len(lines) - 1) / 2 - k) * step
            made.move_to([0, at, 0]).align_to([x - inner / 2 + (len(v) - len(v.lstrip())) * letter * size if not chalk else x - wide * size / 2, 0, 0], LEFT); self.put(("line", k), (v, size, len(lines)), made, "right")
        if things:
            ink = kit.INK; self.row(things, [], x + w / 2 + 0.25, 6.95, None, ink, ink, [])

    # --- from one picture to the next ------------------------------------------------------------------------------------------
    def show(self, number):
        s, p = self.scene, self.pictures[number]; old = self.now; new = self.build(p); kept, gone, come = [], [], []; self.told = number
        for key, (look, drawing, coming) in new.items():
            if key in old and old[key][0] == look: kept.append((key, old[key][1], drawing))
            else: come.append((key, drawing, coming))
        gone += [(key, old[key][1]) for key in old if key not in new or old[key][0] != new[key][0]]; moves = []; fresh = []
        for key, here, there in kept:
            new[key] = (new[key][0], here, new[key][2]); far = np.abs(here.get_center() - there.get_center()).max() > 0.02 or abs(here.height - there.height) > 0.02
            self.at = {i: here if d is there else d for i, d in self.at.items()}
            if far and key[0] != "thing" and abs(here.width / max(here.height, 0.01) - there.width / max(there.height, 0.01)) > 0.05 * there.width / max(there.height, 0.01):  # its words stand in other lines now
                new[key] = (new[key][0], there, new[key][2]); gone.append((key, here)); come.append((key, there, new[key][2])); continue
            if far: moves.append(here.animate.scale(there.height / max(here.height, 0.01)).move_to(there))
        full = [k for k in ("place", "ground") if any(key == k for key, _, _ in come)]; before = any(key in ("place", "ground") for key, _ in gone)
        if gone and full and before:  # one background follows another: the new one lies below until the old one is gone
            back = [d for key, d, _ in come if key in full]; s.add(*(d.set_z_index(-10) for d in back)); s.bring_to_back(*back); come = [c for c in come if c[0] not in full]
            for key in full: fresh.append(key)
        if gone or moves: s.play(*(m.FadeOut(d) for _, d in gone), *moves, run_time=0.6)
        for key in fresh: new[key][1].set_z_index(-9)
        for key, d, _ in [c for c in come if c[0] in full]: s.play(m.FadeIn(d), run_time=0.4)
        come = [c for c in come if c[0] not in full]; falls = {t["id"] for t in p["things"] if t.get("does") == "falls"}
        first = [c for c in come if not (isinstance(c[0], tuple) and c[0][0] in ("mark", "says", "arrow"))]; then = [c for c in come if c not in first]
        for group in (first, then):
            if not group: continue
            whole = m.LaggedStart(*(self.arrive(key, d, coming, falls) for key, d, coming in group), lag_ratio=0.25, run_time=min(2.0, 0.6 + 0.15 * len(group))); s.play(whole)
        self.now = new; did = False
        for t in p["things"]:
            if t.get("does") and not p.get("again") and t["id"] in self.at: did |= self.act(t, p)
        if not (come or fresh or moves or gone or did) and self.at: s.play(self.nod(self.at[p["things"][0]["id"]] if p["things"] and p["things"][0]["id"] in self.at else next(iter(self.at.values()))))
        elif not (come or fresh or moves or gone or did): s.play(self.nod(next(d for key, (_, d, _) in reversed(list(new.items())))))

    def arrive(self, key, d, coming, falls):
        if isinstance(key, tuple) and key[0] == "thing" and key[1] in falls: return m.FadeIn(d, shift=DOWN * 3, rate_func=m.rate_functions.ease_out_bounce)
        far = {"rise": UP * 1.5, "up": UP * 0.8, "down": DOWN * 0.6, "right": RIGHT * 1.2, "left": LEFT * 1.2}.get(coming)
        return m.FadeIn(d) if coming == "fade" else m.FadeIn(d, scale=0.6) if far is None else m.FadeIn(d, shift=far)

    def nod(self, d): return d.animate(rate_func=m.there_and_back, run_time=0.7).scale(1.08)

    def act(self, t, p):
        """What a thing does after it has come. It ends where it was."""
        d, does = self.at[t["id"]], t["does"]; there = m.there_and_back
        if does == "shakes": self.scene.play(m.Wiggle(d, scale_value=1.03, rotation_angle=0.03 * m.TAU, run_time=0.9))
        elif does == "jumps": self.scene.play(d.animate(rate_func=there, run_time=0.7).shift(UP * 0.35))
        elif does == "turns": self.scene.play(m.Rotate(d, m.TAU, run_time=1.1))
        elif does == "grows": self.scene.play(d.animate(rate_func=there, run_time=0.9).scale(1.12))
        elif does == "shrinks": self.scene.play(d.animate(rate_func=there, run_time=0.9).scale(0.7))
        elif does == "disappears":  # a shadow of it stays until the next picture
            keys = [k for k in self.now if isinstance(k, tuple) and k[1:] == (t["id"],) and k[0] in ("thing", "name", "mark", "says")] or [k for k in self.now if self.now[k][1] is d]
            pale = d.copy()
            for x in pale.get_family():
                if len(x.points): x.set_fill(opacity=x.get_fill_opacity() * 0.38, family=False).set_stroke(opacity=x.get_stroke_opacity() * 0.38, family=False)
            self.scene.play(m.Transform(d, pale), *(m.FadeOut(self.now[k][1]) for k in keys if k[0] in ("mark", "says")), run_time=1.0)
            for k in keys:
                if k[0] == "name": continue  # what is gone keeps its name
                left = self.now.pop(k)
                if k[0] in ("thing", "item"): self.now[("gone", *k)] = left
        elif does == "goes to the next" and p["kind"] == "story":
            ids = [x["id"] for x in p["things"]]; k = ids.index(t["id"])
            if k + 1 >= len(ids) or ids[k + 1] not in self.at: return False
            goal = self.at[ids[k + 1]]; small = d.copy().scale(0.45).set_z_index(5); self.scene.add(small)
            self.scene.play(m.MoveAlongPath(small, m.ArcBetweenPoints(d.get_center(), goal.get_center(), angle=-0.8)), run_time=1.0); self.scene.play(m.FadeOut(small, scale=0.4), run_time=0.3)
        else: return False
        return True


NAMES = {"Film": Film}
