"""Renders lesson steps to video files, several at a time, and keeps finished ones."""

import gc
import hashlib
import json
import os
import subprocess
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import contextmanager
from pathlib import Path

from videogen.settings import program
from videogen.timeline import FPS

SIZES = {"draft": (854, 480), "hd": (1280, 720), "full": (1920, 1080)}


def render_step(step: dict, size: tuple[int, int], target: str) -> None:
    import cv2

    from videogen.visuals.scenes import SCENES

    gc.collect()  # the drawings of the scene before this one, about 200 MB, which Python would keep for a while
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


def free_memory() -> float:
    """How many GB new programs can still get. On Windows this counts the page file, because there a program stops without it."""
    if os.name == "nt":
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in ("ram", "free_ram", "all", "free", "space", "free_space", "extended")
            ]

        status = Status(length=ctypes.sizeof(Status))
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return status.free / 2**30
    try:
        lines = Path("/proc/meminfo").read_text(encoding="utf-8").splitlines()
        return next(int(line.split()[1]) for line in lines if line.startswith("MemAvailable")) / 2**20
    except (OSError, StopIteration):
        return float("inf")


def at_once(scenes: int, size: tuple[int, int], cores: int, free: float) -> int:
    """How many scenes to draw at the same time. Measured on Windows: 0.7 GB for each scene in draft, 1.3 GB in full HD."""
    need = 0.6 + 0.33 * size[0] * size[1] / 1e6
    return max(1, min(scenes, cores if cores <= 4 else cores - 2, 12, int((free - 1) / need)))  # 1 GB stays free


@contextmanager
def one_thread_each():
    """NumPy sets memory aside for every core, about 700 MB in each program on a PC with 12 cores. The scenes do not need it."""
    name = "OPENBLAS_NUM_THREADS"
    before = os.environ.get(name)
    os.environ[name] = "1"  # read by the programs that start from here
    try:
        yield
    finally:
        if before is None:
            del os.environ[name]
        else:
            os.environ[name] = before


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
        workers = at_once(len(waiting), SIZES[quality], os.cpu_count() or 2, free_memory())
        with one_thread_each(), ProcessPoolExecutor(workers) as pool:
            jobs = {pool.submit(render_step, step, SIZES[quality], str(file)): step["id"] for step, file in waiting}
            for count, job in enumerate(as_completed(jobs), 1):
                job.result()
                report(f"Pictures: {count} of {len(jobs)} scenes ready")
    return files
