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

KIT = set("Icon Headline Banner Cards Steps Flow Choices Split Lanes Fact Buttons Dots Screen Speech Place Arrive Leave Film".split())  # these are not drawings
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


def wall():
    bricks = [slab(0.62, 0.3, c, (-0.99 + 0.66 * x + (0.33 if y % 2 else 0), -0.82 + 0.33 * y), 0.03) for y in range(6) for x in range(4 - y % 2) for c in ["#C8553D" if (x + y) % 3 else "#B0452F"]]
    ends = [slab(0.29, 0.3, "#B0452F", (x, -0.82 + 0.33 * y), 0.03) for y in (1, 3, 5) for x in (-1.155, 1.155)]
    return [slab(2.68, 2.04, "#E8D3C0", round_=0.03), *bricks, *ends]


def lake():
    water = lambda w, h, colour, y: flat(m.Ellipse(width=w, height=h), colour).move_to([0, y, 0])
    waves = [line([(x, y), (x + 0.5, y)], "#D5F1FF", 5) for x, y in ((-0.8, -0.05), (0.25, 0.12), (-0.2, -0.3))]
    return [water(2.8, 1.2, "#5FA85B", -0.08), water(2.5, 0.96, "#3F9FEA", -0.1), *waves]


def river():
    bank = [(-0.25, 0.9), (0.15, 0.9), (0.05, 0.45), (0.7, 0.0), (0.45, -0.45), (1.1, -0.95), (-0.5, -0.95), (-0.45, -0.4), (-0.1, 0.0), (-0.45, 0.45)]
    waves = [line([(x, y), (x + 0.4, y)], "#D5F1FF", 4) for x, y in ((0.05, 0.0), (-0.2, -0.45), (0.1, -0.72))]
    return [slab(2.6, 1.9, "#6DB565", (0, -0.02), 0.12), poly(bank, "#3F9FEA"), *waves]


def straw():
    return [*glass(), poly([(0.55, 1.3), (0.68, 1.24), (0.2, 0.05), (0.07, 0.05)], "#F8312F"), poly([(0.02, 0.05), (0.15, 0.05), (-0.2, -0.78), (-0.32, -0.74)], "#C62828")]


def ball():
    return [flat(m.Circle(1), "#F8312F"), flat(m.Ellipse(width=0.5, height=0.3), "#FF9C94").rotate(0.7).move_to([-0.42, 0.5, 0])]


def dots(places, r, colour):
    return [flat(m.Circle(r), colour).move_to([x, y, 0]) for x, y in places]


def sugar():
    cube = lambda x, y: [slab(0.8, 0.66, "#FFFFFF", (x, y), 0.06), slab(0.8, 0.16, "#DCE6EE", (x, y - 0.25), 0.06), *dots([(x - 0.2, y + 0.12), (x + 0.1, y), (x + 0.24, y + 0.18)], 0.03, "#C3D2DE")]
    return [*cube(-0.44, -0.4), *cube(0.44, -0.4), *cube(0.02, 0.3)]


def sack():
    return [slab(1.7, 1.7, "#D9B27C", (0, -0.2), 0.3), poly([(-0.55, 1.05), (0.55, 1.05), (0.35, 0.6), (-0.35, 0.6)], "#C99C62"), slab(0.95, 0.16, "#8F6335", (0, 0.62), 0.07), slab(1.0, 0.7, "#F3E3C6", (0, -0.25), 0.08), *leaf_mark()]


def leaf_mark():
    return [flat(m.Ellipse(width=0.42, height=0.2), "#4CAF50").rotate(a).move_to([x, -0.2, 0]) for a, x in ((0.6, 0.16), (-0.6, -0.16))] + [line([(0, -0.5), (0, -0.25)], "#4CAF50", 5)]


def chip():
    pins = [slab(*size, "#C9CDD3", at, 0.02) for k in (-0.5, -0.17, 0.17, 0.5) for size, at in (((0.12, 2.0), (k, 0)), ((2.0, 0.12), (0, k)))]
    return [*pins, slab(1.5, 1.5, "#2F6B4F", round_=0.1), slab(0.86, 0.86, "#B8BEC6", round_=0.06), slab(0.6, 0.6, "#D9DDE2", round_=0.04)]


def server():
    unit = lambda y: [slab(1.5, 0.56, "#5C6F87", (0, y), 0.07), *[slab(0.5, 0.06, "#A9B8CA", (-0.35, y + d), 0.02) for d in (-0.1, 0.1)], *dots([(0.35, y)], 0.07, "#4CE06B"), *dots([(0.56, y)], 0.07, "#FFC83D")]
    return [slab(1.8, 2.1, "#33415A", round_=0.1), *unit(0.66), *unit(0), *unit(-0.66)]


def code():
    rows = [(-0.8, 0.35, 0.5, "#FF8A65"), (-0.2, 0.35, 0.8, "#81D4FA"), (-0.6, 0.05, 0.6, "#FFD54F"), (0.1, 0.05, 0.5, "#E1E5EA"), (-0.6, -0.25, 0.9, "#A5D6A7"), (-0.8, -0.55, 0.7, "#81D4FA")]
    return [slab(2.5, 1.9, "#2B3448", round_=0.12), slab(2.5, 0.32, "#8FA0B8", (0, 0.79), 0.1), *dots([(-1.05, 0.79), (-0.85, 0.79), (-0.65, 0.79)], 0.06, "#FFFFFF"), *[slab(w, 0.12, c, (x + w / 2 - 0.2, y), 0.05) for x, y, w, c in rows]]


def pipe():
    return [slab(2.4, 0.6, "#8C9BAA", round_=0.02), slab(2.4, 0.16, "#B9C5D0", (0, 0.14), 0.02), slab(0.28, 0.86, "#6B7A89", (-1.1, 0), 0.05), slab(0.28, 0.86, "#6B7A89", (1.1, 0), 0.05), slab(0.2, 0.74, "#6B7A89", (0, 0), 0.04)]


