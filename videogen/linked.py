"""Links our models: a lesson text goes in, finished videos come out.

1. The script model reads the lesson and writes a teaching script.
   A larger model reads the script once more, and corrects sentences that are false.
2. The video model writes one scene for every part of the script.
3. The voice speaks, and the pictures are timed to the measured words.

Only one model is on the graphics card at a time. Every finished part is kept,
so the same command goes on after a stop.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from videogen import script, settings

Report = Callable[[str], None]
CHECK = "Please check"  # messages that start so are for a person, and the app keeps them on the screen
WEIGHTS = "adapter_model.safetensors"
MEMORY = 9500  # MiB of free graphics memory the models need


def model_python(folder: Path) -> Path:
    return folder / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def newest_adapter(folder: Path, names: tuple[str, ...]) -> Path | None:
    """The trained part of the newest version, for example runs/v2/best."""
    found = []
    for run in folder.glob("runs/v*"):
        saved = next((run / name / WEIGHTS for name in names if (run / name / WEIGHTS).exists()), None)
        if saved and version(run):
            found.append((version(run), saved.stat().st_mtime_ns, saved.parent))
    return max(found)[2] if found else None


def best_script_model(folder: Path) -> Path | None:
    """The trained part that won the comparison of the script models, which is noted in runs/best.txt.

    make_script.py makes the same choice by itself in its newer copies. It is made here, because the app also has to
    know which languages that model learned, and because older copies have to be told. Without a note, or when the
    noted model is not on this PC, it is the newest one.
    """
    note = folder / "runs" / "best.txt"
    if note.exists():
        name = note.read_text(encoding="utf-8-sig").strip()
        chosen = folder / "runs" / name / "best"
        if re.fullmatch(r"\w+", name) and (chosen / WEIGHTS).exists():
            return chosen
    return newest_adapter(folder, ("best", "last"))


def version(run: Path) -> int:
    """2 for runs/v2, and also for runs/v2q: a letter marks another try of the same version, and the last one counts."""
    number = re.fullmatch(r"v(\d+)[a-z]?", run.name)
    return int(number[1]) if number else 0


def learned_languages(adapter: Path) -> list[str]:
    """The languages a script model was trained to write, from the examples kept with its run."""
    examples = adapter.parent / "data" / "train.jsonl"
    if not examples.exists():
        return ["en"]
    with examples.open(encoding="utf-8") as rows:
        found = {row["lang"] for row in map(json.loads, rows) if row.get("task") == "write"}
    return [code for code in script.LANGUAGES if code in found] or ["en"]


def check_card() -> None:
    """Stop with a clear message when another job is using the graphics card."""
    if not shutil.which("nvidia-smi"):
        raise settings.NotInstalled("Our models need the PC with the big NVIDIA graphics card.")
    shown = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"], capture_output=True, text=True
    )
    free = [int(line) for line in shown.stdout.split() if line.isdigit()]
    if free and max(free) < MEMORY:
        raise RuntimeError(
            f"The graphics card is busy: {max(free)} MiB is free and {MEMORY} is needed. Try again when its job is finished."
        )


def run(command: list, folder: Path, what: str) -> None:
    done = subprocess.run(
        [str(part) for part in command], cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=os.environ | {"PYTHONUTF8": "1"},
    )  # fmt: skip
    if done.returncode:
        last = (done.stderr.strip() or done.stdout.strip() or "no message").splitlines()[-1]
        raise RuntimeError(f"{what} stopped: {last}")


def second_reader(folder: Path) -> Path | None:
    """The large teacher model on this PC, if the script model's folder has the reading that judges every sentence by itself."""
    rules = folder / "scripts" / "polish.py"
    if not (folder / "scripts" / "read_over.py").exists() or not rules.exists():
        return None
    if "def each_by_itself" not in rules.read_text(encoding="utf-8"):  # older copies kept false sentences
        return None
    return next(iter(sorted(folder.glob("gguf/gemma-4-26B*.gguf"))), None)


def scripts_in(kept: Path) -> list[Path]:
    """The second reading keeps the first version beside a script, as <name>.first.json."""
    return [file for file in sorted(kept.glob("*.json")) if not file.name.endswith(".first.json")]


def read_again(kept: Path, folder: Path, reader: Path, report: Report) -> None:
    """Every sentence is checked once more before a video is made. A script that was read is not read again after a stop."""
    check_card()
    report("The scripts are read a second time, to find false sentences")
    run([model_python(folder), "scripts/read_over.py", *scripts_in(kept), "--model", reader], folder, "The second reading")
    changed = sum(
        note["verdict"] == "use the new"
        for file in scripts_in(kept) for note in json.loads(file.read_text(encoding="utf-8")).get("read_over", [])
    )  # fmt: skip
    report(f"The second reading corrected {changed} sentences")


