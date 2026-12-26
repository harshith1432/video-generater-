"""Ready-made drawings that a scene asks for by name: Icon("jar"), Icon("red car", height=2).

add_to(space, code) puts Icon into the names a scene can use. It also answers calls such as House() or Car(), which
our video model writes by itself although Manim has no such things. An unknown name gives a box with the name on it.
The pictures in svg/ are from Microsoft's Fluent Emoji (MIT licence, see LICENSE-FluentEmoji.txt). The drawings in this file are our own.
"""
import ast
import builtins
import re
import shutil
import tempfile
from pathlib import Path

import manim as m
import numpy as np
from manim import DOWN, LEFT, ORIGIN, RIGHT, UP

try:
    from .names import known, words_of
except ImportError:
    from names import known, words_of

KIT = set("Icon Headline Banner Cards Steps Flow Choices Split Lanes Fact Buttons Dots Screen Speech Place Arrive Leave".split())  # these are not drawings
HERE = Path(__file__).resolve().parent
HEIGHT, WIDEST = 2.0, 2.8
COLOURS = {
    "red": "RED", "blue": "BLUE", "green": "GREEN", "yellow": "YELLOW", "orange": "ORANGE", "purple": "PURPLE", "pink": "PINK",
    "white": "WHITE", "grey": "GRAY", "gray": "GRAY", "brown": "#A56953", "black": "#3A3A46", "golden": "GOLD", "gold": "GOLD",
}  # fmt: skip
EXTRA = set(
    "a an the my one single simple basic small little big large huge tiny tall short long old new young cute happy wooden metal plastic "
    "clay steel iron cartoon standing empty full plain flat heavy light local indian side front icon drawing picture image shape object".split()
)


def find(name: str) -> tuple[str | None, str | None]:
    """The drawing for a name, and the colour the name asks for. No guessing: an unclear name finds nothing."""
    words = words_of(name)
    for part in (words, re.split(r" (?:with|on|in|and|from|for|at|made|full) ", " ".join(words))[0].split()):
        if known(part):
            return known(part), None
        colour = next((COLOURS[w] for w in part if w in COLOURS), None)
        for keep in ([w for w in part if w not in COLOURS], [w for w in part if w not in COLOURS and w not in EXTRA]):
            if keep and known(keep):
                return known(keep), colour
    return None, None


# --- our own drawings, in the same flat style -------------------------------------------------------------------------------
def flat(shape, colour, opacity=1.0):
    return shape.set_stroke(width=0).set_fill(colour, opacity)


def line(points, colour, width=5):
    return m.VMobject().set_points_as_corners([np.array([x, y, 0.0]) for x, y in points]).set_stroke(colour, width).set_fill(opacity=0)


def poly(points, colour):
    return flat(m.Polygon(*[np.array([x, y, 0.0]) for x, y in points]), colour)


def slab(w, h, colour, at=(0, 0), round_=0.08):
    return flat(m.RoundedRectangle(width=w, height=h, corner_radius=min(round_, w / 2.01, h / 2.01)), colour).move_to([*at, 0])


def bottle():
    glass = poly([(-0.42, -1), (0.42, -1), (0.42, 0.25), (0.17, 0.6), (0.17, 0.85), (-0.17, 0.85), (-0.17, 0.6), (-0.42, 0.25)], "#AEDDFF")
    return [glass, slab(0.84, 1.0, "#3F9FEA", (0, -0.5), 0.05), slab(0.84, 0.35, "#F4F4F4", (0, -0.35), 0), slab(0.44, 0.18, "#2166C4", (0, 0.92)), slab(0.08, 1.0, "#FFFFFF", (-0.29, -0.35))]


def beaker():
    glass = poly([(-0.7, 0.9), (-0.55, 0.75), (-0.55, -0.9), (0.55, -0.9), (0.55, 0.9)], "#C9E9FF")
    marks = [line([(0.2, y), (0.5, y)], "#5F7F95", 4) for y in (-0.5, -0.2, 0.1, 0.4)]
    return [glass, slab(1.1, 0.95, "#4FB3F5", (0, -0.43), 0.04), *marks]


