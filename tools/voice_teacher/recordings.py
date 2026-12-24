"""Turns voice recordings into what the voice model needs.

python recordings.py clone sample.ogg --name teacher      a first clone from a short sample; the words are not needed
python recordings.py data recordings --name teacher       training data from recordings of the files in lines/

For `data`, there is one sound file per section, named after it: en_story.ogg, hi_thinking.m4a, kn_recap.wav.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
LANGUAGES = ("en", "hi", "kn")
CLEAR = -1.2  # a line heard worse than this was read differently, and is left out
sys.path.insert(0, str(HERE))


def sections(language: str) -> dict[str, list[str]]:
    """The lines to record, by delivery."""
    found: dict[str, list[str]] = {}
    for line in (HERE / "lines" / f"{language}.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            found[line[1:].strip()] = []
        elif line.strip():
            list(found.values())[-1].append(line.strip())
    return found


def marked_words(line: str) -> list[dict]:
    """The words of a line, with their stress. A stress mark can be around several words."""
    words, stressed = [], False
    for part in line.split():
        opened = stressed or "*" in part
        if part.count("*") % 2:
            stressed = not stressed
        words.append({"text": part.replace("*", ""), "stress": opened})
    return words


def load(path: Path, rate: int) -> np.ndarray:
    """Any sound file as one channel, evened out in loudness. FFmpeg also reads phone formats such as m4a."""
    command = ["ffmpeg", "-v", "error", "-i", str(path), "-af", "highpass=f=60", "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"]
    done = subprocess.run(command, capture_output=True)
    if done.returncode:
        raise SystemExit(f"{path.name} cannot be read: {done.stderr.decode(errors='replace').strip()[-200:]}")
    audio = np.frombuffer(done.stdout, np.float32).astype(np.float64)
    return audio * min(0.95 / max(np.abs(audio).max(), 1e-6), 0.1 / max(np.sqrt(np.mean(audio**2)), 1e-6))


def chunks(audio: np.ndarray, rate: int, longest: float = 12.0) -> list[np.ndarray]:
    """Pieces that end in a quiet moment."""
    out, start, size = [], 0, int(longest * rate)
    window = int(0.1 * rate)
    while start < len(audio):
        end = min(len(audio), start + size)
        if end < len(audio):
            look = audio[end - size // 3 : end]
            level = np.convolve(look**2, np.ones(window) / window, mode="valid")
            end = end - size // 3 + int(np.argmin(level)) + window // 2
        if end - start > 2 * rate:
            out.append(audio[start:end])
        start = end
    return out


def speaker_of(codec, pieces: list[np.ndarray], device: str):
    """The sound of the voice itself: the average over all pieces."""
    import torch

    found = [
        codec.encode(torch.from_numpy(p.astype(np.float32)).to(device), return_content=False).global_embedding for p in pieces
    ]
    return torch.stack([f.float().cpu() for f in found]).mean(0)


def clone(o) -> None:
    import soundfile as sf
    import torch
    from mio import load_codec

    device = "cuda" if torch.cuda.is_available() else "cpu"
    codec = load_codec(o.models / "codec", device)
    rate = codec.config.sample_rate
    pieces = chunks(load(o.source, rate), rate)
    if not pieces:
        raise SystemExit("The sample is too short. It needs at least 3 seconds of speech.")
    speaker = speaker_of(codec, pieces, device)
    home = o.models / "voices" / o.name
    home.mkdir(parents=True, exist_ok=True)
    torch.save(speaker, home / "speaker.pt")
    # The same words again through the codec: this is the best likeness the model can reach.
    codes = codec.encode(torch.from_numpy(pieces[0].astype(np.float32)).to(device)).content_token_indices
    sf.write(home / "check_original.wav", pieces[0], rate)
    sf.write(
        home / "check_codec.wav",
        codec.decode(global_embedding=speaker.to(device), content_token_indices=codes).float().cpu().numpy(),
        rate,
    )
    print(
        f"The voice '{o.name}' is saved in {home}, made from {len(pieces)} pieces. Compare check_original.wav and check_codec.wav."
    )


def cut(times: list[tuple[float, float]], counts: list[int], length: float) -> list[tuple[float, float]]:
    """Where each line starts and ends in a long recording: up to 0.25 s of the silence on both sides is kept."""
    edges, first = [], 0
    for count in counts:
        edges.append((times[first][0], times[first + count - 1][1]))
        first += count
    out = []
    for index, (start, end) in enumerate(edges):
        before = edges[index - 1][1] if index else 0.0
        after = edges[index + 1][0] if index + 1 < len(edges) else length
        out.append((max(start - 0.25, (before + start) / 2), min(end + 0.25, (end + after) / 2)))
    return out


def data(o) -> None:
    import soundfile as sf
    import torch
    from align import Aligner
    from mio import load_codec, prompt

    device = "cuda" if torch.cuda.is_available() else "cpu"
    codec, aligner = load_codec(o.models / "codec", device), Aligner(o.models / "aligner", device)
    rate = codec.config.sample_rate
    home = o.models / "voices" / o.name
    clips = home / "clips"
    clips.mkdir(parents=True, exist_ok=True)
    rows, again, pieces, seconds = [], [], [], 0.0
    for language in LANGUAGES:
        for delivery, lines in sections(language).items():
            files = sorted(o.source.glob(f"{language}_{delivery}.*"))
            if not files:
                continue
            audio = load(files[-1], rate)
            words = [marked_words(line) for line in lines]
            try:
                times, sure = aligner.words(audio, rate, [word["text"] for line in words for word in line])
            except ValueError:
                again.append(f"{language}_{delivery}: the recording is shorter than its text")
                continue
            place = 0
            spans = cut(times, [len(line) for line in words], len(audio) / rate)
            for number, (line, (start, end)) in enumerate(zip(words, spans), 1):
                heard = sure[place : place + len(line)]
                place += len(line)
                name = f"{language}_{delivery}_{number}"
                if np.nanmean(heard) < CLEAR:
                    again.append(f"{name}: {' '.join(word['text'] for word in line)}")
                    continue
                piece = audio[int(start * rate) : int(end * rate)]
                sf.write(clips / f"{name}.wav", piece, rate)
                codes = codec.encode(
                    torch.from_numpy(piece.astype(np.float32)).to(device), return_global=False
                ).content_token_indices
                rows.append(
                    {"id": name, "lang": language, "text": prompt(line, delivery, frozenset([delivery])), "codes": codes.tolist()}
                )
                pieces.append(piece)
                seconds += len(piece) / rate
    if not rows:
        raise SystemExit(f"No recordings were found in {o.source}. They need names such as en_story.ogg.")
    (home / "data.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    long = [piece for piece in pieces if len(piece) > 2 * rate]
    torch.save(speaker_of(codec, long or pieces, device), home / "speaker.pt")
    (home / "read_again.txt").write_text("\n".join(again), encoding="utf-8")
    print(f"{len(rows)} lines, {seconds / 60:.1f} minutes. {len(again)} to read again, listed in {home / 'read_again.txt'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("job", choices=["clone", "data"])
    ap.add_argument("source", type=Path)
    ap.add_argument("--name", default="teacher")
    ap.add_argument("--models", type=Path, default=HERE.parent.parent / "data" / "voices" / "teacher")
    options = ap.parse_args()
    {"clone": clone, "data": data}[options.job](options)