def canal():
    waves = [line([(x, y), (x + 0.4, y)], "#D5F1FF", 4) for x, y in ((-0.3, 0.1), (0.05, -0.3), (-0.45, -0.65))]
    return [slab(2.6, 1.9, "#6DB565", round_=0.12), poly([(-0.42, 0.95), (0.42, 0.95), (1.05, -0.95), (-1.05, -0.95)], "#B9B2A5"), poly([(-0.3, 0.95), (0.3, 0.95), (0.82, -0.95), (-0.82, -0.95)], "#3F9FEA"), *waves]


def samosa():
    return [poly([(0, 0.95), (1.1, -0.65), (0.8, -0.85), (-0.8, -0.85), (-1.1, -0.65)], "#D98E32"), poly([(0, 0.95), (0.25, -0.85), (-0.8, -0.85), (-1.1, -0.65)], "#EBAA4D"), *dots([(-0.4, -0.3), (-0.1, 0.1), (0.45, -0.4), (0.3, 0)], 0.05, "#B56E1E")]


def laddu():
    one = lambda x, y: [flat(m.Circle(0.5), "#F5A623").move_to([x, y, 0]), *dots([(x - 0.2, y + 0.2), (x + 0.15, y + 0.25), (x + 0.25, y - 0.1), (x - 0.1, y - 0.05), (x - 0.25, y - 0.22)], 0.055, "#D97F0E")]
    return [*one(-0.5, -0.2), *one(0.5, -0.2), *one(0, 0.5), slab(2.4, 0.2, "#B8BEC6", (0, -0.75), 0.09)]


def coal():
    return [poly([(-1.1, -0.7), (-0.9, 0), (-0.4, 0.2), (0, -0.2), (0.1, -0.7)], "#4A4F5C"), poly([(0, -0.7), (0.05, 0), (0.6, 0.25), (1.1, -0.1), (1.15, -0.7)], "#5C6270"), poly([(-0.5, 0.15), (-0.2, 0.8), (0.4, 0.75), (0.6, 0.2), (0.05, -0.1)], "#6E7585"), poly([(-0.2, 0.8), (0.4, 0.75), (0.1, 0.45)], "#8C94A5")]


def molecule():
    return [line([(-0.8, -0.5), (0, 0.25)], "#C9CDD3", 14), line([(0.8, -0.5), (0, 0.25)], "#C9CDD3", 14), flat(m.Circle(0.56), "#F8312F").move_to([0, 0.25, 0]), *dots([(-0.8, -0.5), (0.8, -0.5)], 0.38, "#E8EEF4"), *dots([(-0.18, 0.45)], 0.12, "#FF9C94")]


def forest():
    fir = lambda x, y, s, c: [slab(0.16 * s, 0.4 * s, "#7D4533", (x, y - 0.75 * s), 0.02), *[poly([(x - w * s, y + (b - 0.55) * s), (x + w * s, y + (b - 0.55) * s), (x, y + (b + 0.25) * s)], c) for w, b in ((0.6, 0), (0.48, 0.4), (0.34, 0.8))]]
    return [*fir(-0.9, 0.1, 0.9, "#2F8F4E"), *fir(0.9, 0.1, 0.9, "#2F8F4E"), *fir(0, -0.05, 1.1, "#44AA5E"), slab(2.9, 0.16, "#6DB565", (0, -1.0), 0.07)]


def stall():
    roof = [poly([(-1.3 + 0.52 * k, 0.45), (-1.3 + 0.52 * (k + 1), 0.45), (-1.05 + 0.42 * (k + 1), 1.0), (-1.05 + 0.42 * k, 1.0)], "#F8312F" if k % 2 == 0 else "#FFFFFF") for k in range(5)]
    return [slab(0.1, 1.6, "#8A5A34", (-1.05, -0.2), 0.02), slab(0.1, 1.6, "#8A5A34", (1.05, -0.2), 0.02), *roof, slab(2.3, 0.75, "#C98B4E", (0, -0.65), 0.05), slab(2.5, 0.14, "#8A5A34", (0, -0.27), 0.04), slab(0.3, 0.34, "#FFC83D", (-0.55, -0.03), 0.05), slab(0.44, 0.26, "#B8BEC6", (0.3, -0.07), 0.08)]


def spices():
    heaps = [("#F8312F", 0, 0), ("#FFB02E", 0.52, 0.3), ("#8F6335", 0.52, -0.3), ("#5FA85B", 0, -0.6), ("#FCD53F", -0.52, -0.3), ("#C8553D", -0.52, 0.3), ("#E8D3C0", 0, 0.6)]
    return [flat(m.Circle(1.02), "#8C9BAA"), flat(m.Circle(0.93), "#D9DDE2")] + [x for c, a, b in heaps for x in (flat(m.Circle(0.27), "#8C9BAA").move_to([a, b, 0]), flat(m.Circle(0.21), c).move_to([a, b, 0]))]


def stove():
    flames = [poly([(x - 0.14, 0.12), (x + 0.14, 0.12), (x, 0.55)], "#3F9FEA") for x in (-0.3, 0, 0.3)]
    return [slab(2.4, 0.75, "#8C9BAA", (0, -0.5), 0.1), slab(1.2, 0.14, "#4A5566", (0, -0.02), 0.04), *flames, slab(1.5, 0.08, "#4A5566", (0, 0.62), 0.03), slab(0.08, 0.6, "#4A5566", (-0.7, 0.3), 0.02), slab(0.08, 0.6, "#4A5566", (0.7, 0.3), 0.02), *dots([(-0.7, -0.5), (0.7, -0.5)], 0.17, "#33415A")]


