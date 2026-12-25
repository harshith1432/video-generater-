"""The templates a lesson can use."""

import manim as m
import numpy as np

from videogen.visuals import general, layouts
from videogen.visuals.labels import label
from videogen.visuals.raster import Canvas
from videogen.visuals.stage import BLUE, CORAL, GREEN, MUTED, PATH, WHITE, YELLOW, ease, rgb
from videogen.visuals.stage import Stage as AnyStage

CARD = (0.075, 0.105, 0.250)


class Stage(AnyStage):
    """The templates in this file show the Moon and the Sun, so they always have the night sky."""

    only_theme = "night_sky"


def on_circle(x: float, y: float, radius: float, degrees: float) -> tuple[float, float]:
    return x + radius * np.cos(np.radians(degrees)), y + radius * np.sin(np.radians(degrees))


def at(mob, x: float, y: float):
    return mob.move_to([x, y, 0])


def phase_name(degrees: float) -> str:
    names = {0: "new_moon", 45: "crescent", 90: "first_quarter", 180: "full_moon", 270: "last_quarter", 315: "crescent"}
    return names.get(round(degrees) % 360, "")


def moonlit(town: np.ndarray, light: float) -> np.ndarray:
    """Dim the town but keep its windows bright."""
    windows = np.clip((town[..., :1] - town[..., 2:3] - 0.12) * 5, 0, 1)
    dim = town.copy()
    dim[..., :3] *= light + (1 - light) * windows
    return dim


class Title(Stage):
    def setup(self):
        self.show(at(self.text(self.params["text"][self.language], 60, heading=True, width=11), 0, -0.6), 0.2)

    def paint(self, c, t, on):
        self.bodies.moon(0, 1.9, 1.0, 60, on)


class SkyMoon(Stage):
    def setup(self):
        title = self.text(self.params["title"][self.language], 66, YELLOW, heading=True, width=11.5)
        when = self.cue("title", self.length)
        self.show(at(title, 0, 1.3), when, "rise", run=0.8, pulse=[self.stress_after(when)])

    def paint(self, c, t, on):
        thin, gone = self.cue("thin", 1e9), self.cue("gone", 1e9)
        phase = 180 - 146 * ease(t, thin - 0.5, 1.3)
        shown = on * (1 - ease(t, gone - 0.1, 0.9))
        self.bodies.moon(0, 1.75, 1.3 * (1 + 0.035 * self.beat(t)), phase, shown, 0.55 + 0.3 * self.beat(t), dark=0.0, sky=True)
        town = self.asset("town/000.png", 14.3)
        # The town gets darker as the moonlight goes.
        light = (1 - np.cos(np.radians(phase))) / 2 * (1 - ease(t, gone - 0.1, 0.9))
        c.paste(moonlit(town, 0.62 + 0.38 * light), 0, 0, on)


class KeyWords(Stage):
    def setup(self):
        self.rows = [1.75, -1.15]
        for index, term in enumerate(self.params["terms"][:2]):
            when, y = self.cue(f"term{index + 1}"), self.rows[index]
            name = self.text(term["term"][self.language], 58, YELLOW, heading=True)
            meaning = self.text(term["meaning"][self.language], 34, width=7.4, left=True)
            name.move_to([-1.9 + name.width / 2, y + 0.55, 0])
            meaning.move_to([-1.9 + meaning.width / 2, y - 0.42, 0])
            self.show(name, when, "rise", pulse=[self.stress_after(when)])
            self.show(meaning, when + 0.7)
            self.masks[f"card{index}"] = self.canvas.card(0, y, 12.2, 2.5)

    def paint(self, c, t, on):
        for index, y in enumerate(self.rows[: len(self.params["terms"])]):
            when = self.cue(f"term{index + 1}")
            seen = on * ease(t, when - 0.15, 0.5)
            c.fill(self.masks[f"card{index}"], CARD, 0.8 * seen)
            x = -4.1
            if index == 0:
                turn = max(0.0, t - when) * 48
                c.ring(x, y, 0.88, 0.035, rgb(MUTED), 0.7 * seen)
                c.ring(x, y, 0.88, 0.075, rgb(PATH), seen, 0, min(359.9, turn))
                self.bodies.earth_top(x, y, 0.36, t * 14, seen)
                self.bodies.moon_top(*on_circle(x, y, 0.88, turn), 0.17, turn, seen)
            else:
                self.bodies.moon(x, y, 0.92, 28 + 34 * ease(t, when, 3.5), seen, 0.4)


