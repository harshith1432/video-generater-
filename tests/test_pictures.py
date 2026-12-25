"""Every scene must keep its words inside the frame and apart from each other."""

from pathlib import Path

import cv2
import manim
import manimpango
import numpy as np
import pytest

from videogen import timeline
from videogen.lesson import load_lesson
from videogen.visuals import render
from videogen.visuals.raster import Globe, phase_light
from videogen.visuals.scenes import SCENES
from videogen.visuals.stage import prepare_manim
from videogen.voice import guess, line_jobs

LESSON = Path(__file__).parent.parent / "lessons" / "moon_phases" / "lesson.json"


@pytest.fixture(scope="module")
def assets(tmp_path_factory):
    """Plain stand-ins, so the test does not need Blender."""
    folder = tmp_path_factory.mktemp("pictures")
    for name, count in (("town", 1), ("student", 181)):
        folder.joinpath(name).mkdir()
        for number in range(0, count, 3):
            cv2.imwrite(str(folder / name / f"{number:03d}.png"), np.full((90, 160 if name == "town" else 90, 4), 60, np.uint8))
    return folder


@pytest.mark.parametrize("language", ["en", "kn"])
def test_words_fit_and_do_not_overlap(language, assets, tmp_path):
    lesson = load_lesson(LESSON)
    spoken = {job["id"]: guess(job, tmp_path) for job in line_jobs(lesson, language)}
    problems = []
    for step in timeline.build(lesson, language, spoken, str(assets)):
        stage = SCENES[step["template"]](step, 320, 180)
        for t in np.linspace(0.5, step["duration"] - 0.5, 12):
            boxes = stage.boxes(t)
            for index, (words, (a, b, c, d)) in enumerate(boxes):
                if a < -7.05 or c > 7.05 or b < -3.95 or d > 3.95:
                    problems.append(f"{step['id']} at {t:.1f}: '{words}' leaves the frame")
                for other, (e, f, g, h) in boxes[index + 1 :]:
                    if min(c, g) - max(a, e) > 0.03 and min(d, h) - max(b, f) > 0.03:
                        problems.append(f"{step['id']} at {t:.1f}: '{words}' covers '{other}'")
    assert not problems, "\n".join(sorted(set(problems)))


def test_the_fonts_are_loaded_only_once():
    """On Windows each text used to load every font of the PC again and keep it: 150 MB and 6 seconds for each text."""
    prepare_manim()
    assert not [font for font in manimpango.registered_fonts if font.type == "win32"]
    assert {"VG Noto", "VG Noto Kannada", "VG Baloo", "VG Baloo Tamma"} <= set(manim.Text.font_list())
    shapes = {font: manim.Text("Moon", font=font).width for font in ("VG Noto", "VG Baloo", "a font that is not here")}
    assert len({round(width, 3) for width in shapes.values()}) == 3  # each font really draws, not a replacement for it


@pytest.mark.parametrize(
    ("scenes", "quality", "cores", "free", "expected"),
    [
        (14, "full", 12, 100, 10), (14, "full", 12, 8, 5), (14, "draft", 12, 8, 9), (14, "full", 12, 0.5, 1),
        (2, "full", 12, 100, 2), (14, "draft", 4, 100, 4), (14, "draft", 32, float(10**6), 12),
    ],
)  # fmt: skip
def test_no_more_scenes_at_once_than_the_memory_allows(scenes, quality, cores, free, expected):
    assert render.at_once(scenes, render.SIZES[quality], cores, free) == expected
    assert render.free_memory() > 0


@pytest.mark.parametrize(("phase", "share"), [(0, 0.0), (45, 0.146), (90, 0.5), (180, 1.0), (270, 0.5)])
def test_the_right_share_of_the_moon_is_lit(phase, share):
    sprite = Globe(None).sprite(400, phase_light(phase), dark=0.0)
    inside = sprite[..., 3] > 0.99
    bright = sprite[..., :3].max(2) > 0.02
    assert (bright & inside).sum() / inside.sum() == pytest.approx(share, abs=0.02)
    right = bright[:, 200:].sum() - bright[:, :200].sum()
    assert right >= 0 if phase <= 180 else right < 0  # it grows from the right, as seen from India
