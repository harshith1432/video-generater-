"""Templates for any subject. They take their colours, background and movement from the lesson's theme."""

import json
from pathlib import Path

import cv2
import numpy as np

from videogen.theme import channels
from videogen.visuals.stage import Stage, ease


class Opening(Stage):
    """The title, a line under it, and the question the lesson will answer."""

    def setup(self):
        question = self.params.get("question", {}).get(self.language, "")
        words = self.text(self.params["title"][self.language], 74, self.theme.text, heading=True, width=11.5)
        words.move_to([0, 0.95 if question else 0.2, 0])
        self.show(words, 0.35, self.theme.enter if self.theme.enter != "pop" else "rise", run=0.8)
        self.line_y = words.get_bottom()[1] - 0.35
        if question:
            asked = self.text(question, 42, self.theme.highlight, heading=True, width=11)
            asked.move_to([0, self.line_y - 0.55 - asked.height / 2, 0])
            when = self.step["beats"][0]["time"] if self.step["beats"] else min(2.0, self.length * 0.4)
            self.show(
                asked, when, "rise", run=0.7, pulse=[s["start"] for s in self.step["stresses"][:1] if s["start"] > when + 0.6]
            )
            self.places["b1"] = (0, asked.get_y(), asked.width, asked.height)

    def paint(self, c, t, on):
        for index, color in enumerate(self.theme.accents):
            grown = ease(t, 0.5 + 0.09 * index, 0.6)
            if grown > 0.01:
                x = (index - 1.5) * 1.05
                c.fill(c.card(x, self.line_y, max(0.13, 0.9 * grown), 0.12, 0.05), channels(color), on * grown)


class Ideas(Stage):
    """Up to six short texts on cards. A card arrives with its beat, and the one being explained stands out."""

    def setup(self):
        points = self.params["points"].get(self.language, [])[:6]
        self.when = arrival_times(len(points), self.step)
        self.spots = grid(len(points))
        for index, (point, (x, y, w, h)) in enumerate(zip(points, self.spots)):
            size = 50 if len(points) <= 2 else 42 if len(points) <= 4 else 36
            words = self.text(point, size, self.theme.text, heading=True, width=w - 1.75)
            if words.height > h - 0.4:
                words.scale_to_fit_height(h - 0.4)
            when = self.when[index]
            self.show(
                words.move_to([x + 0.5, y, 0]), when, self.theme.enter, run=self.theme.enter_seconds, pulse=self.pulses(index)
            )
            number = self.text(str(index + 1), 40, self.theme.background[0], heading=True)
            self.show(number.move_to([x - w / 2 + 0.72, y, 0]), when, "fade", run=self.theme.enter_seconds)
            self.masks[index] = self.canvas.card(x, y, w, h)
            self.masks[f"dot{index}"] = self.canvas.card(x - w / 2 + 0.72, y, 0.86, 0.86, 0.42)
            self.masks[f"edge{index}"] = self.canvas.card(x, y, w + 0.14, h + 0.14, 0.31)
        for beat in self.step["beats"]:
            shown = [i for i, when in enumerate(self.when) if when <= beat["time"] + 0.05]
            if shown:
                self.places[beat["cue"]] = self.spots[shown[-1]]

    def pulses(self, index: int) -> list[float]:
        """Stressed words said while this card is the newest one."""
        start = self.when[index]
        end = self.when[index + 1] if index + 1 < len(self.when) else self.length
        return [word["start"] for word in self.step["stresses"] if start + 0.6 < word["start"] < end][:2]

    def paint(self, c, t, on):
        for index in range(len(self.spots)):
            seen = on * ease(t, self.when[index] - self.theme.enter_seconds / 2, self.theme.enter_seconds)
            color = channels(self.theme.accents[index % 4])
            following = self.when[index + 1] if index + 1 < len(self.when) else 1e9
            now = 1 - ease(t, following - 0.2, 0.5)
            c.fill(self.masks[f"edge{index}"], color, seen * (0.25 + 0.75 * now))
            c.fill(self.masks[index], channels(self.theme.card), seen * (self.theme.card_opacity if self.theme.dark else 1))
            c.fill(self.masks[f"dot{index}"], color, seen)


class Made(Stage):
    """Plays the scene our video model wrote. videogen/made.py has drawn it already, in time with the voice."""

    def setup(self):
        clip = Path(self.step["clip"])
        self.video = cv2.VideoCapture(str(clip))
        self.places = {cue: tuple(box) for cue, box in json.loads(clip.with_suffix(".json").read_text())["places"].items()}
        self.at, self.picture = -1, np.zeros_like(self.canvas.pixels)

    def own_ground(self) -> bool:
        """The picture covers the theme's background up to its edges. Then it starts and ends with a cut, as a fade would flash."""
        edges = [np.abs(a - b).mean() for a, b in zip(borders(self.picture), borders(self.canvas.pixels))]
        return max(edges) > 0.04

    def paint(self, c, t, on):
        wanted = round(t * 30)
        while self.at < wanted:
            read, frame = self.video.read()
            self.at += 1
            if not read:
                break  # the last picture stays
            if self.at == wanted or self.at + 1 == wanted:
                frame = (
                    cv2.resize(frame, (c.width, c.height), interpolation=cv2.INTER_AREA) if frame.shape[1] != c.width else frame
                )
                self.picture = frame[..., ::-1].astype(np.float32) / 255
        c.pixels += (self.picture - c.pixels) * (1.0 if on < 1 and self.own_ground() else on)


def borders(pixels: np.ndarray) -> list[np.ndarray]:
    return [pixels[:4], pixels[-4:], pixels[:, :4], pixels[:, -4:]]


FIRST = 0.3  # seconds until the first card: the screen is never empty while the voice speaks


def arrival_times(count: int, step: dict) -> list[float]:
    """When each text appears: the first at once, and the others with their beats.

    When there are fewer beats than texts, the rest is shared out over the speech.
    """
    beats = [min(FIRST, step["beats"][0]["time"]), *(beat["time"] for beat in step["beats"][1:])] if step["beats"] else []
    if len(beats) >= count:
        return beats[:count]
    start = beats[-1] if beats else FIRST
    left = count - len(beats)
    gap = max(0.4, (step["speech_end"] - start) / (left + 1))
    return beats + [start + gap * (index + (1 if beats else 0)) for index in range(left)]


def grid(count: int) -> list[tuple[float, float, float, float]]:
    """The middle and size of every card."""
    if count <= 3:
        high = {1: 2.6, 2: 2.3}.get(count, 1.9)
        gap = high + 0.35
        return [(0, gap * ((count - 1) / 2 - index), 11.6, high) for index in range(count)]
    rows = (count + 1) // 2
    high = 2.6 if rows == 2 else 1.95
    spots = []
    for index in range(count):
        x = 0 if index == count - 1 and count % 2 else (-3.2 if index % 2 == 0 else 3.2)
        spots.append((x, (high + 0.35) * ((rows - 1) / 2 - index // 2), 6.0, high))
    return spots
