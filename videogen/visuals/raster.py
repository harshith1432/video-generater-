"""The picture layer under the drawings: sky, Moon, Earth, Sun and Blender pictures.

Places use the same units as Manim: the frame is 8 units high, (0, 0) is the
middle and y points up. Colours are floats from 0 to 1.
"""

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).parent
UNITS_HIGH = 8.0


def _load(path: Path) -> np.ndarray:
    # cv2.imread cannot open paths with some letters on Windows, so read the bytes first.
    picture = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
    if picture is None:
        raise RuntimeError(f"This picture cannot be read: {path}")
    if picture.dtype == np.uint16:
        picture = (picture >> 8).astype(np.uint8)
    if picture.ndim == 3:
        picture = picture[..., [2, 1, 0, 3][: picture.shape[2]]]
    return picture.astype(np.float32) / 255


@lru_cache(maxsize=4)
def picture(path: Path, width: int) -> np.ndarray:
    full = _load(path)
    return cv2.resize(full, (width, round(full.shape[0] * width / full.shape[1])), interpolation=cv2.INTER_AREA)


class Canvas:
    """One video frame being painted."""

    def __init__(self, width: int, height: int):
        self.width, self.height = width, height
        self.unit = height / UNITS_HIGH
        self.pixels = np.zeros((height, width, 3), np.float32)
        self._out = np.empty((height, width, 4), np.uint8)
        self._noise = np.random.default_rng(1).uniform(-0.5, 0.5, (height, width, 1)).repeat(3, 2).astype(np.float32)
        self._scaled = np.empty_like(self.pixels)

    def place(self, x: float, y: float) -> tuple[float, float]:
        return self.width / 2 + x * self.unit, self.height / 2 - y * self.unit

    def _window(self, x: float, y: float, w: int, h: int):
        """The part of the frame a w by h picture centred on (x, y) covers, and its sub-pixel offset."""
        cx, cy = self.place(x, y)
        left, top = cx - w / 2, cy - h / 2
        x0, y0 = int(np.floor(left)), int(np.floor(top))
        a, b = max(0, x0), max(0, y0)
        c, d = min(self.width, x0 + w + 1), min(self.height, y0 + h + 1)
        if a >= c or b >= d:
            return None
        return (slice(b, d), slice(a, c)), (c - a, d - b), (left - a, top - b)

    def _moved(self, sprite: np.ndarray, size: tuple[int, int], offset: tuple[float, float]) -> np.ndarray:
        matrix = np.float32([[1, 0, offset[0]], [0, 1, offset[1]]])
        return cv2.warpAffine(sprite, matrix, size, flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))

    def paste(self, sprite: np.ndarray, x: float, y: float, opacity: float = 1.0) -> None:
        """Put a picture (colour already multiplied by its alpha) on the frame."""
        found = self._window(x, y, sprite.shape[1], sprite.shape[0]) if opacity > 0.003 else None
        if found:
            part, size, offset = found
            moved = self._moved(sprite, size, offset) * opacity
            self.pixels[part] = self.pixels[part] * (1 - moved[..., 3:]) + moved[..., :3]

    def glow(self, x: float, y: float, radius: float, color, strength: float, falloff: float = 2.0) -> None:
        """Add soft light that fades to nothing at the radius."""
        if strength <= 0.003:
            return
        size = max(8, int(2 * radius * self.unit))
        found = self._window(x, y, size, size)
        if found:
            part, wanted, offset = found
            light = self._moved(_glow(size, falloff), wanted, offset)
            self.pixels[part] += light[..., None] * np.float32(color) * strength

    def fill(self, mask: np.ndarray, color, opacity: float = 1.0) -> None:
        """Paint a colour through a mask made by `shape` or `card`."""
        if opacity > 0.003:
            part, soft = mask
            soft = soft * opacity
            under = self.pixels[part]
            under += (np.float32(color) - under) * soft

    def _cut(self, mask: np.ndarray):
        rows, columns = np.flatnonzero(mask.any(1)), np.flatnonzero(mask.any(0))
        part = slice(rows[0], rows[-1] + 1), slice(columns[0], columns[-1] + 1)
        return part, mask[part][..., None].astype(np.float32) / 255

    def shape(self, points, blur: float = 0.0, line: float = 0.0):
        """A mask of a filled outline, or of a line when `line` gives its width."""
        mask = np.zeros((self.height, self.width), np.uint8)
        spots = np.int32([[round(c * 16) for c in self.place(x, y)] for x, y in points])
        if line:
            cv2.polylines(mask, [spots], False, 255, max(1, round(line * self.unit)), cv2.LINE_AA, 4)
        else:
            cv2.fillPoly(mask, [spots], 255, cv2.LINE_AA, 4)
        if blur:
            mask = cv2.GaussianBlur(mask, (0, 0), blur * self.unit)
        return self._cut(mask)

    def card(self, x: float, y: float, w: float, h: float, corner: float = 0.25):
        turns = [(1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)]
        points = []
        for sx, sy, start in turns:
            for a in np.radians(np.linspace(start, start + 90, 12)):
                points.append((x + sx * (w / 2 - corner) + corner * np.cos(a), y + sy * (h / 2 - corner) + corner * np.sin(a)))
        return self.shape(points)

    def ring(self, x, y, radius, width, color, opacity=1.0, start=0.0, sweep=360.0) -> None:
        """A circle line, or the part of it that starts at an angle and sweeps anticlockwise."""
        size = int(2 * (radius + width) * self.unit) + 4
        found = self._window(x, y, size, size) if opacity > 0.003 and sweep > 0 else None
        if found is None:
            return
        part, _, _ = found
        cx, cy = self.place(x, y)
        across = np.arange(part[1].start, part[1].stop, dtype=np.float32)[None] + 0.5 - cx
        down = cy - np.arange(part[0].start, part[0].stop, dtype=np.float32)[:, None] - 0.5
        line = np.clip(width * self.unit / 2 + 0.5 - np.abs(np.hypot(across, down) - radius * self.unit), 0, 1)
        if sweep < 360:
            angle = (np.degrees(np.arctan2(down, across)) - start) % 360
            line *= np.clip((sweep - angle) * radius * self.unit * 0.01745 + 0.5, 0, 1)
        self.fill((part, line[..., None]), color, opacity)

    def finish(self) -> np.ndarray:
        """The frame as 8-bit RGBA. A little fixed noise hides bands in dark skies."""
        out = self._out  # always the same array: Manim keeps a drawing context for every new one
        cv2.addWeighted(self.pixels, 255, self._noise, 1, 0, dst=self._scaled)
        cv2.cvtColor(cv2.convertScaleAbs(self._scaled), cv2.COLOR_RGB2RGBA, dst=out)
        return out


