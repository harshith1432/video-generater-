"""Turns the spoken lines into exact times for pictures, sound and subtitles."""

from videogen.lesson import Lesson, Step

FPS = 30
# Silence, in seconds. The voice must not leave the student waiting.
LEAD = 0.35  # from the start of a step to its first word
TAIL = 0.35  # from the last word of a step to its end
LAST = 1.5  # after the last word of the lesson
SEEN, SEEN_CLOSE = 1.3, 1.9  # the least time to look at the last change of a step, and at one with a zoom
EXTRA = 0.8  # the most a step may wait for that
THINK = 0.8  # after a question, before the next line
QUIET_BEFORE, QUIET_AFTER = 0.06, 0.12  # already in every sound file, see tools/voice_shared.py


def line_gap(pause_after: float, text: str = "") -> float:
    """The silence between two lines. A longer pause in the lesson plan gives a little more, up to 0.55 s.

    After a question the voice waits a little longer, as a teacher does, so that the student can think.
    """
    if text.rstrip("\"'”’)").endswith("?"):
        return THINK
    return min(0.3 + 0.3 * pause_after, 0.55)


def build(lesson: Lesson, language: str, spoken: dict[str, dict], assets: str) -> list[dict]:
    clock, steps = 0.0, []
    for step in lesson.steps:
        made = build_step(step, language, spoken, step is lesson.steps[-1])
        made |= {"start": round(clock, 6), "language": language, "assets": assets, "not_to_scale": lesson.not_to_scale}
        made["theme"] = step.theme or lesson.theme
        clock += made["duration"]
        steps.append(made)
    return steps


def build_step(step: Step, language: str, spoken: dict[str, dict], last: bool = False) -> dict:
    clock = LEAD - QUIET_BEFORE
    cues: dict[str, float] = {}
    stresses, lines = [], []
    for line in step.spoken(language):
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
        clock += sound["duration"] + line_gap(line.pause_after, words[-1]["text"]) - QUIET_BEFORE - QUIET_AFTER
    speech_end = lines[-1]["end"] - QUIET_AFTER
    wait = float(step.params.get("wait", 0))
    beats = [{"time": cues[beat.cue], "cue": beat.cue, "zoom": beat.zoom} for beat in step.beats]
    end = speech_end + wait + (LAST if last else TAIL)
    seen = max((beat["time"] + (SEEN_CLOSE if beat["zoom"] else SEEN) for beat in beats), default=0.0)
    frames = round(max(end, min(seen, end + EXTRA)) * FPS)  # whole frames, so joined steps never drift
    sounds = [{"time": cues[beat.cue], "sound": beat.sound} for beat in step.beats if beat.sound != "none"]
    return {
        "beats": beats, "sounds": sounds,
        "id": step.id, "template": step.template, "params": step.params, "duration": frames / FPS, "frames": frames,
        "cues": cues, "stresses": stresses, "lines": lines, "speech_end": round(speech_end, 3), "wait": wait,
    }  # fmt: skip
