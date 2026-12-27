"""Large flat shapes for lesson scenes: Cards, Steps, Flow, Choices, Split, Lanes, Fact, Banner, Headline, Place, Screen, Speech, Buttons, Dots.

A scene says what to show, and the kit decides about places, sizes and colours, so that nothing overlaps and every text can be read.
Every thing is a VGroup of parts: steps[0] is the first step. self.play(Arrive(steps[0])) brings it in, and Leave takes it out.
icons.add_to puts these names into a scene, for the checker and for the app. From version 3 on, the model writes a plan (plan.py) and board.py draws it with these shapes.
"""
import inspect

import manim as m
import numpy as np
from manim import DL, DOWN, LEFT, ORIGIN, RIGHT, UP

COLOURS = {
    "red": "#E23B2A", "yellow": "#FFC933", "blue": "#2553D8", "green": "#2E9E5B", "orange": "#F48A1D", "pink": "#FBA6BD", "sky": "#A6DCF2",
    "purple": "#7A1E55", "teal": "#00857A", "mint": "#BFE8D3", "white": "#FFFFFF", "dark": "#221E1C",
}  # fmt: skip
ORDER = ("yellow", "sky", "red", "green", "pink", "blue", "orange", "purple")  # neighbours that differ clearly
INK, PAPER = "#221E1C", "#FFFFFF"
WIDTH, HEIGHT = 128 / 9, 8.0
AREAS = {  # x, y, width, height: a headline fits above them and a banner below
    "middle": (0, -0.2, 13.2, 5.0), "left": (-3.45, -0.2, 6.3, 5.0), "right": (3.45, -0.2, 6.3, 5.0), "top": (0, 1.15, 13.2, 2.3), "bottom": (0, -1.55, 13.2, 2.3),
}  # fmt: skip
PLACE_NAMES = {"lake": "field", "river": "field", "farm": "field", "village": "field", "garden": "field", "forest": "field", "park": "field", "road": "street", "city": "street", "school": "classroom", "kitchen": "home", "room": "home", "house": "home",
               "hospital": "lab", "police": "office", "bank": "office", "market": "shop", "beach": "desert", "ocean": "sea", "moon": "space"}  # other words for a place
PLACES = {  # sky or wall, ground or floor, hills or window
    "office": ("#C6D9F7", "#8A4A2C", "window"), "classroom": ("#BFE8D3", "#8A4A2C", "window"), "home": ("#FFD1DA", "#9A5B3A", "window"), "shop": ("#A6DCF2", "#7A4A34", "window"),
    "field": ("#A6DCF2", "#3E8F57", "#8CC79A"), "street": ("#A6DCF2", "#5B6068", "#8CC79A"), "desert": ("#FFE1A0", "#D99A4E", "#EDBE72"), "sea": ("#BFE8F7", "#1E78B4", "#5FB3DC"),
    "night": ("#33123A", "#1E0B24", "#4B1F55"), "space": ("#161233", "#161233", ""), "lab": ("#E3F4F1", "#4E8F88", "window"),
}  # fmt: skip


def light(colour) -> float:
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in m.ManimColor(colour).to_rgb())
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(one, two) -> float:
    a, b = sorted((light(one), light(two)))
    return (b + 0.05) / (a + 0.05)


def ink_on(colour) -> str:
    """Dark or white words, whichever is easier to read on this colour."""
    return PAPER if contrast(PAPER, colour) >= 3.4 else INK


def paint(colour, number=0) -> str:
    """The value of a colour name. Without a name, the next colour that stands out from the background."""
    if isinstance(colour, m.ManimColor):
        return colour.to_hex()
    if isinstance(colour, str) and colour:
        name = colour.lower().split("_")[0]
        return COLOURS.get(name) or (colour if colour.startswith("#") else m.ManimColor(getattr(m, colour.upper(), COLOURS["blue"])).to_hex())
    ground = np.array(m.ManimColor(m.config.background_color).to_rgb())
    free = [COLOURS[name] for name in ORDER if np.abs(np.array(m.ManimColor(COLOURS[name]).to_rgb()) - ground).sum() > 0.35]
    return free[number % len(free)]


def words(text, size, colour, width, height=9.0, bold=True):
    """A text that fits into its place: it gets a second and a third line first, and only then smaller letters."""
    text = " ".join(str(text).split())
    text = " ".join(str(m.Text(text or "-").original_text).split())  # the app shows the words in the language of the video
    fonts = m.Text.font_list()
    fitting = "VG Baloo Tamma" if any("\u0c80" <= letter <= "\u0cff" for letter in text) else "VG Baloo"
    font = {"font": fitting} if bold and fitting in fonts and (text.isascii() or fitting != "VG Baloo") else {}
    best = None
    for lines in range(1, 4):
        parts = wrapped(text, lines)
        made = centred(m.Text("\n".join(parts), font_size=size, color=colour, line_spacing=0.75, **font), parts) if len(parts) > 1 else m.Text(text, font_size=size, color=colour, **font)
        fit = min(1.0, width / max(made.width, 0.01), height / max(made.height, 0.01))
        if best is None or fit > best[0] + 0.12:
            best = (fit, made)
        if fit == 1.0 or len(parts) < lines:
            break
    return best[1].scale(best[0]) if best[0] < 1 else best[1]


