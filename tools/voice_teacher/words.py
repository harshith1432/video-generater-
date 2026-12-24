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
from videos import greedy, language_of, mp3, page

AGREE = 0.6  # how alike the two texts must be, from 0 to 1


def plain(text: str) -> str:
    """Only letters, vowel signs and digits, all Indian ones moved to Hindi letters.

    The small listener sometimes writes Kannada speech in Hindi letters. The Indian alphabets have the same order in Unicode.
    """
    kept = (char for char in unicodedata.normalize("NFC", text.lower()) if unicodedata.category(char)[0] in "LMN")
    return "".join(chr(0x900 + ord(char) % 0x80) if "\u0900" <= char <= "\u0d7f" else char for char in kept)


def agreement(one: str, other: str) -> float:
    return difflib.SequenceMatcher(None, plain(one), plain(other), autojunk=False).ratio()


def language(kannada: float, letters: str | None) -> str:
    """The language of a stretch of sound, "?" when the two models do not fit together.

    The big model knows Kannada for certain but takes English and Hindi for other languages. The letters that the small
    model writes tell those two apart. Tried on the sample of 2026-12-24: Kannada 1.0, everything else at most 0.45.
    """
    if kannada >= 0.9:
        return "kn"
    return letters if kannada < 0.6 and letters in ("en", "hi") else "?"


def stretches(audio: np.ndarray, rate: int) -> list[np.ndarray]:
    """Four seconds each, two seconds apart. Over a whole piece, a change of language would be missed."""
    size, step = 4 * rate, 2 * rate
    return [audio[start : start + size] for start in [*range(0, len(audio) - size, step), max(0, len(audio) - size)]]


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

        langs = []
        for part in stretches(audio, rate):
            letters = hear(part)
            if len(plain(letters)) >= 8:  # a few letters tell nothing
                sf.write(home / "stretch.wav", part, rate)
                scores = dict(model.identify(str(home / "stretch.wav"), topk=3, allowed_langs=("en", "hi", "kn")))
                langs.append(language(scores.get("kn", 0.0), language_of(letters)))
        done[row["id"]] = {"text": "", "agree": 0.0, "langs": langs}
        if len(set(langs)) == 1 and langs[0] != "?":  # a piece in two languages would get wrong words
            text = text_of(model.transcribe(str(clip), lang=langs[0]))
            done[row["id"]] |= {"text": text, "agree": round(agreement(text, hear(audio)), 2)}
        if number % 20 == 0:
            save(target, done)
            print(f"{number} of {len(rows)}", flush=True)
    save(target, done)

    mixed = [row for row in rows if len(set(done[row["id"]]["langs"])) != 1 or "?" in done[row["id"]]["langs"]]
    used = [row for row in rows if done[row["id"]]["agree"] >= AGREE]
    print(
        f"Left out because the language changes or is not clear: {len(mixed)} of {len(rows)} pieces, {minutes(mixed):.1f} minutes"
    )
    print(f"Both heard the same: {len(used)} pieces, {minutes(used):.1f} minutes")
    for name in ("en", "hi", "kn"):
        print(f"  {name}: {minutes([row for row in used if done[row['id']]['langs'][0] == name]):.1f} minutes")

    chosen = to_check(rows, done)
    sound = {row["id"]: mp3(home / "video_clips" / f"{row['id']}.wav", 0, 60) for row in chosen}
    intro = "Listen and read along. Write down the numbers where the words or the language are wrong."
    (home / "are_the_words_right.html").write_text(page(chosen, sound, "Are the words right?", intro), encoding="utf-8")


def to_check(rows: list[dict], done: dict) -> list[dict]:
    """For a person: in each language the three pieces the models agree on least and three others, then four left-out ones."""
    out = []
    for name in ("en", "hi", "kn"):
        used = [row | {"text": done[row["id"]]["text"], "lang": name} for row in rows if set(done[row["id"]]["langs"]) == {name}]
        used = sorted((row for row in used if done[row["id"]]["agree"] >= AGREE), key=lambda row: done[row["id"]]["agree"])
        out += used[:3] + used[3:][:: max(1, len(used[3:]) // 3)][:3]
    left = [row for row in rows if len(set(done[row["id"]]["langs"])) > 1][:4]
    return out + [row | {"lang": " ".join(done[row["id"]]["langs"]), "reason": "the language changes"} for row in left]


def minutes(rows: list[dict]) -> float:
    return sum(row["end"] - row["start"] for row in rows) / 60


if __name__ == "__main__":
    main()
