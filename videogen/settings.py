"""Where the tools, voices and working files are on this PC."""

import hashlib
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

PROJECT = Path(__file__).parent.parent
TOOLS = PROJECT / "tools"


class NotInstalled(RuntimeError):
    pass


def home() -> Path:
    """The folder for voices, finished videos and working files. VIDEOGEN_HOME changes it."""
    return Path(os.environ.get("VIDEOGEN_HOME", PROJECT / "data"))


@dataclass(frozen=True)
class Voice:
    engine: str  # the folder in tools/
    voice: str
    code: str  # the language code the engine uses
    model: str  # the folder in data/voices/


VOICES = {
    "en": Voice("voice_kokoro", "af_heart", "en-us", "kokoro"),
    "hi": Voice("voice_kokoro", "hf_alpha", "hi", "kokoro"),
    "kn": Voice("voice_piper", "kn_IN-google-medium", "kn", "piper"),
}
TEACHER_LANGUAGES = ("en", "hi", "kn")
BY_LESSON = "by-lesson"
LESSON_VOICES = ("woman_1", "man_1b")  # the two that were liked best in the listening test of 24 December 2026
VOICE_NAMES = {"man_1b": "Man 1, calmer"}


def cloned_voices() -> list[str]:
    """The voices made with tools/voice_teacher on this PC."""
    return sorted(file.parent.name for file in (home() / "voices" / "teacher" / "voices").glob("*/speaker.pt"))


def lesson_voice(lesson: str) -> str:
    """The voice of a lesson: lessons get different people, and one lesson always keeps the same one."""
    here = [name for name in LESSON_VOICES if name in cloned_voices()]
    return here[int(hashlib.sha256(lesson.encode()).hexdigest(), 16) % len(here)] if here else ""


def voice_name(speaker: str) -> str:
    return VOICE_NAMES.get(speaker) or speaker.replace("_", " ").capitalize()


def voice_for(language: str, speaker: str = "") -> Voice:
    """The built-in voice of a language, or one of the cloned voices."""
    if speaker:
        if speaker not in cloned_voices():
            raise NotInstalled(f"There is no voice called '{speaker}' on this PC. See tools/voice_teacher in the README.")
        if language in TEACHER_LANGUAGES:
            return Voice("voice_teacher", speaker, language, "teacher")
    if language not in VOICES:
        raise NotInstalled(f"There is no voice for the language '{language}' yet.")
    return VOICES[language]


LANGUAGE_NAMES = {"en": "English", "hi": "हिन्दी", "kn": "ಕನ್ನಡ"}
LANGUAGE_CODES = {"en": "eng", "hi": "hin", "kn": "kan"}  # three-letter codes for subtitle tracks


def tool_python(tool: str) -> Path:
    """Each voice engine and Blender script has its own Python, so their packages never clash."""
    override = os.environ.get(f"VIDEOGEN_{tool.upper()}_PYTHON")
    if override:
        return Path(override)
    folder = TOOLS / tool / ".venv"
    python = folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        raise NotInstalled(f"The tool {tool} is not set up yet. Run setup.bat first.")
    return python


def program(name: str) -> str:
    found = os.environ.get(f"VIDEOGEN_{name.upper()}") or shutil.which(name)
    if found:
        return found
    if name == "blender" and os.name == "nt":
        base = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Blender Foundation"
        versions = sorted(base.glob("Blender */blender.exe"), key=lambda p: [int(n) for n in p.parent.name.split()[1].split(".")])
        if versions:
            return str(versions[-1])
    raise NotInstalled(f"{name} was not found on this PC. Run setup.bat first.")
