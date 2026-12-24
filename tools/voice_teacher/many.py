"""Training data from the natural talk of many people, so that every voice learns how people really speak.

python many.py get        downloads about 23 GB. The Indian recordings need a signed-in account that accepted their terms
python many.py make       chooses lively, clear clips and turns them into training rows; continues after a stop
python train.py --name many --run m1 --epochs 2 --lr 5e-5 --save-every 200
python compare.py --name many --voice woman_1 --runs m1 --saves 4

Hindi and Kannada: IndicVoices-R, AI4Bharat, CC BY 4.0, https://huggingface.co/datasets/ai4bharat/indicvoices_r
English: DisfluencySpeech, AMAAI Lab, Apache-2.0, https://huggingface.co/datasets/amaai-lab/DisfluencySpeech

The model never learns whose voice a clip has: only the sound codes are taught, and the voice is added later.
"""

import argparse
import io
import json
import os
import random
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
RATE = 24000
INDIAN, ENGLISH = "ai4bharat/indicvoices_r", "amaai-lab/DisfluencySpeech"
HOURS = {"kn": 9.0, "hi": 8.0, "en": 7.0}  # Kannada gets most: it lost clear words in the first trainings
FACTS = ["verbatim", "speaker_id", "scenario", "utterance_pitch_mean", "utterance_pitch_std", "duration"]
KEPT = 8  # lines of each language that are never taught, for comparing
ONE_PERSON = 600.0  # seconds; nobody may shape the way of talking alone


def files_of(lang: str) -> list[tuple[str, str]]:
    """The files to use, spread evenly over the whole set."""
    if lang == "en":
        return [(ENGLISH, f"data/train-{n:05d}-of-00003.parquet") for n in range(3)]
    folder, count = ("Kannada", 61) if lang == "kn" else ("Hindi", 99)
    return [(INDIAN, f"{folder}/train-{round(n * (count - 1) / 23):05d}-of-{count:05d}.parquet") for n in range(24)]


def clean(text: str) -> str:
    """The words that were said. Empty when the text has marks for things that nobody can read aloud."""
    text = re.sub(r"\s+", " ", text or "").strip()
    return "" if re.search(r"[<>{}\[\]#@_=/+\\]|\d", text) or len(text.split()) < 4 else text


def without_marks(text: str) -> str:
    """The English set marks a filler as {F uh, } and a new start as [ I, + I ]. All of these words were spoken."""
    text = re.sub(r"\{[A-Z] ([^{}]*)\}", r"\1", text or "")
    return re.sub(r"(?<= )/(?= |$)|\[|\]|(?<= )\+(?= )|--", " ", text)