def wire():
    curve = m.VMobject().set_points_smoothly([[-1.2, -0.3, 0], [-0.6, 0.4, 0], [0, -0.3, 0], [0.6, 0.4, 0], [1.2, -0.3, 0]]).set_fill(opacity=0).set_stroke("#F8312F", 16)
    return [curve, line([(-1.2, -0.3), (-1.38, -0.58)], "#F2A65A", 8), line([(1.2, -0.3), (1.38, -0.58)], "#F2A65A", 8)]


def cloth():
    return [slab(2.2, 0.42, c, (0, y), 0.18) for c, y in (("#8E5BD0", -0.6), ("#F8312F", -0.17), ("#FFB02E", 0.26), ("#3FA7A0", 0.69))]


def gold():
    bar = lambda x, y: [poly([(x - 0.6, y - 0.28), (x + 0.6, y - 0.28), (x + 0.44, y + 0.2), (x - 0.44, y + 0.2)], "#F5B82E"), poly([(x - 0.44, y + 0.2), (x + 0.44, y + 0.2), (x + 0.34, y + 0.32), (x - 0.34, y + 0.32)], "#FFE07A")]
    return [*bar(-0.63, -0.4), *bar(0.63, -0.4), *bar(0, 0.24)]


def solar_panel():
    grid = [line([(-1.1 + 0.55 * k, -0.35), (-0.9 + 0.55 * k, 0.75)], "#A6DCF2", 3) for k in range(1, 4)] + [line([(-1.03, 0.02), (1.17, 0.02)], "#A6DCF2", 3), line([(-0.97, 0.39), (1.23, 0.39)], "#A6DCF2", 3)]
    return [slab(0.14, 0.7, "#6B7A89", (0.05, -0.6), 0.02), slab(1.0, 0.14, "#6B7A89", (0.05, -0.92), 0.03), poly([(-1.1, -0.35), (1.1, -0.35), (1.3, 0.75), (-0.9, 0.75)], "#1F5FA8"), *grid]


def blood_vessel():
    return [slab(2.6, 1.3, "#C62828", round_=0.1), slab(2.6, 0.9, "#FF8A80", round_=0.02)] + [flat(m.Ellipse(width=0.46, height=0.34), c).move_to([x, y, 0]) for (x, y) in ((-0.9, 0.15), (-0.3, -0.18), (0.3, 0.17), (0.9, -0.12)) for c in ("#D32F2F",)] + [flat(m.Ellipse(width=0.2, height=0.14), "#A31F1F").move_to([x, y, 0]) for x, y in ((-0.9, 0.15), (-0.3, -0.18), (0.3, 0.17), (0.9, -0.12))]


def arc(r, start, angle, colour, width=5, at=(0, 0), tall=1.0):
    return m.Arc(radius=r, start_angle=start, angle=angle).stretch(tall, 1, about_point=ORIGIN).shift([*at, 0]).set_stroke(colour, width).set_fill(opacity=0)


def hand_arrow(x, y, size=1.0):
    """The arrow of a computer mouse. Its point is at x, y."""
    shape = [(0, 0), (0, -1.0), (0.24, -0.78), (0.4, -1.14), (0.58, -1.06), (0.42, -0.71), (0.72, -0.68)]
    return poly([(x + a * size, y + b * size) for a, b in shape], "#221E1C").set_stroke("#FFFFFF", 4)


def cross(x, y, size, colour="#E23B2A"):
    bar = lambda a: slab(size * 1.25, size * 0.32, colour, (x, y), 0.05).rotate(a)
    return [bar(m.PI / 4), bar(-m.PI / 4)]


def window(colour="#FFFFFF", top="#8FA0B8"):
    return [slab(2.6, 2.0, top, round_=0.12), slab(2.44, 1.56, colour, (0, -0.14), 0.05), *dots([(-1.1, 0.82), (-0.9, 0.82), (-0.7, 0.82)], 0.06, "#FFFFFF")]


def fingerprint():
    rows = [arc(r, -0.5, m.PI + 1.0, "#2553D8", 7, (0, 0.05), 1.25) for r in (0.24, 0.42, 0.6)]
    return [flat(m.Ellipse(width=1.75, height=2.2), "#DCE8FF"), *rows, line([(0, 0.1), (0.02, -0.35), (-0.08, -0.75)], "#2553D8", 7), line([(0.24, -0.05), (0.26, -0.5), (0.18, -0.85)], "#2553D8", 7), line([(-0.24, -0.05), (-0.25, -0.4), (-0.34, -0.7)], "#2553D8", 7)]


def memory_chip():
    return [slab(2.7, 1.0, "#2E9E5B", (0, 0.1), 0.05), *[slab(0.48, 0.6, "#2B3448", (x, 0.18), 0.04) for x in (-0.98, -0.33, 0.33, 0.98)], *[slab(0.12, 0.26, "#FFC933", (-1.2 + 0.2 * k, -0.45), 0.01) for k in range(13) if k != 5]]


def computer_at(x, y):
    return [slab(0.8, 0.56, "#33415A", (x, y), 0.06), slab(0.66, 0.42, "#5BC8F5", (x, y), 0.02), slab(0.16, 0.14, "#33415A", (x, y - 0.33), 0.0), slab(0.46, 0.08, "#33415A", (x, y - 0.42), 0.02)]


def network():
    ends = [(-1.05, 0.75), (1.05, 0.75), (-1.05, -0.65), (1.05, -0.65)]
    return [*[line([(0, 0.05), e], "#2E9E5B", 9) for e in ends], *[x for e in ends for x in computer_at(*e)], slab(0.6, 0.6, "#F48A1D", (0, 0.05), 0.1), *dots([(-0.14, 0.05), (0.0, 0.05), (0.14, 0.05)], 0.05, "#FFFFFF")]


