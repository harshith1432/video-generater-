"""The ready layouts, for scenes that the video model could not draw without faults. layouts.py chooses the kind.

A word stands under a drawing only when it names that drawing.
"""

import textwrap

import manim as m
import numpy as np

from videogen.layouts import choose, is_sum, mentions, opinion, pairs
from videogen.theme import channels
from videogen.visuals.general import FIRST, Ideas, arrival_times
from videogen.visuals.stage import ease


class Layout(Ideas):
    """Drawings and words that arrive with the voice. There is no zoom: it would cut off what they stand next to."""

    def setup(self):
        self.words = [str(w) for w in self.params["points"].get(self.language, [])]
        self.layout = self.params.get("layout", {})
        self.panels: list[tuple] = []  # mask, colour, strength, when
        self.kind = choose(self.layout, self.words, self.language)
        getattr(self, self.kind)()

    # The kinds

    def drawings(self):
        """The drawings at the left, the words at the right."""
        names = self.layout["drawings"]
        if len(names) == 1:
            spots, size = [(-3.8, 0.0)], 3.9
        elif len(names) == 2:
            spots, size = [(-3.8, 1.7), (-3.8, -1.7)], 2.7
        else:
            spots, size = [(-5.15, 1.7), (-2.45, 1.7), (-5.15, -1.7), (-2.45, -1.7)], 2.3
        self.panels.append((self.canvas.card(-3.8, 0, 5.9, 7.0), self.theme.card, None, 0.0))  # seen on every background
        for name, spot, when in zip(names, spots, self.drawing_times(names)):
            self.draw(name, spot, size, when)
        high = min(1.9, 6.4 / len(self.words) - 0.35)
        middle = (len(self.words) - 1) / 2
        for index, (word, when) in enumerate(zip(self.words, arrival_times(len(self.words), self.step))):
            self.card(word, 2.95, (middle - index) * (high + 0.35), 7.0, high, 44, when, self.theme.accents[index % 4])

    def named(self):
        """Every drawing with its own word under it."""
        names = self.layout["drawings"]
        wide = 13.0 / len(names)
        times = self.drawing_times(names)
        for index, (name, word) in enumerate(zip(names, pairs(names, self.words))):
            x = (index - (len(names) - 1) / 2) * wide
            self.panels.append((self.canvas.card(x, 0.75, wide - 0.4, 4.2), self.theme.card, None, times[index]))
            self.draw(name, (x, 0.75), min(3.4, wide - 0.6), times[index])
            self.card(word, x, -2.35, wide - 0.4, 1.3, 40, times[index] + 0.25, self.theme.accents[index % 4])

    def sides(self):
        """Two things to compare, next to each other."""
        times = arrival_times(2, self.step)
        for index, word in enumerate(self.layout["sides"]):
            when = times[self.words.index(word)] if word in self.words else times[index]
            self.card(word, (-3.3, 3.3)[index], 0, 6.1, 3.6, 54, when, self.theme.accents[index])

    def sums(self):
        """Lines of a calculation, one under the other."""
        gap = min(1.75, 6.0 / len(self.words))
        self.panels.append((self.canvas.card(0, 0, 11.4, gap * len(self.words) + 0.6), self.theme.card, 1.0, 0.0))
        times = arrival_times(len(self.words), self.step)
        for index, (word, when) in enumerate(zip(self.words, times)):
            y = ((len(self.words) - 1) / 2 - index) * gap
            last = index == len(self.words) - 1
            line = self.text(word, 62 if is_sum(word) else 46, self.theme.highlight if last else self.theme.text, width=10.4)
            line = self.fitted(line, gap - 0.25).move_to([0, y, 0])
            self.show(line, when, self.theme.enter, run=self.theme.enter_seconds, pulse=self.stressed(index, times))

    def mistake(self):
        """The wrong idea with a cross from the start, then the right one with a tick."""
        beats = [beat["time"] for beat in self.step["beats"]]
        end = self.step["speech_end"]
        later = beats[-1] if len(beats) > 1 or (beats and beats[0] > 0.35 * end) else 0.5 * end
        for index, (kind, sign, color, when) in enumerate(
            (("wrong", "cross mark", self.theme.bad, FIRST), ("right", "check mark", self.theme.good, max(later, FIRST + 1.5)))
        ):
            x = (-3.35, 3.35)[index]
            idea = "\n".join(textwrap.wrap(opinion(self.layout["mistake"][kind]), 25))
            self.card(idea, x, -0.65, 6.3, 4.6, 38, when, color)
            self.draw(sign, (x, 2.55), 1.35, when, still=True)

    def cards(self):
        """Only words are left, for example in a language without the texts of the two sides."""
        super().setup()

    # Parts

    def draw(self, name: str, spot: tuple[float, float], size: float, when: float, still: bool = False):
        from videogen.visuals.icons.icons import Icon

        picture = Icon(name)
        picture.scale(min(size / picture.height, size * 1.15 / picture.width)).move_to([*spot, 0])
        said = [] if still else [t for t in self.said(name) if t > when + 1.0][:3]
        phase = sum(map(ord, name)) % 6

        def floating(t: float) -> tuple[float, float]:
            return spot[0], spot[1] + 0.07 * float(np.sin(1.1 * t + phase))

        self.show(picture, when, "pop", run=0.6, pulse=said, move=None if still else floating)

    def card(self, words, x, y, w, h, size, when, color):
        wrapped = "\n" in words
        text = self.text(words, size, self.theme.text, heading=True, width=None if wrapped else w - 0.9)
        if text.width > w - 0.6:
            text.scale_to_fit_width(w - 0.6)
        self.show(self.fitted(text, h - 0.35).move_to([x, y, 0]), when, self.theme.enter, run=self.theme.enter_seconds)
        self.panels.append((self.canvas.card(x, y, w + 0.12, h + 0.12, 0.3), color, 0.8, when))
        self.panels.append((self.canvas.card(x, y, w, h), self.theme.card, None, when))

    @staticmethod
    def fitted(text: m.Mobject, high: float) -> m.Mobject:
        return text.scale_to_fit_height(high) if text.height > high else text

    # Times

    def said(self, name: str) -> list[float]:
        """When the voice says the name of a drawing."""
        spoken = [word for line in self.step["lines"] for word in line["words"]]
        return [word["start"] for word in spoken if mentions(word["text"], name.split()[-1])]

    def drawing_times(self, names: list[str]) -> list[float]:
        """The first drawing is there at once. The others come with their name, or else one after the other."""
        latest = 0.5 * self.step["speech_end"]
        times = [FIRST]
        for index, name in enumerate(names[1:], 1):
            named = next((t for t in self.said(name) if t <= latest), None)
            times.append(max(FIRST, named if named is not None else latest * index / len(names)))
        return times

    def stressed(self, index: int, times: list[float]) -> list[float]:
        end = times[index + 1] if index + 1 < len(times) else self.length
        return [word["start"] for word in self.step["stresses"] if times[index] + 0.6 < word["start"] < end][:2]

    def paint(self, c, t, on):
        if self.kind == "cards":
            return super().paint(c, t, on)
        solid = self.theme.card_opacity if self.theme.dark else 1
        for mask, color, strength, when in self.panels:
            seen = ease(t, when - self.theme.enter_seconds / 2, self.theme.enter_seconds) if when else 1.0
            c.fill(mask, channels(color), on * seen * (solid if strength is None else strength))
