"""The looks a lesson can have: colours, background, movement and zoom. The values are in visuals/themes.json.

The names are the ones the script model writes. A lesson without a theme gets one from its subject.
"""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).parent / "visuals" / "themes.json"
DEFAULT = "laboratory"


@dataclass(frozen=True)
class Theme:
    name: str
    subjects: tuple[str, ...]
    background: tuple[str, ...]  # first colour at the top (or in the middle), last colour at the bottom (or the edge)
    angle: float | str  # 90 is top to bottom, 0 left to right, "radial" from the middle out
    card: str
    card_opacity: float
    text: str
    muted: str
    highlight: str
    primary: str
    secondary: str
    path: str
    good: str
    bad: str
    motif: str  # the faint pattern at the edges, drawn in visuals/backdrop.py
    motif_color: str
    motif_opacity: float
    enter: str  # how things appear: rise, pop or fade
    enter_seconds: float
    pulse: float  # how much a stressed thing grows
    zoom: float
    zoom_in: float
    zoom_out: float
    dim: float  # brightness of the rest of the picture during a zoom

    @property
    def dark(self) -> bool:
        return luminance(self.background[0]) < 0.18

    @property
    def accents(self) -> tuple[str, ...]:
        return self.primary, self.secondary, self.path, self.good


@lru_cache(maxsize=1)
def themes() -> dict[str, Theme]:
    found = {}
    for name, values in json.loads(FILE.read_text(encoding="utf-8")).items():
        values = {key: tuple(value) if isinstance(value, list) else value for key, value in values.items()}
        found[name] = Theme(name=name, **values)
    return found


def get(name: str) -> Theme:
    if name not in themes():
        raise ValueError(f"There is no theme called {name}. The themes are: {', '.join(themes())}")
    return themes()[name]


def for_subject(text: str) -> str:
    """The theme whose subject words appear most often in the text."""
    words = re.findall(r"[a-z]+", text.lower())
    scores = {
        name: sum(words.count(part) for part in {part for subject in theme.subjects for part in subject.split()} if len(part) > 3)
        for name, theme in themes().items()
    }
    best = max(scores, key=scores.get)
    return best if scores[best] else DEFAULT


# The clean flat looks that suit the job of a scene, best first.
JOBS = {
    "hook": ("night_fire", "morning"), "explain": ("daylight", "fresh", "blush", "morning"), "example": ("fresh", "morning", "daylight"),
    "question": ("morning", "blush"), "mistake": ("alarm",), "recap": ("evidence", "lights_out"),
}  # fmt: skip
# What a scene is about can ask for a look too. Whole words, in simple English, as in the plan of a scene.
ABOUT = {
    "alarm": "danger dangerous attack attacker virus poison explosion emergency warning",
    "lights_out": "night dark darkness space star stars moon planet planets shadow sleep",
    "night_fire": "fire flame flames burn burns burning candle volcano lava",
    "daylight": "sky water sea ocean river rain ice cloud clouds air wind fish boat",
    "fresh": "plant plants leaf leaves tree trees grass seed seeds soil food farm",
    "blush": "heart blood skin body baby family friend friends feeling feelings",
    "morning": "sun sunlight sunrise morning money coin coins gold summer",
}


def for_scenes(scenes: list[tuple[str, str]]) -> list[str]:
    """A look for every scene of a lesson, from its job and what it is about. Two scenes in a row never look the same."""
    chosen: list[str] = []
    for job, text in scenes:
        words = re.findall(r"[a-z]+", text.lower())
        suits = JOBS.get(job, JOBS["explain"])

        def score(look: str, suits=suits, words=words) -> float:
            fits = 4 - suits.index(look) if look in suits else 0
            about = min(3, sum(words.count(word) for word in ABOUT.get(look, "").split()))
            return fits + 2.5 * about - 1.5 * chosen.count(look)

        looks = [look for look in dict.fromkeys((*suits, *ABOUT)) if look not in chosen[-1:]]
        if job == "mistake" and "alarm" in looks:
            looks = ["alarm"]  # the same signal in every lesson
        chosen.append(max(looks, key=score))
    return chosen


def channels(color: str) -> tuple[float, float, float]:
    return tuple(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))


def luminance(color: str) -> float:
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(one: str, two: str) -> float:
    """The WCAG contrast ratio of two colours, from 1 to 21."""
    a, b = sorted((luminance(one), luminance(two)))
    return (b + 0.05) / (a + 0.05)
