"""Joins scenes, voice and subtitles into the finished video."""

import json
import subprocess
import wave
from pathlib import Path

import numpy as np

from videogen import sounds
from videogen.settings import LANGUAGE_CODES, LANGUAGE_NAMES, program

LOUDNESS = "loudnorm=I=-14:TP=-1.5:LRA=11"


def run(command: list[str]) -> str:
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode:
        raise RuntimeError(f"FFmpeg stopped: {done.stderr.strip()[-600:]}")
    return done.stderr


def narration(steps: list[dict], path: Path) -> None:
    """Put every spoken line at its time in one sound file."""
    sounds, rate = [], None
    for step in steps:
        for line in step["lines"]:
            with wave.open(line["wav"], "rb") as sound:
                rate = rate or sound.getframerate()
                if (sound.getframerate(), sound.getnchannels(), sound.getsampwidth()) != (rate, 1, 2):
                    raise RuntimeError(f"The sound of {line['id']} has a different format from the other lines")
                sounds.append((step["start"] + line["start"], np.frombuffer(sound.readframes(sound.getnframes()), np.int16)))
    names = [line["id"] for step in steps for line in step["lines"]]
    for (start, samples), (later, _), name in zip(sounds, sounds[1:], names):
        if start + len(samples) / rate > later + 0.02:
            raise RuntimeError(f"The sound of {name} runs into the next line. Make the video again.")
    whole = np.zeros(round((steps[-1]["start"] + steps[-1]["duration"]) * rate), np.int32)
    for start, samples in sounds:
        at = round(start * rate)
        whole[at : at + len(samples)] += samples
    with wave.open(str(path), "wb") as sound:
        sound.setparams((1, 2, rate, 0, "NONE", ""))
        sound.writeframes(np.clip(whole, -32768, 32767).astype(np.int16).tobytes())


def level(source: Path, target: Path) -> None:
    """Set the voice to a steady, normal loudness. The first pass measures, the second changes."""
    ffmpeg = program("ffmpeg")
    report = run(
        [
            ffmpeg,
            "-hide_banner",
            "-nostats",
            "-i",
            str(source),
            "-af",
            f"{LOUDNESS}:print_format=json",
            "-f",
            "null",
            "-",
        ]
    )
    seen = json.loads(report[report.rindex("{") : report.rindex("}") + 1])
    if seen["input_i"] == "-inf":  # silent preview
        run([ffmpeg, "-y", "-i", str(source), "-ar", "48000", "-ac", "2", str(target)])
        return
    keys = {
        "measured_I": "input_i",
        "measured_TP": "input_tp",
        "measured_LRA": "input_lra",
        "measured_thresh": "input_thresh",
    }
    known = ":".join(f"{name}={seen[key]}" for name, key in keys.items())
    chain = f"{LOUDNESS}:{known}:offset={seen['target_offset']}:linear=true"
    run([ffmpeg, "-y", "-i", str(source), "-af", chain, "-ar", "48000", "-ac", "2", str(target)])


def add_sounds(voice: Path, steps: list[dict], target: Path) -> None:
    """Mix the sound effects under the voice. They are quiet, and get quieter while someone speaks."""
    effects = target.with_name("effects.wav")
    samples = np.clip(sounds.track(steps) * 32767, -32768, 32767).astype(np.int16)
    with wave.open(str(effects), "wb") as sound:
        sound.setparams((1, 2, sounds.RATE, 0, "NONE", ""))
        sound.writeframes(samples.tobytes())
    mix = (
        "[0:a]asplit=2[voice][key];[1:a]aformat=channel_layouts=stereo[raw];"
        "[raw][key]sidechaincompress=threshold=0.05:ratio=2:attack=5:release=150[effects];"
        "[voice][effects]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.84:level=0"
    )
    run([program("ffmpeg"), "-y", "-i", str(voice), "-i", str(effects), "-filter_complex", mix, "-ar", "48000", str(target)])


def join(clips: list[Path], sound: Path, tracks: list[tuple[str, Path]], title: str, target: Path) -> None:
    """`tracks` are subtitle files. They become separate tracks that a player can show or hide."""
    listing = sound.with_name("clips.txt")
    listing.write_text(
        "".join("file '{}'\n".format(clip.resolve().as_posix().replace("'", r"'\''")) for clip in clips),
        encoding="utf-8",
    )
    command = [program("ffmpeg"), "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(sound)]
    for _, path in tracks:
        command += ["-i", str(path)]
    command += ["-map", "0:v", "-map", "1:a"]
    for index, (language, _) in enumerate(tracks):
        name = LANGUAGE_NAMES.get(language, language)
        command += ["-map", str(index + 2), f"-metadata:s:s:{index}", f"language={LANGUAGE_CODES.get(language, 'und')}"]
        command += [f"-metadata:s:s:{index}", f"title={name}", f"-metadata:s:s:{index}", f"handler_name={name}"]
        command += [f"-disposition:s:{index}", "default" if index == 0 else "0"]
    command += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-c:s", "mov_text", "-metadata", f"title={title}"]
    run([*command, "-movflags", "+faststart", str(target)])


def write_otio(steps: list[dict], clips: list[Path], sound: Path, title: str, target: Path) -> None:
    """An editing timeline for Premiere Pro and other editors: one clip for each step."""
    import opentimelineio as otio

    from videogen.timeline import FPS

    def span(frames: int):
        return otio.opentime.TimeRange(otio.opentime.RationalTime(0, FPS), otio.opentime.RationalTime(frames, FPS))

    def media(path: Path, frames: int):
        return otio.schema.ExternalReference(target_url=path.resolve().as_uri(), available_range=span(frames))

    timeline = otio.schema.Timeline(name=title)
    pictures = otio.schema.Track("Pictures", kind=otio.schema.TrackKind.Video)
    voice = otio.schema.Track("Voice", kind=otio.schema.TrackKind.Audio)
    for step, clip in zip(steps, clips, strict=True):
        pictures.append(otio.schema.Clip(step["id"], media(clip, step["frames"]), span(step["frames"])))
    total = sum(step["frames"] for step in steps)
    voice.append(otio.schema.Clip("Voice", media(sound, total), span(total)))
    timeline.tracks.extend([pictures, voice])
    otio.adapters.write_to_file(timeline, str(target))
