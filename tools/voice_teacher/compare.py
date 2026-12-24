"""Measures versions of the voice on lines that were kept out of the training.

python compare.py --name teacher --runs v1 v2 v3
python compare.py --name teacher --ways 1.0 1.2 "0.8 <happy>"     the untrained model, spoken more freely or with a feeling

From each run it takes the save with the best check and the last one, and always the untrained model. Every version says
the kept lines and the lines of listen.py three times. All takes count, not only the best, so luck matters less:

words   how much of the text a speech-to-text model hears back, 1 is all of it
like    how much the voice print is like the speaker's own recordings
pitch   how lively the melody is: the spread of the pitch in semitones
speed   letters per second
pauses  the share of the time that is quiet
ended   the share of takes that stopped by themselves

The row "real" is the speaker. The nearer to it, the better.
"""

import argparse
import gc
import json
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from train import read_rows, split
from videos import loudness
from words import agreement, joined, plain, save, text_of

RATE = 16000
TAKES = 3
KINDS = ("words", "like", "pitch", "speed", "pauses", "ended")


def pitch_of(audio: np.ndarray, rate: int = RATE) -> np.ndarray:
    """The pitch in Hz of every 20 ms that has one, from how well the sound fits itself one swing later."""
    size, step, low, high = rate // 25, rate // 50, rate // 400, rate // 70
    if len(audio) < size + high:
        return np.array([])
    starts = np.arange(0, len(audio) - size - high, step)
    level = np.array([np.sqrt(np.mean(audio[s : s + size] ** 2)) for s in starts])
    found = []
    for start in starts[level > 0.1 * np.percentile(level, 95)]:
        part = audio[start : start + size]
        later = np.lib.stride_tricks.sliding_window_view(audio[start : start + size + high], size)[low : high + 1]
        fit = later @ part / (np.linalg.norm(later, axis=1) * np.linalg.norm(part) + 1e-9)
        tops = np.flatnonzero((fit[1:-1] >= fit[:-2]) & (fit[1:-1] > fit[2:]) & (fit[1:-1] > max(0.7, 0.92 * fit.max()))) + 1
        if len(tops):  # the first swing that fits nearly as well as the best; a later one would be an octave too low
            found.append(rate / (low + int(tops[0])))
    return np.array(found)


def way_of_speaking(audio: np.ndarray, text: str) -> dict[str, float]:
    """The melody, the speed and the pauses of a take at 16 kHz."""
    pitch, level = pitch_of(audio), loudness(audio, RATE)
    tones = 12 * np.log2(pitch / np.median(pitch)) if len(pitch) else np.zeros(1)
    return {
        "pitch": float(np.percentile(tones, 90) - np.percentile(tones, 10)),
        "speed": len(plain(text)) / (len(audio) / RATE),
        "pauses": float(np.mean(level < np.percentile(level, 95) - 25)),
    }