def table():
    return [slab(2.4, 0.2, "#C98A5B", (0, 0.5)), slab(0.18, 1.2, "#A56953", (-1.0, -0.2), 0.03), slab(0.18, 1.2, "#A56953", (1.0, -0.2), 0.03), slab(2.0, 0.14, "#B5774F", (0, 0.32), 0)]


def shelf():
    return [slab(1.8, 2.0, "#A56953", (0, 0)), *[slab(1.56, 0.5, "#6E4335", (0, y), 0.02) for y in (0.62, 0.0, -0.62)]]


def blackboard():
    return [slab(2.7, 1.8, "#C98A5B"), slab(2.45, 1.55, "#1F5B49", round_=0.03), slab(0.4, 0.08, "#FFFFFF", (0.8, -0.72), 0.03)]


def spring():
    turns = [(-0.35 if i % 2 else 0.35, 0.7 - i * 0.14) for i in range(11)]
    return [line([(0, 1), (0, 0.8), *turns, (0, -0.8), (0, -1)], "#BEBEC8", 7)]


def pendulum():
    return [slab(1.4, 0.14, "#A56953", (0, 1)), line([(0, 0.95), (0.55, -0.65)], "#D3D3D3", 4), flat(m.Circle(0.26), "#F8A13C").move_to([0.6, -0.8, 0])]


def tap():
    return [slab(1.3, 0.32, "#BEBEC8", (-0.1, 0.35)), slab(0.32, 0.65, "#BEBEC8", (0.5, 0.1)), slab(0.16, 0.4, "#9B9BA8", (-0.1, 0.65), 0.02), slab(0.75, 0.16, "#F8312F", (-0.1, 0.9)),
            slab(0.2, 0.9, "#8D8DA0", (-0.8, 0.35)), flat(m.Circle(0.12), "#4FB3F5").move_to([0.5, -0.5, 0]), poly([(0.41, -0.45), (0.59, -0.45), (0.5, -0.25)], "#4FB3F5")]  # fmt: skip


def weight():
    return [flat(m.Circle(0.26), "#636370").move_to([0, 0.75, 0]), flat(m.Circle(0.13), "#C9C9D2").move_to([0, 0.75, 0]), poly([(-0.55, 0.55), (0.55, 0.55), (0.9, -0.9), (-0.9, -0.9)], "#636370"), slab(0.8, 0.16, "#B4B4C0", (0, -0.45))]


def switch():
    return [slab(1.2, 1.7, "#F4F4F4"), slab(0.5, 0.9, "#CDC4D6"), slab(0.42, 0.42, "#00D26A", (0, 0.2))]


def fan():
    blades = [flat(m.Ellipse(width=0.85, height=0.42), "#74B9F0").move_to([0.5, 0, 0]).rotate(k * m.TAU / 3 + m.PI / 2, about_point=ORIGIN).shift(UP * 0.35) for k in range(3)]
    return [slab(0.14, 1.1, "#8D8DA0", (0, -0.4)), slab(0.9, 0.16, "#636370", (0, -0.95)), *blades, flat(m.Circle(0.15), "#636370").shift(UP * 0.35)]


def pulley():
    return [slab(1.4, 0.14, "#A56953", (0, 1)), slab(0.1, 0.5, "#8D8DA0", (0, 0.75), 0), flat(m.Circle(0.45), "#8D8DA0").move_to([0, 0.35, 0]), flat(m.Circle(0.32), "#C9C9D2").move_to([0, 0.35, 0]), flat(m.Circle(0.08), "#636370").move_to([0, 0.35, 0]),
            line([(-0.45, 0.35), (-0.45, -0.9)], "#F3C98B", 5), line([(0.45, 0.35), (0.45, -0.5)], "#F3C98B", 5), slab(0.5, 0.45, "#F8A13C", (0.45, -0.7), 0.03)]  # fmt: skip


def ramp():
    return [poly([(-1.3, -0.7), (1.3, -0.7), (1.3, 0.7)], "#C98A5B")]