class MoonLitHalf(Stage):
    X, Y, R = -0.2, 0.25, 2.35

    def setup(self):
        lit, dark, rotate = self.cue("lit"), self.cue("dark"), self.cue("rotate")
        line = self.step["lines"][0]
        self.sunrise = line["start"] + 0.58 * (line["end"] - line["start"])
        x, y, r = self.X, self.Y, self.R + 0.17
        bright = m.Arc(r, -np.pi / 2, np.pi, arc_center=[x, y, 0], color=YELLOW, stroke_width=9)
        night = m.Arc(r, np.pi / 2, np.pi, arc_center=[x, y, 0], color=BLUE, stroke_width=9)
        self.show(bright, lit - 0.1, "draw", run=0.7)
        self.show(night, dark - 0.1, "draw", run=0.7)
        name = self.text(label("bright_half", self.language), 38, YELLOW, heading=True, width=2.6)
        self.show(at(name, x + r + 0.35 + name.width / 2, y - 1.55), lit, "rise", pulse=[self.stress_after(lit)])
        name = self.text(label("dark_half", self.language), 38, BLUE, heading=True, width=2.6)
        self.show(at(name, x - r - 0.35 - name.width / 2, y - 1.55), dark, "rise")
        half = self.stress_after(rotate)
        banner = self.text(label("always_half", self.language), 50, WHITE, heading=True)
        self.show(at(banner, x, 3.35), half - 0.05, "pop", run=0.55, pulse=[self.stress_after(half + 0.05)])

        def rays(t):
            strength = ease(t, self.sunrise, 0.7)
            made = []
            for index in range(5):
                along = (t * 0.55 + index * 0.37) % 1.0
                end = 5.9 - 2.3 * along
                glow = strength * np.sin(np.pi * along) * 0.9
                height = y + (index - 2) * 0.78
                if index == 0 and t > lit - 0.3:
                    continue  # leave room for the label
                made.append(
                    m.Arrow([end + 1.0, height, 0], [end, height, 0], buff=0, color=YELLOW, stroke_width=5, tip_length=0.2)
                )
                made[-1].set_opacity(glow)
            return made

        self.live.append(rays)

    def paint(self, c, t, on):
        up = ease(t, self.sunrise, 1.2)
        c.glow(8.4, self.Y, 4.6, (1.0, 0.70, 0.28), 1.1 * up * on, 1.6)
        turn = 3 * t + 26 * max(0.0, t - self.cue("rotate", 1e9))
        beat = self.beat(t) if t > self.cue("lit") - 0.2 else 0
        self.bodies.moon(self.X, self.Y, self.R, 90, on, 0.35 * up, dark=0.10, turn=turn, gain=(1.2 + 0.25 * beat) * up)


