"""Turns the spoken lines into exact times for pictures, sound and subtitles."""

from videogen.lesson import Lesson, Step

FPS = 30
LEAD = 0.45  # the picture arrives a moment before the voice
TAIL = 0.45


def build(lesson: Lesson, language: str, spoken: dict[str, dict], assets: str) -> list[dict]:
    clock, steps = 0.0, []
    for step in lesson.steps:
        made = build_step(step, language, spoken)
        made |= {"start": round(clock, 6), "language": language, "assets": assets, "not_to_scale": lesson.not_to_scale}
        clock += made["duration"]
        steps.append(made)
    return steps


def build_step(step: Step, language: str, spoken: dict[str, dict]) -> dict:
    clock = LEAD
    cues: dict[str, float] = {}
    stresses, lines = [], []
    for line in step.lines:
        clock += line.pause_before
        sound = spoken[line.id]
        words = []
        for word, timing in zip(line.words(language), sound["words"], strict=True):
            start, end = round(clock + timing["start"], 3), round(clock + timing["end"], 3)
            cues |= {cue: start for cue in word.cues}
            if word.stress:
                if stresses and words and words[-1]["stress"] and not words[-1]["pause_after"]:
                    stresses[-1]["end"] = end  # one stressed phrase of several words
                else:
                    stresses.append({"text": word.text, "start": start, "end": end})
            words.append({"text": word.text, "start": start, "end": end, "stress": word.stress, "pause_after": word.pause_after})
        shown = line.show[language] if line.show and language in line.show else None
        lines.append(
            {
                "id": line.id, "delivery": line.delivery, "wav": sound["wav"], "show": shown, "words": words,
                "start": round(clock, 3), "end": round(clock + sound["duration"], 3),
            }
        )  # fmt: skip
        clock += sound["duration"] + line.pause_after
    speech_end = clock
    wait = float(step.params.get("wait", 0))
    frames = round((clock + wait + TAIL) * FPS)  # whole frames, so joined steps never drift
    return {
        "id": step.id, "template": step.template, "params": step.params, "duration": frames / FPS, "frames": frames,
        "cues": cues, "stresses": stresses, "lines": lines, "speech_end": round(speech_end, 3), "wait": wait,
    }  # fmt: skip
