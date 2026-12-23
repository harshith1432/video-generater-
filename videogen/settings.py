"""Where the tools, voices and working files are on this PC."""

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
    "kn": Voice("voice_piper", "kn_IN-google-medium", "kn", "piper"),
}
LANGUAGE_NAMES = {"en": "English", "kn": "ಕನ್ನಡ"}
LANGUAGE_CODES = {"en": "eng", "kn": "kan"}  # three-letter codes for subtitle tracks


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
