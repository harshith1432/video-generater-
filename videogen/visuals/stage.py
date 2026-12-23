"""One lesson step on screen: a painted picture layer with Manim text and lines on top.

Everything is a function of time. A template says when things appear, using the
cue times that come from the finished narration, so pictures and voice cannot
drift apart.
"""

import tempfile
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

import manim as m
import manimpango
import numpy as np

from videogen.visuals.labels import label
from videogen.visuals.raster import Bodies, Canvas, Sky, picture

WHITE, YELLOW, BLUE = "#F6F2E8", "#FFD25A", "#86C8FF"
CORAL, GREEN, MUTED, PATH = "#FF7D6E", "#7FE3AC", "#A9B4D6", "#C6A2FF"
FADE = 0.4

HEADING = {"kn": "VG Baloo Tamma"}
BODY = {"kn": "VG Noto Kannada"}
FONTS = Path(__file__).parent / "fonts"


def rgb(color: str) -> tuple[float, float, float]:
    return tuple(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))


@lru_cache(maxsize=1)
def prepare_manim() -> None:
    for font in sorted(FONTS.glob("*.ttf")):
        manimpango.register_font(str(font))
    m.config.media_dir = tempfile.mkdtemp(prefix="videogen_text_")
    m.config.verbosity = "ERROR"


def ease(t: float, start: float, run: float) -> float:
    """0 before the start, 1 after start + run, smooth in between."""
    x = min(1.0, max(0.0, (t - start) / max(run, 1e-3)))
    return x * x * x * (x * (x * 6 - 15) + 10)


def overshoot(x: float) -> float:
    return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2 if x > 0 else 0.0


class Item:
    """A Manim drawing with an entrance, an exit and optional movement."""

    def __init__(self, mob, at, how, until, run, pulse, move, zoom):
        self.mob, self.at, self.how, self.until, self.run = mob, at, how, until, run
        self.pulse, self.move, self.zoom = pulse, move, zoom
        self.parts = [
            (
                part,
                part.points.copy(),
                np.array(part.fill_rgbas),
                np.array(part.stroke_rgbas),
                np.array(part.background_stroke_rgbas),
            )
            for part in mob.family_members_with_points()
        ]
        self.middle = mob.get_center()
        self.last = None

    def pose(self, t: float, fade: float):
        come = ease(t, self.at, self.run)
        leave = 1 - ease(t, self.until, 0.35) if self.until is not None else 1.0
        opacity = come * leave * fade
        scale, dx, dy = 1.0, 0.0, 0.0
        if self.how == "rise":
            dy = -0.28 * (1 - come)
        elif self.how == "pop":
            opacity = ease(t, self.at, self.run * 0.45) * leave * fade
            scale = max(0.3, overshoot(min(1, max(0, (t - self.at) / self.run))))
        for beat in self.pulse:
            scale *= 1 + 0.13 * ease(t, beat - 0.06, 0.16) * (1 - ease(t, beat + 0.30, 0.45))
        if self.zoom:
            scale *= self.zoom(t)
        if self.move:
            x, y = self.move(t)
            dx, dy = dx + x - self.middle[0], dy + y - self.middle[1]
        return round(opacity, 4), round(scale, 5), round(dx, 5), round(dy, 5)

    def update(self, t: float, fade: float) -> bool:
        pose = self.pose(t, fade)
        if pose != self.last:
            self.last = pose
            opacity, scale, dx, dy = pose
            shift = np.array([dx, dy, 0])
            drawn = ease(t, self.at, self.run) if self.how == "draw" else 1
            for part, points, *paints in self.parts:
                part.points = (points - self.middle) * scale + self.middle + shift
                if drawn < 1 and len(points) >= 4:
                    whole = part.copy()
                    part.pointwise_become_partial(whole, 0, max(drawn, 0.001))
                for name, paint in zip(("fill_rgbas", "stroke_rgbas", "background_stroke_rgbas"), paints):
                    changed = paint.copy()
                    changed[:, 3] *= opacity if self.how != "draw" else fade * (drawn > 0)
                    setattr(part, name, changed)
        elif self.how == "draw":
            self.last = None
        return pose[0] > 0.002


