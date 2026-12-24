"""The app window: choose a lesson, make its videos and watch them with subtitles on or off."""

import asyncio
import queue
import re
import subprocess
from pathlib import Path

from nicegui import app, run, ui

from videogen import linked, settings
from videogen.build import build
from videogen.lesson import Lesson, load_lesson

LESSONS = settings.PROJECT / "lessons"
MADE = settings.home() / "lessons"  # lesson plans our models wrote
TEXTS = settings.home() / "texts"
QUALITY = {"draft": "Draft (fast)", "hd": "HD 720p", "full": "Full HD 1080p"}
VIDEOS = settings.home() / "videos"

busy = False  # one build at a time: it uses the whole PC


def lessons() -> dict[str, str]:
    found = {}
    for file in [*sorted(LESSONS.glob("*/lesson.json")), *sorted(MADE.glob("*/lesson.json"))]:
        try:
            found[str(file)] = load_lesson(file).title.get("en") or file.parent.name
        except ValueError:
            found[str(file)] = f"{file.parent.name} (has problems)"
    return found


def version() -> str:
    """The date and id of this copy, to compare two PCs."""
    try:
        command = ["git", "log", "-1", "--format=%cd %h", "--date=format:%Y-%m-%d %H:%M"]
        shown = subprocess.run(command, cwd=settings.PROJECT, capture_output=True, text=True)
    except OSError:
        return ""
    return f"Version {shown.stdout.strip()}" if shown.returncode == 0 else ""


def finished(lesson: Lesson) -> list[Path]:
    return sorted((VIDEOS / lesson.id).glob("*.html"), key=lambda file: -file.stat().st_mtime)


def describe(lesson: Lesson) -> None:
    for step in lesson.steps:
        with ui.expansion(f"{step.id}  {step.idea}").classes("w-full"):
            for language in lesson.languages:
                for line in step.lines:
                    ui.label(line.subtitle(language)).classes("text-body1")
            ui.label(step.visual_note).classes("text-caption opacity-70")


async def write_lesson(name: str, words: str, button, status) -> list[Path]:
    """Hand a pasted text to our models. Returns the new lesson plans."""
    global busy
    if busy or not name.strip() or not words.strip():
        ui.notify("Another job is running." if busy else "Fill in the name and the text first.")
        return []
    busy = True
    button.disable()
    messages: queue.Queue[str] = queue.Queue()
    notes: list[str] = []
    try:
        TEXTS.mkdir(parents=True, exist_ok=True)
        text = TEXTS / (re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:60] + ".txt")
        if text.name == ".txt":
            raise ValueError("Use English letters in the name.")
        text.write_text(words, encoding="utf-8")
        task = asyncio.create_task(run.io_bound(linked.prepare, text, messages.put))
        while not task.done():
            while not messages.empty():
                status.text = messages.get()
                notes += [status.text] if status.text.startswith(linked.CHECK) else []
            await asyncio.sleep(0.3)
        made = await task
        while not messages.empty():
            left = messages.get()
            notes += [left] if left.startswith(linked.CHECK) else []
        status.style("white-space: pre-line")
        status.text = "\n".join([f"{len(made)} new lessons are in the list.", *notes])
        return made
    except (RuntimeError, ValueError, OSError) as problem:
        status.text = str(problem)
        return []
    finally:
        busy = False
        button.enable()