def saves_to_try(home: Path, runs: list[str], count: int = 0) -> dict[str, Path | None]:
    """The untrained model, and from every run the save with the best check, the last one and `count` others between."""
    found: dict[str, Path | None] = {"untrained": None}
    for run in runs:
        saves = sorted(folder.parent for folder in (home / "runs" / run).glob("step_*/done"))
        if not saves:
            raise SystemExit(f"The run {run} has no finished save")
        best = min(saves, key=lambda folder: json.loads((folder / "done").read_text(encoding="utf-8"))["check"])
        found |= {
            f"{run}/{folder.name}": folder
            for folder in sorted({best, saves[-1], *saves[:: max(1, len(saves) // count)]} if count else {best, saves[-1]})
        }
    return found


def way_of(version: str) -> tuple[float, str]:
    """How freely a version speaks, and the feeling it is asked for: "untrained at 0.8 <happy>"."""
    temperature, _, feeling = version.partition(" at ")[2].partition(" ")
    return float(temperature or 0.8), feeling


def table(measured: dict[str, list[dict]]) -> str:
    """One line for each version, over all languages and for each one."""
    out = [f"{'':30}{'':5}" + "".join(f"{kind:>8}" for kind in KINDS)]
    for version, takes in measured.items():
        for lang in ("all", "en", "kn", "hi"):
            mine = [take for take in takes if lang in ("all", take["lang"])]
            if mine:
                means = [np.mean([take[kind] for take in mine if kind in take] or [np.nan]) for kind in KINDS]
                out.append(f"{version if lang == 'all' else '':30}{lang:5}" + "".join(f"{mean:8.2f}" for mean in means))
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="teacher")
    ap.add_argument("--runs", nargs="+", default=[])
    ap.add_argument("--ways", nargs="+", default=[], help="temperatures, each with a feeling after it if wanted")
    ap.add_argument("--saves", type=int, default=0, help="also about this many saves from the whole of each run")
    ap.add_argument("--voice", help="speak in this voice, and compare the voice prints with it")
    ap.add_argument("--models", type=Path, default=HERE.parent.parent / "data" / "voices" / "teacher")
    o = ap.parse_args()

    import soundfile as sf
    import torch
    from listen import LINES
    from mio import Voice, prompt
    from recordings import load, marked_words
    from videos import Ear

    home = o.models / "voices" / o.name
    device = "cuda" if torch.cuda.is_available() else "cpu"
    learned, kept = split(read_rows(home), home)
    lines = [(row["id"], row["lang"], row["text"], None) for row in kept]
    lines += [(f"{lang}_{n}", lang, line, way) for lang, group in LINES.items() for n, (way, line) in enumerate(group)]

    out = (
        home / "compare" / f"{len(kept)}_kept{'_' + o.voice if o.voice else ''}"
    )  # more recordings bring more kept lines, and then all are measured again
    out.mkdir(parents=True, exist_ok=True)

    ear = Ear(o.models / "ear", device)

    def own(row: dict) -> np.ndarray:
        return load(home / "video_clips" / f"{row['id']}.wav", RATE)

    prints: dict[str, list[np.ndarray]] = {}
    for row in learned:
        if (home / "video_clips" / f"{row['id']}.wav").exists():
            prints.setdefault(row["lang"], []).append(ear.print_of(own(row)))
    if o.voice:
        prints = {
            "made": [ear.print_of(load(file, RATE)) for file in sorted((o.models / "voices" / o.voice / "made").glob("*.wav"))]
        }
    prints["all"] = [one for group in prints.values() for one in group]
    middle = {lang: np.mean(group, axis=0) / np.linalg.norm(np.mean(group, axis=0)) for lang, group in prints.items()}

    def measure(audio: np.ndarray, lang: str, text: str) -> dict:
        like = float(ear.print_of(audio) @ middle.get(lang, middle["all"]))
        return {"lang": lang, "said": text, "like": like} | way_of_speaking(audio, text)

    def said(line: str) -> str:
        return " ".join(word["text"] for word in marked_words(line))

    target = out / "measures.json"
    done = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    if "real" not in done:
        done["real"] = []
        for row in kept:
            clip = home / "video_clips" / f"{row['id']}.wav"
            if clip.exists():
                done["real"].append(measure(own(row), row["lang"], said(row["text"])) | {"file": str(clip), "ended": 1.0})
        save(target, done)
    versions = saves_to_try(home, o.runs, o.saves) | {f"untrained at {way}": None for way in o.ways}
    for version, adapter in versions.items():
        if version in done:
            continue
        torch.manual_seed(0)
        voice = Voice(o.models, o.voice or o.name, adapter, trained=bool(adapter))
        temperature, feeling = way_of(version)
        folder = out / re.sub(r"[^\w.]+", "_", version)
        folder.mkdir(exist_ok=True)
        takes = []
        for name, lang, line, way in lines:
            text = prompt(marked_words(line), way, voice.learned) if way else line
            if feeling:
                text = f"{re.sub(r' <[a-z]+>$', '', text)} {feeling}"
            for number, (audio, ended) in enumerate(voice.takes(text, TAKES, 20, temperature)):
                file = folder / f"{name}_{number}.wav"
                sf.write(file, audio, voice.rate)
                takes.append(measure(load(file, RATE), lang, said(line)) | {"file": str(file), "ended": float(ended)})
        done[version] = takes
        save(target, done)
        print(f"{version}: {len(takes)} takes", flush=True)
        del voice
        gc.collect()
        torch.cuda.empty_cache()

    if any("words" not in take for takes in done.values() for take in takes):
        del ear
        gc.collect()
        torch.cuda.empty_cache()
        sys.path.insert(0, str(o.models / "writer"))  # the model brings its own program
        from cache_fix import fix_cache
        from indic_transcribe import IndicTranscribe

        writer = IndicTranscribe.from_pretrained(str(o.models / "writer"))
        fix_cache(writer.model)
        for takes in done.values():
            for take in takes:
                if "words" not in take:
                    take["heard"] = joined(text_of(writer.transcribe(take["file"], lang=take["lang"])))
                    take["words"] = agreement(take["heard"], take["said"])
            save(target, done)
    shown = table(done)
    (out / "table.txt").write_text(shown + "\n", encoding="utf-8")
    print(shown)


if __name__ == "__main__":
    main()
