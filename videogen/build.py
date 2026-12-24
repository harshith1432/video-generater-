"""Makes the finished videos of a lesson: voice, then pictures, then joining and checks."""

import json
import os
import subprocess
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from videogen import assemble, made, pictures, settings, sounds, subtitles, timeline, voice
from videogen.lesson import load_lesson
from videogen.visuals.render import SIZES, render


@dataclass
class Result:
    language: str
    video: Path
    player: Path
    seconds: float


@contextmanager
def making_video():
    """A mark that tells update.ps1 not to change the software now."""
    mark = settings.PROJECT / "data" / "making_video.txt"
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.write_text("A video is being made.", encoding="utf-8")
    try:
        yield
    finally:
        mark.unlink(missing_ok=True)


@contextmanager
def only_build(work: Path):
    """One build at a time for a lesson: two would mix their sound files. Windows and Linux free the lock when a build dies."""
    work.mkdir(parents=True, exist_ok=True)
    with (work / "build.lock").open("a+b") as file:
        try:
            if os.name == "nt":
                import msvcrt

                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError("This lesson is already being made. Wait until that video is finished.") from None
        yield


def build(*args, **options) -> list[Result]:
    lesson_file = args[0] if args else options["lesson_file"]
    with only_build(settings.home() / "work" / load_lesson(lesson_file).id), making_video():
        return _build(*args, **options)


def _build(
    lesson_file: Path, languages: list[str] | None = None, quality: str = "full", silent: bool = False,
    report: Callable[[str], None] = print, speaker: str = "",
) -> list[Result]:  # fmt: skip
    lesson = load_lesson(lesson_file)
    languages = languages or lesson.languages
    if speaker == settings.BY_LESSON:
        speaker = settings.lesson_voice(lesson.id)
        report(f"Speaker: {settings.voice_name(speaker) if speaker else 'the built-in voice'}")
    unknown = [language for language in languages if language not in lesson.languages]
    if unknown:
        raise ValueError(f"This lesson has no text in: {', '.join(unknown)}")
    work = settings.home() / "work" / lesson.id
    finished = settings.home() / "videos" / lesson.id
    finished.mkdir(parents=True, exist_ok=True)
    assets = pictures.make(lesson, settings.home() / "pictures", report)
    results = []
    for language in languages:
        name = settings.LANGUAGE_NAMES.get(language, language)
        report(f"{name}: speaking the lesson")
        spoken = voice.speak(lesson, language, work / language / "voice", silent, speaker)
        steps = timeline.build(lesson, language, spoken, str(assets))
        (work / language / "timeline.json").write_text(json.dumps(steps, ensure_ascii=False, indent=1), encoding="utf-8")
        code_file = lesson_file.parent / "scenes.json"  # what the video model wrote for this lesson
        codes = json.loads(code_file.read_text(encoding="utf-8")) if code_file.exists() else {}
        made.draw(steps, codes, SIZES[quality], work / language / "made", report)
        report(f"{name}: drawing {len(steps)} scenes")
        clips = render(steps, quality, work / language / "scenes", report)
        report(f"{name}: joining")
        stem = (
            f"{lesson.id}_{language}"
            + ("" if quality == "full" else f"_{quality}")
            + (f"_{speaker}" if speaker else "")
            + ("_no_voice" if silent else "")
        )
        raw, sound = work / language / "voice_raw.wav", work / language / "voice.wav"
        assemble.narration(steps, raw)
        if sounds.chosen(steps):
            level = work / language / "voice_level.wav"
            assemble.level(raw, level)
            assemble.add_sounds(level, steps, sound)
        else:
            assemble.level(raw, sound)
        tracks = []
        for code in [language, *(other for other in lesson.languages if other != language)]:
            items = subtitles.spoken(steps) if code == language else subtitles.translated(lesson, steps, code)
            path = finished / f"{stem}.{code}.srt"
            subtitles.write_srt(items, path)
            tracks.append((code, path, items))
        title, video = lesson.title[language], finished / f"{stem}.mp4"
        assemble.join(clips, sound, [(code, path) for code, path, _ in tracks], title, video)
        assemble.write_otio(steps, clips, sound, title, finished / f"{stem}.otio")
        player = finished / f"{stem}.html"
        named = [(code, settings.LANGUAGE_NAMES.get(code, code), items) for code, _, items in tracks]
        subtitles.write_player(video, named, title, player)
        seconds = steps[-1]["start"] + steps[-1]["duration"]
        check(video, seconds, len(tracks))
        report(f"{name}: finished, {int(seconds // 60)} min {int(seconds % 60)} s")
        results.append(Result(language, video, player, seconds))
    return results


def check(video: Path, seconds: float, subtitle_tracks: int) -> None:
    """Stop if the finished file is not what was planned."""
    shown = subprocess.run(
        [settings.program("ffprobe"), "-v", "error", "-show_entries", "stream=codec_type,duration", "-of", "json", str(video)],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    streams = json.loads(shown.stdout)["streams"]
    kinds = [stream["codec_type"] for stream in streams]
    problems = []
    if kinds.count("video") != 1 or kinds.count("audio") != 1 or kinds.count("subtitle") != subtitle_tracks:
        problems.append(f"it should have picture, sound and {subtitle_tracks} subtitle tracks, but has {kinds}")
    for stream in streams:
        if stream["codec_type"] in ("video", "audio") and abs(float(stream["duration"]) - seconds) > 0.15:
            problems.append(f"its {stream['codec_type']} lasts {stream['duration']} s, not {seconds:.2f} s")
    if problems:
        raise RuntimeError(f"{video.name} did not pass the final check: " + "; ".join(problems))
