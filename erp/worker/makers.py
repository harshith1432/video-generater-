"""The two ways a worker can make a video of a lesson text.

`stand_in` shows the text on plain cards, so that the ERP can be tried on any PC with FFmpeg.
`videogen` is our real video maker, in the same repository as this folder.
"""

import json
import re
import shutil
import subprocess
import textwrap
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

Report = Callable[[str], None]


class Busy(RuntimeError):
    """The graphics card does something else now. Nothing is wrong with the lesson."""


class NotReady(RuntimeError):
    """This PC can't make videos until someone installs what is missing."""


class Stopped(RuntimeError):
    """The ERP gave the job to someone else, or the worker is closing."""


@dataclass
class Made:
    files: list[Path]
    stand_in: bool = False
    models: str = ""
    notes: list[str] = field(default_factory=list)


def program(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise NotReady(f"{name} is not installed on this PC.")
    return found


def seconds_of(file: Path) -> float:
    shown = subprocess.run(
        [program("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "json", str(file)],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    return float(json.loads(shown.stdout)["format"]["duration"])


def stand_in(job: dict, folder: Path, report: Report, stop: threading.Event) -> Made:
    from PIL import Image, ImageDraw, ImageFont

    size, seconds = (1280, 720), 5
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", job["lesson_text"].replace("\n", " ")) if part.strip()][:12]
    cards = [(job["title"], 64), *((sentence, 40) for sentence in sentences)]
    lines = []
    for number, (words, letters) in enumerate(cards):
        report(f"Drawing card {number + 1} of {len(cards)}")
        picture = Image.new("RGB", size, "#12332f")
        draw = ImageDraw.Draw(picture)
        text = "\n".join(textwrap.wrap(words, 30 if number == 0 else 48))
        draw.multiline_text((90, 330), text, "#f4efe2", ImageFont.load_default(letters), anchor="lm", spacing=18)
        draw.text((90, 640), "Stand-in video. The real one is made by the video models.", "#e6a93a", ImageFont.load_default(22))
        draw.rectangle([0, 708, size[0] * (number + 1) // len(cards), 720], "#e6a93a")
        picture.save(folder / f"card{number}.png")
        lines += [f"file 'card{number}.png'", f"duration {seconds}"]
    lines.append(f"file 'card{len(cards) - 1}.png'")
    (folder / "cards.txt").write_text("\n".join(lines), encoding="utf-8")
    report("Joining the cards")
    out = folder / "video.mp4"
    done = subprocess.run(
        [
            program("ffmpeg"), "-y", "-v", "error", "-f", "concat", "-i", "cards.txt", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
            "-t", str(seconds * len(cards)), "-r", "10", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "20", "-c:a", "aac",
            "-movflags", "+faststart", str(out.resolve()),
        ],
        cwd=folder, capture_output=True, text=True,
    )  # fmt: skip
    if done.returncode:
        raise RuntimeError(f"FFmpeg could not join the cards: {done.stderr.strip()[-300:]}")
    return Made([out], stand_in=True, models="stand-in")


def videogen(job: dict, folder: Path, report: Report, stop: threading.Event, *, home: Path, quality: str) -> Made:
    """Runs `videogen make` and passes on what it says. It keeps finished steps, so a second try goes on where it stopped."""
    text = folder / f"topic_{job['key'][:16]}.txt"
    text.write_text(f"{job['title']}\n\n{job['lesson_text']}", encoding="utf-8")
    command = [program("uv"), "run", "--no-dev", "videogen", "make", str(text.resolve()), "--language", job["language"],
               "--quality", quality, "--speaker", job["voice"]]  # fmt: skip
    running = subprocess.Popen(
        command, cwd=home, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace"
    )
    watcher = threading.Thread(target=lambda: (stop.wait(), running.poll() is None and end(running)), daemon=True)
    watcher.start()
    files, notes, last = [], [], "It said nothing"
    for line in running.stdout:
        line = line.strip()
        if not line:
            continue
        if line.lower().endswith(".mp4") and Path(line).is_file():
            files.append(Path(line))
            continue
        last = line
        if line.startswith("Please check"):
            notes.append(line)
        report(line)
    code = running.wait()
    if stop.is_set():
        raise Stopped
    if code:
        if "graphics card is busy" in last:
            raise Busy(last)
        if "not trained yet" in last or "is missing" in last or "need the PC with" in last:
            raise NotReady(last)
        raise RuntimeError(last)
    if not files:
        raise RuntimeError(f"The video maker finished without a video. It said: {last}")
    copies = []
    for number, file in enumerate(files, 1):  # its own copy, because the next lesson may use the same name
        copies.append(folder / f"part{number}.mp4")
        shutil.copyfile(file, copies[-1])
    return Made(copies, models=f"videogen {version(home)}", notes=notes)


def end(running: subprocess.Popen) -> None:
    """Also ends the programs that `uv run` started."""
    if shutil.which("taskkill"):
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(running.pid)], capture_output=True)
    else:
        running.terminate()


def version(home: Path) -> str:
    shown = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=home, capture_output=True, text=True)
    return shown.stdout.strip() or "unknown"
