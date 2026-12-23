"""Small sound effects, made by code, so there is no licence to follow and nothing to download.

The script model chooses a sound for a picture change. The time comes from the
measured voice: the loudest moment of the sound lands on the change.
"""

from collections.abc import Callable
from functools import cache

import numpy as np

RATE = 48000
LOUDEST = -19.0  # peak of an effect in dB; the voice peaks near -2
MOST_PER_MINUTE = 6
CLOSEST = 1.5  # seconds between two effects


def _time(seconds: float) -> np.ndarray:
    return np.arange(int(RATE * seconds)) / RATE


def _fall(count: int, attack: float, decay: float) -> np.ndarray:
    t = np.arange(count) / RATE
    return np.minimum(t / attack, 1.0) * np.exp(-np.maximum(t - attack, 0) / decay)


def _sweep(low: float, high: float, seconds: float) -> np.ndarray:
    pitch = low * (high / low) ** (_time(seconds) / seconds)
    return np.sin(2 * np.pi * np.cumsum(pitch) / RATE)


def _band(noise: np.ndarray, centre: np.ndarray) -> np.ndarray:
    """Noise around a moving pitch: each short piece is filtered by its own centre."""
    size, out = 1024, np.zeros(len(noise) + 2048)
    window, pitches = np.hanning(size), np.fft.rfftfreq(size, 1 / RATE)
    for start in range(0, len(noise) - size, size // 4):
        middle = centre[start + size // 2]
        shape = np.exp(-((np.log2(np.maximum(pitches, 1) / middle)) ** 2) / 0.5)
        out[start : start + size] += np.fft.irfft(np.fft.rfft(noise[start : start + size] * window) * shape) * window
    return out[: len(noise)]


def pop() -> np.ndarray:
    return _sweep(320, 880, 0.09) * _fall(len(_time(0.09)), 0.002, 0.022)


def tick() -> np.ndarray:
    t = _time(0.03)
    return np.sin(2 * np.pi * 2600 * t) * _fall(len(t), 0.0008, 0.004)


def thud() -> np.ndarray:
    t = _time(0.26)
    return np.tanh(1.5 * np.sin(2 * np.pi * np.cumsum(48 + 92 * np.exp(-t / 0.03)) / RATE)) * _fall(len(t), 0.002, 0.07)


def whoosh() -> np.ndarray:
    t = _time(0.5)
    along = t / t[-1]
    swell = np.where(along < 0.6, along / 0.6, (1 - along) / 0.4)
    swell = 0.5 - 0.5 * np.cos(np.pi * swell)
    noise = np.random.default_rng(7).standard_normal(len(t))
    return _band(noise, 350 * (2600 / 350) ** swell) * swell**1.5


def ding() -> np.ndarray:
    out = np.zeros(int(RATE * 1.0))
    for index, note in enumerate((1046.5, 1568.0)):
        t = _time(0.9)
        parts = ((1, 1, 0.28), (2.0, 0.35, 0.16), (3.01, 0.15, 0.08))
        bell = sum(level * np.sin(2 * np.pi * note * ratio * t) * _fall(len(t), 0.003, decay) for ratio, level, decay in parts)
        start = int(index * 0.09 * RATE)
        out[start : start + len(bell)] += bell
    return out


def sparkle() -> np.ndarray:
    chance, out = np.random.default_rng(3), np.zeros(int(RATE * 0.8))
    scale = 2093 * 2 ** (np.array([0, 2, 4, 7, 9, 12]) / 12)
    for index in range(9):
        t = _time(0.18)
        grain = np.sin(2 * np.pi * chance.choice(scale) * t) * _fall(len(t), 0.002, 0.045) * (1 - 0.6 * index / 9)
        start = int((index / 9 * 0.48 + chance.uniform(0, 0.02)) * RATE)
        out[start : start + len(grain)] += grain
    return out


SOUNDS: dict[str, Callable[[], np.ndarray]] = {
    "pop": pop, "whoosh": whoosh, "ding": ding, "tick": tick, "sparkle": sparkle, "thud": thud,
}  # fmt: skip


@cache
def sound(name: str) -> tuple[np.ndarray, int]:
    """The effect at its final loudness, and the sample where it is loudest."""
    made = SOUNDS[name]()
    fade = int(0.004 * RATE)
    made[:16] *= np.linspace(0, 1, 16)
    made[-fade:] *= np.linspace(1, 0, fade)
    made *= 10 ** (LOUDEST / 20) / np.abs(made).max()
    smooth = np.convolve(np.abs(made), np.ones(240) / 240, mode="same")
    peak = int(np.argmax(smooth)) if name == "whoosh" else int(np.argmax(np.abs(made)))
    return made, peak


def chosen(steps: list[dict]) -> list[tuple[float, str]]:
    """The effects of the whole lesson. Ones that come too close or too often are left out."""
    wanted = sorted((step["start"] + event["time"], event["sound"]) for step in steps for event in step["sounds"])
    kept: list[tuple[float, str]] = []
    for time, name in wanted:
        recent = [when for when, _ in kept if when > time - 60]
        if len(recent) < MOST_PER_MINUTE and (not recent or time - recent[-1] >= CLOSEST):
            kept.append((time, name))
    return kept


def track(steps: list[dict]) -> np.ndarray:
    """All effects in one sound, as long as the lesson."""
    whole = np.zeros(round((steps[-1]["start"] + steps[-1]["duration"]) * RATE))
    for time, name in chosen(steps):
        made, peak = sound(name)
        start = round(time * RATE) - peak
        made = made[max(0, -start) :]
        start = max(0, start)
        room = max(0, len(whole) - start)
        whole[start : start + len(made)] += made[:room]
    return whole
