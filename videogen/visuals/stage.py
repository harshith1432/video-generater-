"""One lesson step on screen: a painted picture layer with Manim text and lines on top.

Everything is a function of time. A template says when things appear, using the
cue times that come from the finished narration, so pictures and voice cannot
drift apart.
"""

import tempfile
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

import cv2
import manim as m
import manimpango
import numpy as np

from videogen import theme as looks
from videogen.visuals.backdrop import backdrop
from videogen.visuals.labels import label
from videogen.visuals.raster import Bodies, Canvas, picture

WHITE, YELLOW, BLUE = "#F6F2E8", "#FFD25A", "#86C8FF"
CORAL, GREEN, MUTED, PATH = "#FF7D6E", "#7FE3AC", "#A9B4D6", "#C6A2FF"
FADE = 0.3
HOLD = 1.5  # seconds a zoom stays close, at least

HEADING_PLAIN, BODY_PLAIN = "VG Baloo", "VG Noto"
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
    load_fonts()


def load_fonts() -> None:
    """Load the added fonts once per program, not again for every text.

    On Windows, manimpango gives all added fonts to Pango before every text. Pango then reads every font of the PC again and
    keeps the old ones in memory: on one PC, 150 MB and 6 seconds for each text. Pango remembers the fonts after the first
    text, so they can leave manimpango's list. Linux adds them in another way and does not have this problem.
    """
    added = {font for font in manimpango.registered_fonts if font.type == "win32"}
    if added:
        m.Text("a")
        manimpango.registered_fonts.difference_update(added)
        names = {HEADING_PLAIN, BODY_PLAIN, *HEADING.values(), *BODY.values()}
        m.Text.font_list().extend(names)  # Manim keeps this list, and looks in it before it uses a font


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
        self.theme = looks.get(self.only_theme or step.get("theme", "night_sky"))
        self.sky, self.bodies = backdrop(self.canvas, self.theme), Bodies(self.canvas)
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
        self.places: dict[str, tuple[float, float, float, float]] = {}  # cue -> x, y, width, height of what changes
        self.setup()
        self.shots = plan_shots(step, self.places, self.theme)
        if step["not_to_scale"] and self.uses_scale:
            note = self.text(label("not_to_scale", self.language), 20, MUTED)
            self.show(note.to_corner(m.DL, buff=0.35), 0.0, "fade")

    uses_scale = False
    only_theme: str | None = None  # pictures of space need the night sky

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

    def text(
        self, words: str, size: float, color: str | None = None, heading: bool = False, width: float | None = None, left=False
    ):
        color = color or self.theme.text
        fonts, plain = (HEADING, HEADING_PLAIN) if heading else (BODY, BODY_PLAIN)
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
        """Bring a drawing in at a time, normally that of a word. It starts early, so it is half there when the word starts."""
        at = max(0.0, at - run / 2) if how != "pop" else at
        self.items.append(Item(mob, at, how, until, run, pulse, move, zoom))
        return mob

    def asset(self, name: str, width: float) -> np.ndarray:
        return picture(Path(self.step["assets"]) / name, round(width * self.canvas.unit))

    # Frames

    def frame(self, t: float) -> np.ndarray:
        on = self.fade(t)
        self.sky.paint(self.canvas, self.step["start"] + t)
        self.paint(self.canvas, t, on)
        x, y, scale = self.view(t)
        self.camera.pixel_array = self.look(self.canvas.finish(), x, y, scale)
        mobs = [mob for make in self.live for mob in make(t)] if on > 0.003 else []
        for mob in mobs:
            for part in mob.family_members_with_points():
                part.set_stroke(opacity=part.get_stroke_opacity() * on, family=False)
                part.set_fill(opacity=part.get_fill_opacity() * on, family=False)
        mobs += [item.mob for item in self.items if item.update(t, on)]
        self.camera.capture_mobjects(mobs)
        made = self.camera.pixel_array[..., :3].copy()
        return self.dim(made, scale) if scale > 1.001 else made

    def view(self, t: float) -> tuple[float, float, float]:
        """Where the camera looks and how close it is."""
        for shot in self.shots:
            near = ease(t, shot["start"], shot["in"]) * (1 - ease(t, shot["leave"], shot["out"]))
            if near > 0:
                return shot["x"] * near, shot["y"] * near, 1 + (shot["scale"] - 1) * near
        return 0.0, 0.0, 1.0

    def look(self, pixels: np.ndarray, x: float, y: float, scale: float) -> np.ndarray:
        """Zoom the painted layer, and tell Manim to draw the text and lines the same way, so they stay sharp."""
        now = (round(x, 4), round(y, 4), round(scale, 4))
        if now != self.looking:
            self.looking = now
            self.camera.frame_width = 8.0 * self.canvas.width / self.canvas.height / scale
            self.camera.frame_height = 8.0 / scale
            self.camera.frame_center = np.array([x, y, 0.0])
            self.camera.pixel_array_to_cairo_context.clear()  # Manim keeps the old view in here
        if scale > 1.001:
            cx, cy = self.canvas.place(x, y)
            move = np.float32([[scale, 0, self.canvas.width / 2 - cx * scale], [0, scale, self.canvas.height / 2 - cy * scale]])
            size = (self.canvas.width, self.canvas.height)
            np.copyto(pixels, cv2.warpAffine(pixels, move, size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE))
        return pixels

    def dim(self, pixels: np.ndarray, scale: float) -> np.ndarray:
        """During a zoom the edges get a little darker, which keeps the eye in the middle."""
        if self.edges is None:
            across, down = np.meshgrid(np.linspace(-1, 1, self.canvas.width), np.linspace(-1, 1, self.canvas.height))
            self.edges = np.clip((np.hypot(across, down) - 0.72) / 0.6, 0, 1).astype(np.float32)[..., None].repeat(3, 2)
        near = min(1.0, (scale - 1) / (self.theme.zoom - 1))
        return cv2.multiply(pixels, 1 - self.edges * near * (1 - self.theme.dim) * 0.5, dtype=cv2.CV_8U)

    looking = (0.0, 0.0, 1.0)
    edges: np.ndarray | None = None

    def boxes(self, t: float) -> list[tuple[str, tuple[float, float, float, float]]]:
        """Where each visible text is, for the layout check."""
        found = []
        for item in self.items:
            if isinstance(item.mob, m.Text) and item.update(t, 1.0) and item.last[0] > 0.6:
                x, y = item.mob.get_center()[:2]
                w, h = item.mob.width / 2, item.mob.height / 2
                found.append((item.mob.original_text, (x - w, y - h, x + w, y + h)))
        return found


