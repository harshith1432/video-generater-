"""Adds feeling to a spoken line: its pace, how high it is spoken, and a clear lift on the important words.

The model writes one steady way of talking, whatever the line says. People change it all the time: faster and higher when
something is exciting, slower and lower when they tell a secret, and with a jump on the word that matters.
"""

import itertools
import subprocess

import numpy as np

# feel: what the model is told, or nothing. pace: 1 is the model's own speed. lift: the whole line, in semitones.
# stress and loud: what an important word gets on top, in semitones and decibels. ending: the slide of the last word.
FEELINGS = {
    "story": dict(feel="", pace=1.0, lift=0.0, stress=2.0, loud=2.0, ending=0.0),
    "excited": dict(feel="<happy>", pace=1.08, lift=1.5, stress=3.0, loud=3.0, ending=0.5),
    "wonder": dict(feel="<surprise>", pace=0.96, lift=1.2, stress=3.5, loud=2.5, ending=1.0),
    "question": dict(feel="<surprise>", pace=1.02, lift=0.8, stress=2.5, loud=2.0, ending=2.5),
    "thinking": dict(feel="", pace=0.88, lift=-0.8, stress=1.5, loud=1.0, ending=1.0),
    "serious": dict(feel="", pace=0.9, lift=-1.0, stress=2.0, loud=3.0, ending=-1.0),
    "explain": dict(feel="", pace=1.03, lift=0.0, stress=2.2, loud=2.0, ending=0.0),
    "stress": dict(feel="", pace=0.9, lift=0.0, stress=3.0, loud=3.5, ending=-1.0),
    "calm": dict(feel="", pace=0.94, lift=-0.5, stress=1.5, loud=1.0, ending=-0.5),
    "recap": dict(feel="<happy>", pace=0.98, lift=0.3, stress=2.2, loud=2.0, ending=0.0),
}
LANGUAGES = {"kn"}  # chosen by ear on 25 December 2026: Kannada with changing feelings, English steady; Hindi was not heard
STEP = 0.02  # seconds between two settings of the pitch
RISE = 0.06  # seconds to reach the height of an important word, so that nothing jumps


def feel(delivery: str, language: str) -> str:
    """What the model is told. In English it does not know surprise, so wonder sounds happy there."""
    told = FEELINGS.get(delivery, {}).get("feel", "")
    if language == "en" and told == "<surprise>":
        return "<happy>" if delivery == "wonder" else ""
    return told


def possible() -> bool:
    """Whether this PC's ffmpeg can change pace and height."""
    try:
        return " rubberband " in subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    except OSError:
        return False


def curves(length: float, words: list[dict], marks: list[tuple[float, float]], style: dict) -> tuple[np.ndarray, np.ndarray]:
    """For every 20 ms of the line: how many semitones higher, and how many decibels louder."""
    times = np.arange(0, length + STEP, STEP)
    tones, louder = np.full(len(times), style["lift"]), np.zeros(len(times))
    for word, (start, end) in zip(words, marks):
        if word.get("stress"):
            near = np.interp(times, [start - RISE, start + RISE, max(end - RISE, start + RISE), end + RISE], [0, 1, 1, 0])
            tones, louder = tones + near * style["stress"], louder + near * style["loud"]
    start, end = marks[-1]
    tones += np.interp(times, [start, max(end, start + 0.01)], [0, 1]) * style["ending"]
    return tones, louder


def shape(audio: np.ndarray, rate: int, words: list[dict], marks: list[tuple[float, float]], delivery: str):
    """The line with feeling, and the new times of its words. The timbre of the voice stays."""
    style = FEELINGS.get(delivery, FEELINGS["explain"])
    tones, louder = curves(len(audio) / rate, words, marks, style)
    place = np.arange(len(audio)) / rate
    gain = 10 ** (np.interp(place, np.arange(len(louder)) * STEP, louder) / 20)
    ratio = 2 ** (tones / 12)
    orders = [
        f"{i * STEP:.2f} rubberband pitch {now:.4f}" for i, (was, now) in enumerate(itertools.pairwise(ratio), 1) if was != now
    ]
    stretch = f"rubberband=tempo={style['pace']}:pitch={ratio[0]:.4f}:formant=preserved:pitchq=consistency"
    chain = (f"asendcmd=c='{';'.join(orders)}'," if orders else "") + f"asetnsamples={int(STEP * rate)}:p=0," + stretch
    done = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "-", "-af", chain, "-f", "f32le", "-"],
        input=(audio * gain).astype(np.float32).tobytes(), capture_output=True, check=True,
    )  # fmt: skip
    out = np.frombuffer(done.stdout, np.float32).astype(np.float64)
    peak = np.abs(out).max()
    out = out * min(1.0, 0.95 / max(peak, 1e-6))
    return out, [(start / style["pace"], end / style["pace"]) for start, end in marks]


def lively(pitch: np.ndarray, loud: np.ndarray) -> float:
    """How much the melody and the loudness move in a take: a flat reading is near 0, a lively one near 1."""
    if len(pitch) < 10:
        return 0.0
    tones = 12 * np.log2(pitch / np.median(pitch))
    moves = float(np.percentile(tones, 90) - np.percentile(tones, 10))
    return min(moves, 14.0) / 14.0 + min(float(np.std(loud)), 8.0) / 16.0
