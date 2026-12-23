"""What the voice engines have in common: speaking styles, pauses and saving."""

import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

# pace: speaking speed. range: how far pitch moves around its middle (1 = the
# model's own choice). lift: pitch shift in semitones. stress_*: added on
# stressed words. ending: pitch slide on the last word, in semitones.
DELIVERY = {
    "explain": dict(pace=0.95, range=1.10, lift=0.0, stress_pitch=2.2, stress_long=1.45, stress_energy=0.35, ending=0.0),
    "stress": dict(pace=0.86, range=1.20, lift=0.0, stress_pitch=3.2, stress_long=1.75, stress_energy=0.55, ending=-1.0),
    "question": dict(pace=0.95, range=1.25, lift=0.5, stress_pitch=2.5, stress_long=1.42, stress_energy=0.30, ending=2.5),
    "wonder": dict(pace=0.93, range=1.40, lift=1.0, stress_pitch=3.0, stress_long=1.60, stress_energy=0.40, ending=0.0),
    "calm": dict(pace=0.90, range=0.92, lift=-0.5, stress_pitch=1.6, stress_long=1.35, stress_energy=0.20, ending=-0.5),
    "recap": dict(pace=0.93, range=1.10, lift=0.0, stress_pitch=2.2, stress_long=1.50, stress_energy=0.35, ending=-0.8),
}


def smooth(values: np.ndarray, width: int) -> np.ndarray:
    if len(values) < 3 or width < 2:
        return values
    window = np.hanning(width + 2)[1:-1]
    padded = np.pad(values, width, mode="edge")
    return np.convolve(padded, window / window.sum(), mode="same")[width:-width]


def stress_shift(natural: float, style: dict) -> float:
    """How many semitones to raise a stressed word whose own pitch is `natural` semitones from the line's middle.

    A word the voice already lifts needs less, and one near a falling end needs
    more, so every stressed word stands out and none of them squeaks.
    """
    wanted = min(max(natural + style["stress_pitch"], 0.9 * style["stress_pitch"]), 6.5)
    return min(max(wanted - natural, 0.0), 7.0)


def add_pauses(audio: np.ndarray, words: list[dict], marks: list[tuple[int, int]], rate: int) -> tuple[np.ndarray, list[dict]]:
    """Insert the marked pauses at the quietest point between two words. Marks are in samples."""
    audio = audio.copy()
    pieces, cursor, added, result = [], 0, 0, []
    fade = int(0.012 * rate)
    for index, (word, (start, end)) in enumerate(zip(words, marks)):
        result.append({"text": word["text"], "start": (start + added) / rate, "end": (end + added) / rate})
        pause = word.get("pause_after", 0.0)
        if pause <= 0 or index == len(words) - 1:
            continue
        low = max(cursor, end - int(0.02 * rate))
        high = max(low + fade, min(marks[index + 1][0] + int(0.01 * rate), len(audio)))
        window = int(0.01 * rate)
        level = np.convolve(audio[low:high] ** 2, np.ones(window) / window, mode="same")
        cut = low + int(np.argmin(level))
        piece = audio[cursor:cut].copy()
        tail = min(fade, len(piece))
        piece[-tail:] *= np.linspace(1, 0, tail)
        silence = int(pause * rate)
        pieces += [piece, np.zeros(silence)]
        head = min(fade, len(audio) - cut)
        audio[cut : cut + head] *= np.linspace(0, 1, head)
        cursor, added = cut, added + silence
    pieces.append(audio[cursor:])
    return np.concatenate(pieces), result


def save(line: dict, audio: np.ndarray, words: list[dict], rate: int) -> None:
    """Trim the long silence at both ends, then write the sound and the word times."""
    keep = int(0.06 * rate)
    begin = max(0, int(words[0]["start"] * rate) - keep)
    finish = min(len(audio), int(words[-1]["end"] * rate) + int(0.18 * rate))
    audio = audio[begin:finish].copy()
    audio[-keep:] *= np.linspace(1, 0, keep)
    for word in words:
        word["start"] = round(max(0.0, word["start"] - begin / rate), 3)
        word["end"] = round(word["end"] - begin / rate, 3)
    target = Path(line["wav"])
    target.parent.mkdir(parents=True, exist_ok=True)
    sf.write(target, np.clip(audio, -1, 1), rate, subtype="PCM_16")
    timing = {"duration": len(audio) / rate, "words": words}
    target.with_suffix(".json").write_text(json.dumps(timing, ensure_ascii=False), encoding="utf-8")
    print(f"spoken {line['id']}", flush=True)


def run(speaker_class) -> None:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    speaker = speaker_class(Path(job["model_dir"]), job["voice"], job["language"])
    for line in job["lines"]:
        audio, words = speaker.speak(line)
        save(line, audio, words, speaker.rate)
