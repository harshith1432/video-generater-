"""Speak lesson lines with Kokoro: `python speak.py job.json`.

The job lists lines as words with stress and pause marks. For each line this
writes a WAV file and the start and end time of every word.
"""

import re
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from kokoro_onnx.tokenizer import Tokenizer
from prepare_model import DURATION, FRAMES, PITCH, prepare

sys.path.insert(0, str(Path(__file__).parent.parent))
from voice_shared import DELIVERY, add_pauses, run, smooth, stress_shift

RATE = 24000
FRAME = 600  # audio samples per duration frame; pitch and energy have two values per frame
VOWELS = set("aeiouæɑɐɒɔəɚɛɜɪʊʌᵻAIOQWYᵊɨʉøœyɯɤ")
PUNCTUATION = set(",.;:!?—…")


def group_phonemes(phonemes: str, singles: list[str]) -> list[tuple[int, int]]:
    """Find which part of the sentence's phonemes belongs to each word.

    espeak joins small words ("of the" becomes one group), so spaces cannot be
    counted. Align the sentence with the words spoken one at a time instead.
    """
    joined, owner = "", []
    for index, single in enumerate(singles):
        for char in single:
            joined += char
            owner.append(index)
    n, m = len(phonemes), len(joined)
    cost = np.zeros((n + 1, m + 1))
    cost[:, 0], cost[0, :] = np.arange(n + 1), np.arange(m + 1)
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            a, b = phonemes[i - 1], joined[j - 1]
            swap = 0 if a == b else (0.6 if a in VOWELS and b in VOWELS else 1.4)
            cost[i, j] = min(cost[i - 1, j - 1] + swap, cost[i - 1, j] + 1, cost[i, j - 1] + 1)
    word_of = [-1] * n
    i, j = n, m
    while i and j:
        a, b = phonemes[i - 1], joined[j - 1]
        swap = 0 if a == b else (0.6 if a in VOWELS and b in VOWELS else 1.4)
        if np.isclose(cost[i, j], cost[i - 1, j - 1] + swap):
            if a not in " " and a not in PUNCTUATION:
                word_of[i - 1] = owner[j - 1]
            i, j = i - 1, j - 1
        elif np.isclose(cost[i, j], cost[i - 1, j] + 1):
            i -= 1
        else:
            j -= 1
    spans = []
    cursor = 0
    for index in range(len(singles)):
        hits = [k for k in range(n) if word_of[k] == index and k >= cursor]
        start, end = (hits[0], hits[-1] + 1) if hits else (cursor, cursor)
        spans.append((start, end))
        cursor = end
    return spans


def mark_stress(part: str) -> str:
    """Make sure a stressed word carries primary stress on one vowel."""
    if "ˈ" in part:
        return part
    if "ˌ" in part:
        return part.replace("ˌ", "ˈ", 1)
    for index, char in enumerate(part):
        if char in VOWELS:
            return part[:index] + "ˈ" + part[index:]
    return part


