"""The lesson plan format and the marks inside spoken lines.

Marks in a line: *words* are stressed, | is a short pause, || is a long pause,
and {name} is a cue, the moment something changes on screen.
"""

import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SHORT_PAUSE = 0.25  # seconds of silence between the two words
LONG_PAUSE = 0.5

Delivery = Literal["story", "explain", "stress", "question", "wonder", "excited", "thinking", "serious", "calm", "recap"]
Sound = Literal["none", "pop", "whoosh", "ding", "tick", "sparkle", "thud"]
Words = dict[str, str]  # language code -> text


class Word(BaseModel):
    text: str
    stress: bool = False
    pause_after: float = 0.0
    cues: list[str] = []  # cues that fire when this word starts


class MarkError(ValueError):
    pass


def parse_marks(text: str) -> list[Word]:
    """Split a marked line into words. Raises MarkError if the marks are wrong."""
    words: list[Word] = []
    waiting: list[str] = []
    stressed = False
    for token in re.findall(r"\{[^{}]*\}|\*|\|\||\||[^\s{}*|]+|\s+", text):
        if token.isspace():
            glued = False
            continue
        if token == "*":
            stressed = not stressed
        elif token in ("|", "||"):
            if not words:
                raise MarkError(f"A pause cannot come before the first word: {text}")
            words[-1].pause_after = LONG_PAUSE if token == "||" else SHORT_PAUSE
            glued = False
        elif token.startswith("{"):
            name = token[1:-1]
            if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
                raise MarkError(f"Cue names use small letters, digits and _ only: {token}")
            waiting.append(name)
        elif words and glued and not waiting:
            words[-1].text += token  # punctuation straight after a closing *
        else:
            words.append(Word(text=token, stress=stressed, cues=waiting))
            waiting = []
            glued = True
    if stressed:
        raise MarkError(f"A * is not closed: {text}")
    if waiting:
        raise MarkError(f"The cue {{{waiting[0]}}} has no word after it: {text}")
    if not words:
        raise MarkError("The line has no words")
    return words


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Line(Strict):
    id: str
    delivery: Delivery = "explain"
    say: Words
    show: Words | None = None  # subtitle text, only when it differs from the spoken text
    pause_before: float = Field(0.0, ge=0, le=5)
    pause_after: float = Field(0.35, ge=0, le=10)
    pace: float = Field(1.0, ge=0.7, le=1.3)

    def words(self, language: str) -> list[Word]:
        return parse_marks(self.say[language])

    def subtitle(self, language: str) -> str:
        if self.show and language in self.show:
            return self.show[language]
        return " ".join(word.text for word in self.words(language))


class Beat(Strict):
    """What else happens at a cue: a sound effect, or a zoom to what is changing."""

    cue: str
    change: str = ""  # what changes in the picture, for the video model
    zoom: bool = False
    sound: Sound = "none"


class Step(Strict):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    idea: str
    template: str
    params: dict[str, Any] = {}
    visual_note: str = ""
    theme: str = ""  # the look of this scene, when it differs from the lesson's
    beats: list[Beat] = []
    own_lines: bool = False  # each language has its own lines, which are not translations of each other
    lines: list[Line] = Field(min_length=1)

    def spoken(self, language: str) -> list[Line]:
        return [line for line in self.lines if language in line.say]


class Question(Strict):
    q: Words
    a: Words


class Lesson(Strict):
    format: Literal[1]
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    level: str
    languages: list[str] = Field(min_length=1)
    title: Words
    goal: Words
    theme: str = "night_sky"
    not_to_scale: bool = False
    steps: list[Step] = Field(min_length=1)
    quiz: list[Question] = []

    @model_validator(mode="after")
    def check(self) -> "Lesson":
        from videogen.catalog import TEMPLATES
        from videogen.theme import get

        get(self.theme)  # stops with the list of names when it does not exist
        for step in self.steps:
            get(step.theme or self.theme)
        problems: list[str] = []
        step_ids = [step.id for step in self.steps]
        line_ids = [line.id for step in self.steps for line in step.lines]
        for name, ids in (("step", step_ids), ("line", line_ids)):
            problems += [f"The {name} id {i} is used twice" for i in sorted({i for i in ids if ids.count(i) > 1})]
        for step in self.steps:
            template = TEMPLATES.get(step.template)
            if template is None:
                problems.append(f"{step.id}: there is no template called {step.template}")
                continue
            problems += [f"{step.id}: {step.template} needs the setting {name}" for name in template.needs - set(step.params)]
            cues_by_language: dict[str, list[str]] = {}
            for language in self.languages:
                found: list[str] = []
                for line in step.lines:
                    if language not in line.say:
                        if step.own_lines:
                            continue
                        problems.append(f"{line.id}: the {language} text is missing")
                        continue
                    try:
                        found += [cue for word in line.words(language) for cue in word.cues]
                    except MarkError as error:
                        problems.append(f"{line.id} ({language}): {error}")
                if step.own_lines and not step.spoken(language):
                    problems.append(f"{step.id}: there are no {language} lines")
                cues_by_language[language] = found
                problems += [f"{step.id} ({language}): no word has the cue {b.cue}" for b in step.beats if b.cue not in found]
                problems += [
                    f"{step.id} ({language}): the cue {c} is used twice" for c in {c for c in found if found.count(c) > 1}
                ]
                problems += [f"{step.id}: {step.template} has no cue called {c}" for c in found if c not in template.cues]
            if len({frozenset(cues) for cues in cues_by_language.values()}) > 1:
                problems.append(f"{step.id}: the languages do not have the same cues")
        if problems:
            raise ValueError("\n".join(problems))
        return self


def load_lesson(path: Path) -> Lesson:
    return Lesson.model_validate_json(path.read_text(encoding="utf-8"))
