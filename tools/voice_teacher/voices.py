"""Makes female and male voices from openly licensed recordings of people who recorded them for speaking programs.

python voices.py woman=kn_in_female.zip man=kn_in_male.zip

Our model writes the way of speaking without knowing the voice; the codec adds the voice afterwards. So a voice from
Kannada recordings also speaks English and Hindi, and everything the model learns about talking works in all of them.
From each zip it takes the two cleanest speakers whose voices are high and low, and saves them as woman_1, woman_2 ...
"""

import argparse
import io
import json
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


def two_voices(measured: list[dict]) -> list[dict]:
    """Of the cleaner half, at least four, the highest and the lowest voice."""
    clean = sorted(measured, key=lambda one: -one["behind"])[: max(4, len(measured) // 2)]
    clean.sort(key=lambda one: -one["pitch"])
    return clean if len(clean) < 2 else [clean[0], clean[-1]]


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
    ap.add_argument("zips", nargs="+", help="name=file.zip, for example woman=kn_in_female.zip")
    ap.add_argument("--source", default=SOURCE, help="where the recordings come from, and their licence")
    ap.add_argument("--models", type=Path, default=HERE.parent.parent / "data" / "voices" / "teacher")
    o = ap.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    codec = load_codec(o.models / "codec", device)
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
