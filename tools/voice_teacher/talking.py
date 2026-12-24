"""Measures how people talk in the videos: where they pause and for how long, how fast they go, how lively the melody is.

python talking.py --folder ..\\..\\data\\voices\\youtube

Only numbers and single words are kept, nobody's voice. So everyone in the videos can be measured, also with a little
noise behind them. The speaker's own pieces are measured apart from the others.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from compare import RATE, way_of_speaking
from videos import loudness, unpack
from words import good, spoken

HEARD = 15.0  # dB; with more noise behind the voice, its pauses cannot be seen
PAUSE = 0.15  # seconds; shorter silences belong to letters such as p and t


def silences(audio: np.ndarray, rate: int = RATE) -> list[tuple[float, float]]:
    """The pauses inside a piece, in seconds."""
    level = loudness(audio, rate)
    floor, top = np.percentile(level, 5), np.percentile(level, 95)
    quiet = level < max(top - 25, floor + 0.25 * (top - floor))
    edges = np.flatnonzero(np.diff(np.concatenate([[0], quiet.astype(int), [0]])))
    found = [(start / 100, end / 100) for start, end in zip(edges[::2], edges[1::2])]
    return [(start, end) for start, end in found if end - start >= PAUSE and start > 0.1 and end < len(level) / 100 - 0.1]


def spread(values: list[float]) -> dict[str, float]:
    """A few numbers that show how a value varies."""
    shares = (10, 25, 50, 75, 90)
    return {str(n): round(float(x), 2) for n, x in zip(shares, np.percentile(values, shares))} if values else {}


def around(pauses: list[tuple[float, float]], words: list[str], times: list[tuple[float, float]]) -> list[tuple[str, str]]:
    """The words before and after each pause."""
    found = []
    for start, end in pauses:
        middle = (start + end) / 2
        after = next((n for n, (begin, _) in enumerate(times) if begin >= middle), None)
        if after:
            found.append((words[after - 1], words[after]))
    return found


def main() -> None:
    import torch
    from align import Aligner
    from recordings import load

    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", type=Path, required=True)
    ap.add_argument("--name", default="teacher")
    ap.add_argument("--models", type=Path, default=HERE.parent.parent / "data" / "voices" / "teacher")
    o = ap.parse_args()
    home = o.models / "voices" / o.name
    rows = json.loads((home / "video_pieces.json").read_text(encoding="utf-8"))
    heard = json.loads((home / "words.json").read_text(encoding="utf-8"))
    aligner = Aligner(o.models / "aligner", "cuda" if torch.cuda.is_available() else "cpu")
    found: dict[str, dict] = {}
    for file in unpack(o.folder):
        mine = [row for row in rows if row["file"] == file.name and row["behind"] >= HEARD]
        audio = load(file, RATE) if mine else np.zeros(0)
        for row in mine:
            part = audio[int(row["start"] * RATE) : int(row["end"] * RATE)]
            words = heard.get(row["id"])
            who = (spoken(words["langs"]) if words and good(words) else None) or "others"
            group = found.setdefault(who, {"seconds": 0.0, "pauses": [], "between": [], "pitch": [], "words": 0, "at": []})
            pauses = silences(part)
            edges = [0.0, *(edge for pause in pauses for edge in pause), len(part) / RATE]
            group["seconds"] += len(part) / RATE
            group["pauses"] += [end - start for start, end in pauses]
            group["between"] += [end - start for start, end in zip(edges[::2], edges[1::2])]
            group["pitch"].append(way_of_speaking(part, "")["pitch"])
            if who != "others":
                said = words["text"].split()
                group["words"] += len(said)
                try:
                    group["at"] += around(pauses, said, aligner.words(part, RATE, said)[0])
                except ValueError:
                    pass
        print(file.name, flush=True)
    result = {}
    for who, group in found.items():
        minutes = group["seconds"] / 60
        result[who] = {
            "minutes": round(minutes, 1),
            "pauses_a_minute": round(len(group["pauses"]) / minutes, 1),
            "pause_seconds": spread(group["pauses"]),
            "seconds_between_pauses": spread(group["between"]),
            "melody_semitones": spread(group["pitch"]),
            "words_a_minute": round(group["words"] / minutes),
            "before_a_pause": Counter(before for before, _ in group["at"]).most_common(25),
            "after_a_pause": Counter(after for _, after in group["at"]).most_common(25),
        }
    target = home / "way_of_talking.json"
    target.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
