"""Takes one speaker's clean speech out of their own videos.

python videos.py FOLDER --sample teacher_sample.ogg --name teacher            finds the speech and reports the minutes
python videos.py FOLDER --sample teacher_sample.ogg --name teacher --codes    also makes the training rows

FOLDER can hold videos, sound files and the zip files of Google Takeout. A
piece is kept when it is the voice of the sample, when nothing plays behind
it, and when every word was heard clearly. Each finished video is kept, so the
same command continues after a stop. `--cpu` leaves the graphics card free.
"""

import argparse
import base64
import hashlib
import html
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np

# transformers would otherwise fetch extra program code (kernels-community) from Hugging Face and run it on its own.
os.environ["USE_HUB_KERNELS"] = "NO"
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
MEDIA = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".3gp", ".m4a", ".mp3", ".wav", ".ogg", ".opus", ".flac", ".aac"}
SHORTEST, LONGEST = 2.5, 14.0  # seconds of one piece
QUIET_BEHIND = 25.0  # dB between the voice and what is left when it pauses; music or a fan makes this small
SAME_VOICE = (
    0.86  # likeness to the sample, up to 1, as the model's makers advise; `limit` lowers it when the sample asks for that
)
LOWEST = 0.84  # but never below this: four other voices reached 0.82 on 2026-12-24
SHORT_PART = 0.06  # three seconds may be this much less like the sample than a whole piece
WORTH_READING = 0.6  # below this it is surely someone else, and the words are not written down
SURE = -0.6  # mean score of the recognised letters


def unpack(folder: Path) -> list[Path]:
    """All videos in the folder, also the ones inside zip files."""
    for archive in sorted(folder.glob("*.zip")):
        with zipfile.ZipFile(archive) as pack:
            for member in pack.infolist():
                name = Path(member.filename.replace("\\", "/")).name  # never a path from the zip file
                if Path(name).suffix.lower() not in MEDIA:
                    continue
                target = folder / "unpacked" / name
                if target.exists() and target.stat().st_size == member.file_size:
                    continue
                target.parent.mkdir(exist_ok=True)
                with pack.open(member) as source, target.open("wb") as out:
                    shutil.copyfileobj(source, out)
    return sorted(file for file in folder.rglob("*") if file.suffix.lower() in MEDIA)