def cupboard():
    return [slab(1.6, 2.0, "#A56953"), slab(0.7, 1.8, "#C98A5B", (-0.38, 0), 0.03), slab(0.7, 1.8, "#C98A5B", (0.38, 0), 0.03), flat(m.Circle(0.06), "#FFD35C").move_to([-0.12, 0, 0]), flat(m.Circle(0.06), "#FFD35C").move_to([0.12, 0, 0])]


def fridge():
    return [slab(1.1, 2.0, "#D7E3EE"), slab(1.0, 0.6, "#F1F7FB", (0, 0.63), 0.04), slab(1.0, 1.2, "#F1F7FB", (0, -0.33), 0.04), slab(0.07, 0.3, "#8D8DA0", (-0.36, 0.6), 0.02), slab(0.07, 0.5, "#8D8DA0", (-0.36, -0.1), 0.02)]


def coins():
    return [flat(m.Ellipse(width=1.3, height=0.42), c).move_to([0, -0.7 + 0.16 * i, 0]) for i, c in enumerate(["#D3883E", "#FCD53F"] * 4)] + [flat(m.Ellipse(width=0.95, height=0.27), "#F9C23C").move_to([0, 0.42, 0])]


def soil():
    return [slab(2.6, 0.9, "#7D4533", round_=0.15), slab(2.6, 0.22, "#44A047", (0, 0.42), 0.1), *[flat(m.Circle(0.06), "#A56953").move_to([x, y, 0]) for x, y in ((-0.9, -0.1), (-0.3, -0.25), (0.35, 0.0), (0.9, -0.2))]]


def glass():
    return [poly([(-0.6, 0.95), (0.6, 0.95), (0.45, -0.95), (-0.45, -0.95)], "#D5EDFC"), poly([(-0.52, 0.05), (0.52, 0.05), (0.43, -0.85), (-0.43, -0.85)], "#4FB3F5"), poly([(0.4, 0.8), (0.48, 0.8), (0.37, -0.7), (0.3, -0.7)], "#FFFFFF")]


def pizza():
    toppings = [flat(m.Circle(0.12), "#F8312F").move_to([0.62 * np.cos(a), 0.62 * np.sin(a), 0]) for a in np.arange(8) * m.TAU / 8 + m.TAU / 16]
    cuts = [line([(0, 0), (0.86 * np.cos(a), 0.86 * np.sin(a))], "#D3883E", 3) for a in np.arange(8) * m.TAU / 8]
    return [flat(m.Circle(1), "#D3883E"), flat(m.Circle(0.86), "#FCD53F"), *cuts, *toppings]


def leaf():
    half = lambda side: [np.array([side * 0.55 * np.sin(np.pi * t) ** 0.8, -0.7 + 1.6 * t, 0]) for t in np.linspace(0, 1, 24)]
    blade = lambda points, colour: flat(m.VMobject().set_points_as_corners([*points, points[0]]), colour)
    veins = [line([(0, y), (s * 0.3, y + 0.25)], "#2E7D32", 3) for y in (-0.35, -0.05, 0.25) for s in (-1, 1)]
    return [blade([*half(-1), *half(1)[::-1]], "#66BB4A"), blade([*half(1), np.array([0, -0.7, 0])], "#4FA53C"), *veins, line([(0, -1), (0, 0.75)], "#2E7D32", 5)]


def cell():
    dots = [flat(m.Ellipse(width=0.26, height=0.14), "#F8A13C").rotate(a).move_to([x, y, 0]) for x, y, a in ((-0.6, 0.3, 0.5), (0.55, 0.45, -0.6), (0.5, -0.5, 0.4), (-0.4, -0.6, -0.4))]
    return [flat(m.Ellipse(width=2.4, height=2), "#E07BB5"), flat(m.Ellipse(width=2.22, height=1.82), "#FBC5E1"), flat(m.Circle(0.4), "#8E5BC4").shift(LEFT * 0.05), flat(m.Circle(0.15), "#5B3392").shift(LEFT * 0.05), *dots]


def road():
    return [slab(2.8, 0.7, "#5A5A66", round_=0.02), *[slab(0.36, 0.08, "#FFFFFF", (x, 0), 0.01) for x in (-1.1, -0.55, 0, 0.55, 1.1)]]