class Orbits(Stage):
    """Shared by the pictures seen from above. The Sun is on the right."""

    uses_scale = True
    X, Y, R = -3.75, 0.05, 2.15
    MOON, EARTH = 0.36, 0.62
    SUN = (0.55, 0.05, 0.42)

    def angle(self, t: float) -> float:
        return float(self.params["from_deg"])

    def sun_seen(self, t: float) -> float:
        return 1.0

    def names(self, sun_at=0.0, sun_shift=-0.95):
        self.show(at(self.text(label("earth", self.language), 26, BLUE), self.X, self.Y - self.EARTH - 0.28), 0.1, "fade")
        self.show(at(self.text(label("sun", self.language), 28, YELLOW), self.SUN[0], self.SUN[1] + sun_shift), sun_at, "fade")
        moon = self.text(label("moon", self.language), 24, WHITE)

        def beside(t):
            a = self.angle(t)
            x, y = on_circle(self.X, self.Y, self.R + self.MOON + 0.28, a)
            x += np.cos(np.radians(a)) * (moon.width / 2 - 0.1)
            inside = max(x, moon.width / 2 - 6.95)  # keep it in the frame, and above the Moon when it had to move
            return inside, y + min(1.0, (inside - x) * 3) * (self.MOON + 0.25)

        self.show(at(moon, *beside(0)), 0.1, "fade", move=beside)

    def sunbeams(self, start: float):
        x0, r0 = self.SUN[0] - self.SUN[2] - 0.35, self.X + self.R + 0.55
        span = max(0.5, x0 - r0)

        def rays(t):
            made = []
            for index in range(4):
                along = (t * 0.45 + index * 0.43) % 1.0
                high = self.Y + (index - 1.5) * 0.95
                x = x0 - span * along
                ray = m.Arrow([x + 0.35, high, 0], [x - 0.35, high, 0], buff=0, color=YELLOW, stroke_width=4, tip_length=0.15)
                made.append(ray.set_opacity(0.75 * np.sin(np.pi * along) * ease(t, start, 0.6)))
            return made

        self.live.append(rays)

    def sight(self, start: float):
        """Lines from the Earth to the Moon, and the side of the Moon that faces us."""

        def lines(t):
            seen = ease(t, start - 0.1, 0.6)
            if seen < 0.01:
                return []
            a = self.angle(t)
            mx, my = on_circle(self.X, self.Y, self.R, a)
            ex, ey = on_circle(self.X, self.Y, self.EARTH * 1.02, a)
            made = []
            for side in (-1, 1):
                px, py = on_circle(mx, my, self.MOON * 1.12, a + side * 90)
                tip = [ex + (px - ex) * seen, ey + (py - ey) * seen, 0]
                made.append(m.DashedLine([ex, ey, 0], tip, color=BLUE, stroke_width=3, dash_length=0.09))
            made.append(
                m.Arc(
                    self.MOON * 1.2,
                    np.radians(a + 90),
                    np.pi * seen,
                    arc_center=[mx, my, 0],
                    color=BLUE,
                    stroke_width=6,
                )
            )
            if a % 360 > 2:
                made.append(self.lit_arc(mx, my, a, seen))
            return made

        self.live.append(lines)

    def lit_arc(self, mx, my, a, seen):
        """Overlap of the side facing us (a + 90 to a + 270) with the sunlit side (-90 to 90)."""
        a = a % 360
        begin, end = (270, a + 270) if a <= 180 else (a + 90, 450)
        return m.Arc(
            self.MOON * 1.2,
            np.radians(begin),
            np.radians(end - begin) * seen,
            arc_center=[mx, my, 0],
            color=YELLOW,
            stroke_width=9,
        )

    def paint_orbit(self, c: Canvas, t: float, on: float, boost: float = 0.0):
        a = self.angle(t)
        self.bodies.sun(*self.SUN, self.step["start"] + t, on * self.sun_seen(t), boost)
        c.ring(self.X, self.Y, self.R, 0.03, rgb(MUTED), 0.65 * on)
        if a > 0:
            c.ring(self.X, self.Y, self.R, 0.07, rgb(PATH), 0.9 * on, 0, min(a, 359.9))
        self.bodies.earth_top(self.X, self.Y, self.EARTH, 40 + (self.step["start"] + t) * 14, on)
        x, y = on_circle(self.X, self.Y, self.R, a)
        self.bodies.moon_top(x, y, self.MOON, a, on, 0.35 + 0.5 * boost)


class Orbit(Orbits):
    X, Y, R = -1.6, 0.05, 2.75
    MOON, EARTH = 0.46, 0.8
    SUN = (5.4, 0.05, 0.85)

    def setup(self):
        self.names(self.cue("sun"), -1.25)
        self.sunbeams(self.cue("sun") + 0.4)
        self.sight(self.cue("sight", 1e9))

    def sun_seen(self, t):
        return ease(t, self.cue("sun") - 0.2, 0.7)

    def angle(self, t):
        begin, end = self.params["from_deg"], self.params["to_deg"]
        start = self.cue("move")
        x = min(1, max(0, (t - start) / max(1.0, self.length - 1.0 - start)))
        x = x * x * (3 - 2 * x) * 0.4 + x * 0.6
        return begin + (end - begin) * x

    def paint(self, c, t, on):
        self.paint_orbit(c, t, on, self.beat(t) if t > self.cue("lit", 1e9) - 0.2 else 0)