def loudness(audio: np.ndarray, rate: int) -> np.ndarray:
    """Level of every hundredth of a second, in dB."""
    step = rate // 100
    parts = audio[: len(audio) // step * step].reshape(-1, step)
    return 10 * np.log10(np.mean(parts**2, axis=1) + 1e-10)


def pieces(audio: np.ndarray, rate: int) -> list[tuple[float, float]]:
    """Stretches of sound between pauses, joined or cut to a useful length. Times are in seconds."""
    level = loudness(audio, rate)
    if not len(level):
        return []
    loud = level > np.percentile(level, 95) - 30
    runs, start = [], None
    for index, on in enumerate([*loud, False]):
        if on and start is None:
            start = index
        elif not on and start is not None:
            runs.append([start / 100, index / 100])
            start = None
    joined: list[list[float]] = []
    for run in runs:
        if joined and run[0] - joined[-1][1] < 0.6 and run[1] - joined[-1][0] <= LONGEST:
            joined[-1][1] = run[1]
        else:
            joined.append(run)
    out = []
    for begin, end in joined:
        while end - begin > LONGEST:  # nobody pauses here: cut at the quietest moment
            low, high = int((begin + LONGEST * 0.6) * 100), int((begin + LONGEST) * 100)
            cut = (low + int(np.argmin(np.convolve(level[low:high], np.ones(10) / 10, mode="same")))) / 100
            out.append((begin, cut))
            begin = cut
        out.append((begin, end))
    return [(begin, end) for begin, end in out if end - begin >= SHORTEST]


def behind(audio: np.ndarray, rate: int) -> float:
    """How far the background is below the voice, in dB. The quiet moments between words show it."""
    level = loudness(audio, rate)
    return float(np.percentile(level, 90) - np.percentile(level, 5))


def language_of(text: str) -> str | None:
    """English, Hindi or Kannada, from the letters."""
    found = Counter()
    for char in text:
        if "\u0c80" <= char <= "\u0cff":
            found["kn"] += 1
        elif "\u0900" <= char <= "\u097f":
            found["hi"] += 1
        elif char.isascii() and char.isalpha():
            found["en"] += 1
    return found.most_common(1)[0][0] if found else None


def greedy(scores: np.ndarray, blank: int, names: dict[int, str]) -> tuple[str, float]:
    """What was said, letter by letter, and how sure the listener was."""
    best = scores.argmax(axis=1)
    kept = [index for index in range(len(best)) if best[index] != blank and (index == 0 or best[index] != best[index - 1])]
    if not kept:
        return "", -9.0
    text = "".join(names[int(best[index])] for index in kept).replace("|", " ")
    return re.sub(r"\s+", " ", text).strip(), float(np.mean([scores[index, best[index]] for index in kept]))


def stressed(audio: np.ndarray, rate: int, words: list[str], times: list[tuple[float, float]]) -> list[bool]:
    """Words that are clearly louder and longer than the others around them. At most one word in five."""
    if len(words) < 4:
        return [False] * len(words)
    loud, slow = [], []
    for word, (start, end) in zip(words, times):
        part = audio[int(start * rate) : max(int(start * rate) + 1, int(end * rate))]
        loud.append(10 * np.log10(np.mean(part**2) + 1e-10))
        slow.append((end - start) / (len(word) + 2))  # short words are always slow for their letters

    def compare(values):
        values = np.array(values)
        return (values - values.mean()) / max(values.std(), 1e-6)

    score = compare(loud) + compare(slow)
    chosen = [index for index in np.argsort(-score)[: max(1, len(words) // 5)] if score[index] > 1.8]
    return [index in chosen for index in range(len(words))]


def teaching_text(aligner, audio: np.ndarray, rate: int, text: str, end: str = ".") -> tuple[str, float]:
    """The text as the model reads it, with the stress and the pauses that are in the sound, and how surely it was heard."""
    from mio import prompt

    words = text.split()
    times, sure = aligner.words(audio, rate, words)
    marks = stressed(audio, rate, words, times)
    gaps = [after[0] - before[1] for before, after in itertools.pairwise(times)] + [0.0]
    said = [{"text": w, "stress": mark, "pause_after": gap if gap > 0.25 else 0} for w, mark, gap in zip(words, marks, gaps)]
    if said[-1]["text"][-1].isalnum() or unicodedata.category(said[-1]["text"][-1]) in ("Mn", "Mc"):
        said[-1]["text"] += end
    return prompt(said, ""), float(np.nanmean(sure)) if np.isfinite(sure).any() else -9.0


def chosen_words(good: list[dict], heard: dict, corrected: dict) -> list[dict]:
    """Rows with the text to teach. A person's correction wins, and an empty one means: do not use this piece."""
    from words import good as both_agree
    from words import joined

    out = []
    for row in good:
        found = heard.get(row["id"], {"text": "", "agree": 0.0, "langs": []})
        text = corrected[row["id"]] if row["id"] in corrected else found["text"] if both_agree(found) else ""
        if text:
            text = joined(text)
            out.append(row | {"text": text, "lang": language_of(text)})
    return out


class Ear:
    """Tells whether a piece is the voice of the sample."""

    def __init__(self, folder: Path, device: str):
        import torch
        from transformers import AutoFeatureExtractor, WavLMForXVector

        self.torch, self.device = torch, device
        self.prepare = AutoFeatureExtractor.from_pretrained(folder)
        self.model = WavLMForXVector.from_pretrained(folder).to(device).eval()

    def print_of(self, audio: np.ndarray) -> np.ndarray:
        """The voice print of a piece at 16 kHz."""
        values = self.prepare(audio.astype(np.float32), sampling_rate=16000, return_tensors="pt").to(self.device)
        with self.torch.inference_mode():
            found = self.model(**values).embeddings[0].float().cpu().numpy()
        return found / np.linalg.norm(found)


def limit(prints: np.ndarray) -> float:
    """How alike a piece must be. One person sounds less alike in another language, and the parts of the sample show how much."""
    alike = prints @ prints.T - 2 * np.eye(len(prints))
    lowest = float(alike.max(axis=1).min()) if len(prints) > 1 else 1.0
    return max(LOWEST, min(SAME_VOICE, lowest - 0.02))


def likeness(ear, audio: np.ndarray, prints: np.ndarray) -> tuple[float, float]:
    """How much the whole piece is like the nearest part of the sample, and how much its weakest three seconds are."""

    def match(part: np.ndarray) -> float:
        return float((prints @ ear.print_of(part)).max())

    whole, size, step = match(audio), 3 * 16000, 24000
    if len(audio) < size + step:
        return whole, whole
    starts = [*range(0, len(audio) - size, step), len(audio) - size]
    return whole, min(match(audio[start : start + size]) for start in starts)


def judge(row: dict, same: float = SAME_VOICE, quiet: float = QUIET_BEHIND) -> str:
    """Why a piece is not used. Empty when it is good."""
    if row["behind"] < quiet:
        return "music or noise"
    if row["like"] < same:
        return "another voice"
    if row["weakest"] < same - SHORT_PART:
        return "perhaps a second voice"
    if row["sure"] < SURE or len(row["text"].split()) < 3:
        return "words not clear"
    return ""


def report(rows: list[dict]) -> str:
    """Minutes per language and per reason."""
    good, bad = Counter(), Counter()
    for row in rows:
        (bad if row["reason"] else good)[row["reason"] or row["lang"]] += row["end"] - row["start"]
    lines = [f"Good speech: {sum(good.values()) / 60:.1f} minutes in {sum(not r['reason'] for r in rows)} pieces"]
    lines += [f"  {name}: {seconds / 60:.1f} minutes" for name, seconds in good.most_common()]
    lines += [f"Left out, {name}: {seconds / 60:.1f} minutes" for name, seconds in bad.most_common()]
    for name in ("en", "hi", "kn"):
        found = [row["like"] for row in rows if row["lang"] == name]
        if found:
            low, middle, high = np.percentile(found, [10, 50, 90])
            lines.append(
                f"Likeness of all {name} pieces that were read: lowest tenth {low:.2f}, middle {middle:.2f}, highest tenth {high:.2f}"
            )
    return "\n".join(lines)


def to_hear(rows: list[dict]) -> list[dict]:
    """The pieces a person should judge: the most doubtful ones we keep, the ones with
    the loudest background, some ordinary ones, and near misses."""
    good = sorted((row for row in rows if not row["reason"]), key=lambda row: row["weakest"])
    doubtful, rest = good[:10], good[10:]
    ordinary = [rest[index] for index in np.linspace(0, len(rest) - 1, min(6, len(rest))).astype(int)] if rest else []
    missed = [row for row in rows if row["reason"] in ("another voice", "perhaps a second voice")]
    noisy = sorted(rest, key=lambda row: row["behind"])[:8]
    ordinary = [row for row in ordinary if row not in noisy]
    return doubtful + noisy + ordinary + sorted(missed, key=lambda row: -row["like"])[:8]


INTRO = (
    "Write down two kinds of numbers: pieces marked as used where someone else speaks or music plays, "
    "and pieces marked as left out that are only you. The words shown are only a rough first hearing."
)


def page(rows: list[dict], sound: dict[str, bytes], title: str = "Is this only you?", intro: str = INTRO) -> str:
    """One file with the sound inside, so that it opens on any device."""
    parts = []
    for number, row in enumerate(rows, 1):
        state = f"Left out: {row['reason']}" if row["reason"] else "Used for training"
        data = base64.b64encode(sound[row["id"]]).decode()
        parts.append(
            f"<section><h2>{number}</h2><p>{state}</p><audio controls preload='none' src='data:audio/mpeg;base64,{data}'></audio>"
            f"<p>{html.escape(row['text'])}</p><small>{row['lang'] or ''} {row['like']:.2f}, background {row['behind']:.0f} dB below, {html.escape(row['file'])}, {row['start'] / 60:.1f} min</small></section>"
        )
    return (
        "<!doctype html><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
        f"<title>{title}</title>"
        "<style>body{font:18px system-ui;max-width:720px;margin:auto;padding:16px}section{border-top:1px solid #999}audio{width:100%}</style>"
        f"<h1>{title}</h1><p>{intro}</p>" + "".join(parts)
    )


def mp3(file: Path, start: float, end: float) -> bytes:
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-ss",
        str(start),
        "-t",
        str(end - start),
        "-i",
        str(file),
        "-vn",
        "-ac",
        "1",
        "-b:a",
        "64k",
        "-f",
        "mp3",
        "-",
    ]
    return subprocess.run(command, capture_output=True, check=True).stdout


def main() -> None:
    import soundfile as sf
    import torch
    from align import Aligner
    from recordings import chunks, load

    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--sample", type=Path, required=True)
    ap.add_argument("--name", default="teacher")
    ap.add_argument("--models", type=Path, default=HERE.parent.parent / "data" / "voices" / "teacher")
    ap.add_argument("--codes", action="store_true")
    ap.add_argument("--match", type=float, help="how alike a piece must be, in place of the limit from the sample")
    ap.add_argument("--quiet", type=float, default=QUIET_BEHIND, help="how many dB the background must be below the voice")
    ap.add_argument("--cpu", action="store_true")
    o = ap.parse_args()
    device = "cuda" if torch.cuda.is_available() and not o.cpu else "cpu"
    ear, aligner = Ear(o.models / "ear", device), Aligner(o.models / "aligner", device)
    names = {number: letter if len(letter) == 1 else "" for letter, number in aligner.letters.items()}  # no <unk> and so on
    home = o.models / "voices" / o.name
    work, clips = home / "videos", home / "video_clips"
    work.mkdir(parents=True, exist_ok=True)
    clips.mkdir(parents=True, exist_ok=True)

    prints = np.array([ear.print_of(part) for part in chunks(load(o.sample, 16000), 16000, 8.0)])
    same = o.match or limit(prints)
    print("The parts of the sample are this much alike:", np.round(prints @ prints.T, 2).tolist(), flush=True)
    print(f"A piece must be at least {same:.2f} like the nearest part", flush=True)

    files, rows = unpack(o.folder), []
    for number, file in enumerate(files, 1):
        key = hashlib.sha256(f"{file.name}{file.stat().st_size}".encode()).hexdigest()[:10]
        kept = work / f"{key}.json"
        found = json.loads(kept.read_text(encoding="utf-8")) if kept.exists() else None
        # A lower --quiet lets more pieces through than an earlier run looked at.
        if found is None or any(row["behind"] >= o.quiet and not row["like"] for row in found):
            try:
                audio = load(file, 16000)
            except SystemExit as problem:
                print(problem, flush=True)
                audio = np.zeros(0)
        if found is None:
            found = []
            for index, (start, end) in enumerate(pieces(audio, 16000)):
                part = audio[int(start * 16000) : int(end * 16000)]
                row = {
                    "id": f"{key}_{index:04d}",
                    "file": file.name,
                    "start": start,
                    "end": end,
                    "behind": round(behind(part, 16000), 1),
                }
                row |= {"like": 0.0, "weakest": 0.0, "text": "", "sure": -9.0, "lang": None}
                found.append(row)
        for row in found:
            if row["behind"] < o.quiet or row["like"]:
                continue
            part = audio[int(row["start"] * 16000) : int(row["end"] * 16000)]
            whole, weakest = likeness(ear, part, prints)
            row |= {"like": round(whole, 3), "weakest": round(weakest, 3)}
            if row["like"] >= WORTH_READING:
                row["text"], sure = greedy(aligner.scores(part, 16000), aligner.blank, names)
                row |= {"sure": round(sure, 2), "lang": language_of(row["text"])}
        half = kept.with_suffix(".part")
        half.write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
        half.replace(kept)
        rows += found
        print(f"{number} of {len(files)}: {file.name}", flush=True)
    for row in rows:
        row["reason"] = judge(row, same, o.quiet)
    (home / "video_pieces.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    good = [row for row in rows if not row["reason"]]

    paths = {file.name: file for file in files}
    for name in sorted({row["file"] for row in good}):
        audio = load(paths[name], 24000)
        for row in good:
            if row["file"] == name:
                start = max(0, int((row["start"] - 0.1) * 24000))
                sf.write(clips / f"{row['id']}.wav", audio[start : int((row["end"] + 0.1) * 24000)], 24000)
    chosen = to_hear(rows)
    heard = {row["id"]: mp3(paths[row["file"]], row["start"], row["end"]) for row in chosen}
    (home / "is_this_you.html").write_text(page(chosen, heard), encoding="utf-8")
    print(report(rows), flush=True)
    print(f"Listen before training: {home / 'is_this_you.html'}", flush=True)
    if o.codes:
        make_rows(o, home, clips, good, aligner, device)


def make_rows(o, home: Path, clips: Path, good: list[dict], aligner, device: str) -> None:
    """The training rows: the words with their stress, and the sound codes. The words come from words.json and corrections.json."""
    import soundfile as sf
    import torch
    from mio import load_codec

    heard = home / "words.json"
    if not heard.exists():
        raise SystemExit("The words are not written down yet. Run the step words first.")
    codec = load_codec(o.models / "codec", device)
    fixed = home / "corrections.json"
    corrected = json.loads(fixed.read_text(encoding="utf-8")) if fixed.exists() else {}
    rows = []
    for row in chosen_words(good, json.loads(heard.read_text(encoding="utf-8")), corrected):
        audio, rate = sf.read(clips / f"{row['id']}.wav")
        try:
            line, _ = teaching_text(aligner, audio, rate, row["text"])
        except ValueError:
            continue
        sound = torch.from_numpy(audio.astype(np.float32)).to(device)
        if codec.config.sample_rate != rate:
            import torchaudio.functional as F

            sound = F.resample(sound, rate, codec.config.sample_rate)
        codes = codec.encode(sound, return_global=False).content_token_indices.tolist()
        rows.append({"id": row["id"], "lang": row["lang"], "text": line, "codes": codes})
    target = home / "video_data.jsonl"
    target.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    print(f"{len(rows)} training rows in {target}")


if __name__ == "__main__":
    main()