def mouse_pointer():
    rays = [line([(-0.75 + 0.42 * a, 0.95 + 0.42 * b), (-0.75 + 0.75 * a, 0.95 + 0.75 * b)], "#F48A1D", 8) for a, b in ((-1, 0.1), (-0.7, 0.75), (0.1, 1), (-0.75, -0.65), (0.8, 0.6))]
    return [*rays, hand_arrow(-0.62, 0.85, 1.6)]


def web_link():
    return [*window(), slab(1.9, 0.2, "#2553D8", (-0.1, 0.25), 0.04), slab(1.9, 0.05, "#2553D8", (-0.1, 0.05), 0.0), slab(1.4, 0.12, "#CFD8E3", (-0.35, -0.3), 0.04), slab(1.7, 0.12, "#CFD8E3", (-0.2, -0.55), 0.04), hand_arrow(0.45, 0.2, 0.85)]


def web_page():
    return [*window(), slab(2.2, 0.36, "#2553D8", (0, 0.38), 0.03), slab(0.95, 0.75, "#A6DCF2", (-0.62, -0.35), 0.03), poly([(-1.05, -0.7), (-0.7, -0.2), (-0.35, -0.7)], "#2E9E5B"), *[slab(0.95, 0.12, "#B8C4D2", (0.55, y), 0.04) for y in (-0.08, -0.35, -0.62)]]


def error_message():
    return [*window("#FFFFFF", "#E23B2A"), flat(m.Circle(0.42), "#E23B2A").move_to([-0.6, -0.1, 0]), *cross(-0.6, -0.1, 0.42, "#FFFFFF"), *[slab(w, 0.14, "#B8C4D2", (0.1 + w / 2, y), 0.04) for w, y in ((0.95, 0.1), (0.75, -0.18))], slab(0.7, 0.24, "#33415A", (0, -0.7), 0.06)]


def deleted_folder():
    return [slab(1.0, 0.4, "#D99A2B", (-0.7, 0.7), 0.08), slab(2.5, 1.6, "#D99A2B", (0, -0.05), 0.1), slab(2.5, 1.36, "#FFC933", (0, -0.17), 0.1), flat(m.Circle(0.55), "#FFFFFF").move_to([0, -0.17, 0]), *cross(0, -0.17, 0.62)]


def barrier_tape():
    stripes = [poly([(x, -0.22), (x + 0.3, -0.22), (x + 0.55, 0.22), (x + 0.25, 0.22)], "#221E1C") for x in (-1.2, -0.65, -0.1, 0.45)]
    posts = [x for a in (-1.25, 1.25) for x in (slab(0.16, 1.9, "#8A94A3", (a, 0), 0.03), slab(0.6, 0.14, "#5C6675", (a, -0.95), 0.04), *dots([(a, 0.98)], 0.13, "#E23B2A"))]
    strip = lambda y: [x.shift(UP * y) for x in (slab(2.34, 0.44, "#FFC933", (0, 0), 0.0), *[a.copy() for a in stripes])]
    return [*posts, *strip(0.5), *strip(-0.25)]


def unplugged_cable():
    return [line([(-1.45, -0.5), (-1.2, -0.5), (-1.0, -0.1), (-0.85, 0)], "#33415A", 12), slab(0.5, 0.6, "#33415A", (-0.6, 0), 0.08), slab(0.26, 0.09, "#A9B8CA", (-0.24, 0.15), 0.01), slab(0.26, 0.09, "#A9B8CA", (-0.24, -0.15), 0.01), slab(0.6, 0.9, "#2553D8", (1.0, 0), 0.1), slab(0.14, 0.12, "#101A33", (0.78, 0.15), 0.01), slab(0.14, 0.12, "#101A33", (0.78, -0.15), 0.01),
            *[line([(0.3 + 0.0 * k, 0.45 * k), (0.3 + 0.16 * (k == 0), 0.75 * k + 0.0)], "#F48A1D", 7) for k in (-1, 1)], line([(0.12, 0.42), (-0.02, 0.68)], "#F48A1D", 7), line([(0.12, -0.42), (-0.02, -0.68)], "#F48A1D", 7)]


def ones_and_zeros(rows, colour, wide=0.42, tall=0.5):
    out = []
    for r, row in enumerate(rows):
        for c, one in enumerate(row):
            x, y = (c - (len(row) - 1) / 2) * wide, ((len(rows) - 1) / 2 - r) * tall
            out.append(slab(0.09, 0.3, colour, (x, y), 0.02) if one == "1" else m.Ellipse(width=0.2, height=0.3).move_to([x, y, 0]).set_stroke(colour, 5).set_fill(opacity=0))
    return out


def binary_code():
    return [slab(2.6, 1.9, "#14284F", round_=0.12), *ones_and_zeros(("10110", "01001", "11010"), "#4CE06B")]


def hash_code():
    grid = [line([(-0.78, y), (-0.12, y)], "#221E1C", 9) for y in (0.17, -0.13)] + [line([(x - 0.06, -0.38), (x + 0.06, 0.42)], "#221E1C", 9) for x in (-0.58, -0.32)]
    return [poly([(-1.4, 0), (-1.0, 0.65), (1.3, 0.65), (1.3, -0.65), (-1.0, -0.65)], "#FFC933"), *dots([(-1.1, 0)], 0.09, "#FFFFFF"), *grid, *[slab(0.2, h, "#221E1C", (0.15 + 0.27 * k, -0.25 + h / 2), 0.02) for k, h in enumerate((0.5, 0.25, 0.6, 0.38))]]


def photo():
    return [slab(2.0, 2.2, "#FFFFFF", round_=0.05), slab(1.7, 1.45, "#A6DCF2", (0, 0.2), 0.02), poly([(-0.85, -0.52), (-0.3, 0.35), (0.1, -0.1), (0.4, 0.2), (0.85, -0.52)], "#2E9E5B"), *dots([(0.5, 0.6)], 0.17, "#FFC933")]