@lru_cache(maxsize=24)
def _glow(size: int, falloff: float) -> np.ndarray:
    small = min(size, 256)
    axis = (np.arange(small, dtype=np.float32) + 0.5) / small * 2 - 1
    far = np.sqrt(axis[None] ** 2 + axis[:, None] ** 2)
    light = np.clip(1 - far, 0, 1) ** falloff
    return cv2.resize(light, (size, size), interpolation=cv2.INTER_CUBIC)


class Sky:
    """A dark blue sky with stars that twinkle a little."""

    def __init__(self, canvas: Canvas):
        h, w = canvas.height, canvas.width
        down = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        top, low = np.float32([0.020, 0.027, 0.085]), np.float32([0.060, 0.085, 0.215])
        self.base = np.broadcast_to(top + (low - top) * down, (h, w, 3)).copy()
        chance = np.random.default_rng(12)
        cloud = cv2.resize(chance.normal(size=(9, 16)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
        self.base += np.clip(cloud, 0, 2)[..., None] * np.float32([0.010, 0.006, 0.022])
        self.stars = []
        for index in range(330):
            x, y = chance.uniform(-7.1, 7.1), chance.uniform(-4, 4)
            bright = float(chance.uniform(0.12, 0.42) if index % 11 else chance.uniform(0.6, 0.95))
            size = 0.020 + 0.030 * bright
            tint = np.float32([1, 0.93, 0.82]) if chance.random() < 0.3 else np.float32([0.80, 0.88, 1])
            if index % 11:
                self._star(canvas, x, y, size, tint, bright)
            else:
                self.stars.append((x, y, size * 1.25, tint, bright, chance.uniform(0, 6.28), chance.uniform(0.7, 1.9)))

    def _star(self, canvas, x, y, size, tint, bright):
        canvas.pixels, kept = self.base, canvas.pixels
        canvas.glow(x, y, size * 1.6, tint, bright, 1.2)
        canvas.pixels = kept

    def paint(self, canvas: Canvas, clock: float) -> None:
        np.copyto(canvas.pixels, self.base)
        for x, y, size, tint, bright, start, speed in self.stars:
            level = bright * (0.72 + 0.28 * np.sin(start + clock * speed))
            canvas.glow(x, y, size * 1.6, tint, level, 1.1)


class Globe:
    """A lit ball with a map on it, seen from any side, under any light."""

    def __init__(self, color: str | None, height: str | None = None, bump: float = 0.0, plain=(1, 1, 1)):
        self.color = _load(HERE / "textures" / color) if color else None
        self.plain = np.float32(plain)
        self.bump = bump
        self.slopes = None
        if height:
            ground = _load(HERE / "textures" / height)
            ground = ground[..., 0] if ground.ndim == 3 else ground
            ground = cv2.GaussianBlur(ground, (0, 0), 1.0)
            tall, wide = ground.shape
            lat = np.linspace(np.pi / 2, -np.pi / 2, tall, dtype=np.float32)[:, None]
            east = (np.roll(ground, -1, 1) - np.roll(ground, 1, 1)) * wide / (4 * np.pi) / np.maximum(np.cos(lat), 0.15)
            north = -np.gradient(ground, axis=0) * tall / np.pi
            self.slopes = np.dstack([east, north]).astype(np.float32)
        self._maps: dict[int, tuple] = {}
        self._surfaces: dict[tuple, tuple] = {}

    @staticmethod
    @lru_cache(maxsize=16)
    def _ball(size: int):
        axis = (np.arange(size, dtype=np.float32) + 0.5) / size * 2 - 1
        x, y = np.meshgrid(axis, -axis)
        far = np.sqrt(x * x + y * y)
        alpha = np.clip((1 - far) * size / 2 + 0.5, 0, 1)
        shrink = np.minimum(1, 0.9995 / np.maximum(far, 1e-6))
        x, y = x * shrink, y * shrink
        return x, y, np.sqrt(np.maximum(0, 1 - x * x - y * y)), alpha

    @staticmethod
    @lru_cache(maxsize=12)
    def _directions(size: int, view: str, tip: float):
        """For every pixel of the ball: its direction, its place on the map from 0 to 1, and the way east and north."""
        x, y, z, _ = Globe._ball(size)
        ball = np.dstack([x, y, z]).astype(np.float32)
        c, s = np.cos(np.radians(tip)), np.sin(np.radians(tip))
        if view == "top":  # looking down on the north pole; the map's middle points down the picture
            east, north, front, up = x, z, -y, np.float32([0, 0, 1])
        else:  # the map's middle faces us, tipped so that we look from a little north or south
            east, north, front, up = x, y * c + z * s, z * c - y * s, np.float32([0, c, s])
        lon = (np.arctan2(east, front) / (2 * np.pi) + 0.5).astype(np.float32)
        lat = (0.5 - np.arcsin(np.clip(north, -1, 1)) / np.pi).astype(np.float32)
        to_east = np.cross(up, ball).astype(np.float32)
        to_east /= np.maximum(np.linalg.norm(to_east, axis=2, keepdims=True), 1e-3)
        to_north = np.cross(ball, to_east).astype(np.float32)
        calm = np.clip((z[..., None] - 0.04) * 3, 0, 1).astype(np.float32)  # bumps at the rim would sparkle
        return ball, lon, lat, to_east, to_north, calm

    def _surface(self, size: int, view: str, turn: float, tip: float):
        key = (size, view, round(turn, 2), round(tip, 2))
        if key in self._surfaces:
            return self._surfaces[key]
        ball, lon, lat, to_east, to_north, calm = self._directions(size, view, tip)
        if self.color is None:
            found = np.broadcast_to(self.plain, ball.shape), ball
        else:
            step = -(-size // 64) * 64  # one map serves a range of sizes, so a growing Moon stays quick
            if step not in self._maps:
                wide = min(self.color.shape[1], max(256, int(step * 3.4)))
                shape = (wide, wide // 2)
                slopes = cv2.resize(self.slopes, shape, interpolation=cv2.INTER_AREA) if self.slopes is not None else None
                self._maps[step] = cv2.resize(self.color, shape, interpolation=cv2.INTER_AREA), slopes
            color, slopes = self._maps[step]
            tall, wide = color.shape[:2]
            u = ((lon - turn / 360) % 1.0) * wide - 0.5
            v = lat * tall - 0.5
            look = {"interpolation": cv2.INTER_LINEAR, "borderMode": cv2.BORDER_WRAP}
            normal = ball
            if slopes is not None:
                slope = cv2.remap(slopes, u, v, **look) * (self.bump * calm)
                normal = ball - to_east * slope[..., :1] - to_north * slope[..., 1:]
                normal /= np.sqrt(np.einsum("ijk,ijk->ij", normal, normal))[..., None]
            found = cv2.remap(color, u, v, **look), normal
        if len(self._surfaces) > 6:
            self._surfaces.pop(next(iter(self._surfaces)))
        self._surfaces[key] = found
        return found

    def sprite(self, size: int, light, view="front", turn=0.0, tip=0.0, dark=0.03, gain=1.2, soft=0.7, tint=(1, 1, 1), rim=None):
        """The ball as a picture. `light` points to the Sun: x right, y up, z towards us."""
        color, normal = self._surface(size, view, turn, tip)
        light = np.float32(light) / np.linalg.norm(light)
        level = np.clip(normal @ light, 0, 1) ** soft * gain
        cold = np.float32([0.72, 0.86, 1.15]) * dark
        out = color * (level[..., None] * np.float32(tint) + cold)
        x, y, z, alpha = self._ball(size)
        if rim is not None:
            facing = np.clip(x * light[0] + y * light[1] + z * light[2] + 0.25, 0, 1)
            out = out + ((1 - z) ** 3 * facing)[..., None] * np.float32(rim)
        return np.dstack([np.clip(out, 0, 1) * alpha[..., None], alpha]).astype(np.float32)


def phase_light(degrees: float) -> tuple[float, float, float]:
    """Where sunlight comes from when we look at the Moon: 0 new, 90 first quarter, 180 full."""
    a = np.radians(degrees)
    return float(np.sin(a)), 0.0, float(-np.cos(a))


class Bodies:
    """The Moon, Earth, Sun and practice ball, ready to paint."""

    def __init__(self, canvas: Canvas):
        self.canvas = canvas
        self._made: dict[str, Globe] = {}

    def _get(self, name: str) -> Globe:
        if name not in self._made:
            self._made[name] = {
                "moon": lambda: Globe("moon_color.jpg", "moon_height.jpg", bump=0.05),
                "earth": lambda: Globe("earth_color.jpg"),
                "ball": lambda: Globe(None, plain=(0.96, 0.95, 0.92)),
            }[name]()
        return self._made[name]

    def _size(self, radius: float) -> int:
        return max(8, round(2 * radius * self.canvas.unit))

    def moon(
        self,
        x,
        y,
        radius,
        phase,
        opacity=1.0,
        glow=0.25,
        dark=0.11,
        turn=0.0,
        tint=(1.0, 0.985, 0.94),
        gain=1.45,
        sky=False,
    ):
        lit = (1 - np.cos(np.radians(phase))) / 2
        side = np.sin(np.radians(phase)) * (1 - lit) * radius * 0.8  # the light is where the bright part is
        self.canvas.glow(x + side, y, radius * 2.6, (0.55, 0.62, 0.85), glow * opacity * lit, 3.0)
        sprite = self._get("moon").sprite(
            self._size(radius),
            phase_light(phase),
            turn=turn,
            dark=dark,
            gain=gain * (1.55 - 0.55 * lit),
            soft=0.5,
            tint=tint,
        )
        if sky:  # in a real sky the dark part cannot be told from the sky around it
            sprite[..., 3] = np.minimum(sprite[..., 3], sprite[..., :3].max(2) * 1.6)
        self.canvas.paste(sprite, x, y, opacity)

    def moon_top(self, x, y, radius, angle, opacity=1.0, glow=0.3):
        """The Moon from above. Its near side always faces the Earth."""
        self.canvas.glow(x + radius * 0.4, y, radius * 2.4, (0.9, 0.85, 0.7), glow * opacity, 3.0)
        sprite = self._get("moon").sprite(self._size(radius), (1, 0, 0), "top", turn=angle - 90, dark=0.10, gain=1.7, soft=0.5)
        self.canvas.paste(sprite, x, y, opacity)

    def earth_top(self, x, y, radius, turn, opacity=1.0):
        self.canvas.glow(x, y, radius * 1.7, (0.20, 0.45, 0.95), 0.5 * opacity, 2.2)
        sprite = self._get("earth").sprite(
            self._size(radius), (1, 0, 0), "top", turn=turn, dark=0.20, gain=1.9, soft=0.6, rim=(0.25, 0.5, 0.95)
        )
        self.canvas.paste(sprite, x, y, opacity)

    def earth_side(self, x, y, radius, turn=-78.0, opacity=1.0, light=(1, 0, 0.25)):
        self.canvas.glow(x, y, radius * 1.6, (0.20, 0.45, 0.95), 0.45 * opacity, 2.2)
        sprite = self._get("earth").sprite(
            self._size(radius), light, turn=turn, tip=12, dark=0.12, gain=1.8, soft=0.65, rim=(0.25, 0.5, 0.95)
        )
        self.canvas.paste(sprite, x, y, opacity)

    def ball(self, x, y, radius, phase, opacity=1.0):
        sprite = self._get("ball").sprite(self._size(radius), phase_light(phase), dark=0.16, gain=1.05, tint=(1.0, 0.86, 0.62))
        self.canvas.paste(sprite, x, y, opacity)

    def sun(self, x, y, radius, clock, opacity=1.0, boost=0.0):
        breathe = 1 + 0.03 * np.sin(clock * 1.3)
        self.canvas.glow(x, y, radius * 5.5 * breathe, (1.0, 0.55, 0.16), (0.42 + 0.25 * boost) * opacity, 2.6)
        self.canvas.glow(x, y, radius * 2.1 * breathe, (1.0, 0.74, 0.30), 0.95 * opacity, 1.6)
        size = self._size(radius)
        _, _, pz, alpha = Globe._ball(size)
        disc = np.float32([1.0, 0.78, 0.30]) + (pz[..., None] ** 0.8) * np.float32([0.0, 0.18, 0.45])
        self.canvas.paste(np.dstack([np.clip(disc, 0, 1) * alpha[..., None], alpha]).astype(np.float32), x, y, opacity)