class Speaker:
    def __init__(self, model_dir: Path, voice: str, language: str):
        self.rate, self.language = RATE, language
        model = model_dir / "kokoro-v1.0-expressive.onnx"
        if not model.exists():
            prepare(model_dir / "kokoro-v1.0.onnx", model)
        self.session = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])
        self.style = np.load(model_dir / "voices-v1.0.bin")[voice]
        self.tokenizer = Tokenizer()

    def phonemes(self, text: str) -> str:
        found = self.tokenizer.phonemize(text, self.language)
        return "".join(char for char in found if char in self.tokenizer.vocab)

    def speak(self, line: dict) -> tuple[np.ndarray, list[dict]]:
        words = line["words"]
        style = DELIVERY[line["delivery"]]
        text = " ".join(word["text"] for word in words)
        phonemes = self.phonemes(text)
        singles = [self.phonemes(re.sub(r"[^\w'’-]+", " ", word["text"])).strip() for word in words]
        spans = group_phonemes(phonemes, singles)

        # Rebuild the string with stress marks and remember where words moved to.
        built, moved, cursor = "", [], 0
        for word, (start, end) in zip(words, spans):
            built += phonemes[cursor:start]
            part = phonemes[start:end]
            if word["stress"]:
                part = mark_stress(part)
            moved.append((len(built), len(built) + len(part)))
            built += part
            cursor = end
        built += phonemes[cursor:]
        tokens = self.tokenizer.tokenize(built)
        if len(tokens) != len(built):
            raise RuntimeError(f"Some sounds in this line are not supported by the voice: {text}")
        if len(tokens) > 500:
            raise RuntimeError(f"This line is too long to speak in one go. Split it: {text[:60]}")
        first = 1  # position of the first real token after the start marker
        ids = np.array([[0, *tokens, 0]], dtype=np.int64)
        count = ids.shape[1]
        feed = {
            "tokens": ids,
            "style": self.style[len(tokens)].reshape(1, 256).astype(np.float32),
            "speed": np.array([style["pace"] * line.get("pace", 1.0)], dtype=np.float32),
        }
        neutral = {"pitch_scale": np.ones((1, 1), np.float32), "energy_add": np.zeros((1, 1), np.float32)}

        # Pass 1: natural length of each sound, then lengthen stressed words.
        raw = self.session.run([f"{DURATION}_raw"], {**feed, **neutral, "duration_scale": np.ones((1, count), np.float32)})[
            0
        ].reshape(-1)
        wanted = np.maximum(raw, 1.0)
        for word, (start, end) in zip(words, moved):
            if word["stress"]:
                for k in range(start, end):
                    gain = style["stress_long"] if built[k] in VOWELS else 1 + (style["stress_long"] - 1) * 0.5
                    wanted[first + k] *= gain
        edges = np.round(np.concatenate([[0.0], np.cumsum(wanted)]))
        frames = np.maximum(np.diff(edges), 1)
        feed["duration_scale"] = (frames / np.maximum(raw, 1e-4)).reshape(1, -1).astype(np.float32)

        # Pass 2: read the natural pitch, then shape it.
        f0 = self.session.run([f"{PITCH}_raw"], {**feed, **neutral})[0].reshape(-1)
        times = np.concatenate([[0], np.cumsum(frames)]).astype(int)
        voiced = f0 > 60
        middle = np.exp(np.mean(np.log(f0[voiced]))) if voiced.any() else 1.0
        natural = np.where(voiced, 12 * np.log2(np.maximum(f0, 1) / middle) * style["range"], np.nan)
        shift = np.full(len(f0), style["lift"], dtype=np.float64)
        energy = np.zeros(len(f0))
        for word, (start, end) in zip(words, moved):
            if word["stress"] and end > start:
                a, b = 2 * times[first + start], 2 * times[first + end]
                own = natural[a:b][voiced[a:b]]
                shift[a:b] += stress_shift(float(np.median(own)) if len(own) else 0.0, style)
                energy[a:b] += style["stress_energy"]
        spoken = [span for span in moved if span[1] > span[0]]
        if style["ending"] and spoken:
            a, b = 2 * times[first + spoken[-1][0]], 2 * times[first + spoken[-1][1]]
            shift[a:b] += np.linspace(0, style["ending"], b - a)
            shift[b:] += style["ending"]
        shift, energy = smooth(shift, 9), smooth(energy, 7)
        scale = 2 ** (shift / 12)
        if voiced.any():
            scale[voiced] *= (f0[voiced] / middle) ** (style["range"] - 1)
        feed["pitch_scale"] = scale.reshape(1, -1).astype(np.float32)
        feed["energy_add"] = energy.reshape(1, -1).astype(np.float32)
        audio, used = self.session.run(["audio", FRAMES], feed)
        audio = audio.reshape(-1).astype(np.float64)
        times = np.concatenate([[0], np.cumsum(used.reshape(-1))]).astype(int) * FRAME

        marks = [[int(times[first + s]), int(times[first + e])] for s, e in moved]
        return add_pauses(audio, words, marks, RATE)


if __name__ == "__main__":
    run(Speaker)