class OrbitAndView(Orbits):
    VX, VY, VR = 4.35, 0.12, 1.72

    def setup(self):
        self.names()
        self.sunbeams(0.0)
        self.sight(self.cue("view"))
        self.panel()
        name = phase_name(self.params["to_deg"])
        if name:
            when = self.stress_after(self.cue("compare"))
            words = self.text(label(name, self.language), 50, YELLOW, heading=True, width=4.4)
            self.show(at(words, self.VX, -2.42), when - 0.06, "pop", run=0.55, pulse=[when + 0.55])

    def panel(self):
        self.masks["panel"] = self.canvas.card(self.VX, 0.12, 4.75, 6.3)
        self.show(at(self.text(label("our_view", self.language), 27, BLUE, width=4.4), self.VX, 2.72), 0.1, "fade")

    def angle(self, t):
        begin, end = self.params["from_deg"], self.params["to_deg"]
        start = self.cue("move")
        finish = max(start + 2.2, min(self.cue("compare", self.length) + 0.1, start + 5.0))
        return begin + (end - begin) * ease(t, start, finish - start)

    def paint(self, c, t, on):
        self.paint_orbit(c, t, on)
        c.fill(self.masks["panel"], CARD, 0.82 * on)
        named = t > self.stress_after(self.cue("compare")) - 0.1
        beat = self.beat(t) if named else 0
        self.bodies.moon(self.VX, self.VY, self.VR * (1 + 0.03 * beat), self.angle(t), on, 0.45 + 0.35 * beat, dark=0.075)


class QuestionTime(OrbitAndView):
    def setup(self):
        self.wait = self.step["wait"]
        self.has_orbit = "orbit_deg" in self.params
        self.uses_scale = self.has_orbit
        when = self.cue("think")
        words = self.params["text"][self.language]
        if self.has_orbit:
            self.X, self.Y = -3.75, -0.45
            self.SUN = (0.55, -0.45, 0.42)
            self.VY = -0.55
            self.names()
            self.sunbeams(0.0)
            self.masks["panel"] = self.canvas.card(self.VX, -0.45, 4.75, 5.3)
            self.show(at(self.text(label("our_view", self.language), 27, BLUE, width=4.4), self.VX, 1.75), 0.1, "fade")
            self.show(at(self.text(words, 46, YELLOW, heading=True, width=12.8), 0, 3.05), when + 0.3)
        else:
            self.VX, self.VY = 0, -1.2
            self.show(at(self.text(words, 54, YELLOW, heading=True, width=12), 0, 2.2), when)
        mark = self.text("?", 170, WHITE, heading=True)
        self.show(at(mark, self.VX, self.VY), max(0.1, when), "pop", pulse=[s["start"] for s in self.step["stresses"]])

    def angle(self, t):
        return self.params.get("orbit_deg", 0)

    def paint(self, c, t, on):
        if self.has_orbit:
            self.paint_orbit(c, t, on)
            c.fill(self.masks["panel"], CARD, 0.82 * on)
        c.ring(self.VX, self.VY, 1.6, 0.06, rgb(MUTED), 0.45 * on)
        start = self.step["speech_end"]
        left = 1 - min(1, max(0, (t - start) / max(0.1, self.wait)))
        c.ring(self.VX, self.VY, 1.6, 0.13, rgb(YELLOW), on * ease(t, start - 0.4, 0.4), 90, 359.9 * left)


