"""Makes female and male voices for our model, from another speaking program or from openly licensed recordings.

python voices.py --app C:\\path\\to\\the\\app                      from the made-up voices of Kokoro, which the app already has
python voices.py woman=kn_in_female.zip man=kn_in_male.zip   from recordings of real people

Our model writes the way of speaking without knowing the voice; the codec adds the voice afterwards. So a voice from
Kannada recordings also speaks English and Hindi, and everything the model learns about talking works in all of them.
Kokoro (Apache-2.0) speaks a few lines in four of its voices, and our model takes over how they sound.
From each zip it takes the two cleanest speakers whose voices are high and low, and saves them as woman_1, woman_2 ...
"""

import argparse
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from compare import pitch_of
from videos import behind

SOURCE = "OpenSLR 79, Crowdsourced high-quality Kannada speech data set, Google, CC BY-SA 4.0, https://www.openslr.org/79"
ENOUGH = 20  # clips of one speaker
KOKORO = "Made by Kokoro-82M, voice {}, Apache-2.0, https://huggingface.co/hexgrad/Kokoro-82M"
MADE_UP = {
    "woman_1": ("hf_alpha", "hi"),
    "woman_2": ("af_heart", "en-us"),
    "man_1": ("hm_omega", "hi"),
    "man_2": ("am_michael", "en-us"),
}
SAY = {
    "hi": [
        "नमस्ते दोस्तों, आज हम एक बहुत मज़ेदार चीज़ के बारे में बात करेंगे।",
        "क्या तुमने कभी सोचा है कि बारिश के बाद आसमान में रंग कहाँ से आते हैं?",
        "सूरज की रोशनी पानी की छोटी बूँदों से होकर गुज़रती है, और अलग-अलग रंगों में बँट जाती है।",
        "चलो, अब इसे एक आसान उदाहरण से समझते हैं।",
    ],
    "en-us": [
        "Hello everyone, today we are going to talk about something really interesting.",
        "Have you ever wondered where the colours in the sky come from after the rain?",
        "Sunlight passes through tiny drops of water, and it splits into many different colours.",
        "Let's look at a simple example, and then you can try it yourself at home.",
    ],
}


def by_speaker(names: list[str]) -> dict[str, list[str]]:
    """The clips of each speaker. A name is language and gender, speaker, line: knf_00281_00041234567.wav."""
    found: dict[str, list[str]] = {}
    for name in sorted(names):
        parts = Path(name).stem.split("_")
        if name.lower().endswith(".wav") and len(parts) == 3:
            found.setdefault("_".join(parts[:2]), []).append(name)
    return {speaker: clips for speaker, clips in found.items() if len(clips) >= ENOUGH}


def spread_out(items: list, count: int) -> list:
    """`count` items from all over the list."""
    return [items[round(n * (len(items) - 1) / max(1, count - 1))] for n in range(min(count, len(items)))]


def blend_of(text: str) -> tuple[str, str, float]:
    """ "woman_1=woman_2:0.4": the voice, the one whose manner is mixed in, and how much of it."""
    voice, _, rest = text.partition("=")
    other, _, share = rest.partition(":")
    if not (voice and other and re.fullmatch(r"0?\.\d+", share) and float(share) > 0):
        raise SystemExit(f"Write a blend like woman_1=woman_2:0.4, not {text}")
    return voice, other, float(share)


def blend(models: Path, text: str) -> None:
    import torch

    voice, other, share = blend_of(text)
    one, two = (torch.load(models / "voices" / name / "speaker.pt", weights_only=True) for name in (voice, other))
    mixed = (1 - share) * one + share * two
    home = models / "voices" / f"{voice}b"
    home.mkdir(parents=True, exist_ok=True)
    torch.save(mixed * (one.norm() / mixed.norm()), home / "speaker.pt")
    about = json.loads((models / "voices" / voice / "about.json").read_text(encoding="utf-8"))
    (home / "about.json").write_text(json.dumps(about | {"mixed_with": other, "share": share}, indent=1), encoding="utf-8")
    alike = float(torch.nn.functional.cosine_similarity(one.flatten(), two.flatten(), dim=0))
    print(f"{home.name}: {1 - share:.0%} {voice} and {share:.0%} {other}; the two are {alike:.2f} alike")