def centred(made, parts):
    """Manim starts every line at the left."""
    sizes = [len(part.replace(" ", "")) for part in parts]
    if sum(sizes) != len(made.submobjects):
        return made
    middle, start = made.get_center()[0], 0
    for size in sizes:
        line = m.VGroup(*made.submobjects[start : start + size])
        line.shift(RIGHT * (middle - line.get_center()[0]))
        start += size
    return made


def wrapped(text, lines):
    """The text in about equally long lines."""
    found, room = [""], max(max(map(len, text.split()), default=1), round(len(text) / lines) + 1)
    for word in text.split():
        if found[-1] and len(found[-1]) + 1 + len(word) > room and len(found) < lines:
            found.append("")
        found[-1] = f"{found[-1]} {word}".strip()
    return found


def block(colour, width, height, x=0.0, y=0.0, corner=0.0):
    look = dict(width=width, height=height, color=m.ManimColor(paint(colour)), fill_opacity=1, stroke_width=0)  # painted from the start, so that the app does not take it for an empty box
    return (m.RoundedRectangle(corner_radius=corner, **look) if corner else m.Rectangle(**look)).move_to([x, y, 0])


def picture(name, height, x=0.0, y=0.0):
    try:
        from .icons import Icon
    except ImportError:
        from icons import Icon

    drawing = name if isinstance(name, m.Mobject) else Icon(str(name))
    return drawing.scale(min(height / max(drawing.height, 0.01), 1.4 * height / max(drawing.width, 0.01))).move_to([x, y, 0])


def alike(drawing, colour):
    """How much of a drawing has nearly this colour: 0 to 1."""
    parts = [p for p in drawing.family_members_with_points() if p.get_fill_opacity() > 0.25]
    size = sum(p.width * p.height for p in parts) or 1
    ground = np.array(m.ManimColor(colour).to_rgb())
    return sum(p.width * p.height for p in parts if np.abs(np.array(p.get_fill_color().to_rgb()) - ground).sum() < 0.75) / size


def disc_for(drawing, ground):
    """The colour of a circle behind a drawing: one that both the drawing and the ground stand out from."""
    free = [COLOURS[x] for x in ("yellow", "white", "sky", "dark") if np.abs(np.array(m.ManimColor(COLOURS[x]).to_rgb()) - np.array(m.ManimColor(ground).to_rgb())).sum() > 0.35]
    return min(free, key=lambda x: round(max(0.0, alike(drawing, x) - 0.25), 1))  # the first one that is good enough


def on_colour(drawing, colour):
    """The drawing, with a circle behind it when it has nearly the same colour as the card."""
    if alike(drawing, colour) < 0.4:
        return [drawing]
    r = 0.5 * max(drawing.width, drawing.height)
    return [m.Circle(radius=r).set_fill(m.ManimColor(disc_for(drawing, colour)), 1).set_stroke(width=0).move_to(drawing), drawing.scale(0.7)]


def item(given):
    """"Disk", ("Disk", "floppy disk"), ("Disk", "floppy disk", "a small text"): the words, a picture and a second line."""
    if isinstance(given, dict):
        given = [given.get("text") or given.get("name") or "", given.get("picture") or given.get("icon"), given.get("small")]
    parts = [given] if isinstance(given, (str, int, float, m.Mobject)) else list(given)
    return (*parts, None, None)[:3]


def area(where):
    return AREAS.get(str(where).lower(), AREAS["middle"])


class Kit(m.VGroup):
    """The parts are found by number, and also len(), for and [-1] work as in a list."""

    def __init__(self, *parts):
        super().__init__(*parts)
        self.coming = "up"

    def named(self, coming):
        for part in self.submobjects:
            part.coming = coming
        self.coming = coming
        return self


class Headline(Kit):
    """One line at the top. In the colour that can be read on the background."""

    def __init__(self, text="", color=None, on=None, **ignored):
        ground = paint(on) if on else m.ManimColor(m.config.background_color).to_hex()
        super().__init__(words(text, 54, paint(color) if color and contrast(paint(color), ground) >= 3 else ink_on(ground), 12.6, 0.95).move_to([0, 3.3, 0]))
        self.coming = "down"


class Banner(Kit):
    """A strip over the whole width at the bottom, for the sentence to remember."""

    def __init__(self, text="", color="dark", picture_name=None, picture=None, **ignored):
        colour, name = paint(color), picture or picture_name
        said = words(text, 44, "#FFC933" if colour == COLOURS["dark"] else ink_on(colour), 11.0 if name else 13.0, 0.8).move_to([0, -3.4, 0])
        super().__init__(block(colour, WIDTH, 1.2, 0, -3.4), said)
        if name:
            drawing = globals()["picture"](name, 0.85)
            said.shift(RIGHT * 0.6)
            self.add(drawing.next_to(said, LEFT, buff=0.35))
        self.coming = "up"