class PhaseRing(Stage):
    X, Y, R = 0.0, 0.2, 2.72

    def setup(self):
        spots = {1: ("new_moon", 1), 3: ("first_quarter", 1), 5: ("full_moon", -1), 7: ("last_quarter", 1)}
        for number, (name, side) in spots.items():
            x, y = on_circle(self.X, self.Y, self.R, (number - 1) * 45)
            words = self.text(label(name, self.language), 32, YELLOW, heading=True, width=3.0)
            y += {3: 0.42, 7: -0.42}.get(number, 0)
            place = [x + side * (0.85 + words.width / 2), y, 0]
            self.show(
                words.move_to(place),
                self.cue(f"p{number}") - 0.05,
                "rise",
                pulse=[self.cue("all")] if number in (1, 5) else [],
            )
        when = self.last_stress()
        self.show(
            at(self.text(label("cycle_days", self.language), 58, WHITE, heading=True, width=3.4), self.X, self.Y),
            when - 0.06,
            "pop",
            run=0.6,
        )

    def paint(self, c, t, on):
        done = self.cue("all")
        c.ring(self.X, self.Y, self.R, 0.03, rgb(MUTED), 0.5 * on)
        c.ring(self.X, self.Y, self.R, 0.08, rgb(YELLOW), 0.9 * on, 0, 359.9 * ease(t, done - 0.1, 2.0))
        middle = on * (1 - ease(t, self.last_stress() - 0.4, 0.4))
        self.bodies.earth_top(self.X, self.Y, 0.85, 40 + t * 14, middle)
        for number in range(1, 9):
            when = self.cue(f"p{number}")
            come = ease(t, when - 0.1, 0.35)
            x, y = on_circle(self.X, self.Y, self.R, (number - 1) * 45)
            fresh = come * (1 - ease(t, when + 0.4, 0.7))
            wave = np.exp(-(((t - done - 0.25 * (number - 1)) / 0.3) ** 2)) if t > done - 0.5 else 0
            self.bodies.moon(
                x,
                y,
                0.66 * (0.86 + 0.14 * come + 0.16 * fresh + 0.1 * wave),
                (number - 1) * 45,
                on * (0.22 + 0.78 * come),
                0.3 + 0.8 * fresh,
            )


class Myth(Stage):
    def setup(self):
        wrong, cross, right = self.cue("wrong"), self.cue("cross"), self.cue("right")
        self.crossed = self.stress_after(cross)
        words = self.text(self.params["wrong"][self.language], 42, WHITE, heading=True, width=6.4)
        self.show(at(words, 2.35, 1.75), wrong + 0.1, "rise")
        for ends in (((-1, 1), (1, -1)), ((-1, -1), (1, 1))):
            a, b = ([-4.0 + 1.5 * p[0], 1.75 + 0.95 * p[1], 0] for p in ends)
            line = m.Line(a, b, color=CORAL, stroke_width=20)
            self.show(line, self.crossed - 0.05 + (0.14 if ends[0][1] < 0 else 0), "draw", run=0.22)
        self.masks["wrong"] = self.canvas.card(0, 1.75, 12.8, 2.7)
        self.masks["right"] = self.canvas.card(0, -1.35, 12.8, 2.7)
        words = self.text(self.params["right"][self.language], 42, GREEN, heading=True, width=6.4)
        self.show(at(words, 2.35, -1.35), right + 0.1, "rise", pulse=[right + 1.4])
        self.masks["shade"] = self.canvas.shape([(-3.55, 2.3), (-3.55, 1.2), (-5.7, 1.38), (-5.7, 2.12)], blur=0.06)

    def paint(self, c, t, on):
        wrong, right = self.cue("wrong"), self.cue("right")
        hit = ease(t, self.crossed - 0.05, 0.15) * (1 - ease(t, self.crossed + 0.35, 0.8))
        seen = on * ease(t, wrong - 0.1, 0.5)
        card = tuple(
            np.float32(CARD) + np.float32([0.28, 0.02, 0.03]) * hit + np.float32([0.10, 0, 0]) * ease(t, self.crossed, 0.5)
        )
        dull = 1 - 0.45 * ease(t, self.crossed + 0.3, 0.6)
        c.fill(self.masks["wrong"], card, 0.85 * seen)
        self.bodies.moon(-5.2, 1.75, 0.5, 180, seen * dull, 0.2)
        c.fill(self.masks["shade"], (0.0, 0.0, 0.02), 0.72 * seen)
        self.bodies.earth_side(-3.35, 1.75, 0.68, opacity=seen * dull)
        seen = on * ease(t, right - 0.1, 0.5)
        c.fill(self.masks["right"], (0.05, 0.20, 0.20), 0.85 * seen)
        for index, phase in enumerate((35, 90, 140, 180)):
            come = seen * ease(t, right + 0.15 + index * 0.22, 0.4)
            self.bodies.moon(-5.5 + index * 1.12, -1.35, 0.48, phase, come, 0.3)