class Stage:
    """Base of every template. `setup` places the drawings, `paint` paints the picture layer."""

    def __init__(self, step: dict, width: int, height: int):
        prepare_manim()
        self.step, self.language, self.params = step, step["language"], step["params"]
        self.length = step["duration"]
        self.canvas = Canvas(width, height)
        self.sky, self.bodies = Sky(self.canvas), Bodies(self.canvas)
        self.camera = m.Camera(
            pixel_width=width,
            pixel_height=height,
            frame_height=8.0,
            frame_width=8.0 * width / height,
            background_opacity=0,
        )
        self.items: list[Item] = []
        self.live: list[Callable[[float], list]] = []
        self.masks: dict[str, tuple] = {}
        self.setup()
        if step["not_to_scale"] and self.uses_scale:
            note = self.text(label("not_to_scale", self.language), 20, MUTED)
            self.show(note.to_corner(m.DL, buff=0.35), 0.0, "fade")

    uses_scale = False

    def setup(self) -> None: ...

    def paint(self, c: Canvas, t: float, on: float) -> None: ...

    # Times

    def cue(self, name: str, otherwise: float = 0.0) -> float:
        return self.step["cues"].get(name, otherwise)

    def stress_after(self, time: float, otherwise: float | None = None) -> float:
        """When the first stressed word at or after this time is spoken."""
        for word in self.step["stresses"]:
            if word["start"] >= time - 0.01:
                return word["start"]
        return time if otherwise is None else otherwise

    def last_stress(self) -> float:
        return self.step["stresses"][-1]["start"] if self.step["stresses"] else 0.0

    def beat(self, t: float) -> float:
        """Rises to 1 while a stressed word is spoken, then falls softly."""
        level = 0.0
        for word in self.step["stresses"]:
            level = max(level, ease(t, word["start"] - 0.08, 0.2) * (1 - ease(t, word["end"], 0.6)))
        return level

    def fade(self, t: float) -> float:
        return ease(t, 0, FADE) * (1 - ease(t, self.length - FADE, FADE))

    # Drawings

    def text(self, words: str, size: float, color: str = WHITE, heading: bool = False, width: float | None = None, left=False):
        fonts, plain = (HEADING, "VG Baloo") if heading else (BODY, "VG Noto")
        font = fonts.get(self.language, plain)

        def make(content: str):
            return m.Text(content, font=font, font_size=size, color=color, line_spacing=0.9 if "\n" in content else -1)

        made = make(words)
        pieces = words.split()
        if width and made.width > width:
            for count in range(2, len(pieces) + 1):
                made = make("\n".join(split_evenly(pieces, count)))
                if made.width <= width:
                    break
            else:
                made.scale_to_fit_width(width)
        return made if left else centre_lines(made)

    def show(self, mob, at=0.0, how="rise", until=None, run=0.5, pulse=(), move=None, zoom=None):
        self.items.append(Item(mob, at, how, until, run, pulse, move, zoom))
        return mob

    def asset(self, name: str, width: float) -> np.ndarray:
        return picture(Path(self.step["assets"]) / name, round(width * self.canvas.unit))

    # Frames

    def frame(self, t: float) -> np.ndarray:
        on = self.fade(t)
        self.sky.paint(self.canvas, self.step["start"] + t)
        self.paint(self.canvas, t, on)
        self.camera.pixel_array = self.canvas.finish()
        mobs = [mob for make in self.live for mob in make(t)] if on > 0.003 else []
        for mob in mobs:
            for part in mob.family_members_with_points():
                part.set_stroke(opacity=part.get_stroke_opacity() * on, family=False)
                part.set_fill(opacity=part.get_fill_opacity() * on, family=False)
        mobs += [item.mob for item in self.items if item.update(t, on)]
        self.camera.capture_mobjects(mobs)
        return self.camera.pixel_array[..., :3].copy()

    def boxes(self, t: float) -> list[tuple[str, tuple[float, float, float, float]]]:
        """Where each visible text is, for the layout check."""
        found = []
        for item in self.items:
            if isinstance(item.mob, m.Text) and item.update(t, 1.0) and item.last[0] > 0.6:
                x, y = item.mob.get_center()[:2]
                w, h = item.mob.width / 2, item.mob.height / 2
                found.append((item.mob.original_text, (x - w, y - h, x + w, y + h)))
        return found


def centre_lines(text):
    """Pango puts every line at the left. Move each line to the middle."""
    rows: list[list] = []
    for glyph in text.submobjects:
        if not len(glyph.points):
            continue
        new_row = (
            rows and glyph.get_left()[0] < rows[-1][-1].get_left()[0] - 0.3 * text.width and glyph.get_y() < rows[-1][0].get_y()
        )
        if not rows or new_row:
            rows.append([])
        rows[-1].append(glyph)
    middle = text.get_x()
    for row in rows if len(rows) > 1 else []:
        shift = middle - (min(g.get_left()[0] for g in row) + max(g.get_right()[0] for g in row)) / 2
        for glyph in row:
            glyph.shift([shift, 0, 0])
    return text


def split_evenly(words: list[str], count: int) -> list[str]:
    """Split words into this many lines of about the same length."""
    total = sum(map(len, words)) + len(words) - 1
    lines, line = [], []
    for index, word in enumerate(words):
        line.append(word)
        left = count - len(lines) - 1
        if left and (len(" ".join(line)) >= total / count - len(word) / 3 or len(words) - index - 1 <= left):
            lines.append(" ".join(line))
            line = []
    return lines + [" ".join(line)] if line else lines