def seed():
    half = [np.array([0.62 * np.sin(np.pi * t) ** 0.75 * (1.15 - 0.5 * t), -0.85 + 1.75 * t, 0]) for t in np.linspace(0, 1, 30)]
    shape = [*half, *[p * [-1, 1, 1] for p in half[::-1]]]
    body = flat(m.VMobject().set_points_as_corners([*shape, shape[0]]), "#B5774F")
    shade = flat(m.VMobject().set_points_as_corners([*half, half[0]]), "#8F5638")
    return [body, shade, flat(m.Ellipse(width=0.12, height=0.7), "#E0B08A").move_to([-0.3, -0.1, 0])]


def calculator():
    keys = [slab(0.26, 0.24, "#F8A13C" if x == 3 else "#F4F4F4", (-0.51 + 0.34 * x, 0.12 - 0.31 * y), 0.05) for y in range(4) for x in range(4)]
    return [slab(1.5, 2.0, "#4A4A5E", round_=0.14), slab(1.28, 0.42, "#BFE8C8", (0, 0.66), 0.05), slab(0.4, 0.07, "#3A3A46", (0.38, 0.58), 0.01), *keys]


def virus():
    spikes = []
    for a in np.arange(10) * m.TAU / 10:
        out = np.array([np.cos(a), np.sin(a), 0])
        spikes += [line([(0.6 * out)[:2], (0.88 * out)[:2]], "#D6336C", 7), flat(m.Circle(0.11), "#D6336C").move_to(0.9 * out)]
    dots = [flat(m.Circle(r), "#C2255C").move_to([x, y, 0]) for x, y, r in ((-0.25, 0.25, 0.13), (0.28, 0.1, 0.1), (-0.1, -0.3, 0.12), (0.2, 0.42, 0.06), (0.3, -0.32, 0.07))]
    return [*spikes, flat(m.Circle(0.68), "#F06595"), *dots]


def flask():
    glass = poly([(-0.22, 0.9), (0.22, 0.9), (0.22, 0.25), (0.8, -0.8), (0.72, -0.95), (-0.72, -0.95), (-0.8, -0.8), (-0.22, 0.25)], "#D5EDFC")
    liquid = poly([(-0.42, -0.2), (0.42, -0.2), (0.73, -0.78), (0.67, -0.87), (-0.67, -0.87), (-0.73, -0.78)], "#4CC38A")
    return [glass, liquid, slab(0.62, 0.13, "#AEDDFF", (0, 0.93), 0.05), *[flat(m.Circle(r), "#C9F2DD").move_to([x, y, 0]) for x, y, r in ((-0.2, -0.6, 0.09), (0.15, -0.42, 0.06), (0.3, -0.68, 0.07))]]


def bag():
    handles = m.Arc(radius=0.32, start_angle=0, angle=m.PI, stroke_width=8, color="#A56953").move_to([0, 0.75, 0])
    return [handles, poly([(-0.75, 0.6), (0.75, 0.6), (0.85, -1), (-0.85, -1)], "#E2A76F"), poly([(0.5, 0.6), (0.75, 0.6), (0.85, -1), (0.5, -1)], "#C98A5B")]


def bridge():
    deck = m.Difference(m.Rectangle(width=2.8, height=1.1), m.VGroup(*[m.Circle(0.55).move_to([x, -0.55, 0]) for x in (-0.7,)])[0])
    deck = flat(m.Difference(deck, m.Circle(0.55).move_to([0.7, -0.55, 0])), "#B4B4C0").shift(UP * 0.05)
    rail = [slab(2.8, 0.12, "#8D8DA0", (0, 0.95), 0.02), *[slab(0.08, 0.35, "#8D8DA0", (x, 0.76), 0) for x in (-1.3, -0.78, -0.26, 0.26, 0.78, 1.3)]]
    return [slab(2.8, 0.3, "#3F9FEA", (0, -0.6), 0.02), deck, *rail, slab(2.8, 0.1, "#8D8DA0", (0, 0.6), 0)]


