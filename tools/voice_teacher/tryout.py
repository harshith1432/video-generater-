"""One short lesson part, told by several voices in three languages, on one page to listen to.

python tryout.py --voices woman_1 woman_2 man_1 man_2 --adapter teacher/runs/v1/step_00078

The first voice also reads the plain text without marks and without our training, to hear the difference.
"""

import argparse
import base64
import itertools
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from recordings import marked_words
from videos import mp3
from words import PLAYER

# | and || are pauses. The way of talking follows what was measured in natural speech: a pause every five to nine words,
# a small word such as "so" at the start of a thought, a question, a wait, and then the answer.
LESSON = {
    "en": [
        ("story", "Okay, so imagine this. | You drop an ice cube into a glass of water, || and it *floats*."),
        ("thinking", "Hmm. | But ice is just water, right? | So why doesn't it *sink*?"),
        ("explain", "See, when water freezes, | its tiny particles move a little *apart*. | So the same water now takes up *more* space."),
        ("excited", "And that makes ice *lighter* than the water around it! || That's the whole secret!"),
    ],
    "hi": [
        ("story", "अच्छा, ज़रा सोचो। | तुमने पानी के गिलास में बर्फ़ का टुकड़ा डाला, || और वो *तैरने* लगा।"),
        ("thinking", "हम्म। | पर बर्फ़ भी तो पानी ही है, ना? | तो फिर वो *डूबती* क्यों नहीं?"),
        ("explain", "देखो, जब पानी जमता है, | तो उसके छोटे-छोटे कण थोड़ा *दूर* हो जाते हैं। | यानी वही पानी अब *ज़्यादा* जगह लेता है।"),
        ("excited", "और इसीलिए बर्फ़ पानी से *हल्की* होती है! || बस, यही है पूरा राज़!"),
    ],
    "kn": [
        ("story", "ಸರಿ, ಈಗ ಹೀಗೆ ಯೋಚನೆ ಮಾಡಿ. | ಒಂದು ಲೋಟ ನೀರಿಗೆ ಐಸ್ ಹಾಕ್ತೀರಾ, || ಅದು *ತೇಲುತ್ತೆ*."),
        ("thinking", "ಹಂ. | ಆದರೆ ಐಸ್ ಕೂಡ ನೀರೇ ಅಲ್ವಾ? | ಹಾಗಾದ್ರೆ ಅದು ಯಾಕೆ *ಮುಳುಗಲ್ಲ*?"),
        ("explain", "ನೋಡಿ, ನೀರು ಗಟ್ಟಿ ಆದಾಗ, | ಅದರ ಸಣ್ಣ ಸಣ್ಣ ಕಣಗಳು ಸ್ವಲ್ಪ *ದೂರ* ಹೋಗುತ್ತೆ. | ಅಂದರೆ ಅದೇ ನೀರಿಗೆ ಈಗ *ಜಾಸ್ತಿ* ಜಾಗ ಬೇಕು."),
        ("excited", "ಅದಕ್ಕೇ ಐಸ್ ನೀರಿಗಿಂತ *ಹಗುರ*! || ಇಷ್ಟೇ ಇದರ ಗುಟ್ಟು!"),
    ],
}  # fmt: skip
# The same lesson in the words and short forms of daily life. The Kannada forms are those of the speaker's own videos.
EVERYDAY = {
    "hi": [
        ("story", "अच्छा, ज़रा सोचो। | तुमने पानी के ग्लास में बर्फ़ डाली, || और वो *तैरने* लगी।"),
        ("thinking", "अरे, पर बर्फ़ भी तो पानी ही है ना? | फिर वो *डूबती* क्यूँ नहीं?"),
        ("explain", "देखो, पानी जब जमता है ना, | तो उसके छोटे-छोटे कण थोड़े *दूर-दूर* हो जाते हैं। | मतलब, उतना ही पानी अब *ज़्यादा* जगह लेता है।"),
        ("excited", "और इसीलिए बर्फ़ पानी से *हल्की* होती है! || बस, इतनी सी बात है!"),
    ],
    "kn": [
        ("story", "ಸರಿ, ಈಗ ಒಂದ್ಸಲ ಯೋಚ್ನೆ ಮಾಡಿ. | ಒಂದ್ ಲೋಟ ನೀರಿಗೆ ಐಸ್ ಹಾಕ್ತೀರಾ, || ಅದು ಮೇಲೇ *ತೇಲ್ತಾ* ಇರುತ್ತೆ."),
        ("thinking", "ಅಲ್ಲಾ, ಐಸೂ ನೀರೇ ಅಲ್ವಾ? | ಮತ್ತೆ ಅದ್ಯಾಕೆ *ಮುಳ್ಗಲ್ಲ*?"),
        ("explain", "ನೋಡಿ, ನೀರು ಗಟ್ಟಿ ಆದಾಗ, | ಅದ್ರೊಳ್ಗಿರೋ ಸಣ್ಣ ಸಣ್ಣ ಕಣಗಳು ಸ್ವಲ್ಪ *ದೂರ ದೂರ* ಹೋಗ್ತವೆ. | ಅಂದ್ರೆ, ಅದೇ ನೀರಿಗೆ ಇವಾಗ *ಜಾಸ್ತಿ* ಜಾಗ ಬೇಕು."),
        ("excited", "ಅದಕ್ಕೇ ಐಸು ನೀರಿಗಿಂತ *ಹಗುರ* ಇರುತ್ತೆ! || ಅಷ್ಟೇ, ತುಂಬಾ ಸಿಂಪಲ್ ಅಲ್ವಾ?"),
    ],
}  # fmt: skip
# The start of the Moon lesson as one would tell it to a friend: other words, not only shorter endings, and a feeling per line.
TALK = {
    "en": [
        ("story", "You've seen this, right? Some nights, the Moon is a big, *round* ball, and other nights it's just a thin little slice."),
        ("wonder", "And some nights, it's *completely* gone!"),
        ("question", "So what's going on? Where did it *go*?"),
        ("explain", "Well, here's the thing. The Moon has *no light* of its own. It only shines when sunlight falls on it."),
        ("excited", "And that is the *whole* secret!"),
    ],
    "kn": [
        ("story", "ನೀವು ನೋಡಿರ್ತೀರಾ ಅಲ್ವಾ, | ಒಂದೊಂದ್ ದಿನ ಚಂದ್ರ *ಫುಲ್ ರೌಂಡಾಗಿ* ಕಾಣ್ಸುತ್ತೆ."),
        ("explain", "ಇನ್ನೊಂದ್ ದಿನ ನೋಡಿದ್ರೆ, | ಬರೀ *ಒಂಚೂರೇ* ಕಾಣ್ಸುತ್ತೆ."),
        ("wonder", "ಕೆಲವೊಂದ್ ದಿನ ಅಂತೂ, | ಕಾಣ್ಸೋದೇ *ಇಲ್ಲ*!"),
        ("question", "ಯಾಕ್ ಹಿಂಗೆ? | ಚಂದ್ರ *ಎಲ್ಲೋಯ್ತು*?"),
        ("thinking", "ಏನ್ ಗೊತ್ತಾ? | ಚಂದ್ರಂಗೆ *ಸ್ವಂತ ಲೈಟೇ* ಇಲ್ಲ."),
        ("explain", "ಸೂರ್ಯನ್ ಲೈಟ್ ಬಿದ್ರೆ *ಮಾತ್ರ* ಅದು ಹೊಳ್ಯೋದು."),
        ("excited", "*ಇಷ್ಟೇ* ವಿಷ್ಯ, ತುಂಬಾ ಸಿಂಪಲ್!"),
    ],
}  # fmt: skip
PLAIN = {
    "en": "When water freezes, its particles move apart and it takes up more space. Therefore, ice is lighter than water and it floats.",
    "hi": "पानी जमने पर उसके कण दूर हो जाते हैं और वह अधिक स्थान घेरता है। इसलिए बर्फ़ पानी से हल्की होती है और तैरती है।",
    "kn": "ನೀರು ಹೆಪ್ಪುಗಟ್ಟಿದಾಗ ಅದರ ಕಣಗಳು ದೂರ ಸರಿಯುತ್ತವೆ ಮತ್ತು ಅದು ಹೆಚ್ಚು ಜಾಗವನ್ನು ಆಕ್ರಮಿಸುತ್ತದೆ. ಆದ್ದರಿಂದ ಮಂಜುಗಡ್ಡೆ ನೀರಿಗಿಂತ ಹಗುರವಾಗಿದ್ದು ತೇಲುತ್ತದೆ.",
}  # fmt: skip
LANGUAGES = {"en": "English", "hi": "Hindi", "kn": "Kannada"}

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Hear the new voices</title><style>
body{font:18px/1.5 system-ui;max-width:720px;margin:auto;padding:16px;color:#1c2430;background:#fff}
section{border-top:1px solid #aab;padding:12px 0}progress{width:45%;margin-left:14px;vertical-align:middle}
h2{margin:0 0 4px;font-size:1.15rem}.row{margin:6px 0}.row span{display:inline-block;width:5.2em}label{margin-right:16px;white-space:nowrap}
input{width:20px;height:20px}button{font:inherit;padding:10px 18px}textarea{width:100%;height:100px;font:inherit}</style>
<h1>Hear the new voices</h1><p>The same short lesson in each voice, about half a minute each. There are three questions at the end.</p>
<main></main><p><button id="copy">Copy answers</button> <span role="status"></span></p><textarea id="out" readonly aria-label="Your answers"></textarea>
<script>const DATA=__DATA__,KEY="tryout-"+DATA.name;let seen={};try{seen=JSON.parse(localStorage.getItem(KEY)||"{}")}catch(e){}
const main=document.querySelector("main"),area=document.querySelector("#out"),note=document.querySelector("#copy+span");
__PLAYER__
function write(){area.value=Object.entries(seen).filter(([k,v])=>v.length).map(([k,v])=>k+": "+(Array.isArray(v)?v.join(", "):v)).join("\\n");
try{localStorage.setItem(KEY,JSON.stringify(seen))}catch(e){}}
function part(title){const box=document.createElement("section"),h=document.createElement("h2");h.textContent=title;box.append(h);main.append(box);return box}
DATA.groups.forEach(g=>{const box=part(g.title);g.takes.forEach(t=>{const row=document.createElement("div"),name=document.createElement("span"),
a=document.createElement("button"),bar=document.createElement("progress");row.className="row";name.textContent=t.language;a.type="button";a.textContent="Play";
bar.value=0;bar.max=1;a.addEventListener("click",()=>play(t,a,bar));row.append(name,a,bar);box.append(row)})});
function ask(title,key,choices){const box=part(title);choices.forEach(c=>{const l=document.createElement("label"),i=document.createElement("input");i.type="checkbox";
i.checked=(seen[key]||[]).includes(c);i.addEventListener("change",()=>{seen[key]=(seen[key]||[]).filter(x=>x!==c).concat(i.checked?[c]:[]);write()});l.append(i," "+c);box.append(l)})}
ask("1. Which voices do you like?","like",[...DATA.groups.filter(g=>g.voice).map(g=>g.title),"None"]);
ask("2. Which languages sound like a real person?","human",[...new Set(DATA.groups.flatMap(g=>g.takes.map(t=>t.language))),"None"]);
const last=part("3. What sounds wrong or like a machine?"),words=document.createElement("textarea");words.value=seen.wrong||"";
words.setAttribute("aria-label","What sounds wrong");words.addEventListener("input",()=>{seen.wrong=words.value;write()});last.append(words);
document.querySelector("#copy").addEventListener("click",async()=>{try{await navigator.clipboard.writeText(area.value);note.textContent="Copied"}
catch(e){area.select();document.execCommand("copy");note.textContent="Copied. If not, copy the text below."}});write()</script></html>"""


def spoken_words(line: str) -> list[dict]:
    """The words of a line with stress and pauses, as the app reads them."""
    words: list[dict] = []
    for part in line.replace("||", " ¦ ").replace("|", " ¦¦ ").split():
        if part in ("¦", "¦¦") and words:
            words[-1]["text"] += f" {part}"
        else:
            words.append({"text": part})
    out = []
    marked = marked_words(" ".join(word["text"].split()[0] for word in words))
    for word, shown in zip(words, marked):
        long, short = word["text"].endswith(" ¦"), word["text"].endswith(" ¦¦")
        pause = 0.5 if long else 0.25 if short else 0.0
        out.append(shown | {"pause_after": pause})
    return out


def try_page(name: str, groups: list[dict]) -> str:
    shown = json.dumps({"name": name, "groups": groups}, ensure_ascii=False).replace("<", "\\u003c")
    return PAGE.replace("__PLAYER__", PLAYER).replace("__DATA__", shown)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voices", nargs="+", default=["woman_1", "woman_2", "man_1", "man_2"])
    ap.add_argument(
        "--adapter", help="a save below voices, for example teacher/runs/v1/step_00078; without it, the untrained model"
    )
    ap.add_argument("--models", type=Path, default=HERE.parent.parent / "data" / "voices" / "teacher")
    ap.add_argument("--everyday", action="store_true", help="only Hindi and Kannada, in the words of daily life, without a page")
    ap.add_argument(
        "--talk", action="store_true", help="only the start of the Moon lesson, steady and with feeling, without a page"
    )
    ap.add_argument("--languages", nargs="+", choices=list(TALK), default=["en"], help="for --talk")
    ap.add_argument(
        "--lines",
        type=Path,
        help="a json file: language, name of the take, then [delivery, line] pairs. All with feeling, no page",
    )
    o = ap.parse_args()

    import soundfile as sf
    import torch
    from compare import pitch_of
    from recordings import load
    from speak import Speaker

    adapter = o.models / "voices" / o.adapter if o.adapter else None
    if adapter and not (adapter / "done").exists():
        raise SystemExit(f"{adapter} is not a finished save")
    out = o.models / "tryout" / (o.adapter or "untrained").replace("/", "_")
    out.mkdir(parents=True, exist_ok=True)

    def told(
        voice: str, language: str, trained: Path | None, lines: list[tuple[str, str]], name: str, feeling: bool = False
    ) -> dict:
        torch.manual_seed(0)
        speaker, parts = Speaker(o.models, voice, language, trained, expressive=feeling), []
        for number, (delivery, line) in enumerate(lines):
            words = spoken_words(line)
            audio, _ = speaker.speak({"id": f"{name}_{number}", "words": words, "delivery": delivery})
            parts += [audio, np.zeros(int((0.8 if line.endswith("?") else 0.4) * speaker.rate))]
        sf.write(out / f"{name}.wav", np.concatenate(parts), speaker.rate)
        found = load(out / f"{name}.wav", 16000)
        print(f"{name}: {len(found) / 16000:.1f} s, pitch {np.median(pitch_of(found)):.0f} Hz", flush=True)
        sound = base64.b64encode(mp3(out / f"{name}.wav", 0, 120)).decode()
        return {"id": name, "language": LANGUAGES[language], "sound": sound}

    if o.lines:
        wanted = json.loads(o.lines.read_text(encoding="utf-8"))
        for voice, (language, takes) in itertools.product(o.voices, wanted.items()):
            for name, lines in takes.items():
                told(voice, language, adapter, lines, f"talk_{name}_{voice}_{language}", feeling=True)
        return
    if o.talk:
        for voice in o.voices:
            for language, lines in ((code, TALK[code]) for code in o.languages):
                told(voice, language, adapter, lines, f"talk_{voice}_{language}")
                told(voice, language, adapter, lines, f"talk_feeling_{voice}_{language}", feeling=True)
        return
    if o.everyday:
        for voice in o.voices:
            for language, lines in EVERYDAY.items():
                told(voice, language, adapter, lines, f"everyday_{voice}_{language}")
        return
    groups = []
    for voice in o.voices:
        takes = [told(voice, language, adapter, lines, f"{voice}_{language}") for language, lines in LESSON.items()]
        groups.append({"title": voice.replace("_", " ").capitalize(), "voice": True, "takes": takes})
    before = [told(o.voices[0], language, None, [("explain", text)], f"before_{language}") for language, text in PLAIN.items()]
    groups.append({"title": "For comparison: before, plain reading", "takes": before})
    (out / "new_voices.html").write_text(try_page(out.name, groups), encoding="utf-8")
    print(f"Open {out / 'new_voices.html'}")


if __name__ == "__main__":
    main()
