"""Writes down what is said in the pieces from the videos, for training.

python words.py --name teacher            the pieces that the step videos kept
python words.py --file x.wav --lang en    only prints the words of one recording, to judge the model

The step videos hears single letters, which is enough to sort pieces but not
to teach pronunciation. Here a full speech-to-text model writes the words. A
piece is used only when both heard nearly the same.
"""

import argparse
import base64
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from videos import greedy, language_of, mp3

AGREE = 0.6  # how alike the two texts must be, from 0 to 1
AGREE_KANNADA = (
    0.45  # the small model is weak in Kannada: a person found the words right in four of four pieces from 0.38 to 0.59
)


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


def told(file: str) -> str | None:
    """The language in the name of a recording made for us, such as hindi_2026-12-24.ogg. Then nobody has to guess it."""
    return {"english_": "en", "hindi_": "hi", "kannada_": "kn"}.get(file.lower().partition("_")[0] + "_")


def stretches(audio: np.ndarray, rate: int) -> list[np.ndarray]:
    """Four seconds each, two seconds apart. Over a whole piece, a change of language would be missed."""
    size, step = 4 * rate, 2 * rate
    return [audio[start : start + size] for start in [*range(0, len(audio) - size, step), max(0, len(audio) - size)]]


def spoken(langs: list[str]) -> str | None:
    """The language to write a piece down in, or nothing when it is mixed.

    English may have a few odd stretches: English words in Indian letters never agree, so `good` can still catch a mistake.
    """
    if langs and len(set(langs)) == 1 and langs[0] != "?":
        return langs[0]
    english, others = langs.count("en"), sum(name in ("hi", "kn") for name in langs)
    return "en" if english >= 2 and english >= 2 * others else None


def good(found: dict) -> bool:
    """Both models heard the same. A piece with odd stretches must agree better."""
    kinds = set(found["langs"])
    return bool(found["text"]) and found["agree"] >= (0.8 if len(kinds) != 1 else AGREE_KANNADA if kinds == {"kn"} else AGREE)


def joined(text: str) -> str:
    """The model writes "that s it" for "that's it"."""
    return re.sub(r"\b([A-Za-z]+) (s|t|m|re|ve|ll|d)\b", r"\1'\2", text)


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
    ap.add_argument("--also", nargs="*", default=[], help="pieces that must be on the page")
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
        before = done.get(row["id"], {})
        if "langs" in before and (before["text"] or not spoken(before["langs"])):
            continue
        clip = home / "video_clips" / f"{row['id']}.wav"
        audio, rate = sf.read(clip)

        def hear(part: np.ndarray, rate: int = rate) -> str:
            return greedy(aligner.scores(part, rate), aligner.blank, names)[0]

        langs = []
        if name := told(row["file"]):
            langs = [name]
        for part in [] if langs else stretches(audio, rate):
            letters = hear(part)
            if len(plain(letters)) >= 8:  # a few letters tell nothing
                sf.write(home / "stretch.wav", part, rate)
                scores = dict(model.identify(str(home / "stretch.wav"), topk=3, allowed_langs=("en", "hi", "kn")))
                langs.append(language(scores.get("kn", 0.0), language_of(letters)))
        done[row["id"]] = {"text": "", "agree": 0.0, "langs": langs}
        if name := spoken(langs):  # a piece in two languages would get wrong words
            text = joined(text_of(model.transcribe(str(clip), lang=name)))
            done[row["id"]] |= {"text": text, "agree": round(agreement(text, hear(audio)), 2)}
        if number % 20 == 0:
            save(target, done)
            print(f"{number} of {len(rows)}", flush=True)
    save(target, done)

    mixed = [row for row in rows if not spoken(done[row["id"]]["langs"])]
    used = [row for row in rows if good(done[row["id"]])]
    print(
        f"Left out because the language changes or is not clear: {len(mixed)} of {len(rows)} pieces, {minutes(mixed):.1f} minutes"
    )
    print(f"Both heard the same: {len(used)} pieces, {minutes(used):.1f} minutes")
    for name in ("en", "hi", "kn"):
        print(f"  {name}: {minutes([row for row in used if spoken(done[row['id']]['langs']) == name]):.1f} minutes")
    chosen = to_check(rows, done, o.also)
    sound = {row["id"]: mp3(home / "video_clips" / f"{row['id']}.wav", 0, 60) for row in chosen}
    target = home / "check_your_voice.html"
    target.write_text(check_page(chosen, sound), encoding="utf-8")
    print(f"{len(chosen)} pieces for a person to check: {target}")