def arrow():
    return [poly([(-1.3, 0.3), (0.3, 0.3), (0.3, 0.75), (1.3, 0), (0.3, -0.75), (0.3, -0.3), (-1.3, -0.3)], "#E23B2A")]


def sand():
    return [poly([(-1.4, -0.7), (-0.7, 0.15), (-0.2, 0.5), (0.3, 0.25), (1.4, -0.7)], "#EDBE72"), poly([(-0.2, 0.5), (0.3, 0.25), (1.4, -0.7), (0.2, -0.7)], "#D99A4E"), *dots([(-0.75, -0.35), (-0.4, 0.0), (-0.3, -0.45), (0.35, -0.2), (0.75, -0.5)], 0.045, "#B97A34")]


def farm_field():
    rows = [poly([(x * 0.45 - 0.06, 0.55), (x * 0.45 + 0.06, 0.55), (x + 0.14, -0.9), (x - 0.14, -0.9)], "#7A4A2C") for x in (-1.0, -0.5, 0, 0.5, 1.0)]
    return [poly([(-0.75, 0.55), (0.75, 0.55), (1.45, -0.9), (-1.45, -0.9)], "#A9743F"), *rows, *[flat(m.Ellipse(width=0.12 + 0.1 * k, height=0.16 + 0.13 * k), "#3FAE5A").move_to([x * (0.45 + 0.2 * k) + 0.14 + 0.03 * k, 0.38 - 0.48 * k, 0]) for k in range(3) for x in (-1.0, -0.5, 0, 0.5)]]


def river_bank():
    return [poly([(-1.4, 0.6), (-0.1, 0.6), (0.25, 0.1), (0.2, -0.35), (0.55, -0.9), (-1.4, -0.9)], "#B9824A"), poly([(-1.4, 0.8), (-0.05, 0.8), (0.1, 0.5), (-0.1, 0.42), (-1.4, 0.42)], "#3FAE5A"), poly([(0.25, 0.0), (1.4, 0.0), (1.4, -0.9), (0.55, -0.9), (0.2, -0.35)], "#3F9FEA"), line([(0.6, -0.3), (1.15, -0.3)], "#D5F1FF", 6), line([(0.8, -0.6), (1.25, -0.6)], "#D5F1FF", 6)]


def blank_book():
    page = lambda k: poly([(0, -0.7), (0, 0.65), (k * 0.55, 0.8), (k * 1.25, 0.7), (k * 1.25, -0.65), (k * 0.55, -0.55)], "#FFFFFF" if k > 0 else "#F1EDE4")
    return [slab(2.75, 1.55, "#B4232A", (0, -0.02), 0.06), page(-1), page(1), line([(0, -0.7), (0, 0.65)], "#C9C2B4", 5)]


def computer_switched_off():
    return [slab(2.5, 1.6, "#8A94A3", (0, 0.25), 0.1), slab(2.25, 1.35, "#15181F", (0, 0.25), 0.03), slab(0.4, 0.3, "#8A94A3", (0, -0.65), 0.0), slab(1.2, 0.14, "#6B7480", (0, -0.85), 0.04), poly([(-0.95, 0.9), (-0.45, 0.9), (-0.95, 0.2)], "#2B303B")]


def power_button():
    return [flat(m.Circle(1.0), "#33415A"), flat(m.Circle(0.84), "#E23B2A"), arc(0.42, m.PI / 2 + 0.6, m.TAU - 1.2, "#FFFFFF", 12), line([(0, 0.12), (0, 0.55)], "#FFFFFF", 12)]


def data_table():
    cells = [slab(0.72, 0.3, "#FFFFFF" if r % 2 else "#DCE8FF", (x, 0.3 - 0.36 * r), 0.02) for r in range(4) for x in (-0.8, 0, 0.8)]
    return [slab(2.6, 2.1, "#2553D8", round_=0.08), *cells, *[slab(0.5, 0.1, "#FFFFFF", (x, 0.78), 0.03) for x in (-0.8, 0, 0.8)], *[slab(w, 0.08, "#33415A", (x, 0.3 - 0.36 * r), 0.02) for r, ws in enumerate(((0.4, 0.3, 0.5), (0.5, 0.4, 0.3), (0.3, 0.5, 0.4), (0.45, 0.35, 0.45))) for x, w in zip((-0.8, 0, 0.8), ws)]]


def sun_rays():
    wave = lambda y: m.VMobject().set_points_smoothly([np.array([-1.3 + 0.2 * k, y + 0.13 * (-1) ** k, 0.0]) for k in range(11)]).set_stroke("#FFB300", 9).set_fill(opacity=0)
    return [x for y in (0.6, 0, -0.6) for x in (wave(y), poly([(0.72, y + 0.26), (1.25, y), (0.72, y - 0.26)], "#FFB300"))]


def chat_message():
    return [poly([(-0.9, -0.4), (-0.3, -0.4), (-0.95, -1.0)], "#2553D8"), slab(2.6, 1.6, "#2553D8", (0, 0.2), 0.25), *[slab(w, 0.16, "#FFFFFF", (-0.95 + w / 2, y), 0.06) for w, y in ((1.9, 0.55), (1.6, 0.2), (1.1, -0.15))]]


def database():
    drum = lambda y, c: [slab(1.7, 0.45, c, (0, y), 0.0), flat(m.Ellipse(width=1.7, height=0.4), c).move_to([0, y - 0.22, 0])]
    lid = lambda y: flat(m.Ellipse(width=1.7, height=0.4), "#8FD3F4").move_to([0, y + 0.22, 0])
    return [x for y in (-0.6, 0.0, 0.6) for x in (*drum(y, "#2553D8"), lid(y))]