def number(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def choose(rows: list[dict], hours: float) -> list[dict]:
    """Unscripted clips of a useful length from the livelier half, in mixed order, with a limit for each person.

    The Indian set was already checked for noise and wrong words by its makers.
    """
    fit = [
        row for row in rows if 3 <= row["duration"] <= 14 and row["text"] and "read" not in str(row.get("scenario", "")).lower()
    ]
    if not fit:
        return []
    low, high = np.percentile([row["lively"] for row in fit], (50, 97))  # the very top are mistakes in the pitch
    fit = [row for row in fit if low <= row["lively"] <= high]
    random.Random(0).shuffle(fit)
    out, total, person = [], 0.0, {}
    for row in fit:
        who = row.get("speaker") or row["id"]
        if person.get(who, 0.0) + row["duration"] > ONE_PERSON and row["lang"] != "en":
            continue
        person[who] = person.get(who, 0.0) + row["duration"]
        total += row["duration"]
        out.append(row)
        if total >= hours * 3600:
            break
    return out


def sound_of(value, rate: int) -> np.ndarray:
    import soundfile as sf
    import torch
    import torchaudio.functional as F

    audio, own = sf.read(io.BytesIO(value["bytes"]), dtype="float32", always_2d=True)
    sound = torch.from_numpy(audio.mean(axis=1))
    sound = (F.resample(sound, own, rate) if own != rate else sound).numpy().astype(np.float64)
    return sound * min(0.95 / max(np.abs(sound).max(), 1e-6), 0.1 / max(np.sqrt(np.mean(sound**2)), 1e-6))


def look(path: Path, lang: str) -> list[dict]:
    """What is known about every clip of a file, without its sound where that is possible."""
    import pyarrow.parquet as pq
    from compare import pitch_of

    file, rows = pq.ParquetFile(path), []
    if lang == "en":
        for batch in file.iter_batches(batch_size=32, columns=["audio", "transcript_annotated", "transcript_a"]):
            for one in batch.to_pylist():
                audio = sound_of(one["audio"], 16000)
                pitch = pitch_of(audio)
                lively = float(np.std(pitch) / np.mean(pitch)) if len(pitch) else 0.0
                text = "" if "<" in (one["transcript_annotated"] or "") else clean(without_marks(one["transcript_a"]))
                rows.append({"text": text, "duration": len(audio) / 16000, "lively": lively})
    else:
        for one in file.read(columns=FACTS).to_pylist():
            mean, spread = number(one["utterance_pitch_mean"]), number(one["utterance_pitch_std"])
            lively = spread / mean if mean > 0 and spread > 0 else 0.0
            row = {"text": clean(one["verbatim"]), "duration": number(one["duration"]), "lively": lively}
            rows.append(row | {"speaker": one["speaker_id"], "scenario": one["scenario"]})
    return [row | {"id": f"{lang}_{path.stem[6:11]}_{n:05d}", "lang": lang, "place": n} for n, row in enumerate(rows)]


def get(folder: Path) -> None:
    from huggingface_hub import hf_hub_download

    for lang in HOURS:
        for repo, name in files_of(lang):
            hf_hub_download(repo, name, repo_type="dataset", local_dir=folder / repo.split("/")[1])
            print(name, flush=True)


def write(path: Path, text: str) -> None:
    half = path.with_suffix(".part")
    half.write_text(text, encoding="utf-8")
    os.replace(half, path)


def make(folder: Path, models: Path) -> None:
    import pyarrow.parquet as pq
    import soundfile as sf
    import torch
    from align import Aligner
    from mio import load_codec
    from recordings import CLEAR
    from videos import teaching_text

    device = "cuda" if torch.cuda.is_available() else "cpu"
    home = models / "voices" / "many"
    parts, clips = home / "parts", home / "video_clips"
    parts.mkdir(parents=True, exist_ok=True)
    clips.mkdir(exist_ok=True)
    codec, aligner = load_codec(models / "codec", device), Aligner(models / "aligner", device)
    everything, kept = [], {}
    for lang, hours in HOURS.items():
        plan = parts / f"{lang}_plan.json"
        paths = {path.stem[6:11]: path for path in (folder / repo.split("/")[1] / name for repo, name in files_of(lang))}
        if not plan.exists():
            rows = []
            for path in paths.values():
                rows += look(path, lang)
                print(f"looked at {path.name}: {len(rows)} clips so far", flush=True)
            chosen = choose(rows, hours)
            print(
                f"{lang}: {len(chosen)} of {len(rows)} clips, {sum(r['duration'] for r in chosen) / 3600:.1f} hours", flush=True
            )
            write(plan, json.dumps(chosen, ensure_ascii=False))
        chosen = json.loads(plan.read_text(encoding="utf-8"))
        holdout = {row["id"] for row in chosen[:KEPT]}
        for shard, path in paths.items():
            target = parts / f"{lang}_{shard}.jsonl"
            if not target.exists():
                mine, made, place = {r["place"]: r for r in chosen if r["id"].split("_")[1] == shard}, [], 0
                for batch in pq.ParquetFile(path).iter_batches(batch_size=16, columns=["audio"]):
                    for index in range(len(batch)):
                        row = mine.get(place)
                        place += 1
                        if not row:
                            continue
                        audio = sound_of(batch.column(0)[index].as_py(), RATE)
                        try:
                            text, sure = teaching_text(aligner, audio, RATE, row["text"])
                        except ValueError:
                            continue
                        if not sure >= CLEAR:
                            continue
                        sound = torch.from_numpy(audio.astype(np.float32)).to(device)
                        codes = codec.encode(sound, return_global=False).content_token_indices.tolist()
                        made.append({"id": row["id"], "lang": lang, "text": text, "codes": codes})
                        if row["id"] in holdout:
                            sf.write(clips / f"{row['id']}.wav", audio, RATE)
                write(target, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in made))
                print(f"{target.name}: {len(made)} of {len(mine)} clips used", flush=True)
            rows = [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()]
            everything += rows
            kept |= {row["id"]: row["id"] in holdout for row in rows}
    write(home / "split.json", json.dumps(kept))
    write(home / "data.jsonl", "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in everything))
    for lang in HOURS:
        mine = [row for row in everything if row["lang"] == lang]
        print(f"{lang}: {len(mine)} rows, {sum(len(row['codes']) for row in mine) / 25 / 3600:.1f} hours")
    print(f"{sum(kept.values())} lines are kept for comparing")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=("get", "make"))
    ap.add_argument("--models", type=Path, default=HERE.parent.parent / "data" / "voices" / "teacher")
    ap.add_argument("--folder", type=Path, help="where the downloads are")
    o = ap.parse_args()
    folder = o.folder or o.models.parent / "talk"
    if o.step == "get":
        get(folder)
    else:
        make(folder, o.models)


if __name__ == "__main__":
    main()