def to_check(rows: list[dict], done: dict, also: list[str]) -> list[dict]:
    """About twenty pieces for a person: named ones, then doubtful voices, loud backgrounds, doubtful words and some English."""
    known = {row["id"]: row | {"text": done[row["id"]]["text"], "lang": spoken(done[row["id"]]["langs"])} for row in rows}
    used = [row for row in known.values() if good(done[row["id"]])]
    unsure = [row for row in known.values() if row["text"] and row["lang"] == "kn" and not good(done[row["id"]])]
    english = [row for row in used if row["lang"] == "en"]
    out = {name: known[name] for name in also if name in known}
    for group, count in (
        (sorted(used, key=lambda row: row["weakest"]), 4),
        (sorted(used, key=lambda row: row["behind"]), 5),
        (sorted(unsure, key=lambda row: -done[row["id"]]["agree"])[:: max(1, len(unsure) // 5)], 5),
        (sorted(english, key=lambda row: done[row["id"]]["agree"]), 2),
    ):
        out |= {row["id"]: row for row in [row for row in group if row["id"] not in out][:count]}
    return list(out.values())


PLAYER = """// Previews inside apps often block audio players. Web Audio plays the same sound there.
let sound=null,now=null;
function stop(){if(!now)return;const old=now;now=null;old.node.onended=null;old.node.stop();old.button.textContent="Play";old.bar.value=0}
async function play(d,button,bar){const same=now&&now.button===button;stop();if(same)return;
try{sound=sound||new AudioContext();await sound.resume();
d.ready=d.ready||await sound.decodeAudioData(Uint8Array.from(atob(d.sound),c=>c.charCodeAt(0)).buffer);stop();
const node=sound.createBufferSource();node.buffer=d.ready;node.connect(sound.destination);node.onended=stop;node.start();
const mine=now={node,button,bar},from=sound.currentTime;button.textContent="Stop";
(function move(){if(now!==mine)return;bar.value=Math.min(1,(sound.currentTime-from)/d.ready.duration);requestAnimationFrame(move)})()
}catch(e){button.textContent="Cannot play here: "+e.message}}"""

CHECK_PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Check your voice pieces</title><style>
body{font:18px/1.5 system-ui;max-width:720px;margin:auto;padding:16px;color:#1c2430;background:#fff}
section{border-top:1px solid #aab;padding:12px 0}progress{width:60%;margin-left:14px;vertical-align:middle}h2{margin:0}
label{display:inline-block;margin:4px 14px 4px 0;padding:6px 0}textarea{width:100%;height:120px}
button{font:inherit;padding:10px 18px}</style>
<h1>Check your voice pieces</h1>
<p>Listen to each piece and read along. Tick <b>Good</b>, or everything that is wrong. Small spelling differences are fine.</p>
<main></main><p><button id="copy">Copy answers</button> <span role="status"></span></p>
<textarea readonly aria-label="Your answers"></textarea>
<script>const DATA=__DATA__,KINDS=["Good","Someone else speaks","Music or noise","Words are wrong"],KEY="voice-pieces";
let seen={};try{seen=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){}
const main=document.querySelector("main"),area=document.querySelector("textarea"),note=document.querySelector("#copy+span");
__PLAYER__

function write(){const rows=DATA.filter(d=>(seen[d.id]||[]).length);
area.value=rows.map(d=>d.id+": "+seen[d.id].join(", ")).join("\\n");note.textContent=rows.length+" of "+DATA.length+" done";
try{localStorage.setItem(KEY,JSON.stringify(seen))}catch(e){}}
DATA.forEach((d,i)=>{const box=document.createElement("section"),h=document.createElement("h2"),a=document.createElement("button"),bar=document.createElement("progress"),p=document.createElement("p");
h.textContent=i+1;a.type="button";a.className="play";a.textContent="Play";bar.value=0;
bar.max=1;a.addEventListener("click",()=>play(d,a,bar));p.textContent=d.text||"(no text)";box.append(h,a,bar,p);
const ticks=KINDS.map(k=>{const l=document.createElement("label"),c=document.createElement("input");c.type="checkbox";c.value=k;
c.checked=(seen[d.id]||[]).includes(k);l.append(c," "+k);box.append(l);return c});
ticks.forEach(c=>c.addEventListener("change",()=>{if(c.checked)ticks.forEach(o=>{if(o!==c&&(c.value==="Good"||o.value==="Good"))o.checked=false});
seen[d.id]=ticks.filter(o=>o.checked).map(o=>o.value);write()}));main.append(box)});
document.querySelector("#copy").addEventListener("click",async()=>{try{await navigator.clipboard.writeText(area.value);note.textContent="Copied"}
catch(e){area.select();document.execCommand("copy");note.textContent="Copied. If not, copy the text below."}});write()</script></html>"""


def check_page(rows: list[dict], sound: dict[str, bytes]) -> str:
    data = [{"id": row["id"], "text": row["text"], "sound": base64.b64encode(sound[row["id"]]).decode()} for row in rows]
    return CHECK_PAGE.replace("__PLAYER__", PLAYER).replace(
        "__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    )


def minutes(rows: list[dict]) -> float:
    return sum(row["end"] - row["start"] for row in rows) / 60


if __name__ == "__main__":
    main()