def locked_file():
    return [poly([(-0.95, -1.15), (-0.95, 1.15), (0.4, 1.15), (0.95, 0.6), (0.95, -1.15)], "#FFFFFF"), poly([(0.4, 1.15), (0.4, 0.6), (0.95, 0.6)], "#B8C4D2"), *[slab(w, 0.12, "#B8C4D2", (-0.65 + w / 2, y), 0.04) for w, y in ((0.8, 0.75), (1.2, 0.45))],
            arc(0.32, 0, m.PI, "#33415A", 13, (0, -0.2)), slab(1.05, 0.8, "#E23B2A", (0, -0.6), 0.1), *dots([(0, -0.52)], 0.12, "#FFFFFF"), slab(0.1, 0.28, "#FFFFFF", (0, -0.68), 0.02)]


def hard_disk():
    return [slab(1.9, 2.5, "#33415A", round_=0.15), slab(1.65, 2.25, "#A9B8CA", (0, 0), 0.1), flat(m.Circle(0.75), "#EEF3F8").move_to([0, 0.3, 0]), flat(m.Circle(0.22), "#33415A").move_to([0, 0.3, 0]), line([(0.6, -0.8), (0.2, 0.05)], "#2553D8", 11), *dots([(0.6, -0.8)], 0.15, "#2553D8"), *dots([(-0.6, -0.9)], 0.09, "#2E9E5B")]


def network_cable():
    end = lambda k: [slab(0.55, 0.5, "#A6DCF2", (1.15 * k, 0.45 * k), 0.05), slab(0.3, 0.3, "#33415A", (0.78 * k, 0.45 * k), 0.03), *[slab(0.12, 0.04, "#D99A2B", (1.33 * k, 0.45 * k + y), 0.0) for y in (-0.15, -0.05, 0.05, 0.15)]]
    return [m.CubicBezier(np.array([-0.7, -0.45, 0]), np.array([0.7, -0.75, 0]), np.array([-0.7, 0.75, 0]), np.array([0.7, 0.45, 0])).set_stroke("#2553D8", 13).set_fill(opacity=0), *end(-1), *end(1)]


def medal_of(light, dark, count):
    ribbon = [poly([(-0.75, 1.2), (-0.3, 1.2), (0.2, 0.2), (-0.2, 0.2)], "#2553D8"), poly([(0.75, 1.2), (0.3, 1.2), (-0.2, 0.2), (0.2, 0.2)], "#E23B2A")]
    return [*ribbon, flat(m.Circle(0.82), dark).move_to([0, -0.4, 0]), flat(m.Circle(0.66), light).move_to([0, -0.4, 0]), *[slab(0.13, 0.6, dark, ((k - (count - 1) / 2) * 0.24, -0.4), 0.02) for k in range(count)]]


def gold_medal(): return medal_of("#FFD54A", "#D9971E", 1)


def silver_medal(): return medal_of("#E6ECF3", "#8793A3", 2)


def bronze_medal(): return medal_of("#E0A070", "#94552B", 3)


def silver_coin():
    return [flat(m.Circle(1.1), "#8793A3"), flat(m.Circle(0.92), "#E6ECF3"), slab(0.62, 0.62, "#A9B8CA", round_=0.02), slab(0.24, 0.24, "#E6ECF3", round_=0.01)]


def tile(x, colour): return slab(0.86, 1.0, colour, (x, 0), 0.1)


def letters():
    a = [line([(-1.22, -0.3), (-0.98, 0.32), (-0.74, -0.3)], "#FFFFFF", 9), line([(-1.12, -0.1), (-0.84, -0.1)], "#FFFFFF", 7)]
    b = [line([(-0.16, -0.3), (-0.16, 0.32)], "#FFFFFF", 9), arc(0.15, -m.PI / 2, m.PI, "#FFFFFF", 9, (-0.02, 0.17)), arc(0.16, -m.PI / 2, m.PI, "#FFFFFF", 9, (-0.0, -0.14)), *[line([(-0.16, y), (0.0, y)], "#FFFFFF", 9) for y in (0.32, 0.02, -0.3)]]
    return [tile(-0.98, "#2553D8"), tile(0, "#E23B2A"), tile(0.98, "#2E9E5B"), *a, *b, arc(0.3, 0.8, m.TAU - 1.6, "#FFFFFF", 9, (1.0, 0.01))]


def numbers():
    two = [arc(0.19, -0.5, m.PI + 0.5, "#FFFFFF", 9, (0, 0.13)), line([(0.167, 0.04), (-0.2, -0.3), (0.22, -0.3)], "#FFFFFF", 9)]
    three = [arc(0.16, -m.PI / 2, m.PI + 0.6, "#FFFFFF", 9, (0.98, 0.16)), arc(0.16, -m.PI / 2 - 0.6, m.PI + 0.6, "#FFFFFF", 9, (0.98, -0.15))]
    return [tile(-0.98, "#2553D8"), tile(0, "#E23B2A"), tile(0.98, "#2E9E5B"), line([(-1.12, 0.18), (-0.96, 0.32), (-0.96, -0.32)], "#FFFFFF", 9), *two, *three]


def cycle():
    out = []
    for k, colour in enumerate(("#2553D8", "#2E9E5B", "#F48A1D")):
        turn = k * m.TAU / 3; tip = poly([(0.0, 0.34), (0.42, 0.0), (0.0, -0.34)], colour).rotate(turn - 0.1 - m.PI / 2 + 0.15, about_point=ORIGIN).shift(0.95 * np.array([np.cos(turn), np.sin(turn), 0]))
        out += [arc(0.95, turn + 0.15, m.TAU / 3 - 0.65, colour, 20), tip]
    return out


