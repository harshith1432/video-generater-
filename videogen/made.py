"""Draws the Manim code our video model wrote, so that each change lands on its word.

The code is run twice. The first run draws nothing and measures how long each
part takes. The second run fits the parts between the measured word times:
pauses are cut first, then movements get quicker, and spare time becomes a
still picture. The model never has to know the times.
"""

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from videogen import settings
from videogen.theme import contrast

ALLOWED = {"manim", "math", "random", "numpy", "itertools", "colorsys", "functools", "typing"}
FORBIDDEN = {
    "open", "exec", "eval", "compile", "__import__", "input", "globals", "locals", "vars", "getattr", "setattr", "delattr",
    "breakpoint", "exit", "quit", "help",
}  # fmt: skip
FORBIDDEN_PARTS = {
    "os", "sys", "subprocess", "shutil", "pathlib", "socket", "builtins", "importlib", "ctypes", "load", "save", "savetxt",
    "loadtxt", "genfromtxt", "fromfile", "tofile", "memmap", "lib", "logger", "console", "renderer", "file_writer", "tempconfig",
}  # fmt: skip
TEX = settings.home() / "model/tools/TinyTeX/bin/windows"  # Manim needs it for formulas
TIME_LIMIT = 900  # seconds for one scene
EARLY = 0.3  # a change takes about 1 s to appear, so it starts this much before its word and is seen on it


class NotSafe(ValueError):
    pass


def check_code(code: str) -> str:
    """The name of the scene class. Stops at code that could touch files, programs or the internet.

    This is a filter for a model's mistakes, not a wall against an attacker, so
    the code also runs in its own process with a time limit.
    """
    tree = ast.parse(code)
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or "."]
        for name in names:
            if name.split(".")[0] not in ALLOWED:
                raise NotSafe(f"it imports {name}")
        if isinstance(node, ast.Name) and (node.id in FORBIDDEN or node.id.startswith("__")):
            raise NotSafe(f"it uses {node.id}")
        if isinstance(node, ast.Attribute) and (
            node.attr.startswith("__") and node.attr != "__init__" or node.attr in FORBIDDEN_PARTS
        ):
            raise NotSafe(f"it uses .{node.attr}")
        if isinstance(node, ast.alias) and node.name in FORBIDDEN | FORBIDDEN_PARTS:
            raise NotSafe(f"it imports {node.name}")
    scenes = [n.name for n in tree.body if isinstance(n, ast.ClassDef) and any(ast.unparse(b).endswith("Scene") for b in n.bases)]
    if not scenes:
        raise NotSafe("it has no Scene class")
    return scenes[-1]


def mark_beats(code: str, count: int) -> str:
    """Turn the comments `# beat 1` into calls. Code without all of them stays as it is and is shared out evenly."""
    pattern = re.compile(r"^([ \t]+)#\s*beat\s*(\d+)\b.*$", re.IGNORECASE | re.MULTILINE)
    if sorted({int(n) for _, n in pattern.findall(code)}) != list(range(1, count + 1)):
        return code
    marked = pattern.sub(lambda found: f"{found[1]}self._beat({int(found[2])})", code)
    try:
        ast.parse(marked)
    except SyntaxError:
        return code
    return marked


def fit(parts: list[dict], times: list[float], duration: float) -> list[dict]:
    """How much quicker the movements and pauses of each part must be, to end when the next word starts."""
    edges = [0.0, *times, duration]
    plan = []
    for part, start, end in zip(parts, edges, edges[1:]):
        room = max(0.0, end - start - 0.05)
        moving, still = part["moving"], part["still"]
        quick = min(1.0, room / moving) if moving else 1.0
        left = room - moving * quick
        plan.append({"end": end, "moving": quick, "still": min(1.0, left / still) if still else 1.0})
    return plan