@ui.page("/")
def home() -> None:
    ui.dark_mode(True)
    ui.colors(primary="#ffd25a")
    choices = lessons()

    with ui.column().classes("w-full max-w-6xl mx-auto gap-4 p-4"):
        with ui.row().classes("w-full items-baseline justify-between"):
            ui.label("Video Generater").classes("text-h5")
            opened = version()
            shown = ui.label(opened).classes("text-caption opacity-70")

        def look_for_update() -> None:
            if version() != opened:
                shown.text = "A new version is here. Close the app window and open start.bat again."
                shown.classes(replace="text-body2 text-primary")

        ui.timer(60, look_for_update)
        with ui.expansion("New lesson from a text", icon="add").classes("w-full"):
            name = ui.input("Name of the lesson").classes("w-80")
            words = ui.textarea("Paste the lesson or the part of the syllabus").classes("w-full")
            write = ui.button("Write the script and draw the scenes", color="primary").props("text-color=dark")
            wrote = ui.label("Our script model and video model do this. It needs the PC with the big graphics card.")
        if not choices:
            write.on_click(lambda: write_lesson(name.value, words.value, write, wrote))
            ui.label(f"There are no lessons yet. Put a lesson.json in a folder inside {LESSONS}.")
            return
        with ui.row().classes("items-end gap-4"):
            chosen = ui.select(choices, value=next(iter(choices)), label="Lesson").classes("w-80")
            language = ui.select({}, label="Language").classes("w-40")
            speakers = {"": "Built-in voice"} | {name: settings.voice_name(name) for name in settings.cloned_voices()}
            if settings.lesson_voice(""):
                speakers = {settings.BY_LESSON: "Chosen for each lesson"} | speakers
            speaker = ui.select(speakers, value=next(iter(speakers)), label="Speaker").classes("w-44")
            quality = ui.select(QUALITY, value="draft", label="Quality").classes("w-44")
            silent = ui.checkbox("No voice (picture check)")
            make = ui.button("Make video", color="primary").props("text-color=dark")
        progress = ui.linear_progress(show_value=False).props("indeterminate").classes("w-full")
        progress.visible = False
        status = ui.label().classes("text-body2")
        watch = ui.select([], label="Watch").classes("w-96")
        player = ui.element("iframe").props("allow=fullscreen allowfullscreen").classes("w-full border-0")
        player.style("aspect-ratio: 16 / 10; background: #0b1024")
        script = ui.column().classes("w-full")

    def show_videos(select_first: bool = True) -> None:
        lesson = load_lesson(Path(chosen.value))
        files = {f"/videos/{lesson.id}/{file.name}?v={int(file.stat().st_mtime)}": file.stem for file in finished(lesson)}
        watch.set_options(files, value=next(iter(files), None) if select_first else watch.value)
        watch.visible = player.visible = bool(files)

    def show_lesson() -> None:
        script.clear()
        try:
            lesson = load_lesson(Path(chosen.value))
        except ValueError as problem:
            make.disable()
            watch.visible = player.visible = False
            with script:
                ui.label("This lesson plan needs fixing:").classes("text-negative")
                ui.label(str(problem)).classes("whitespace-pre-wrap")
            return
        make.enable()
        names = {code: settings.LANGUAGE_NAMES.get(code, code) for code in lesson.languages}
        language.set_options(names, value=lesson.languages[0])
        with script:
            ui.label("Script").classes("text-h6")
            describe(lesson)
        show_videos()

    async def new_lesson() -> None:
        made = await write_lesson(name.value, words.value, write, wrote)
        if made:
            chosen.set_options(lessons(), value=str(made[0]))

    async def make_video() -> None:
        global busy
        if busy:
            ui.notify("Another video is being made. Wait until it is finished.")
            return
        busy = True
        messages: queue.Queue[str] = queue.Queue()
        make.disable()
        progress.visible = True
        task = asyncio.create_task(
            run.io_bound(build, Path(chosen.value), [language.value], quality.value, silent.value, messages.put, speaker.value)
        )
        try:
            while not task.done():
                while not messages.empty():
                    status.text = messages.get()
                await asyncio.sleep(0.3)
            await task
            while not messages.empty():
                status.text = messages.get()
            show_videos()
        except (RuntimeError, ValueError, OSError) as problem:
            status.text = str(problem)
        finally:
            busy = False
            progress.visible = False
            make.enable()

    watch.on_value_change(lambda event: player.props(f'src="{event.value or ""}"'))
    chosen.on_value_change(show_lesson)
    make.on_click(make_video)
    write.on_click(new_lesson)
    show_lesson()


def start(port: int, show: bool) -> None:
    VIDEOS.mkdir(parents=True, exist_ok=True)
    app.add_media_files("/videos", VIDEOS)
    ui.run(host="127.0.0.1", port=port, title="Video Generater", show=show, reload=False)
