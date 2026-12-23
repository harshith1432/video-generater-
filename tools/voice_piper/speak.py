# SPDX-License-Identifier: GPL-3.0-or-later
"""Speak lesson lines with a Piper voice: `python speak.py job.json`.

Piper has no controls for stress. This sets the length of each sound inside the
model, then shapes the pitch of the finished sound with Praat.
"""

import json
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np
import onnxruntime as ort
import parselmouth
from parselmouth.praat import call
from piper_tts.phonemize_espeak import EspeakPhonemizer
from prepare_model import LENGTHS, prepare

sys.path.insert(0, str(Path(__file__).parent.parent))
from voice_shared import DELIVERY, run, set_pauses, smooth, stress_shift

FRAME = 256  # audio samples for each unit of length
VOWELS = set("aeiouæɑɐɒɔəɛɜɪʊʌɨʉøœyɯɤɵɘ")
LONG = set("ːˑ")
STEP = 0.005  # seconds between pitch points


class Speaker:
    def __init__(self, model_dir: Path, voice: str, language: str):
        settings = json.loads((model_dir / f"{voice}.onnx.json").read_text(encoding="utf-8"))
        model = model_dir / f"{voice}-expressive.onnx"
        if not model.exists():
            prepare(model_dir / f"{voice}.onnx", model)
        self.session = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])
        self.inputs = {item.name for item in self.session.get_inputs()}
        self.rate = settings["audio"]["sample_rate"]
        self.ids = settings["phoneme_id_map"]
        self.espeak = settings["espeak"]["voice"]
        self.noise = settings["inference"].get("noise_scale", 0.667)
        self.phonemizer = EspeakPhonemizer()

    def sounds(self, text: str) -> list[str]:
        """The sounds of a text. Each sentence keeps its closing mark."""
        joined: list[str] = []
        for sentence in self.phonemizer.phonemize(self.espeak, unicodedata.normalize("NFC", text)):
            joined += [" ", *sentence] if joined else sentence
        return [sound for sound in joined if sound in self.ids]

    def word_sounds(self, words: list[dict]) -> list[list[str]]:
        """Sounds of each word, from the whole line when its spaces match the words."""
        groups: list[list[str]] = [[]]
        for sound in self.sounds(" ".join(word["text"] for word in words)):
            if sound == " ":
                if groups[-1]:
                    groups.append([])
            else:
                groups[-1].append(sound)
        groups = [group for group in groups if group]
        if len(groups) != len(words):
            groups = [[sound for sound in self.sounds(word["text"]) if sound != " "] for word in words]
        return groups

    def speak(self, line: dict) -> tuple[np.ndarray, list[dict]]:
        words, style = line["words"], DELIVERY[line["delivery"]]
        groups = self.word_sounds(words)
        # Piper expects a start mark, then every sound followed by a filler, then an end mark.
        ids, owner = [*self.ids["^"], *self.ids["_"]], [None, None]
        names = [None, None]
        for index, group in enumerate(groups):
            for sound in group if index == 0 else [" ", *group]:
                ids += [*self.ids[sound], *self.ids["_"]]
                place = index if sound != " " and not re.fullmatch(r"[^\w]", sound) or sound in LONG else None
                owner += [place, place]
                names += [sound, sound]
        ids += self.ids["$"]
        owner.append(None)
        names.append(None)

        feed = {
            "input": np.array([ids], dtype=np.int64),
            "input_lengths": np.array([len(ids)], dtype=np.int64),
            "scales": np.array([self.noise, 1 / (style["pace"] * line.get("pace", 1.0)), 0.0], dtype=np.float32),
        }
        if "sid" in self.inputs:
            feed["sid"] = np.array([0], dtype=np.int64)
        blank = np.zeros((1, 1, len(ids)), np.float32)
        natural = self.session.run([LENGTHS], {**feed, "wanted_lengths": blank, "fixed": np.float32([0])})[0].reshape(-1)
        wanted = np.maximum(natural, 0.05)
        for k, place in enumerate(owner):
            if place is not None and words[place]["stress"]:
                vowel = names[k] in VOWELS or names[k] in LONG
                wanted[k] *= style["stress_long"] if vowel else 1 + (style["stress_long"] - 1) * 0.4
        wanted = np.ceil(wanted) - 0.01  # the model rounds up, so ask for just under a whole number
        audio = self.session.run(
            ["output"],
            {**feed, "wanted_lengths": wanted.reshape(1, 1, -1).astype(np.float32), "fixed": np.float32([1])},
        )[0].reshape(-1)
        edges = np.concatenate([[0], np.cumsum(np.ceil(wanted))]).astype(int) * FRAME
        marks = []
        for index in range(len(words)):
            own = [k for k, place in enumerate(owner) if place == index]
            marks.append((int(edges[own[0]]), int(edges[own[-1] + 1])) if own else (marks[-1][1] if marks else 0,) * 2)
        audio = self.shape_pitch(audio.astype(np.float64), words, marks, style)
        return set_pauses(audio, words, marks, self.rate)

    def shape_pitch(self, audio: np.ndarray, words: list[dict], marks: list[tuple[int, int]], style: dict) -> np.ndarray:
        sound = parselmouth.Sound(audio, self.rate)
        manipulation = call(sound, "To Manipulation", 0.01, 75, 500)
        tier = call(manipulation, "Extract pitch tier")
        count = call(tier, "Get number of points")
        if count < 2:
            return audio
        times = np.array([call(tier, "Get time from index", k) for k in range(1, count + 1)])
        pitch = np.array([call(tier, "Get value at index", k) for k in range(1, count + 1)])

        middle = np.exp(np.mean(np.log(pitch)))
        natural = 12 * np.log2(pitch / middle) * style["range"]
        grid = np.arange(0, len(audio) / self.rate + STEP, STEP)
        shift, louder = np.full(len(grid), style["lift"], dtype=np.float64), np.zeros(len(grid))
        for word, (start, end) in zip(words, marks):
            if word["stress"]:
                inside = slice(int(start / self.rate / STEP), int(end / self.rate / STEP) + 1)
                own = natural[(times >= start / self.rate) & (times <= end / self.rate)]
                shift[inside] += stress_shift(float(np.median(own)) if len(own) else 0.0, style)
                louder[inside] += style["stress_energy"] * 5  # decibels
        if style["ending"]:
            begin, finish = (int(mark / self.rate / STEP) for mark in marks[-1])
            shift[begin:finish] += np.linspace(0, style["ending"], max(0, min(finish, len(shift)) - begin))
            shift[finish:] += style["ending"]
        shift, louder = smooth(shift, 13), smooth(louder, 13)

        shaped = pitch * 2 ** (np.interp(times, grid, shift) / 12) * (pitch / middle) ** (style["range"] - 1)
        call(tier, "Remove points between", 0, len(audio) / self.rate + 1)
        for time, value in zip(times, shaped):
            call(tier, "Add point", float(time), float(np.clip(value, 60, 480)))
        call([tier, manipulation], "Replace pitch tier")
        changed = call(manipulation, "Get resynthesis (overlap-add)").values[0][: len(audio)]
        changed = np.pad(changed, (0, len(audio) - len(changed)))
        return changed * 10 ** (np.interp(np.arange(len(audio)) / self.rate, grid, louder) / 20)


if __name__ == "__main__":
    run(Speaker)