def two_voices(measured: list[dict]) -> list[dict]:
    """Of the cleaner half, at least four, the highest and the lowest voice."""
    clean = sorted(measured, key=lambda one: -one["behind"])[: max(4, len(measured) // 2)]
    clean.sort(key=lambda one: -one["pitch"])
    return clean if len(clean) < 2 else [clean[0], clean[-1]]


def lines_to_say(folder: Path, voice: str, language: str, models: Path) -> dict:
    """The order for tools/voice_kokoro/speak.py."""
    lines = [
        {
            "id": f"{voice}_{number}",
            "delivery": "explain",
            "pace": 1.0,
            "words": [{"text": word, "stress": False, "pause_after": 0.0} for word in text.split()],
            "wav": str(folder / f"{voice}_{number}.wav"),
        }
        for number, text in enumerate(SAY[language])
    ]
    return {"model_dir": str(models), "voice": voice, "language": language, "lines": lines}


def from_app(app: Path, models: Path, codec, device: str) -> None:
    import torch
    from recordings import load, speaker_of

    tool = app / "tools" / "voice_kokoro"
    python = next((file for file in (tool / ".venv/Scripts/python.exe", tool / ".venv/bin/python") if file.exists()), None)
    if not python:
        raise SystemExit(f"Kokoro is not installed in {tool}")
    for name, (voice, language) in MADE_UP.items():
        home = models / "voices" / name
        home.mkdir(parents=True, exist_ok=True)
        order = lines_to_say(home / "made", voice, language, app / "data" / "voices" / "kokoro")
        (home / "job.json").write_text(json.dumps(order, ensure_ascii=False), encoding="utf-8")
        subprocess.run([str(python), str(tool / "speak.py"), str(home / "job.json")], check=True)
        parts = [load(Path(line["wav"]), codec.config.sample_rate) for line in order["lines"]]
        torch.save(speaker_of(codec, parts, device), home / "speaker.pt")
        pitch = float(np.median(np.concatenate([pitch_of(load(Path(line["wav"]), 16000)) for line in order["lines"]])))
        about = {"speaker": voice, "pitch": pitch, "source": KOKORO.format(voice)}
        (home / "about.json").write_text(json.dumps(about, indent=1), encoding="utf-8")
        print(f"{name}: from {voice}, pitch {pitch:.0f} Hz", flush=True)


def read(archive: zipfile.ZipFile, name: str, rate: int) -> np.ndarray:
    import soundfile as sf
    import torch
    import torchaudio.functional as F

    audio, own = sf.read(io.BytesIO(archive.read(name)), dtype="float32", always_2d=True)
    sound = F.resample(torch.from_numpy(audio.mean(axis=1)), own, rate).numpy().astype(np.float64)
    return sound * min(0.95 / max(np.abs(sound).max(), 1e-6), 0.1 / max(np.sqrt(np.mean(sound**2)), 1e-6))


def main() -> None:
    import soundfile as sf
    import torch
    from mio import load_codec
    from recordings import speaker_of

    ap = argparse.ArgumentParser()
    ap.add_argument("zips", nargs="*", help="name=file.zip, for example woman=kn_in_female.zip")
    ap.add_argument("--app", type=Path, help="the folder of the app; makes four voices from its Kokoro voices")
    ap.add_argument("--blend", nargs="+", default=[], help="woman_1=woman_2:0.4 makes woman_1b, with a little of the other voice")
    ap.add_argument("--source", default=SOURCE, help="where the recordings come from, and their licence")
    ap.add_argument("--models", type=Path, default=HERE.parent.parent / "data" / "voices" / "teacher")
    o = ap.parse_args()
    for text in o.blend:
        blend(o.models, text)
    if o.blend:
        return
    device = "cuda" if torch.cuda.is_available() else "cpu"
    codec = load_codec(o.models / "codec", device)
    if o.app:
        from_app(o.app.resolve(), o.models.resolve(), codec, device)
    for entry in o.zips:
        label, _, file = entry.partition("=")
        with zipfile.ZipFile(file) as archive:
            speakers = by_speaker(archive.namelist())
            measured = []
            for speaker, clips in speakers.items():
                parts = [read(archive, clip, 16000) for clip in spread_out(clips, 6)]
                pitch = np.concatenate([pitch_of(part) for part in parts])
                if len(pitch):
                    quiet = float(np.median([behind(part, 16000) for part in parts]))
                    measured.append({"speaker": speaker, "pitch": float(np.median(pitch)), "behind": quiet, "clips": len(clips)})
            if not measured:
                raise SystemExit(f"No speaker with {ENOUGH} clips was found in {file}")
            print(f"{file}: {len(measured)} speakers", flush=True)
            for number, one in enumerate(two_voices(measured), 1):
                rate = codec.config.sample_rate
                parts = [read(archive, clip, rate) for clip in spread_out(speakers[one["speaker"]], 24)]
                home = o.models / "voices" / f"{label}_{number}"
                home.mkdir(parents=True, exist_ok=True)
                torch.save(speaker_of(codec, [part for part in parts if len(part) > 2 * rate], device), home / "speaker.pt")
                sf.write(home / "check_original.wav", parts[0], rate)
                (home / "about.json").write_text(json.dumps(one | {"source": o.source}, indent=1), encoding="utf-8")
                print(
                    f"{home.name}: speaker {one['speaker']}, pitch {one['pitch']:.0f} Hz, background {one['behind']:.0f} dB down"
                )


if __name__ == "__main__":
    main()