def ball():
    return [flat(m.Circle(1), "#F8312F"), flat(m.Ellipse(width=0.5, height=0.3), "#FF9C94").rotate(0.7).move_to([-0.42, 0.5, 0])]


OWN = {"stack of coins": coins} | {x.__name__: x for x in (glass, pizza, leaf, cell, road, bottle, beaker, table, shelf, blackboard, spring, pendulum, tap, weight, switch, fan, pulley, ramp, cupboard, fridge, soil, seed, calculator, virus, flask, bag, bridge, ball)}
DARK = {"crowd": "#B9A5E0", "footprints": "#B9A5E0", "musical note": "#B9A5E0", "ant": "#A08CD0", "spider": "#A08CD0"}  # would hardly be seen on our dark backgrounds
_kept: dict[str, m.VGroup] = {}


def drawing(name: str) -> m.VGroup:
    if name not in _kept:
        if name in OWN:
            _kept[name] = m.VGroup(*OWN[name]())
        else:
            # Manim writes a changed copy beside the file and deletes it again. Each drawing gets its own folder, so that
            # several programs can draw the same thing at once.
            with tempfile.TemporaryDirectory() as folder:
                picture = m.SVGMobject(shutil.copy(HERE / "svg" / f"{name.replace(' ', '_')}.svg", folder))
            _kept[name] = m.VGroup(*picture.submobjects)
            if name in DARK:
                parts = _kept[name].family_members_with_points()
                for i, p in enumerate(parts):
                    p.set_fill(m.ManimColor(DARK[name]).darker(0.25 * (i % 2)))
    return _kept[name].copy()


class Label(m.Text):
    def __init__(self, drawing):
        super().__init__(drawing.asked, font_size=32)
        self.drawing = drawing
        self.next_to(drawing, DOWN, buff=0.3)

    @staticmethod
    def __func__(drawing, text=None):  # for bird.animate.name("Sparrow")
        return drawing.set_name(text)

    def __call__(self, text=None):
        self.drawing.set_name(text)
        return self.drawing


class Icon(m.VGroup):
    """A ready-made drawing. It moves, grows and fades like any other Manim object, always as one piece."""

    one_piece = True  # for the layout fixer
    missing: list = []  # names that nobody drew, for the checker
    made = 0

    def __init__(self, name="", *label, color=None, height=None, width=None, **ignored):
        super().__init__()
        self.asked = " ".join(words_of(name)) or "?"
        self.icon, wanted = find(name)
        Icon.made += 1
        if self.icon:
            self.add(*drawing(self.icon).submobjects)
        else:  # nobody drew this yet: say what it is
            Icon.missing.append(self.asked)
            words = m.Text(self.asked, font_size=32)
            words.scale(min(1.0, 2.4 / words.width))
            self.add(m.RoundedRectangle(width=max(1.6, words.width + 0.5), height=1.2, corner_radius=0.15, color=m.BLUE, fill_opacity=0.15), words)
        self.scale(min(HEIGHT / self.height, WIDEST / self.width) if self.icon else 1.0).move_to(ORIGIN)
        if isinstance(height, (int, float)):
            self.scale(height / self.height)
        elif isinstance(width, (int, float)):
            self.scale(width / self.width)
        colour = color if color is not None else getattr(m, wanted, wanted) if wanted else None
        if colour is not None:
            self.set_color(colour)
        self.parts = len(self.submobjects)
        if label and isinstance(label[0], str):
            self.set_name(label[0])

    def get_name(self, text=None):
        """A label with the name, below the drawing. Our video model likes to ask for it."""
        return m.Text(text or self.asked, font_size=32).next_to(self, DOWN, buff=0.3)

    get_label = get_text = get_name

    @property
    def name(self):
        """bird.name and bird.name("Sparrow") give the label too: version 2 writes both."""
        return Label(self)

    @name.setter
    def name(self, value):  # Manim gives every object a name of its own
        pass

    def set_name(self, text=None):
        """Put the label under the drawing and keep it there."""
        if len(self.submobjects) > self.parts:  # it has one: Manim runs the change again at the end of an animation
            return self
        if isinstance(text, m.Mobject):
            return self.add(text)
        return self.add(self.get_name(text))

    def reflect(self, *axis, **ignored):
        return self.flip()

    def __repr__(self):
        return f"Icon({self.asked!r})"

    __str__ = __repr__

    def set_color(self, color=m.WHITE, family=True):
        """Paint the main colour of the drawing and keep its light and dark parts, so that it stays a picture."""
        import colorsys

        if self.icon is None:
            return super().set_color(color, family)
        target = m.ManimColor(color[0] if isinstance(color, (list, tuple)) and color and not isinstance(color[0], (int, float)) else color)
        parts = [p for p in self.family_members_with_points() if p.get_fill_opacity() > 0.05 and p.get_fill_color() is not None]
        if not parts:
            return super().set_color(color, family)
        look = [(p, colorsys.rgb_to_hls(*p.get_fill_color().to_rgb()), p.width * p.height) for p in parts]
        lively = [x for x in look if x[1][2] > 0.25 and 0.12 < x[1][1] < 0.93] or look
        hue, light, _ = max(lively, key=lambda x: x[2])[1]
        h, l, s = colorsys.rgb_to_hls(*target.to_rgb())
        for p, (a, b, c), _ in look:
            if min(abs(a - hue), 1 - abs(a - hue)) < 0.09 and (c > 0.2 or len(lively) == len(look)):
                p.set_fill(m.ManimColor(colorsys.hls_to_rgb(h, min(0.95, max(0.08, l + (b - light) * 0.8)), s)), p.get_fill_opacity())
        return self


