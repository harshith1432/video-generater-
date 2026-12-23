"""A blind listening test: the same lines from several versions of the voice, in mixed order.

python listen.py --name teacher --run v1      the untrained model and up to four saves of this run
python listen.py --name teacher               only the untrained model with the cloned voice
python listen.py --choose v1/step_00150       use this save in the videos
"""

import argparse
import json
import random
import shutil
from pathlib import Path

HERE = Path(__file__).parent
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

PAGE = """<!doctype html><meta charset="utf-8"><title>Which voice is best?</title>
<style>body{font:17px/1.5 system-ui;max-width:52rem;margin:2rem auto;padding:0 1rem;color:#1d2433}
h2{margin:2rem 0 .3rem;font-size:1.05rem}.row{display:flex;gap:1rem;align-items:center;margin:.4rem 0;flex-wrap:wrap}
audio{height:36px}label{margin-right:.4rem}button{font:inherit;padding:.5rem 1rem}</style>
<h1>Which voice is best?</h1><p>Give each one 1 to 5: does it sound like a real teacher, and like you? The order is mixed.</p>
<div id="list"></div><p><button id="show">Show the result</button></p><pre id="result"></pre>
<script>const DATA=__DATA__,KEY="voice-"+DATA.name,seen=JSON.parse(localStorage.getItem(KEY)||"{}");
const list=document.getElementById("list");
DATA.lines.forEach((line,i)=>{const h=document.createElement("h2");h.textContent=line.text;list.append(h);
line.takes.forEach((take,j)=>{const row=document.createElement("div");row.className="row";const a=document.createElement("audio");
a.controls=true;a.preload="none";a.src=take.file;row.append(a);
for(let n=1;n<=5;n++){const l=document.createElement("label"),r=document.createElement("input");r.type="radio";r.name=i+"-"+j;
r.checked=seen[take.file]===n;r.addEventListener("change",()=>{seen[take.file]=n;localStorage.setItem(KEY,JSON.stringify(seen))});
l.append(r," "+n);row.append(l)}list.append(row)})});
document.getElementById("show").addEventListener("click",()=>{const sums={};
DATA.lines.forEach(l=>l.takes.forEach(t=>{if(seen[t.file]){(sums[t.version]??=[]).push(seen[t.file])}}));
document.getElementById("result").textContent=Object.entries(sums).map(([v,s])=>[v,s.reduce((a,b)=>a+b)/s.length,s.length])
.sort((a,b)=>b[1]-a[1]).map(([v,m,n])=>m.toFixed(2)+"  "+v+"  ("+n+" ratings)").join("\\n")||"No ratings yet"});</script>"""


def versions(home: Path, run: str | None) -> dict[str, Path | None]:
    found: dict[str, Path | None] = {"untrained": None}
    if run:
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

    out = home / "listen" / (o.run or "untrained")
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
                for audio, finished in voice.takes(prompt(words, delivery, bool(adapter)), 4, 20):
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
    lines = []
    for (language, index), takes in made.items():
        random.shuffle(takes)
        lines.append({"text": LINES[language][index][1].replace("*", ""), "takes": takes})
    shown = json.dumps({"name": f"{o.name}-{o.run}", "lines": lines}, ensure_ascii=False).replace("<", "\\u003c")
    (out / "index.html").write_text(PAGE.replace("__DATA__", shown), encoding="utf-8")
    (out / "scores.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"Open {out / 'index.html'} and rate the voices")


if __name__ == "__main__":
    main()