def write_scripts(text: Path, report: Report, languages: list[str] | None = None) -> list[Path]:
    """The script model may split a long lesson into several short ones."""
    folder = settings.home() / "script_model"
    adapter = best_script_model(folder)
    if not adapter or not model_python(folder).exists():
        raise settings.NotInstalled(f"The script model is not trained yet on this PC. It should be in {folder}.")
    learned = learned_languages(adapter)
    unknown = [settings.LANGUAGE_NAMES.get(code, code) for code in languages or [] if code not in learned]
    if unknown:
        raise ValueError(f"The script model has not learned to write {' or '.join(unknown)} yet.")
    languages = [code for code in learned if not languages or code in languages]
    reader = second_reader(folder)
    # Scripts that an older check of the sums, or an older second reading, let through are written again.
    checkers = [folder / "scripts" / name for name in ("sums.py", *(("polish.py", "read_over.py") if reader else ()))]
    rules = b"".join(checker.read_bytes() for checker in checkers if checker.exists())
    mark = hashlib.sha256(text.read_bytes() + f"{adapter} {languages}".encode() + rules).hexdigest()[:8]
    kept = settings.home() / "work" / "scripts" / f"{text.stem}_{mark}"
    if (kept / "done").exists():
        return scripts_in(kept)
    if not (kept / "written").exists():
        check_card()
        report("The script model is reading the lesson")
        kept.mkdir(parents=True, exist_ok=True)
        source = kept / text.name  # its own copy, so that a changed lesson never mixes with an old one
        shutil.copyfile(text, source)
        made = folder / "videos"
        before = {file: file.stat().st_mtime_ns for file in made.glob("*.json")}
        order = [model_python(folder), "scripts/make_script.py", source, "--adapter", adapter, "--languages", *languages]
        run(order, folder, "The script model")
        new = [file for file in sorted(made.glob("*.json")) if before.get(file) != file.stat().st_mtime_ns]
        if not new:
            raise RuntimeError("The script model did not find a lesson in this text.")
        for file in new:
            shutil.copyfile(file, kept / file.name)
        (kept / "written").touch()
    if reader:
        read_again(kept, folder, reader, report)
    (kept / "done").touch()
    return scripts_in(kept)


def draw_scenes(lesson_file: Path, report: Report) -> None:
    """Ask the video model for every scene it has not drawn yet, and keep the ones without faults in scenes.json."""
    lesson = json.loads(lesson_file.read_text(encoding="utf-8"))
    folder = settings.home() / "model"
    adapter = newest_adapter(folder, ("best", "last"))
    kit = (
        bool(adapter) and version(adapter.parent) >= 3
    )  # it learned to draw from the teacher's words, and answers with a plan that board.py draws
    requests = {
        step["id"]: (step["params"].get("spoken_request") if kit else "") or step["params"]["request"]
        for step in lesson["steps"] if step["template"] == "made"
    }  # fmt: skip
    if not requests:
        return
    if not adapter or not model_python(folder).exists():
        report("The video model is not on this PC, so scenes without a drawing show their words")
        return
    rounds = folder / "scripts" / "rounds.py"
    fixer = "--fixer" in rounds.read_text(encoding="utf-8")  # an older copy of the video model has no layout fixer
    checker = folder / "scripts" / "layout.py"
    rules = checker.read_bytes() if checker.exists() else b""  # a better checker looks at every scene again
    mark = hashlib.sha256(json.dumps([str(adapter), requests, fixer]).encode() + rules).hexdigest()[:8]
    out = settings.home() / "work" / lesson["id"] / f"video_model_{mark}"
    if not (out / "final_results.jsonl").exists():
        check_card()
        report(f"The video model is writing {len(requests)} scenes")
        out.mkdir(parents=True, exist_ok=True)
        rows = "".join(json.dumps({"id": name, "request": text}, ensure_ascii=False) + "\n" for name, text in requests.items())
        (out / "requests.jsonl").write_text(rows, encoding="utf-8")
        learned_repair = version(adapter.parent) >= 2
        run(
            [
                model_python(folder), rounds, "--app-python", sys.executable, "--base", "base/qwen3.5-4b",
                "--adapter", adapter, "--data", out / "requests.jsonl", "--out", out,
                "--mode", "repair" if learned_repair else "retry",
                *(["--fixer", "--fonts", Path(__file__).parent / "visuals" / "fonts"] if fixer else []),
            ],
            folder, "The video model",
        )  # fmt: skip
    codes = pick(read(out / "final.jsonl"), read(out / "final_results.jsonl"))
    report(f"{len(codes)} of {len(requests)} scenes have no faults; the others show their words")
    (lesson_file.parent / "scenes.json").write_text(json.dumps(codes, ensure_ascii=False, indent=1), encoding="utf-8")


def read(file: Path) -> list[dict]:
    return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]


def pick(scenes: list[dict], results: list[dict]) -> dict[str, str]:
    """Scenes that ran and had no overlapping or cut-off parts."""
    good = {row["id"] for row in results if row["ok"] and not row.get("faults")}
    return {row["id"]: keep_ground(row["code"]) for row in scenes if row["id"] in good}


def keep_ground(code: str) -> str:
    """The scene without its own background colour, because the look of the lesson decides about the background."""
    return re.sub(r"^([ \t]*)[\w.]+\.background_color[ \t]*=[^=\n].*$", r"\1pass", code, flags=re.MULTILINE)


def prepare(source: Path, report: Report = print, languages: list[str] | None = None) -> list[Path]:
    """Lesson plans, ready to build, from a lesson text, a script, or a lesson plan."""
    if source.suffix.lower() != ".json":
        scripts = write_scripts(source, report, languages)
    elif script.is_script(source):
        scripts = [source]
    else:
        return [source]
    for file in scripts:
        if wrong := script.said_wrong(json.loads(file.read_text(encoding="utf-8"))):
            raise RuntimeError(
                f"No video was made, because the script says something wrong. {' '.join(wrong)} "
                f'To go on, correct the words in {file}, take the message out of "needs_a_look" there, and make the video again.'
            )
    lessons = []
    for file in scripts:
        lesson = script.write_lesson(file, settings.home() / "lessons")
        for note in script.to_check(json.loads(file.read_text(encoding="utf-8"))):
            report(f"{CHECK} {lesson.parent.name}. {note}")
        draw_scenes(lesson, report)
        lessons.append(lesson)
    return lessons


def make(
    source: Path, languages: list[str] | None = None, quality: str = "full", report: Report = print, speaker: str = ""
) -> list:
    from videogen.build import build

    return [
        result
        for lesson in prepare(source, report, languages)
        for result in build(lesson, languages, quality, report=report, speaker=speaker)
    ]