class EclipseTilt(Stage):
    uses_scale = True
    EX, EY, WIDE, DEEP = 1.3, 0.1, 5.1, 0.42

    def setup(self):
        self.miss, self.hit = self.cue("miss"), self.cue("hit")
        self.eclipse = self.last_stress()
        self.show(at(self.text(label("sun", self.language), 28, YELLOW), 6.1, -1.45), 0.1, "fade")
        self.show(at(self.text(label("earth", self.language), 28, BLUE), self.EX, self.EY - 1.3), 0.1, "fade")
        self.show(at(self.text(label("shadow", self.language), 28, MUTED), -1.75, self.EY - 1.05), 0.5, "fade")
        words = self.text(label("eclipse", self.language), 56, CORAL, heading=True)
        self.show(at(words, -3.6, -2.4), self.eclipse - 0.06, "pop", run=0.55, pulse=[self.eclipse + 0.6])
        x, y = self.EX, self.EY
        self.masks["shade"] = self.canvas.shape([(x, y + 0.9), (x, y - 0.9), (-7.4, y - 0.56), (-7.4, y + 0.56)], blur=0.03)
        self.masks["edge"] = self.canvas.shape([(x, y + 0.92), (x, y - 0.92), (-7.4, y - 1.25), (-7.4, y + 1.25)], blur=0.12)

    def tilt(self, t):
        return 17.0 * (1 - ease(t, self.hit - 0.15, 1.0))

    def spot(self, t, degrees):
        a, tilt = np.radians(degrees), np.radians(-self.tilt(t))
        x, y = self.WIDE * np.cos(a), self.DEEP * np.sin(a)
        return self.EX + x * np.cos(tilt) - y * np.sin(tilt), self.EY + x * np.sin(tilt) + y * np.cos(tilt)

    def paint(self, c, t, on):
        self.bodies.sun(6.1, self.EY, 0.95, self.step["start"] + t, on)
        c.fill(self.masks["edge"], (0.0, 0.0, 0.02), 0.45 * on)
        c.fill(self.masks["shade"], (0.0, 0.0, 0.01), 0.80 * on)
        path = c.shape([self.spot(t, d) for d in range(118, 243, 3)], line=0.03)
        c.fill(path, rgb(PATH), 0.75 * on)
        self.bodies.earth_side(self.EX, self.EY, 0.92, opacity=on)
        if t < self.hit - 0.1:
            x = min(1, max(0, (t - self.miss + 0.6) / max(0.5, self.hit - self.miss + 0.4)))
            degrees, seen = 146 + 68 * x, 1 - ease(t, self.hit - 0.5, 0.35)
        else:
            degrees, seen = (
                146 + 34 * ease(t, self.hit + 0.1, max(1.2, self.eclipse - self.hit)),
                ease(t, self.hit - 0.05, 0.4),
            )
        x, y = self.spot(t, degrees)
        deep = np.clip((0.95 - abs(y - self.EY)) / 0.35, 0, 1) * ease(t, self.eclipse - 0.9, 0.9)
        white = np.float32([1.0, 0.985, 0.94])
        tint = white + (np.float32([0.60, 0.21, 0.12]) - white) * deep
        beat = self.beat(t) if t > self.eclipse - 0.2 else 0
        self.bodies.moon(
            x,
            y,
            0.50 * (1 + 0.12 * beat),
            90 + 55 * deep,
            on * seen,
            0.3 * (1 - deep),
            dark=0.09 * (1 - 0.6 * deep),
            tint=tuple(tint),
        )
        c.glow(x, y, 1.6, (1.0, 0.22, 0.10), 0.2 * deep * on * (1 + beat), 2.5)


