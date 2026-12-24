"""Writes down what is said in the pieces from the videos, for training.

python words.py --name teacher            the pieces that the step videos kept
python words.py --file sample.ogg         only prints the words of one recording, to judge the model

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

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
AGREE = 0.6  # how alike the two texts must be, from 0 to 1


def plain(text: str) -> str:
    """Only letters, vowel signs and digits, so that spaces and full stops do not count."""
    return "".join(char for char in unicodedata.normalize("NFC", text.lower()) if unicodedata.category(char)[0] in "LMN")


def agreement(one: str, other: str) -> float:
    return difflib.SequenceMatcher(None, plain(one), plain(other), autojunk=False).ratio()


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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="teacher")
    ap.add_argument("--models", type=Path, default=HERE.parent.parent / "data" / "voices" / "teacher")
    ap.add_argument("--file", type=Path)
    o = ap.parse_args()
    folder = o.models / "writer"
    sys.path.insert(0, str(folder))  # the model brings its own program
    from indic_transcribe import IndicTranscribe

    model = IndicTranscribe.from_pretrained(str(folder))
    if o.file:
        print(text_of(model.transcribe(str(o.file))))
        return

    home = o.models / "voices" / o.name
    rows = json.loads((home / "video_pieces.json").read_text(encoding="utf-8"))
    rows = [row for row in rows if not row["reason"]]
    target = home / "words.json"
    done = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    for number, row in enumerate(rows, 1):
        if row["id"] in done:
            continue
        text = text_of(model.transcribe(str(home / "video_clips" / f"{row['id']}.wav")))
        done[row["id"]] = {"text": text, "agree": round(agreement(text, row["text"]), 2)}
        if number % 20 == 0 or number == len(rows):
            half = target.with_suffix(".part")
            half.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
            half.replace(target)
            print(f"{number} of {len(rows)}", flush=True)
    used = [row for row in rows if done[row["id"]]["agree"] >= AGREE]
    print(
        f"Both heard the same in {len(used)} of {len(rows)} pieces, {sum(r['end'] - r['start'] for r in used) / 60:.1f} minutes"
    )


if __name__ == "__main__":
    main()