def recolour(manim, theme) -> None:
    """Give Manim's named colours the values of the theme, everywhere at once, also in Manim's own defaults."""
    from manim.utils.color import ManimColor, manim_colors

    groups = {
        "WHITE": theme.text, "YELLOW": theme.highlight, "GOLD": theme.highlight, "BLUE": theme.primary, "PURE_BLUE": theme.primary,
        "PURPLE": theme.secondary, "PINK": theme.secondary, "LIGHT_PINK": theme.secondary, "ORANGE": theme.path, "TEAL": theme.good,
        "GREEN": theme.good, "PURE_GREEN": theme.good, "RED": theme.bad, "PURE_RED": theme.bad, "MAROON": theme.bad,
        "GRAY": theme.muted, "GREY": theme.muted, "LIGHT_GRAY": theme.muted, "LIGHT_GREY": theme.muted, "LIGHTER_GRAY": theme.text,
        "LIGHTER_GREY": theme.text, "DARK_BLUE": theme.primary, "BLACK": theme.background[-1],
    }  # fmt: skip
    for name, colour in vars(manim_colors).items():
        if isinstance(colour, ManimColor):
            wanted = groups.get(name) or groups.get(re.sub(r"_[A-E]$", "", name))
            if wanted:
                colour._internal_value[:] = ManimColor(wanted)._internal_value
    # LaTeX writes in real black, and Manim gives a formula its colour only where it finds that black.
    from manim.mobject.text import tex_mobject

    tex_mobject.BLACK = ManimColor("#000000")


def fill_boxes(manim, theme) -> bool:
    """In the clean flat looks boxes are solid: a box of lines becomes a card behind its words, and a see-through colour,
    which looks muddy on a coloured background, becomes the same colour on a card. True when these looks are on.
    """
    if theme.motif != "plain":
        return False
    box, card = manim.Rectangle, manim.ManimColor(theme.card)
    build, paint = box.__init__, box.set_fill

    def __init__(self, *args, **options):
        self.card = None  # until its size is known
        build(self, *args, **options)
        self.card = False
        if isinstance(self, manim.SurroundingRectangle) or self.width > 12:
            return  # it points at something, or it is a background
        seen = self.get_fill_opacity()
        if seen < 0.9:
            self.card = not seen
            paint(self, card.interpolate(self.get_fill_color(), seen), 1, family=False)
            self.set_z_index(-1 - self.width * self.height / 1000, family=False)  # behind its words, and small on large

    def set_fill(self, color=None, opacity=None, family=True):
        known = getattr(self, "card", None)
        if known is None or color is None or isinstance(color, (list, tuple)):
            return paint(self, color, opacity, family)
        if known and opacity is None:  # set_color means the line of a box without a colour inside
            for part in self.submobjects if family else []:
                part.set_fill(color, opacity, family)
            return self
        self.card = False
        if opacity is not None and 0 < opacity < 0.9 and self.width <= 12:
            color, opacity = card.interpolate(manim.ManimColor(color), opacity), 1
        return paint(self, color, opacity, family)

    box.__init__, box.set_fill = __init__, set_fill
    return True


def readable(manim, theme, shown: list) -> None:
    """Words on a solid box whose colour is too near to their own become dark or light, so that they can be read."""
    parts = [part for thing in shown for part in thing.get_family()]
    boxes = [part for part in parts if isinstance(part, manim.Rectangle) and part.get_fill_opacity() > 0.9]
    for text in parts:
        letters = text.family_members_with_points() if isinstance(text, manim.Text) else []
        if not letters or len({letter.get_fill_color().to_hex() for letter in letters}) > 1:
            continue
        low, high = text.get_corner(manim.DL)[:2], text.get_corner(manim.UR)[:2]
        behind = [
            box for box in boxes
            if box.z_index <= text.z_index
            and (box.get_corner(manim.DL)[:2] <= low + 0.05).all() and (box.get_corner(manim.UR)[:2] >= high - 0.05).all()
        ]  # fmt: skip
        if behind:
            ground = max(behind, key=lambda box: (box.z_index, -box.width * box.height)).get_fill_color().to_hex()
            if contrast(letters[0].get_fill_color().to_hex(), ground) < 3:
                text.set_color(max((theme.text, theme.background[-1], "#1F1B18"), key=lambda colour: contrast(colour, ground)))


def translate(manim, words: dict[str, str]) -> None:
    """Show the on-screen words in the language of the video. The video model writes them in English."""
    known = {original.strip().lower(): shown for original, shown in words.items()}

    plain = manim.Text

    class Text(plain):
        def __init__(self, text, *args, **options):
            shown = known.get(str(text).strip().lower())
            super().__init__(shown or text, *args, **options)
            if shown:
                room = plain(text, *args, **options).width * 1.1  # never much wider than the layout expects
                if self.width > room:
                    self.scale(room / self.width)

    manim.Text = Text


