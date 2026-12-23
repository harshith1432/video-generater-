"""Renders lesson steps to video files, several at a time, and keeps finished ones."""

import hashlib
import json
import os
import subprocess
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from videogen.settings import program
from videogen.timeline import FPS

SIZES = {"draft": (854, 480), "hd": (1280, 720), "full": (1920, 1080)}


def render_step(step: dict, size: tuple[int, int], target: str) -> None:
    import cv2

    from videogen.visuals.scenes import SCENES

    cv2.setNumThreads(1)  # the steps already share the processor between them
    width, height = size
    stage = SCENES[step["template"]](step, width, height)
    part = Path(target).with_suffix(".part.mp4")
    command = [
        program("ffmpeg"), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-threads", "1",
        "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709",
        "-color_trc", "bt709", "-video_track_timescale", "30000", str(part),
    ]  # fmt: skip
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for number in range(step["frames"]):
            encoder.stdin.write(stage.frame(number / FPS).tobytes())
        encoder.stdin.close()
    if encoder.returncode:
        raise RuntimeError(f"FFmpeg could not write the step {step['id']}")
    part.replace(target)


def _code_mark() -> bytes:
    here = Path(__file__).parent
    return b"".join(
        hashlib.sha256(file.read_bytes()).digest() for file in sorted(here.rglob("*")) if file.suffix in (".py", ".ttf", ".jpg")
    )


def render(steps: list[dict], quality: str, folder: Path, report: Callable[[str], None] = print) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    mark, files, waiting = _code_mark(), [], []
    for step in steps:
        key = json.dumps([step, quality], ensure_ascii=False, sort_keys=True).encode()
        file = folder / f"{step['id']}_{quality}_{hashlib.sha256(mark + key).hexdigest()[:12]}.mp4"
        files.append(file)
        if not file.exists():
            waiting.append((step, file))
    waiting.sort(key=lambda pair: -pair[0]["frames"])
    if waiting:
        workers = max(1, min(len(waiting), (os.cpu_count() or 2) - (0 if (os.cpu_count() or 2) <= 4 else 2), 12))
        with ProcessPoolExecutor(workers) as pool:
            jobs = {pool.submit(render_step, step, SIZES[quality], str(file)): step["id"] for step, file in waiting}
            for count, job in enumerate(as_completed(jobs), 1):
                job.result()
                report(f"Pictures: {count} of {len(jobs)} scenes ready")
    return files