def spiral():
    curve = lambda width, colour: m.VMobject().set_points_smoothly([np.array([(0.08 + 0.085 * k) * np.cos(0.7 * k), 0.8 * (0.08 + 0.085 * k) * np.sin(0.7 * k), 0.0]) for k in range(15)]).set_stroke(colour, width).set_fill(opacity=0)
    return [curve(22, "#2553D8"), curve(10, "#5BC8F5")]


def steam():
    wave = lambda x, h: m.VMobject().set_points_smoothly([np.array([x + 0.16 * (-1) ** k, -h + h * 0.4 * k, 0.0]) for k in range(6)]).set_stroke("#B8C9DB", 19).set_fill(opacity=0)
    return [wave(-0.7, 0.8), wave(0, 1.05), wave(0.7, 0.8)]


def pot_lid():
    return [flat(m.Circle(0.2), "#33415A").move_to([0, 0.62, 0]), flat(m.Sector(radius=1.25, start_angle=0, angle=m.PI), "#8FA0B8").stretch(0.5, 1, about_point=ORIGIN).shift(DOWN * 0.15), slab(2.8, 0.2, "#5C6B80", (0, -0.2), 0.06), poly([(-0.85, 0.1), (-0.6, 0.27), (-0.45, 0.27), (-0.7, 0.05)], "#D5DEE8")]


def podium():
    bar = lambda x, h, c, n: [slab(0.9, h, c, (x, -1.0 + h / 2), 0.02), *[slab(0.1, 0.34, "#FFFFFF", (x + (k - (n - 1) / 2) * 0.2, -1.0 + h - 0.32), 0.01) for k in range(n)]]
    return [*bar(-0.92, 1.2, "#8793A3", 2), *bar(0.92, 0.85, "#B4703C", 3), *bar(0, 1.7, "#F5B82E", 1)]


def eye_wash_station():
    jet = lambda k: arc(0.42, 0 if k < 0 else m.PI, m.PI * 0.8 * -k * -1 if k < 0 else -m.PI * 0.8, "#5BC8F5", 9, (0.45 * k + 0.0, 0.35))
    return [slab(0.24, 1.3, "#5C6B80", (0, -0.75), 0.02), slab(0.95, 0.14, "#33415A", (0, -1.35), 0.04), flat(m.Sector(radius=1.05, start_angle=m.PI, angle=m.PI), "#2E9E5B").stretch(0.55, 1, about_point=ORIGIN).shift(UP * 0.25), slab(2.2, 0.16, "#1F7A45", (0, 0.27), 0.05), jet(-1), jet(1), flat(m.Ellipse(width=0.9, height=0.5), "#FFFFFF").move_to([0, 1.15, 0]).set_stroke("#33415A", 5), *dots([(0, 1.15)], 0.17, "#2553D8")]


def pointed(angle):
    """The same arrow, the other way."""
    return [x.rotate(angle, about_point=ORIGIN) for x in arrow()]


def left_arrow(): return pointed(m.PI)


def up_arrow(): return pointed(m.PI / 2)


def down_arrow(): return pointed(-m.PI / 2)


def diagonal_arrow(): return pointed(m.PI / 5)


def times_sign(): return [slab(2.3, 0.5, "#E23B2A", round_=0.1).rotate(a) for a in (m.PI / 4, -m.PI / 4)]


def equals_sign(): return [slab(2.0, 0.48, "#2553D8", (0, y), 0.1) for y in (-0.42, 0.42)]


def stool():
    leg = lambda x: poly([(0.55 * x - 0.09, 0.6), (0.55 * x + 0.09, 0.6), (0.85 * x + 0.09, -1), (0.85 * x - 0.09, -1)], "#8A5526")
    return [leg(-1), leg(1), slab(1.35, 0.14, "#A96B33", (0, -0.35), 0.02), slab(1.7, 0.3, "#C98645", (0, 0.7), 0.1)]


def watering_can():
    drops = [flat(m.Ellipse(width=0.13, height=0.24), "#3F9FEA").move_to([x, y, 0]) for x, y in ((-1.62, 0.1), (-1.42, -0.2), (-1.78, -0.35))]
    return [arc(0.62, -m.PI / 2, m.PI, "#1F7A45", 14, (0.62, 0.0)), poly([(-0.5, -0.45), (-0.5, -0.05), (-1.4, 0.72), (-1.58, 0.52)], "#1F7A45"), poly([(-1.78, 0.5), (-1.3, 0.92), (-1.22, 0.78), (-1.66, 0.36)], "#8FA0B8"), poly([(-0.6, 0.6), (0.6, 0.6), (0.72, -0.9), (-0.72, -0.9)], "#2E9E5B"), slab(1.36, 0.18, "#1F7A45", (0, 0.6), 0.05), *drops]


def pipette():
    parts = [flat(m.Ellipse(width=0.62, height=0.85), "#E23B2A").move_to([0, 0.95, 0]), slab(0.66, 0.18, "#33415A", (0, 0.5), 0.05), slab(0.36, 1.0, "#C9E9FF", (0, -0.05), 0.03), slab(0.36, 0.55, "#F5B82E", (0, -0.28), 0.03), poly([(-0.18, -0.5), (0.18, -0.5), (0.05, -1.0), (-0.05, -1.0)], "#F5B82E"), flat(m.Ellipse(width=0.2, height=0.32), "#F5B82E").move_to([0, -1.28, 0])]
    return parts


