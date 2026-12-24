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
    "story": dict(pace=0.94, range=1.25, lift=0.2, stress_pitch=2.4, stress_long=1.45, stress_energy=0.35, ending=0.0),
    "excited": dict(pace=1.02, range=1.45, lift=1.4, stress_pitch=3.4, stress_long=1.45, stress_energy=0.60, ending=0.5),
    "thinking": dict(pace=0.84, range=1.05, lift=-0.4, stress_pitch=1.8, stress_long=1.60, stress_energy=0.20, ending=0.8),
    "serious": dict(pace=0.88, range=0.95, lift=-0.8, stress_pitch=2.0, stress_long=1.60, stress_energy=0.40, ending=-1.2),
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


SENTENCE_GAP = 0.35  # seconds of silence after a sentence that has no pause mark
COMMA_GAP = 0.22  # the most silence after a comma
RUN_ON = 0.12  # the most silence inside a sentence when the talk runs on: as long as the silence in a hard consonant
QUIET_BEFORE, QUIET_AFTER = 0.06, 0.12  # silence kept at the ends of a line; videogen/timeline.py counts on these


def quiet_frames(audio: np.ndarray, rate: int) -> tuple[np.ndarray, int]:
    """Which hundredths of a second are silent, and how many samples each has."""
    step = rate // 100
    level = np.sqrt(np.mean(audio[: len(audio) // step * step].reshape(-1, step) ** 2, axis=1))
    return level < np.percentile(level, 98) * 0.013, step


def find_silence(quiet: np.ndarray, step: int, end: int, start: int, rate: int) -> tuple[int, int] | None:
    """The longest silence around the join of two words, in samples."""
    near = int(0.12 * rate)
    best, first = None, None
    for index in range(len(quiet) + 1):
        if index < len(quiet) and quiet[index]:
            first = index if first is None else first
        elif first is not None:
            begin, finish = first * step, index * step
            touches = finish > end - near and begin < start + near
            if touches and (best is None or finish - begin > best[1] - best[0]):
                best = begin, finish
            first = None
    return best


def wanted_gap(word: dict, runs_on: bool = False) -> tuple[float, bool] | None:
    """The silence wanted after a word, and whether a shorter one must be made longer."""
    if word.get("pause_after", 0.0) > 0:
        return word["pause_after"], True
    last = word["text"].rstrip("\"'\u201d\u2019)")[-1:]
    if last and last in ".?!\u0964":
        return SENTENCE_GAP, False
    if last and last in ",;:":
        return COMMA_GAP, False
    if runs_on:
        return RUN_ON, False
    return None


def set_pauses(
    audio: np.ndarray, words: list[dict], marks: list[tuple[int, int]], rate: int, runs_on: bool = False
) -> tuple[np.ndarray, list[dict]]:
    """Give every pause its wanted length, counting the silence the voice already made. Marks are in samples.

    When the talk runs on, a stop the voice made inside a sentence is shortened too.
    """
    audio = audio.copy()
    quiet, step = quiet_frames(audio, rate)
    fade = int(0.012 * rate)
    starts, ends = [float(start) for start, _ in marks], [float(end) for _, end in marks]
    pieces, cursor, moved = [], 0, 0
    for index, word in enumerate(words):
        starts[index] += moved
        wanted = wanted_gap(word, runs_on) if index < len(words) - 1 else None
        if wanted is None:
            ends[index] += moved
            continue
        gap, stretch = wanted
        end, start = marks[index][1], marks[index + 1][0]
        silence = find_silence(quiet, step, end, start, rate)
        if silence is None:  # the words touch: cut at the quietest point between them
            low = max(cursor, end - int(0.02 * rate))
            high = max(low + fade, min(start + int(0.01 * rate), len(audio)))
            window = int(0.01 * rate)
            level = np.convolve(audio[low:high] ** 2, np.ones(window) / window, mode="same")
            silence = (low + int(np.argmin(level)),) * 2
        begin, finish = max(silence[0], cursor), max(silence[1], cursor)
        change = int(gap * rate) - (finish - begin)
        ends[index] = min(ends[index], begin) + moved
        if change > 0 and not stretch:
            continue
        if change < 0:  # keep the edges of the silence, where the breath of the words is
            left = begin + int(gap * rate) // 2
            right, added = left - change, 0
        else:
            left = right = (begin + finish) // 2
            added = change
        piece = audio[cursor:left].copy()
        tail = min(fade, len(piece))
        piece[len(piece) - tail :] *= np.linspace(1, 0, tail)
        pieces += [piece, np.zeros(added)]
        head = min(fade, len(audio) - right)
        audio[right : right + head] *= np.linspace(0, 1, head)
        cursor, moved = right, moved + change
        starts[index + 1] = max(starts[index + 1], finish)
    pieces.append(audio[cursor:])
    timed = [{"text": word["text"], "start": a / rate, "end": max(a, b) / rate} for word, a, b in zip(words, starts, ends)]
    return np.concatenate(pieces), timed


def save(line: dict, audio: np.ndarray, words: list[dict], rate: int) -> None:
    """Trim the silence at both ends, then write the sound and the word times."""
    quiet, step = quiet_frames(audio, rate)
    loud = np.flatnonzero(~quiet)
    begin = max(0, int(loud[0] * step - QUIET_BEFORE * rate))
    finish = min(len(audio), int((loud[-1] + 1) * step + QUIET_AFTER * rate))
    audio = audio[begin:finish].copy()
    tail = int(0.06 * rate)
    audio[-tail:] *= np.linspace(1, 0, tail)
    length = len(audio) / rate
    for word in words:
        word["start"] = round(min(max(0.0, word["start"] - begin / rate), length), 3)
        word["end"] = round(min(max(word["start"], word["end"] - begin / rate), length), 3)
    target = Path(line["wav"])
    target.parent.mkdir(parents=True, exist_ok=True)
    sf.write(target, np.clip(audio, -1, 1), rate, subtype="PCM_16")
    timing = {"duration": length, "words": words}
    target.with_suffix(".json").write_text(json.dumps(timing, ensure_ascii=False), encoding="utf-8")
    print(f"spoken {line['id']}", flush=True)


def run(speaker_class) -> None:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    speaker = speaker_class(Path(job["model_dir"]), job["voice"], job["language"])
    for line in job["lines"]:
        audio, words = speaker.speak(line)
        save(line, audio, words, speaker.rate)
