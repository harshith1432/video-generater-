"""The visuals a lesson can use, with the settings and cues each one understands."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Template:
    about: str
    cues: frozenset[str] = frozenset()
    needs: frozenset[str] = frozenset()
    assets: frozenset[str] = field(default_factory=frozenset)  # Blender picture sets


def _t(about: str, cues: str = "", needs: str = "", assets: str = "") -> Template:
    return Template(about, frozenset(cues.split()), frozenset(needs.split()), frozenset(assets.split()))


BEATS = "b1 b2 b3 b4 b5 b6 b7 b8"

TEMPLATES: dict[str, Template] = {
    "opening": _t("The lesson's title and its big question, in the lesson's theme", BEATS, "title"),
    "ideas": _t("Words or short sentences that arrive one at a time, in the lesson's theme", BEATS, "points"),
    "made": _t("A picture drawn by our video model", BEATS, "request points"),
    "layout": _t("Ready-made drawings, two sides, sums or a mistake, with their words", BEATS, "points layout"),
    "title": _t("Lesson title on a starry sky", needs="text"),
    "sky_moon": _t("Night sky over a town, with the Moon changing", "full thin gone title", "title", "town"),
    "key_words": _t("New words with their meaning and a small drawing", "term1 term2", "terms"),
    "moon_lit_half": _t("Close-up of the Moon, half lit", "lit dark rotate"),
    "orbit": _t("Sun, Earth and Moon from above", "sun move sight lit", "from_deg to_deg"),
    "orbit_and_view": _t("The orbit beside what we see from Earth", "move view compare", "from_deg to_deg"),
    "phase_strip": _t("The eight phases in a ring", "p1 p2 p3 p4 p5 p6 p7 p8 all"),
    "myth": _t("A wrong idea crossed out and replaced", "wrong cross right", "wrong right"),
    "eclipse_tilt": _t("The Earth's shadow missing and then hitting the Moon", "miss hit"),
    "ball_and_lamp": _t("A home experiment with a ball and a lamp", "lamp ball turn", assets="student"),
    "question": _t("A question with time to think", "think", "text"),
    "recap": _t("Up to four points with small pictures", "r1 r2 r3 r4", "points", "town"),
}