def plan_shots(step: dict, places: dict[str, tuple[float, float, float, float]], theme: looks.Theme) -> list[dict]:
    """Zooms that arrive as their word starts, stay long enough to look, and never show past the edge of the picture."""
    shots: list[dict] = []
    ready = FADE + 0.4  # first the whole picture, so nobody loses their place
    beats = [beat for beat in step.get("beats", []) if beat["cue"] in places]
    for index, beat in enumerate(beats):
        if not beat["zoom"]:
            continue
        x, y, wide, high = places[beat["cue"]]
        scale = min(theme.zoom, 0.86 * 14.2 / max(wide, 0.1), 0.86 * 8 / max(high, 0.1))
        if scale < 1.08:
            continue  # it already fills the picture
        start = max(ready, beat["time"] - theme.zoom_in)
        following = beats[index + 1]["time"] if index + 1 < len(beats) else step["duration"]
        end = step["duration"] - FADE
        leave = max(start + theme.zoom_in + HOLD, following - theme.zoom_out)
        if leave > end - theme.zoom_out:
            leave = step["duration"]  # stay close until the scene fades out
        if end < start + theme.zoom_in + 0.8:
            continue  # no time to look at it
        wide_room, high_room = 7.11 * (1 - 1 / scale), 4 * (1 - 1 / scale)
        shots.append(
            {
                "start": start, "in": theme.zoom_in, "leave": leave, "out": theme.zoom_out, "scale": scale,
                "x": min(max(x, -wide_room), wide_room), "y": min(max(y, -high_room), high_room),
            }
        )  # fmt: skip
        ready = leave + theme.zoom_out + 0.5
    return shots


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