class Cards(Kit):
    """Two to six things beside each other, each with its picture and its name."""

    def __init__(self, items=(), where="middle", colors=None, **ignored):
        items = [item(x) for x in items][:6]
        x, y, wide, high = area(where)
        columns = len(items) if len(items) <= (4 if wide > 8 else 2) else (len(items) + 1) // 2
        rows = -(-len(items) // max(1, columns))
        gap = 0.3
        w, h = min(4.2, (wide - gap * (columns - 1)) / max(1, columns)), min(3.9, (high - gap * (rows - 1)) / max(1, rows))
        made = []
        for n, (text, drawing, small) in enumerate(items):
            row, column = divmod(n, columns)
            here = min(columns, len(items) - row * columns)
            cx, cy = x + (column - (here - 1) / 2) * (w + gap), y + ((rows - 1) / 2 - row) * (h + gap)
            made.append(card(text, drawing, small, paint((colors or {}) and list(colors)[n % len(colors)], n), cx, cy, w, h))
        super().__init__(*made)
        self.named("grow")


def card(text, drawing, small, colour, x, y, w, h, corner=0.14):
    ink, made = ink_on(colour), [block(colour, w, h, x, y, corner)]
    if drawing and h < 1.9:  # a low card has its picture at the left
        side = min(h - 0.3, w * 0.35)
        made += on_colour(picture(drawing, side * 0.85, x - w / 2 + side / 2 + 0.2, y), colour)
        said, left, room = [], x + side / 2 + 0.1, w - side - 0.6
    else:
        said, left, room = [], x, w - 0.4
        if drawing:
            size = h * (0.42 if small else 0.54)
            made += on_colour(picture(drawing, size, x, y + h / 2 - size / 2 - h * 0.09), colour)
    free = h - 0.3 if not drawing or h < 1.9 else h * (0.42 if small else 0.28)
    said.append(words(text, 44, ink, room, free * (0.5 if small else 1)))
    if small:
        said.append(words(small, 28, ink, room, free * 0.42, bold=False))
    lines = m.VGroup(*said).arrange(DOWN, buff=0.14)
    lines.move_to([left, y if not drawing or h < 1.9 else y - h / 2 + free / 2 + h * 0.04, 0])
    return Kit(*made, *said)


class Steps(Kit):
    """Two to six steps as columns that stand on the bottom and get higher. Leave the bottom free, or use a Banner."""

    def __init__(self, items=(), colors=None, banner=False, **ignored):
        items = [item(x) for x in items][:6]
        w, low, made = WIDTH / max(1, len(items)), -4.0, []
        for n, (text, drawing, small) in enumerate(items):
            colour, high, x = paint((colors or {}) and list(colors)[n % len(colors)], n), 5.2 + 1.2 * n / max(1, len(items) - 1), (n - (len(items) - 1) / 2) * w
            top, ink = low + high, ink_on(colour)
            parts = [block(colour, w, high, x, low + high / 2), words(n + 1, 44, ink, 1).move_to([x, top - 0.5, 0])]
            size = min(1.9, w - 0.5)
            if drawing:
                parts += [m.Circle(radius=size / 2).set_fill(m.ManimColor(PAPER), 1).set_stroke(width=0).move_to([x, -0.85, 0]), picture(drawing, size * 0.62, x, -0.85)]
            said = words(text, 42, ink, w - 0.3, 0.9).move_to([x, -2.35 if drawing else -0.6, 0])
            parts.append(said)
            if small:
                parts.append(words(small, 26, ink, w - 0.3, 0.5, bold=False).next_to(said, DOWN, buff=0.12))
            made.append(Kit(*parts))
        super().__init__(*made)
        self.named("rise")


class Flow(Kit):
    """Two to five things that lead to each other, as one band of arrows from left to right."""

    def __init__(self, items=(), where="middle", colors=None, tall=2.6, **ignored):
        items = [item(x) for x in items][:5]
        x, y, wide, high = area(where)
        point, h = 0.55, min(max(high, tall), tall if any(i[1] for i in items) else 1.5)
        w, made = (wide - point) / max(1, len(items)), []
        for n, (text, drawing, small) in enumerate(items):
            colour, left = paint((colors or {}) and list(colors)[n % len(colors)], n), x - wide / 2 + n * w
            corners = [[left, h / 2], [left + w, h / 2], [left + w + point, 0], [left + w, -h / 2], [left, -h / 2]] + ([[left + point, 0]] if n else [])
            shape = m.Polygon(*[[a, y + b, 0] for a, b in corners]).set_fill(m.ManimColor(colour), 1).set_stroke(width=0)
            middle, ink, parts = left + w / 2 + point / 2 + (0.1 if n else -0.15), ink_on(colour), [shape]
            if drawing:
                made_of = picture(drawing, h * 0.5, middle, y + h * 0.15)
                parts += on_colour(made_of.scale(min(1.0, (w - point - 0.3) / made_of.width)), colour)
            said = words(text, 38, ink, w - point - 0.35, h * 0.28 if drawing else h * 0.6).move_to([middle, y - (h * 0.27 if drawing else 0), 0])
            made.append(Kit(*parts, said))
        super().__init__(*made)
        self.named("right")


class Choices(Kit):
    """Two to four answers to a question at the bottom, with the letters A, B, C. choices.right(2) shows that the third is right."""

    def __init__(self, items=(), colors=None, **ignored):
        items = [item(x)[0] for x in items][:4]
        w, made = WIDTH / max(1, len(items)), []
        for n, text in enumerate(items):
            colour, x = paint((colors or {}) and list(colors)[n % len(colors)], n), (n - (len(items) - 1) / 2) * w
            made.append(Kit(block(colour, w, 2.3, x, -2.85), words("ABCD"[n], 48, ink_on(colour), 1).move_to([x, -2.15, 0]), words(text, 38, ink_on(colour), w - 0.5, 0.95).move_to([x, -3.15, 0])))
        super().__init__(*made)
        self.named("rise")

    def right(self, number=0):
        """An animation: the right answer turns green and the others step back."""
        moves = []
        for n, part in enumerate(self.submobjects):
            if n == number:
                ink = PAPER if ink_on(COLOURS["green"]) == PAPER else INK
                moves += [part[0].animate.set_fill(m.ManimColor(COLOURS["green"]), 1), *(said.animate.set_color(ink) for said in part[1:])]
            else:
                moves.append(part.animate.set_opacity(0.25))
        return m.AnimationGroup(*moves, lag_ratio=0)

    show_right = answer = right


class Split(Kit):
    """Two sides of the picture, to compare two things: Split(("Response", "fire extinguisher", "stops the damage"), (...))."""

    def __init__(self, left="", right="", colors=("red", "teal"), **ignored):
        made = []
        for given, colour, x in ((left, colors[0], -WIDTH / 4), (right, colors[1], WIDTH / 4)):
            text, drawing, small = item(given)
            colour = paint(colour)
            ink, parts = ink_on(colour), [block(colour, WIDTH / 2, HEIGHT, x, 0)]
            if drawing:
                parts += [m.Circle(radius=1.75).set_fill(m.ManimColor(disc_for(picture(drawing, 1), colour)), 1).set_stroke(width=0).move_to([x, 1.3, 0]), picture(drawing, 2.3 * getattr(drawing, "small", 1), x, 1.3)]
            said = words(text, 60, ink, 6.2, 1.5).move_to([x, -1.35 if drawing else 0.3, 0])
            parts.append(said)
            if small:
                parts.append(words(small, 34, ink, 6.2, 0.9, bold=False).next_to(said, DOWN, buff=0.25))
            made.append(Kit(*parts))
        super().__init__(*made)
        made[0].coming, made[1].coming = "right", "left"


class Lanes(Kit):
    """Two or three people or groups, and what each one does: Lanes([("Doctor", "doctor", [("Looks", "eye"), ...]), ...]).

    lanes[0] is the first lane without its cards, and lanes.cards[0][1] is its second card.
    """

    def __init__(self, items=(), colors=("red", "teal", "purple"), **ignored):
        items = [list(x) if isinstance(x, (list, tuple)) else [x] for x in items][:3]
        h, made, self.cards = HEIGHT / max(1, len(items)), [], []
        for n, given in enumerate(items):
            deeds = next((x for x in given if isinstance(x, (list, tuple))), [])
            text, drawing, _ = item([x for x in given if not isinstance(x, (list, tuple))] or [""])
            colour, y = paint(colors[n % len(colors)]), (len(items) - 1) / 2 * h - n * h
            deep = m.ManimColor(colour).interpolate(m.ManimColor("#000000"), 0.25).to_hex()
            parts = [block(colour, WIDTH, h, 0, y), block(deep, 3.0, h, -WIDTH / 2 + 1.5, y)]
            if drawing:
                parts.append(picture(drawing, h * 0.5, -WIDTH / 2 + 1.5, y + h * 0.12))
            parts.append(words(text, 32, ink_on(deep), 2.7, h * 0.22).move_to([-WIDTH / 2 + 1.5, y - (h * 0.32 if drawing else 0), 0]))
            made.append(Kit(*parts))
            deeds, row = [item(x) for x in deeds][:3], []
            w = (WIDTH - 3.0 - 0.4 * (max(2, len(deeds)) + 1)) / max(2, len(deeds))
            for k, (what, thing, small) in enumerate(deeds):
                x = -WIDTH / 2 + 3.4 + w / 2 + k * (w + 0.4)
                row.append(card(what, thing, small, PAPER, x, y, w, min(1.85, h - 0.7)))
                row[-1].coming = "grow"
            self.cards.append(row)
        super().__init__(*made)
        self.named("right")
        self.cards = [Kit(*row) for row in self.cards]

    def __setattr__(self, name, value):  # the cards come later than their lane, so they are not part of it
        object.__setattr__(self, name, value)


class Fact(Kit):
    """One idea in a large circle: the word, a picture, and what it means."""

    def __init__(self, text="", picture=None, small=None, color="red", where="middle", **ignored):
        x, y, wide, high = area(where)
        colour, r = paint(color), min(wide, high) / 2
        ink, parts = ink_on(colour), [m.Circle(radius=r).set_fill(m.ManimColor(paint(color)), 1).set_stroke(width=0).move_to([x, y, 0])]
        if picture:
            parts.append(globals()["picture"](picture, r * 0.62, x, y + r * 0.48))
        said = words(text, 58, ink, r * 1.55, r * 0.5).move_to([x, y - (r * 0.12 if picture else -r * 0.1), 0])
        parts.append(said)
        if small:
            parts.append(words(small, 32, ink, r * 1.35, r * 0.4, bold=False).move_to([x, y - r * (0.55 if picture else 0.35), 0]))
        super().__init__(*parts)
        self.coming = "grow"


class Buttons(Kit):
    """Up to four short texts under each other that look like buttons."""

    def __init__(self, items=(), where="right", colors=None, **ignored):
        items = [item(x)[0] for x in items][:4]
        x, y, wide, high = area(where)
        h, made = min(1.05, high / max(1, len(items)) - 0.3), []
        for n, text in enumerate(items):
            colour, cy = paint((colors or {}) and list(colors)[n % len(colors)], n), y + ((len(items) - 1) / 2 - n) * (h + 0.35)
            under = m.ManimColor(colour).interpolate(m.ManimColor("#000000"), 0.25).to_hex()
            w = min(wide, 6.0) - 0.2
            made.append(Kit(block(under, w, h, x + 0.08, cy - 0.1, 0.14), block(colour, w, h, x, cy, 0.14), words(text, 40, ink_on(colour), w - 0.5, h - 0.25).move_to([x, cy, 0])))
        super().__init__(*made)
        self.named("grow")


class Dots(Kit):
    """Many small things of the same kind: Dots(60). dots[7] is one of them, for example to colour it red."""

    def __init__(self, number=40, where="left", color=None, colors=None, **ignored):
        x, y, wide, high = area(where)
        number = max(1, min(200, int(number)))
        columns = max(1, round((number * wide / high) ** 0.5))
        rows, chosen = -(-number // columns), [color] if color else list(colors or [c for c in ("blue", "orange", "purple", "yellow", "red") if contrast(COLOURS[c], m.config.background_color) > 1.9][:3])
        step = min(wide / columns, high / rows)
        super().__init__(*[
            m.Dot(radius=step * 0.3).set_fill(m.ManimColor(paint(chosen[(n * 7 + n // columns * 3) % len(chosen)])), 1).set_stroke(width=0).move_to([x + (n % columns - (columns - 1) / 2) * step, y + ((rows - 1) / 2 - n // columns) * step, 0])
            for n in range(number)
        ])  # fmt: skip
        self.coming = "grow"


class Screen(Kit):
    """A large computer screen on the left. screen.show(x) is the animation that puts something on it, and screen.inside(x) only places it."""

    def __init__(self, title="", where="left", color="blue", **ignored):
        x, y, wide, high = area(where)
        w, h, cy = min(wide, 8.0), min(wide, 8.0) * 0.6, y + 0.35
        colour = paint(color)
        parts = [block("dark", 0.9, 1.1, x, cy - h / 2 - 0.4), block("dark", 2.6, 0.22, x, cy - h / 2 - 0.95, 0.1), block("dark", w, h, x, cy, 0.16), block(PAPER, w - 0.4, h - 0.4, x, cy), block(colour, w - 0.4, 0.55, x, cy + h / 2 - 0.475)]
        parts.append(words(title or " ", 28, ink_on(colour), w - 1.2, 0.4).move_to([x, cy + h / 2 - 0.475, 0]))
        super().__init__(*parts)
        self.box = (x, cy - 0.27, w - 0.9, h - 1.25)
        self.coming = "up"

    def inside(self, thing):
        x, y, w, h = self.box
        made = words(thing, 40, INK, w, h) if isinstance(thing, str) else thing
        return made.scale(min(1.0, w / max(made.width, 0.01), h / max(made.height, 0.01))).move_to([x, y, 0])

    def show(self, thing):
        return Arrive(self.inside(thing))


class Speech(Kit):
    """What somebody says, in a bubble above them: Speech("What first?", clerk)."""

    def __init__(self, text="", who=None, color="white", **ignored):
        colour = paint(color)
        said = words(text, 36, ink_on(colour), 4.2, 1.3)
        w, h = said.width + 0.6, said.height + 0.5
        at = who.get_top() if isinstance(who, m.Mobject) else np.array([0, 0, 0])
        x, y = float(np.clip(at[0], -WIDTH / 2 + w / 2 + 0.2, WIDTH / 2 - w / 2 - 0.2)), float(min(at[1] + h / 2 + 0.4, 3.85 - h / 2))
        tail = m.Polygon([at[0] - 0.22, y - h / 2 + 0.05, 0], [at[0] + 0.22, y - h / 2 + 0.05, 0], [at[0], y - h / 2 - 0.35, 0]).set_fill(m.ManimColor(colour), 1).set_stroke(width=0)
        super().__init__(tail, block(colour, w, h, x, y, 0.2), said.move_to([x, y, 0]))
        self.coming = "grow"


def pane(colour, w, h, x, y):
    """A flat part of the background. Things may stand before it, so it is a polygon and no box for the checker."""
    return shape([(x - w / 2, y - h / 2), (x + w / 2, y - h / 2), (x + w / 2, y + h / 2), (x - w / 2, y + h / 2)], colour)


def shape(points, colour):
    return m.Polygon(*[[a, b, 0] for a, b in points]).set_fill(m.ManimColor(colour), 1).set_stroke(width=0)


def mixed(colour, back, share=0.45):
    """A colour that stays in the background: part of it is the colour of the wall."""
    a, b = np.array(m.ManimColor(paint(colour)).to_rgb()), np.array(m.ManimColor(back).to_rgb())
    return m.rgb_to_color(share * a + (1 - share) * b).to_hex()


def furniture(asked, back):
    """What stands at the wall of a room, in quiet colours."""
    soft = lambda colour, share=0.45: mixed(colour, back, share); floor = -1.65

    def window(x, y=1.7, w=2.6, h=2.4):
        return [pane(soft("white", 0.8), w, h, x, y), *(pane(soft("sky", 0.7), w / 2 - 0.2, h / 2 - 0.2, x + a * (w / 4 - 0.03), y + b * (h / 4 - 0.03)) for a in (-1, 1) for b in (-1, 1))]

    def shelf(x, y, w, colours, tall=0.6):
        n = int(w / 0.5); return [pane(soft("#8A4A2C"), w, 0.14, x, y)] + [pane(soft(colours[k % len(colours)], 0.38), 0.3, tall * (0.75 + 0.25 * (k * 7 % 3) / 2), x - w / 2 + 0.3 + k * (w - 0.3) / n, y + 0.07 + tall * (0.75 + 0.25 * (k * 7 % 3) / 2) / 2) for k in range(n)]

    if "class" in asked or "school" in asked:
        return [pane(soft("#8A4A2C"), 7.4, 3.3, 0, 1.4), pane(soft("#1F6B4A", 0.42), 7.0, 2.9, 0, 1.4), pane(soft("white", 0.7), 0.9, 0.1, 2.6, -0.1), *window(-5.6, 1.7, 2.0, 2.2), *window(5.6, 1.7, 2.0, 2.2)]
    if "kitchen" in asked:
        tiles = [pane(soft("white", 0.5), 0.86, 0.5, -6.6 + 0.95 * i, -0.2 - 0.6 * j) for i in range(15) for j in range(2)]
        return [*tiles, *(pane(soft("orange", 0.35), 2.0, 1.5, x, 2.9) for x in (-5.9, -3.7, 3.7, 5.9)), *(pane(soft("dark", 0.4), 0.1, 0.4, x + 0.7, 2.6) for x in (-5.9, -3.7, 3.7, 5.9)), *window(0, 2.1, 3.2, 1.9)]
    if "shop" in asked or "market" in asked:
        stripes = [shape([(-7.11 + 1.185 * k, 4), (-7.11 + 1.185 * (k + 1), 4), (-7.11 + 1.185 * (k + 1), 3.1), (-7.11 + 1.185 * (k + 0.5), 2.85), (-7.11 + 1.185 * k, 3.1)], soft("red" if k % 2 else "white", 0.6)) for k in range(12)]
        return stripes + [x for y in (1.5, -0.1) for a in (-4.6, 0, 4.6) for x in shelf(a, y, 4.0, ("red", "yellow", "green", "blue", "orange"))]
    if "bank" in asked:
        return [pane(soft("white", 0.55), 14.3, 0.7, 0, 3.4), *(x for a in (-6, -3, 0, 3, 6) for x in (pane(soft("white", 0.5), 0.8, 4.4, a, 0.7), pane(soft("white", 0.6), 1.2, 0.3, a, 2.9), pane(soft("white", 0.6), 1.2, 0.3, a, -1.5)))]
    if "hospital" in asked:
        return [*window(-4.8), pane(soft("white", 0.9), 1.9, 1.9, 0, 2.1), pane(soft("red", 0.6), 0.4, 1.3, 0, 2.1), pane(soft("red", 0.6), 1.3, 0.4, 0, 2.1), *window(4.8), pane(soft("teal", 0.4), 14.3, 0.14, 0, -0.4)]
    if "lab" in asked:
        return [*shelf(-4.4, 1.9, 4.4, ("teal", "purple", "sky", "orange"), 0.8), *shelf(4.4, 1.9, 4.4, ("yellow", "teal", "pink", "blue"), 0.8), *window(0, 2.0, 2.8, 2.2)]
    if "home" in asked or "house" in asked or "room" in asked:
        curtain = [shape([(x + a * 1.9, 3.2), (x + a * 0.7, 3.2), (x + a * 1.5, 0.3), (x + a * 1.9, 0.3)], soft("red", 0.35)) for x in (-3.6,) for a in (-1, 1)]
        return [*window(-3.6, 1.7, 3.0, 2.6), *curtain, pane(soft("#8A4A2C"), 1.9, 1.5, 3.4, 1.9), pane(soft("white", 0.7), 1.6, 1.2, 3.4, 1.9), shape([(2.7, 1.4), (3.2, 2.2), (3.6, 1.7), (3.8, 1.95), (4.1, 1.4)], soft("green", 0.5)), pane(soft("white", 0.35), 14.3, 0.16, 0, floor + 0.12)]
    return [*window(-4.9, 1.9, 2.6, 2.2), *window(4.9, 1.9, 2.6, 2.2), *shelf(0, 2.2, 4.4, ("red", "blue", "green", "purple", "orange")), *shelf(0, 1.0, 4.4, ("purple", "green", "yellow", "blue", "red"))]  # an office


def outside(asked, back, hills, ground):
    """Houses, trees and buildings far away, in quiet colours."""
    soft = lambda colour, share=0.4: mixed(colour, back, share); floor = -1.65

    def tree(x, size=1.0, colour="green"):
        crown = m.Polygon(*[[float(np.clip(x + 0.75 * size * np.cos(a), -WIDTH / 2, WIDTH / 2)), floor + 1.7 * size + 0.85 * size * np.sin(a), 0] for a in np.linspace(0, m.TAU, 24, endpoint=False)]).set_fill(m.ManimColor(soft(colour, 0.6)), 1).set_stroke(width=0)
        return [pane(soft("#8A4A2C", 0.6), 0.22 * size, 1.2 * size, x, floor + 0.6 * size), crown]

    def hut(x, size=1.0):
        return [pane(soft("orange", 0.35), 1.9 * size, 1.1 * size, x, floor + 0.55 * size), shape([(x - 1.2 * size, floor + 1.1 * size), (x + 1.2 * size, floor + 1.1 * size), (x, floor + 2.0 * size)], soft("red", 0.5)), pane(soft("dark", 0.4), 0.4 * size, 0.7 * size, x, floor + 0.35 * size)]

    if "forest" in asked:
        return [x for a, s in ((-6.4, 1.5), (-4.7, 1.9), (-2.9, 1.6), (-1.0, 2.0), (1.0, 1.7), (2.8, 2.0), (4.7, 1.6), (6.4, 1.9)) for x in tree(a, s)]
    if "park" in asked or "garden" in asked:
        fence = [pane(soft("white", 0.75), 0.16, 0.8, -7 + 0.5 * k, floor + 0.4) for k in range(29)] + [pane(soft("white", 0.75), 14.3, 0.12, 0, floor + 0.5)]
        return [*tree(-5.6, 1.5), *tree(0.4, 1.2), *tree(5.8, 1.4), *fence]
    if "village" in asked:
        return [*hut(-5.2, 1.2), *tree(-2.9, 1.2), *hut(0.4), *hut(5.4, 1.3), *tree(3.0, 1.1)]
    if "farm" in asked:
        rows = [shape([(a, -2.75), (a + 0.3, -2.75), (a * 1.25 + 0.5, -4), (a * 1.25 - 0.1, -4)], mixed("#8A4A2C", ground, 0.4)) for a in range(-5, 6)]  # below the names
        return [*hut(5.2, 1.3), *tree(-5.8, 1.3), *rows]
    if any(x in asked for x in ("street", "road", "city")):
        homes = ((-6.2, 1.7, 3.0, "red"), (-4.2, 1.9, 4.4, "purple"), (-2.0, 2.0, 2.6, "orange"), (0.2, 1.8, 3.8, "blue"), (2.3, 2.0, 2.9, "teal"), (4.4, 1.8, 4.6, "red"), (6.3, 1.7, 3.2, "purple"))
        rows = [x for a, w, h, c in homes for x in (pane(soft(c, 0.3), w, h, a, floor + h / 2), *(pane(soft("white", 0.55), 0.32, 0.42, a + b * 0.48, floor + 0.7 + 0.8 * k) for k in range(int((h - 0.6) / 0.8)) for b in (-1, 0, 1)))]
        return rows + [pane("#E9E4D4", 1.1, 0.12, -6 + 2.4 * k, -3.1) for k in range(6)]
    if "beach" in asked:
        return [pane(mixed("#3F9FEA", back, 0.8), 14.3, 0.8, 0, floor + 0.4), *(pane("#D5F1FF", 1.1, 0.08, x, floor + y) for x, y in ((-5, 0.5), (-1, 0.3), (2.6, 0.55), (5.6, 0.25)))]
    return []


class Place(Kit):
    """Where the scene happens, over the whole picture: office, classroom, home, shop, lab, field, street, desert, sea, night, space.

    place.floor is the height where people and things stand: place.put("teacher", 4) puts one there, 4 units right of the middle.
    """

    def __init__(self, name="field", sun=True, **ignored):
        asked = str(name).lower()
        self.kind = next((x for x in PLACES if x in asked), None) or next((kind for x, kind in PLACE_NAMES.items() if x in asked), "field")
        back, ground, more = PLACES[self.kind]
        self.floor = -1.65
        parts = [block(back, WIDTH, HEIGHT)]
        if more == "window":
            parts += furniture(asked, back)
        elif more:
            for x, w, h in ((-4.2, 9.5, 3.0), (3.6, 10.5, 2.2)):
                parts.append(m.Polygon(*[[float(np.clip(x + w / 2 * np.cos(a), -WIDTH / 2, WIDTH / 2)), self.floor + h / 2 * np.sin(a), 0] for a in np.linspace(0, np.pi, 60)]).set_fill(m.ManimColor(more), 1).set_stroke(width=0))
        if self.kind == "space":
            rng = np.random.default_rng(3)
            parts += [m.Dot([a, b, 0], radius=r).set_fill(m.ManimColor(PAPER), 0.8).set_stroke(width=0) for a, b, r in zip(rng.uniform(-6.9, 6.9, 40), rng.uniform(-3.8, 3.8, 40), rng.uniform(0.015, 0.05, 40))]
            self.floor = -2.0
        else:
            parts.append(block(ground, WIDTH, self.floor + 4, 0, (self.floor - 4) / 2))
            if sun and more != "window":
                parts.append(m.Circle(radius=0.65).set_fill(m.ManimColor("#FFE9A8" if self.kind == "night" else "#FFD23F"), 1).set_stroke(width=0).move_to([5.4, 2.6, 0]))
            if more != "window":
                parts += outside(asked, back, more, ground)
        if any(x in asked for x in ("lake", "river", "pond")):  # water on the right half of the ground
            parts += [m.Ellipse(width=6.6, height=1.05).set_fill(m.ManimColor("#3F9FEA"), 1).set_stroke(width=0).move_to([3.0, self.floor - 1.55, 0])]
            parts += [m.Line([x, y, 0], [x + 0.9, y, 0]).set_stroke(m.ManimColor("#D5F1FF"), 5) for x, y in ((1.2, self.floor - 1.45), (3.4, self.floor - 1.75), (4.3, self.floor - 1.35))]
        super().__init__(*parts)
        self.coming = "fade"

    def sky(self, thing, x=0, height=1.7):
        """A thing high above the ground, such as a cloud, a bird or the sun."""
        made = thing if isinstance(thing, m.Mobject) else picture(thing, height)
        return made.move_to([float(np.clip(x, -6, 6)), 2.45, 0])

    def put(self, thing, x=0, height=2.4):
        """A person or a thing that stands on the ground."""
        if getattr(thing, "icon", thing) in ("boy", "girl", "child", "man", "face"):  # these pictures are only a head
            thing = "person"
        made = thing if isinstance(thing, m.Mobject) else picture(thing, height)
        return made.move_to([float(np.clip(x, -6, 6)), 0, 0]).align_to([0, self.floor - 0.08, 0], DOWN)


def many(things):
    for thing in things:
        yield from many(thing) if isinstance(thing, (list, tuple)) else [thing]


def Arrive(*things, run_time=0.7, lag=0.15, **ignored):  # noqa: N802  a scene writes it like an animation
    """The things come in, each in its own way. Several come one after the other."""
    moves = []
    for thing in many(things):
        parts = thing.submobjects if isinstance(thing, Kit) and thing.submobjects and all(isinstance(x, Kit) for x in thing.submobjects) else [thing]
        for part in parts:
            coming = getattr(part, "coming", "grow")
            if coming == "grow":
                moves.append(m.FadeIn(part, scale=0.6))
            elif coming == "fade":
                moves.append(m.FadeIn(part))
            else:
                far = {"rise": UP * 1.5, "up": UP * 0.8, "down": DOWN * 0.6, "right": RIGHT * 1.5, "left": LEFT * 1.5}[coming]
                moves.append(m.FadeIn(part, shift=far))
    return m.LaggedStart(*moves, lag_ratio=lag, run_time=run_time * min(3, 1 + 0.35 * (len(moves) - 1)))


def Leave(*things, run_time=0.5, **ignored):  # noqa: N802
    return m.AnimationGroup(*(m.FadeOut(thing) for thing in many(things)), run_time=run_time)


NAMES = {name: thing for name, thing in list(globals().items()) if inspect.isclass(thing) and issubclass(thing, Kit) and thing is not Kit} | {"Arrive": Arrive, "Leave": Leave}