OWN = {"stack of coins": coins, "solar panel": solar_panel, "blood vessel": blood_vessel, "samosa": samosa} | {x.__name__.replace("_", " "): x for x in (glass, pizza, leaf, cell, road, bottle, beaker, table, shelf, blackboard, spring, pendulum, tap, weight, switch, fan, pulley, ramp, cupboard, fridge, soil, seed, calculator, virus, flask, bag, bridge, wall, lake, river, straw, ball, sugar, sack, chip, server, code, pipe, canal, laddu, coal, molecule, forest, stall, spices, stove, wire, cloth, gold,
    fingerprint, memory_chip, network, mouse_pointer, web_link, web_page, error_message, deleted_folder, barrier_tape, unplugged_cable, binary_code, hash_code, photo, arrow, sand, farm_field, river_bank, blank_book, computer_switched_off, power_button, data_table, sun_rays, chat_message, database,
    locked_file, hard_disk, network_cable, gold_medal, silver_medal, bronze_medal, silver_coin, letters, numbers, cycle, spiral, steam, pot_lid, podium, eye_wash_station, left_arrow, up_arrow, down_arrow, diagonal_arrow, times_sign, equals_sign, stool, watering_can, pipette)}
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


# --- names that models write again and again although Manim has none of them -------------------------------------------------
HUES = {"BROWN": "#8B5A2B", "LIGHT_BROWN": "#B9855A", "DARK_GREEN": "#1E6B3A", "BRIGHT_YELLOW": "YELLOW_A", "BRIGHT_RED": "RED", "BRIGHT_GREEN": "GREEN_A", "BRIGHT_BLUE": "BLUE_B", "LIGHT_GREEN": "GREEN_A", "LIGHT_BLUE": "BLUE_B",
        "LIGHT_YELLOW": "YELLOW_A", "LIGHT_RED": "RED_A", "LIGHT_PURPLE": "PURPLE_A", "LIGHT_ORANGE": "#FFC88A", "DARK_RED": "RED_E", "DARK_YELLOW": "YELLOW_E", "DARK_PURPLE": "PURPLE_E", "DARK_ORANGE": "#C96A1B"}  # names of Manim follow the look of the video


def colour_of(name: str):
    """A colour for BROWN, LIGHT_GREEN or TAN_A. None if it is no colour."""
    from manim.utils.color import SVGNAMES, X11

    for x in (name, re.sub(r"_?[A-E0-9]$", "", name), re.sub(r"^(\w+)_(LIGHT|DARK|BRIGHT)$", r"\2_\1", name)):
        if x in HUES:
            return getattr(m, HUES[x]) if not HUES[x].startswith("#") else m.ManimColor(HUES[x])
        for table in (m, SVGNAMES, X11):
            for y in (x, x.replace("_", "")):
                if isinstance(getattr(table, y, None), m.ManimColor):
                    return getattr(table, y)
    return None


STYLES = ("color", "fill_color", "fill_opacity", "stroke_color", "stroke_width")


class X(m.VGroup):
    """A cross, alone or over a thing."""

    def __init__(self, over=None, *_, color=m.RED, stroke_width=8, shape=None, **__):
        a, b = m.Line([-0.5, -0.5, 0], [0.5, 0.5, 0]), m.Line([-0.5, 0.5, 0], [0.5, -0.5, 0])
        super().__init__(a, b)
        self.set_stroke(color, stroke_width)
        over = over if isinstance(over, m.Mobject) else shape
        if isinstance(over, m.Mobject) and over.family_members_with_points():
            self.scale_to_fit_height(max(0.4, min(over.height, over.width) * 0.9 or 0.4)).move_to(over)


class LabeledBox(m.VGroup):
    """Words in a box. If a thing and words are given, the words stand under the thing."""

    def __init__(self, *given, label=None, width=None, height=None, buff=0.25, font_size=32, **options):
        words = next((x for x in (*given, label) if isinstance(x, (str, m.Text)) and str(getattr(x, "text", x)).strip()), None)
        thing = next((x for x in given if isinstance(x, m.Mobject) and x is not words and x.family_members_with_points()), None)
        text = m.Text(words, font_size=font_size) if isinstance(words, str) else words
        if thing is not None:
            super().__init__(thing, *([text.next_to(thing, DOWN, buff=buff)] if text is not None else []))
            return
        inner = text if text is not None else m.VGroup()
        box = m.Rectangle(width=width or max(1.6, inner.width + 2 * buff), height=height or max(0.9, inner.height + 2 * buff), **{k: v for k, v in options.items() if k in STYLES})
        super().__init__(box, *([text.move_to(box)] if text is not None else []))


def turned(thing, *_, about_point=None, run_time=1, rate_func=m.linear, **__):
    return m.Rotate(thing, angle=m.TAU, about_point=about_point, run_time=run_time, rate_func=rate_func)


KNOWN_HELP = {"X": X, "XShape": X, "XMark": X, "CrossMark": X, "LabeledBox": LabeledBox, "LabeledRectangle": LabeledBox, "LabelledBox": LabeledBox, "TextBox": LabeledBox, "LabeledIcon": LabeledBox, "Spin": turned, "GrowText": m.Write}


def missing_names(code: str) -> dict:
    """Help for names that a scene reads, but that neither it nor Manim defines."""
    tree = ast.parse(code)
    names = [n for n in ast.walk(tree) if isinstance(n, ast.Name)]
    made = {n.id for n in names if not isinstance(n.ctx, ast.Load)} | {n.arg for n in ast.walk(tree) if isinstance(n, ast.arg)} | {n.name for n in ast.walk(tree) if isinstance(n, (ast.ClassDef, ast.FunctionDef))}
    wanted = {n.id for n in names if isinstance(n.ctx, ast.Load) and n.id not in made and not hasattr(m, n.id) and not hasattr(builtins, n.id)}
    found = {x: KNOWN_HELP.get(x) or (colour_of(x) if x.isupper() and len(x) > 2 else None) for x in wanted}
    return {x: y for x, y in found.items() if y is not None}


def add_to(space: dict, code: str) -> None:
    """Call this before the scene's code runs in space."""
    try:
        from . import board, kit
    except ImportError:
        import board, kit
    space.update(kit.NAMES | board.NAMES, Icon=Icon, icon=icon)
    space.update({name: answer(name) for name in unknown_things(code)})
    space.update(missing_names(code))
