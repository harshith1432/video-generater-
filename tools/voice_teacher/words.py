"""Writes down what is said in the pieces from the videos, for training.

python words.py --name teacher            the pieces that the step videos kept
python words.py --file x.wav --lang en    only prints the words of one recording, to judge the model

The step videos hears single letters, which is enough to sort pieces but not
to teach pronunciation. Here a full speech-to-text model writes the words. A
piece is used only when both heard nearly the same.
"""

import argparse
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from videos import greedy, language_of

AGREE = 0.6  # how alike the two texts must be, from 0 to 1


def plain(text: str) -> str:
    """Only letters, vowel signs and digits, so that spaces and full stops do not count."""
    return "".join(char for char in unicodedata.normalize("NFC", text.lower()) if unicodedata.category(char)[0] in "LMN")


def agreement(one: str, other: str) -> float:
    return difflib.SequenceMatcher(None, plain(one), plain(other), autojunk=False).ratio()


def languages(audio: np.ndarray, rate: int, hear) -> list[str]:
    """The language of every four seconds. `hear` gives the letters of a stretch of sound.

    Over a whole piece, the listener stays in the letters it began with, even when the speaker changes the language.
    """
    size, step = 4 * rate, 2 * rate
    starts = [*range(0, len(audio) - size, step), max(0, len(audio) - size)]
    texts = [hear(audio[start : start + size]) for start in starts]
    return [language_of(text) for text in texts if len(plain(text)) >= 8]  # a few letters tell nothing


def text_of(answer) -> str:
    """The model answers with a text, or with a record or list that holds it."""
    while not isinstance(answer, str):
        if isinstance(answer, dict):
            answer = answer["text"]
        elif isinstance(answer, (list, tuple)):
            answer = answer[0]
        else:
            answer = answer.text
    return re.sub(r"\s+", " ", answer).strip()


def save(target: Path, done: dict) -> None:
    half = target.with_suffix(".part")
    half.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
    half.replace(target)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="teacher")
    ap.add_argument("--models", type=Path, default=HERE.parent.parent / "data" / "voices" / "teacher")
    ap.add_argument("--file", type=Path)
    ap.add_argument(
        "--lang", default="kn", choices=("en", "hi", "kn"), help="what is spoken in --file; its own guess is often wrong"
    )
    o = ap.parse_args()
    folder = o.models / "writer"
    sys.path.insert(0, str(folder))  # the model brings its own program
    from cache_fix import fix_cache
    from indic_transcribe import IndicTranscribe

    model = IndicTranscribe.from_pretrained(str(folder))
    fix_cache(model.model)
    if o.file:
        print(text_of(model.transcribe(str(o.file), lang=o.lang)))
        return

    import soundfile as sf
    import torch
    from align import Aligner

    aligner = Aligner(o.models / "aligner", "cuda" if torch.cuda.is_available() else "cpu")
    names = {number: letter if len(letter) == 1 else "" for letter, number in aligner.letters.items()}
    home = o.models / "voices" / o.name
    rows = json.loads((home / "video_pieces.json").read_text(encoding="utf-8"))
    rows = [row for row in rows if not row["reason"]]
    target = home / "words.json"
    done = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    for number, row in enumerate(rows, 1):
        if "langs" in done.get(row["id"], {}):
            continue
        clip = home / "video_clips" / f"{row['id']}.wav"
        audio, rate = sf.read(clip)

        def hear(part: np.ndarray, rate: int = rate) -> str:
            return greedy(aligner.scores(part, rate), aligner.blank, names)[0]

        langs = languages(audio, rate, hear)
        done[row["id"]] = {"text": "", "agree": 0.0, "langs": langs}
        if len(set(langs)) == 1:  # a piece in two languages would get wrong words
            text = text_of(model.transcribe(str(clip), lang=langs[0]))
            done[row["id"]] |= {"text": text, "agree": round(agreement(text, hear(audio)), 2)}
        if number % 20 == 0:
            save(target, done)
            print(f"{number} of {len(rows)}", flush=True)
    save(target, done)

    mixed = [row for row in rows if len(set(done[row["id"]]["langs"])) > 1]
    used = [row for row in rows if done[row["id"]]["agree"] >= AGREE]
    print(f"Left out because the language changes: {len(mixed)} of {len(rows)} pieces, {minutes(mixed):.1f} minutes")
    print(f"Both heard the same: {len(used)} pieces, {minutes(used):.1f} minutes")
    for name in ("en", "hi", "kn"):
        print(f"  {name}: {minutes([row for row in used if done[row['id']]['langs'][0] == name]):.1f} minutes")


def minutes(rows: list[dict]) -> float:
    return sum(row["end"] - row["start"] for row in rows) / 60


if __name__ == "__main__":
    main()
