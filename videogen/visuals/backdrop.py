"""The background of a themed scene: a soft colour change and a faint pattern that stays at the edges.

Research on decoration in lessons is clear that it must not compete with the
explanation, so the pattern is weak, slow, and gone in the middle of the picture.
"""

import cv2
import numpy as np

from videogen.theme import Theme, channels
from videogen.visuals.raster import Canvas, Sky


def backdrop(canvas: Canvas, theme: Theme):
    return Sky(canvas) if theme.motif == "stars" else Backdrop(canvas, theme)


class Backdrop:
    def __init__(self, canvas: Canvas, theme: Theme):
        h, w = canvas.height, canvas.width
        across, down = np.meshgrid(np.linspace(-1, 1, w, dtype=np.float32), np.linspace(-1, 1, h, dtype=np.float32))
        if theme.angle == "radial":
            along = np.clip(np.hypot(across, down) / 1.41, 0, 1)
        else:
            turn = np.radians(theme.angle)
            along = across * np.cos(turn) + down * np.sin(turn)
            along = (along - along.min()) / (along.max() - along.min())
        first, last = (np.float32(channels(color)) for color in (theme.background[0], theme.background[-1]))
        self.base = first + (last - first) * along[..., None]
        mask = np.zeros((h, w), np.uint8)
        PATTERNS[theme.motif](mask, canvas)
        edge = np.clip((np.maximum(np.abs(across), np.abs(down)) - 0.55) / 0.45, 0, 1) ** 1.2
        if theme.motif in ("grid", "dots"):
            edge = 0.45 + 0.55 * edge  # a regular pattern looks broken when it stops
        soft = (mask.astype(np.float32) / 255 * edge * theme.motif_opacity * 1.6)[..., None]
        self.base += (np.float32(channels(theme.motif_color)) - self.base) * soft

    def paint(self, canvas: Canvas, clock: float) -> None:
        np.copyto(canvas.pixels, self.base)


def _spot(canvas: Canvas, x: float, y: float) -> tuple[int, int]:
    px, py = canvas.place(x, y)
    return round(px), round(py)


def _curve(mask, canvas, points, width=0.04):
    spots = np.int32([_spot(canvas, x, y) for x, y in points])
    cv2.polylines(mask, [spots], False, 255, max(1, round(width * canvas.unit)), cv2.LINE_AA)


def _grid(mask, canvas):
    for x in np.arange(-7, 7.6, 0.5):
        _curve(mask, canvas, [(x, -4.1), (x, 4.1)], 0.015)
    for y in np.arange(-4, 4.1, 0.5):
        _curve(mask, canvas, [(-7.3, y), (7.3, y)], 0.015)


def _dots(mask, canvas):
    for x in np.arange(-7, 7.1, 0.5):
        for y in np.arange(-3.75, 4, 0.5):
            cv2.circle(mask, _spot(canvas, x, y), max(1, round(0.028 * canvas.unit)), 255, -1, cv2.LINE_AA)


def _hexagons(mask, canvas):
    turns = np.radians(np.arange(0, 361, 60) + 30)
    for row, y in enumerate(np.arange(-4.4, 4.9, 0.9)):
        for x in np.arange(-7.4, 7.9, 1.04) + (row % 2) * 0.52:
            _curve(mask, canvas, [(x + 0.6 * np.cos(a), y + 0.6 * np.sin(a)) for a in turns], 0.03)


def _leaves(mask, canvas):
    for x0, y0, lean in ((-7.3, -4.2, 38), (7.3, 4.2, 218), (-7.3, 4.2, -38), (7.3, -4.2, 142)):
        a = np.radians(lean)
        stem = [(x0 + s * np.cos(a), y0 + s * np.sin(a) + 0.25 * np.sin(s)) for s in np.linspace(0, 4.4, 30)]
        _curve(mask, canvas, stem, 0.07)
        for x, y in stem[5:-2:4]:
            for side in (-1, 1):
                b = a + side * 0.85
                _curve(
                    mask,
                    canvas,
                    [(x + s * np.cos(b - side * s * 0.25), y + s * np.sin(b - side * s * 0.25)) for s in np.linspace(0, 1.2, 12)],
                    0.045,
                )


def _contours(mask, canvas):
    for x0, y0 in ((-6.6, 3.4), (6.7, -3.2)):
        for level in range(1, 8):
            turn = np.linspace(0, 2 * np.pi, 90)
            radius = level * 0.48 * (1 + 0.13 * np.sin(3 * turn + level * 0.35) + 0.08 * np.cos(5 * turn))
            _curve(mask, canvas, list(zip(x0 + radius * np.cos(turn), y0 + 0.8 * radius * np.sin(turn))), 0.03)


def _ribbon(mask, canvas):
    x = np.linspace(-7.4, 7.4, 160)
    for shift in np.linspace(0, 0.7, 6):
        _curve(mask, canvas, list(zip(x, 3.1 + shift + 0.45 * np.sin(x * 0.7 + shift))), 0.035)
        _curve(mask, canvas, list(zip(x, -3.7 + shift + 0.45 * np.sin(x * 0.7 + 2 + shift))), 0.035)


def _field(mask, canvas):
    turn = np.linspace(-1.35, 1.35, 60)
    for side in (-1, 1):
        for size in np.linspace(0.9, 4.2, 7):
            _curve(mask, canvas, list(zip(side * (7.8 - size * np.cos(turn)), size * 1.25 * np.sin(turn))), 0.045)


def _hills(mask, canvas):
    x = np.linspace(-7.4, 7.4, 120)
    for height, speed, shade in ((-2.9, 0.55, 110), (-3.35, 0.8, 190)):
        ridge = height + 0.35 * np.sin(x * speed + height) + 0.15 * np.sin(x * speed * 2.3)
        spots = np.int32([_spot(canvas, a, b) for a, b in [(-7.4, -4.2), *zip(x, ridge), (7.4, -4.2)]])
        cv2.fillPoly(mask, [spots], shade, cv2.LINE_AA)
    for x0, y0 in ((-5.4, 3.4), (4.9, 3.55)):
        for dx, r in ((-0.55, 0.32), (0, 0.48), (0.55, 0.34)):
            cv2.circle(mask, _spot(canvas, x0 + dx, y0), round(r * canvas.unit), 160, -1, cv2.LINE_AA)


def _blobs(mask, canvas):
    for x, y, r in ((-6.9, 3.6, 1.5), (6.8, 3.7, 1.2), (-6.7, -3.7, 1.1), (6.9, -3.5, 1.7), (-3.4, 4.3, 0.7), (3.2, -4.3, 0.7)):
        cv2.circle(mask, _spot(canvas, x, y), round(r * canvas.unit), 200, -1, cv2.LINE_AA)


def _plain(mask, canvas):
    """One clean colour, for scenes that are told with large flat shapes."""


PATTERNS = {
    "plain": _plain,
    "grid": _grid, "dots": _dots, "hexagons": _hexagons, "leaves": _leaves, "contours": _contours,
    "ribbon": _ribbon, "field": _field, "hills": _hills, "blobs": _blobs,
}  # fmt: skip