class BallAndLamp(Stage):
    STEP = 3  # degrees between two Blender pictures

    def setup(self):
        self.X, self.Y, self.W = -3.05, 0.12, 6.7
        lamp, ball, self.turn = self.cue("lamp"), self.cue("ball"), self.cue("turn", 1e9)
        self.show(at(self.text(label("lamp_is_sun", self.language), 28, YELLOW, heading=True), -1.5, 2.65), lamp + 0.2)
        self.show(at(self.text(label("ball_is_moon", self.language), 28, WHITE, heading=True), -4.75, 2.65), ball + 0.2)
        self.show(at(self.text(label("you_see", self.language), 30, BLUE), 3.95, 2.85), ball + 0.2)
        self.masks["panel"] = self.canvas.card(3.95, self.Y, 4.9, self.W)
        frame = self.canvas.card(self.X, self.Y, self.W - 0.04, self.W - 0.04, 0.3)
        self.masks["room"] = frame
        for degrees, name in ((45, "crescent"), (90, "first_quarter"), (180, "full_moon")):
            seen = [t for t in np.arange(self.turn, self.length, 0.04) if self.angle(t) >= degrees - 7]
            gone = [
                t for t in np.arange(self.turn, self.length, 0.04) if self.angle(t) >= (degrees + 18 if degrees < 180 else 999)
            ]
            if seen:
                words = self.text(label(name, self.language), 44, YELLOW, heading=True, width=4.4)
                self.show(at(words, 3.95, -2.55), seen[0], "pop", until=gone[0] if gone else None, run=0.4)

    def angle(self, t):
        return 180 * ease(t, self.turn + 0.1, max(2.5, self.length - 1.2 - self.turn))

    def room(self, t):
        a = self.angle(t) / self.STEP
        low = int(a)
        first = self.asset(f"student/{low * self.STEP:03d}.png", self.W)
        if a - low < 0.01:
            return first
        return first + (self.asset(f"student/{(low + 1) * self.STEP:03d}.png", self.W) - first) * (a - low)

    def paint(self, c, t, on):
        lamp, ball = self.cue("lamp"), self.cue("ball")
        room = self.room(t)[..., :3] * (0.25 + 0.75 * ease(t, lamp - 0.1, 0.6))
        size = room.shape[0]
        part, mask = self.masks["room"]
        full = np.zeros_like(c.pixels)
        x, y = c.place(self.X, self.Y)
        left, top = round(x - size / 2), round(y - size / 2)
        full[top : top + size, left : left + size] = room
        c.fill((part, mask), full[part], on)
        seen = on * ease(t, ball - 0.1, 0.5)
        c.fill(self.masks["panel"], CARD, 0.82 * seen)
        self.bodies.ball(3.95, 0.25, 1.75, self.angle(t), seen)


class Recap(Stage):
    def setup(self):
        points = self.params["points"][:4]
        lines = self.step["lines"]
        self.sky_from = lines[-1]["start"] - 0.5 if len(lines) > 1 else None
        gap = 2.15 if len(points) <= 3 else 1.65
        self.rows = [0.25 + gap * ((len(points) - 1) / 2 - index) for index in range(len(points))]
        for index, (point, y) in enumerate(zip(points, self.rows)):
            when = self.cue(f"r{index + 1}")
            words = self.text(point[self.language], 42, WHITE, heading=True, width=8.6, left=True)
            words.move_to([-2.9 + words.width / 2, y, 0])
            self.show(words, when, "rise", until=self.sky_from, pulse=[self.stress_after(when)])
            self.masks[f"card{index}"] = self.canvas.card(0, y, 12.6, gap - 0.25)

    def paint(self, c, t, on):
        away = 1 - ease(t, self.sky_from, 0.6) if self.sky_from is not None else 1.0
        for index, y in enumerate(self.rows):
            when = self.cue(f"r{index + 1}")
            seen = on * away * ease(t, when - 0.15, 0.5)
            c.fill(self.masks[f"card{index}"], CARD, 0.8 * seen)
            phase = (180, 90, 20 + 160 * (0.5 - 0.5 * np.cos(max(0, t - when) * 1.1)), 60)[index]
            self.bodies.moon(-4.6, y, 0.72, phase, seen, 0.35)
        if self.sky_from is not None and away < 1:
            seen = on * (1 - away)
            self.bodies.moon(2.4, 1.9, 1.15, 48, seen, 0.9, dark=0.0, sky=True)
            c.paste(moonlit(self.asset("town/000.png", 14.3), 0.85), 0, 0, seen)


SCENES: dict[str, type[AnyStage]] = {
    "opening": general.Opening,
    "ideas": general.Ideas,
    "made": general.Made,
    "layout": layouts.Layout,
    "title": Title,
    "sky_moon": SkyMoon,
    "key_words": KeyWords,
    "moon_lit_half": MoonLitHalf,
    "orbit": Orbit,
    "orbit_and_view": OrbitAndView,
    "question": QuestionTime,
    "phase_strip": PhaseRing,
    "myth": Myth,
    "eclipse_tilt": EclipseTilt,
    "ball_and_lamp": BallAndLamp,
    "recap": Recap,
}