def play_scene(job: dict) -> None:
    """Runs in its own process: python -m videogen.made job.json"""
    import manim
    import numpy as np

    from videogen import theme as looks
    from videogen.visuals.backdrop import backdrop
    from videogen.visuals.raster import Canvas
    from videogen.visuals.stage import prepare_manim

    prepare_manim()
    theme, times, duration = looks.get(job["theme"]), job["times"], job["duration"]
    recolour(manim, theme)
    cards = fill_boxes(manim, theme)
    manim.Text.set_default(font="VG Noto")
    translate(manim, job.get("words", {}))
    width, height = job["size"]
    target = Path(job["target"])
    name = check_code(job["code"])
    code = mark_beats(job["code"], len(times))
    marked = "self._beat(" in code
    manim.config.update(
        {
            "pixel_width": width, "pixel_height": height, "frame_rate": 30, "background_color": theme.background[-1],
            "media_dir": str(target.parent / f"{target.stem}_media"), "disable_caching": True, "progress_bar": "none",
            "output_file": target.stem, "verbosity": "ERROR",
        }
    )  # fmt: skip
    canvas = Canvas(width, height)
    backdrop(canvas, theme).paint(canvas, 0.0)
    ground = canvas.finish().copy()
    from videogen.visuals.icons import icons  # after recolour and translate, so that it uses their colours and words

    space: dict = {"__name__": "made_scene"}
    icons.add_to(space, code)
    exec(compile(code, "made_scene.py", "exec"), space)  # noqa: S102  checked above

    def goes(move) -> bool:
        inner = getattr(move, "animations", None)
        return all(map(goes, inner)) if inner else move.is_remover()

    def seen(mob) -> bool:
        return any(
            not isinstance(part, manim.VMobject)
            or part.get_fill_opacity() > 0.05
            or (part.get_stroke_width() > 0 and part.get_stroke_opacity() > 0.05)
            for part in mob.family_members_with_points()
        )

    class Timed(space[name]):
        plan: list[dict] | None = None  # None in the measuring run

        stop: int | None = None  # the animation where a last fade to an empty screen starts

        def setup(self):
            super().setup()
            self.part, self.count = 0, 0
            self.leaving, self.stayed = None, False
            self.parts = [{"moving": 0.0, "still": 0.0} for _ in range(len(times) + 1)]
            self.boxes: dict[str, list[float]] = {}
            self.renderer.camera.background = ground
            if self.plan is None:
                self.renderer._original_skipping_status = True

        def get_moving_mobjects(self, *animations):
            """Manim draws what stands still first, which would hide words behind a card that is still arriving."""
            return self.mobjects if cards else super().get_moving_mobjects(*animations)

        def _beat(self, number: int):
            """Everything before this belongs to earlier words: wait for the right moment."""
            if number <= self.part:
                return
            if self.plan:
                self._fill(self.plan[number - 1]["end"])
            self.part = number
            self.leaving, self.stayed = None, False

        def _fill(self, until: float):
            left = until - self.time
            if left >= 1 / 30:
                self._still(left, True)

        def _still(self, seconds: float, frozen):
            self.waiting = True
            if cards:
                readable(manim, theme, self.mobjects)
            super().wait(seconds, frozen_frame=frozen)
            self.waiting = False

        def _next(self):
            """Without marks, the first animation sets the scene and the others are shared out over the beats."""
            self.count += 1
            if not marked and times and self.total:
                self._beat(min(len(times), max(self.part, (self.count - 1) * (len(times) + 1) // self.total)))

        total, waiting = 0, False

        def play(self, *args, subcaption=None, subcaption_duration=None, subcaption_offset=0, **options):
            if self.waiting:  # Manim makes a wait out of an animation
                super().play(*args, **options)
                return
            self._next()
            if self.stop and self.count >= self.stop:
                return
            moves = self.compile_animations(*args, **options)
            if cards:
                coming = [
                    thing
                    for move in moves
                    for thing in (move.mobject, getattr(move, "target_mobject", None))
                    if thing is not None
                ]
                readable(manim, theme, [*self.mobjects, *coming])
            if not all(map(goes, moves)):
                self.leaving, self.stayed = None, True
            elif self.leaving is None:
                self.leaving = self.count
            if self.plan:
                for move in moves:
                    move.run_time = max(1 / 30, move.run_time * self.plan[self.part]["moving"])
            length = max(move.run_time for move in moves)
            self.parts[self.part]["moving"] += length
            fresh = self.part and f"b{self.part}" not in self.boxes
            super().play(*moves)
            if fresh:
                self._remember(moves)

        def _remember(self, moves):
            """Where the change of this beat is, for the zoom."""
            leaving = (manim.FadeOut, manim.Uncreate, manim.Unwrite)
            seen = [move.mobject for move in moves if move.mobject is not None and not isinstance(move, leaving)]
            seen = [mob for mob in seen if mob.width > 0.01 or mob.height > 0.01]
            if seen:
                low = np.min([mob.get_corner(manim.DL) for mob in seen], axis=0)
                high = np.max([mob.get_corner(manim.UR) for mob in seen], axis=0)
                middle, size = (low + high) / 2, high - low
                self.boxes[f"b{self.part}"] = [round(float(v), 3) for v in (middle[0], middle[1], size[0], size[1])]

        def last_fade(self) -> int | None:
            """Where the code clears the screen after its last change. The voice still speaks then, so the picture stays.

            A beat that is only a fade was asked for, so it is kept.
            """
            return self.leaving if self.stayed and not any(map(seen, self.mobjects)) else None

        def wait(self, duration=1.0, stop_condition=None, frozen_frame=None):
            if self.plan:
                duration *= self.plan[self.part]["still"]
            if duration >= 1 / 30:
                self.parts[self.part]["still"] += duration
                self._still(duration, frozen_frame)

        def pause(self, duration=1.0):
            self.wait(duration)

        def wait_until(self, stop_condition, max_time=60):
            self.wait(min(max_time, 1.0))

        def add_sound(self, *args, **options):
            pass

    manim.config.dry_run = True
    trial = Timed()
    trial.render()
    if not marked and times:  # share the animations out, now that their number is known
        Timed.total = trial.count
        trial = Timed()
        trial.render()
    Timed.stop = trial.last_fade()
    if Timed.stop:
        trial = Timed()
        trial.render()
    if not trial.count:
        raise RuntimeError("nothing moves in this scene")
    manim.config.dry_run = False
    Timed.plan = fit(trial.parts, times, duration)
    final = Timed()
    construct = final.construct

    def whole():
        construct()
        for number in range(final.part + 1, len(times) + 1):
            final._beat(number)
        final._fill(duration)

    final.construct = whole
    final.render()
    Path(final.renderer.file_writer.movie_file_path).replace(target)
    shutil.rmtree(manim.config.media_dir, ignore_errors=True)
    target.with_suffix(".json").write_text(json.dumps({"places": final.boxes, "marked": marked}), encoding="utf-8")


def draw(
    steps: list[dict], codes: dict[str, str], size: tuple[int, int], folder: Path, report: Callable[[str], None] = print
) -> None:
    """Draw every step that has code. A step whose code is missing or stops with an error shows its words instead."""
    from concurrent.futures import ThreadPoolExecutor

    folder.mkdir(parents=True, exist_ok=True)

    here = Path(__file__)
    drawn_by = b"".join(file.read_bytes() for file in (here, *sorted((here.parent / "visuals" / "icons").glob("*.py"))))

    def one(step: dict) -> str | None:
        code = codes.get(step["id"])
        if not code:
            return "the video model has not drawn it"
        job = {
            "code": code, "theme": step["theme"], "times": [max(0.0, beat["time"] - EARLY) for beat in step["beats"]],
            "duration": step["duration"], "size": list(size),
            "words": step["params"].get("words", {}).get(step["language"], {}),
        }  # fmt: skip
        mark = hashlib.sha256(drawn_by + json.dumps(job, sort_keys=True).encode()).hexdigest()[:12]
        target = folder / f"{step['id']}_{mark}.mp4"
        if not (target.exists() and target.with_suffix(".json").exists()):
            order = target.with_suffix(".job.json")
            order.write_text(json.dumps(job | {"target": str(target)}), encoding="utf-8")
            try:
                done = subprocess.run(
                    [sys.executable, "-m", "videogen.made", str(order)], capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=TIME_LIMIT, env=os.environ | {"PYTHONUTF8": "1", "PATH": f"{TEX}{os.pathsep}{os.environ.get('PATH', '')}"},
                )  # fmt: skip
            except subprocess.TimeoutExpired:
                return "drawing it took too long"
            if done.returncode:
                target.unlink(missing_ok=True)
                return (done.stderr.strip() or "it stopped").splitlines()[-1][:200]
        step["clip"] = str(target)
        return None

    waiting = [step for step in steps if step["template"] == "made"]
    with ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) // 2))) as pool:
        for step, problem in zip(waiting, pool.map(one, waiting)):
            if problem:
                step["template"] = step["params"].get("otherwise", "ideas")
                report(f"Scene {step['id']} shows its words instead of a drawing: {problem}")


if __name__ == "__main__":
    play_scene(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