def icon(name="", *label, **options):
    return Icon(name, *label, **options)


STYLE = {"color", "height", "width", "fill_color", "fill_opacity", "stroke_color", "stroke_width", "stroke_opacity", "opacity", "scale", "size", "radius", "name", "label", "side_length", "font_size", "z_index"}


def answer(name: str):
    """What a call like House() gives. A call that is about something else keeps its error, so that the model can repair it."""

    def make(*given, **options):
        points = [x for x in given if isinstance(x, (np.ndarray, list, tuple)) and len(x) == 3]
        if words_of(name)[-1:] in (["wire"], ["cable"], ["rope"], ["string"]) and len(points) >= 2:
            return m.Line(np.array(points[0], float), np.array(points[-1], float), color=options.get("color", m.GRAY_B), stroke_width=6)
        known = find(name)[0]
        about_things = any(isinstance(x, (m.Mobject, m.Animation, np.ndarray)) or callable(x) for x in (*given, *options.values()) if not isinstance(x, m.ManimColor))
        if about_things or (not known and (given or not set(options) <= STYLE)):
            raise NameError(f"name '{name}' is not defined")
        label = [x for x in (*given, options.get("name"), options.get("label")) if isinstance(x, str) and not x.startswith("#")][:1]
        return Icon(name, *(label if known else []), color=options.get("color", options.get("fill_color")), height=options.get("height"), width=options.get("width"))

    make.__name__ = name
    return make


def unknown_things(code: str) -> set[str]:
    """Names with a capital letter that the scene calls, but that neither it nor Manim defines."""
    tree = ast.parse(code)
    made = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    made |= {n.name for n in ast.walk(tree) if isinstance(n, (ast.ClassDef, ast.FunctionDef))} | {n.arg for n in ast.walk(tree) if isinstance(n, ast.arg)}
    made |= {(a.asname or a.name).split(".")[0] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    in_play = {id(a) for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "play" for a in n.args}
    old = re.compile(r"(Mobject|Scene|Animation|Transform)s?$|^(Show|Fade|Grow|Write|Draw|Get|Apply|Move|Rotate|Create)[A-Z]")  # other or older Manim versions
    calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and id(n) not in in_play}
    return {x for x in calls if x not in KIT and x[:1].isupper() and not x.isupper() and x not in made and not hasattr(m, x) and not hasattr(builtins, x) and not old.search(x)}


def add_to(space: dict, code: str) -> None:
    """Call this before the scene's code runs in space."""
    try:
        from . import kit
    except ImportError:
        import kit
    space.update(kit.NAMES, Icon=Icon, icon=icon)
    space.update({name: answer(name) for name in unknown_things(code)})
