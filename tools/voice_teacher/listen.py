"""A blind listening test: the same lines from several versions of the voice, in mixed order.

python listen.py --name teacher --run v1             the untrained model and up to four saves of this run
python listen.py --name teacher --run v1/step_00150  the untrained model and this save
python listen.py --name teacher               only the untrained model with the cloned voice
python listen.py --choose v1/step_00150       use this save in the videos
"""

import argparse
import base64
import json
import random
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from videos import mp3
from words import PLAYER

LINES = {
    "en": [
        ("excited", "And *that* is why the sky is blue! Isn't that amazing?"),
        ("thinking", "Hmm, okay. Now we will go for *this* one."),
        ("explain", "A magnet pulls iron, but it does *not* pull copper."),
        ("story", "Asha found an old key, and *nobody* knew which door it opened."),
    ],
    "hi": [
        ("excited", "और *इसीलिए* आसमान नीला दिखता है! कमाल है ना?"),
        ("thinking", "हम्म, ठीक है। अब हम *इसे* देखते हैं।"),
        ("explain", "चुंबक लोहे को खींचता है, पर ताँबे को *नहीं*।"),
        ("story", "आशा को एक पुरानी चाबी मिली, और *किसी को* नहीं पता था कि वह कौन सा दरवाज़ा खोलती है।"),
    ],
    "kn": [
        ("excited", "*ಅದಕ್ಕೇ* ಆಕಾಶ ನೀಲಿ ಕಾಣುವುದು! ಅದ್ಭುತ ಅಲ್ವಾ?"),
        ("thinking", "ಹಂ, ಸರಿ. ಈಗ *ಇದನ್ನು* ನೋಡೋಣ."),
        ("explain", "ಅಯಸ್ಕಾಂತ ಕಬ್ಬಿಣವನ್ನು ಎಳೆಯುತ್ತದೆ, ಆದರೆ ತಾಮ್ರವನ್ನು *ಎಳೆಯುವುದಿಲ್ಲ*."),
        ("story", "ಆಶಾಗೆ ಒಂದು ಹಳೆಯ ಕೀಲಿ ಸಿಕ್ಕಿತು, ಅದು ಯಾವ ಬಾಗಿಲಿನದು ಎಂದು *ಯಾರಿಗೂ* ಗೊತ್ತಿರಲಿಲ್ಲ."),
    ],
}  # none of these is in lines/, so the test is fair

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Which voice is better?</title><style>
body{font:18px/1.5 system-ui;max-width:720px;margin:auto;padding:16px;color:#1c2430;background:#fff}
section{border-top:1px solid #aab;padding:12px 0}progress{width:50%;margin-left:14px;vertical-align:middle}
h2{margin:0 0 8px;font-size:1.05rem}.row{margin:6px 0}label{margin-right:16px;white-space:nowrap}input{width:20px;height:20px}
button{font:inherit;padding:10px 18px}textarea{width:100%;height:120px}</style>
<h1>Which voice is better?</h1><p>Play both voices for each line, then answer the two questions. The order is mixed, so A is not always the same voice.</p>
<main></main><p><button id="copy">Copy answers</button> <span role="status"></span></p>
<textarea readonly aria-label="Your answers"></textarea>
<script>const DATA=__DATA__,ASK={"more like me":"Which is more like you?","more human":"Which sounds more human?"},KEY="voices-"+DATA.name;
let seen={};try{seen=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){}
const main=document.querySelector("main"),area=document.querySelector("textarea"),note=document.querySelector("#copy+span");
__PLAYER__
function write(){const rows=DATA.lines.filter(l=>seen[l.id]);
area.value=rows.map(l=>l.id+": "+Object.entries(seen[l.id]).map(([k,v])=>k+" "+v).join(", ")).join("\\n");
note.textContent=DATA.lines.filter(l=>Object.keys(seen[l.id]||{}).length===2).length+" of "+DATA.lines.length+" done";
try{localStorage.setItem(KEY,JSON.stringify(seen))}catch(e){}}
DATA.lines.forEach((l,i)=>{const box=document.createElement("section"),h=document.createElement("h2");h.textContent=(i+1)+". "+l.text;box.append(h);
l.takes.forEach(t=>{const row=document.createElement("div"),a=document.createElement("button"),bar=document.createElement("progress");
row.className="row";a.type="button";a.textContent="Play";bar.value=0;bar.max=1;a.addEventListener("click",()=>play(t,a,bar));
row.append(t.letter+"  ",a,bar);box.append(row)});
Object.entries(ASK).forEach(([k,q])=>{const row=document.createElement("div");row.className="row";row.append(q+" ");
[...l.takes.map(t=>t.letter),"same"].forEach(v=>{const w=document.createElement("label"),r=document.createElement("input");r.type="radio";r.name=l.id+k;
r.checked=(seen[l.id]||{})[k]===v;r.addEventListener("change",()=>{(seen[l.id]??={})[k]=v;write()});w.append(r," "+v);row.append(w)});box.append(row)});
main.append(box)});
document.querySelector("#copy").addEventListener("click",async()=>{try{await navigator.clipboard.writeText(area.value);note.textContent="Copied"}
catch(e){area.select();document.execCommand("copy");note.textContent="Copied. If not, copy the text below."}});write()</script></html>"""


def listening_page(name: str, lines: list[dict]) -> str:
    """One file that holds all the sound. Which letter is which version is not in it."""
    shown = json.dumps({"name": name, "lines": lines}, ensure_ascii=False).replace("<", "\\u003c")
    return PAGE.replace("__PLAYER__", PLAYER).replace("__DATA__", shown)


def versions(home: Path, run: str | None) -> dict[str, Path | None]:
    found: dict[str, Path | None] = {"untrained": None}
    if run and "/" in run:
        found[run] = home / "runs" / run
    elif run:
        saves = sorted(folder for folder in (home / "runs" / run).glob("step_*") if (folder / "done").exists())
        picked = saves if len(saves) <= 4 else [saves[round(n * (len(saves) - 1) / 3)] for n in range(4)]
        found |= {f"{run}/{folder.name}": folder for folder in picked}
    return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="teacher")
    ap.add_argument("--run")
    ap.add_argument("--choose")
    ap.add_argument("--models", type=Path, default=HERE.parent.parent / "data" / "voices" / "teacher")
    o = ap.parse_args()
    home = o.models / "voices" / o.name
    if o.choose:
        source, target = home / "runs" / o.choose, home / "adapter"
        if not (source / "done").exists():
            raise SystemExit(f"{source} is not a finished save")
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(source, target, ignore=shutil.ignore_patterns("state.pt"))
        print(f"The videos now use {o.choose}")
        return

    import soundfile as sf
    import torch
    from mio import Voice, judge, prompt
    from recordings import marked_words

    out = home / "listen" / (o.run or "untrained").replace("/", "_")
    out.mkdir(parents=True, exist_ok=True)
    made: dict[tuple[str, int], list[dict]] = {}
    report = []
    for version, adapter in versions(home, o.run).items():
        torch.manual_seed(0)
        voice = Voice(o.models, o.name, adapter, trained=bool(adapter))
        for language, lines in LINES.items():
            for index, (delivery, line) in enumerate(lines):
                words = marked_words(line)
                best = None
                for audio, finished in voice.takes(prompt(words, delivery, voice.learned), 4, 20):
                    try:
                        times, sure = voice.aligner.words(audio, voice.rate, [word["text"] for word in words])
                    except ValueError:
                        continue
                    score = judge(audio, voice.rate, words, times, sure, finished)
                    if best is None or score > best[0]:
                        best = score, audio
                report.append({"version": version, "line": f"{language}_{index}", "score": round(best[0], 2) if best else None})
                if best:
                    name = f"{random.randrange(16**8):08x}.wav"
                    sf.write(out / name, best[1], voice.rate)
                    made.setdefault((language, index), []).append({"file": name, "version": version})
        del voice
        torch.cuda.empty_cache()
    lines, key = [], {}
    for (language, index), takes in made.items():
        random.shuffle(takes)
        line = f"{language}_{index}"
        key[line] = {letter: take["version"] for letter, take in zip("ABCDEF", takes)}
        sound = [
            {"letter": letter, "sound": base64.b64encode(mp3(out / take["file"], 0, 60)).decode()}
            for letter, take in zip("ABCDEF", takes)
        ]
        lines.append({"id": line, "text": LINES[language][index][1].replace("*", ""), "takes": sound})
    (out / "which_voice.html").write_text(listening_page(f"{o.name}-{o.run}", lines), encoding="utf-8")
    (out / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    (out / "scores.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"Open {out / 'which_voice.html'} and answer. Which voice is which is in key.json")


if __name__ == "__main__":
    main()
