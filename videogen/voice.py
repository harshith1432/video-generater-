"""Speaks the lesson with the voice engine for each language, and keeps finished lines."""

import hashlib
import json
import subprocess
import wave
from pathlib import Path

from videogen import settings
from videogen.lesson import Lesson


def line_jobs(lesson: Lesson, language: str) -> list[dict]:
    jobs = []
    for step in lesson.steps:
        for line in step.spoken(language):
            words = [word.model_dump(include={"text", "stress", "pause_after"}) for word in line.words(language)]
            jobs.append({"id": line.id, "delivery": line.delivery, "pace": line.pace, "words": words})
    return jobs


def whole(wav: Path) -> bool:
    """The sound is there and is as long as its word times say. A build that was stopped or disturbed can leave a mix."""
    timing = wav.with_suffix(".json")
    if not (wav.exists() and timing.exists()):
        return False
    try:
        length = json.loads(timing.read_text(encoding="utf-8"))["duration"]
        with wave.open(str(wav), "rb") as sound:
            return abs(sound.getnframes() / sound.getframerate() - length) < 0.02
    except (ValueError, KeyError, EOFError, wave.Error):
        return False


def speak(lesson: Lesson, language: str, folder: Path, silent: bool = False, speaker: str = "") -> dict[str, dict]:
    """Make the sound of every line. Returns {line id: {wav, duration, words}}.

    A line is spoken again only when its words, its delivery or the engine changed.
    """
    voice = settings.voice_for(language, speaker)
    jobs = line_jobs(lesson, language)
    folder.mkdir(parents=True, exist_ok=True)
    if silent:
        return {job["id"]: guess(job, folder) for job in jobs}
    source = settings.TOOLS / voice.engine
    engine = b"".join(file.read_bytes() for file in [settings.TOOLS / "voice_shared.py", *sorted(source.glob("*.py"))])
    if speaker:  # a voice that was trained again speaks everything again
        made = settings.home() / "voices" / voice.model / "voices" / speaker
        for file in (made / "speaker.pt", made / "adapter" / "done"):
            engine += file.read_bytes() if file.exists() else b""
    for job in jobs:
        key = json.dumps([voice.voice, voice.code, job], ensure_ascii=False, sort_keys=True).encode()
        job["wav"] = str(folder / f"{job['id']}_{hashlib.sha256(engine + key).hexdigest()[:12]}.wav")
    missing = [job for job in jobs if not whole(Path(job["wav"]))]
    if missing:
        order = {
            "model_dir": str(settings.home() / "voices" / voice.model),
            "voice": voice.voice,
            "language": voice.code,
            "lines": missing,
        }
        job_file = folder / "job.json"
        job_file.write_text(json.dumps(order, ensure_ascii=False), encoding="utf-8")
        done = subprocess.run(
            [str(settings.tool_python(voice.engine)), str(source / "speak.py"), str(job_file)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )  # fmt: skip
        if done.returncode:
            last = (done.stderr.strip() or "no message").splitlines()[-1]
            raise RuntimeError(f"The {settings.LANGUAGE_NAMES.get(language, language)} voice stopped: {last}")
    broken = [job["id"] for job in missing if not whole(Path(job["wav"]))]
    if broken:
        raise RuntimeError(f"The sound of {', '.join(broken)} does not fit its word times. Make the video again.")
    spoken = {}
    for job in jobs:
        timing = json.loads(Path(job["wav"]).with_suffix(".json").read_text(encoding="utf-8"))
        spoken[job["id"]] = {"wav": job["wav"], **timing}
    return spoken


def guess(job: dict, folder: Path) -> dict:
    """Rough timing with no sound, to look at the pictures before a voice is installed."""
    clock, words = 0.05, []
    for word in job["words"]:
        length = 0.13 + 0.052 * len(word["text"]) * (1.4 if word["stress"] else 1)
        words.append({"text": word["text"], "start": round(clock, 3), "end": round(clock + length, 3)})
        clock += length + 0.04 + word["pause_after"]
    path = folder / f"{job['id']}_silent.wav"
    with wave.open(str(path), "wb") as sound:
        sound.setparams((1, 2, 24000, 0, "NONE", ""))
        sound.writeframes(bytes(2 * round(clock * 24000)))
    return {"wav": str(path), "duration": round(clock * 24000) / 24000, "words": words}
