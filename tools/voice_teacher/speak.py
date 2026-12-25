"""Speak lesson lines with our own voice model: `python speak.py job.json`.

Each line is spoken several times. The take where every word is heard clearly
and the stressed words stand out is kept.
"""

import random
import sys
from pathlib import Path

import expression
import numpy as np
from mio import PUNCTUATION, Voice, judge, note, prompt

sys.path.insert(0, str(Path(__file__).parent.parent))
from voice_shared import run, set_pauses

TAKES = 4
GOOD = -1.0  # a take below this is spoken again, up to three rounds
LONGEST = 40  # seconds for one line


# Words that open a thought. In natural talk (2026-12-24, 31 minutes) people often stop for a moment after them.
OPENERS = {
    "so", "and", "but", "now", "okay", "see", "right", "well",
    "सो", "तो", "और", "फिर", "मतलब", "देखो", "अच्छा", "लेकिन", "पर", "यानी",
    "ಸೊ", "ಸೋ", "ಈಗ", "ಮತ್ತು", "ಅಂದರೆ", "ಅಂದ್ರೆ", "ಆದರೆ", "ಸರಿ", "ನೋಡಿ",
}  # fmt: skip
LONG = 0.5  # seconds; the || of a lesson
OPENING = 0.18  # seconds; the pauses in that talk were mostly 0.2 to 0.5


def natural_pauses(words: list[dict], line: str, openers: bool = True) -> list[dict]:
    """No two pauses are the same length, and some small words that open a thought get a short one after them.

    The name of the line decides, so that a line spoken again keeps its pauses.
    """
    chance, out = random.Random(line), []
    for index, word in enumerate(words):
        pause = word.get("pause_after", 0.0)
        opens = index == 0 or words[index - 1].get("pause_after") or words[index - 1]["text"][-1:] in ".?!।"
        small = word["text"].lower().strip(PUNCTUATION) in OPENERS
        if pause:
            pause *= chance.uniform(0.8, 1.25)
        elif openers and opens and small and index < len(words) - 1 and chance.random() < 0.5:
            pause = OPENING * chance.uniform(0.8, 1.25)
        out.append(word | {"pause_after": round(pause, 3)})
    return out


def flowing(words: list[dict], delivery: str) -> list[dict]:
    """Lets a thought run on, as in natural talk, where half as many pauses were measured as in our lessons.

    A short pause stays only where a sentence ends, and before the word that matters in a key idea. Elsewhere the voice
    makes the small stop that a comma needs, or none. A long pause is always kept.
    """
    out = []
    for word in words:
        pause = word.get("pause_after", 0.0)
        ends = word["text"].rstrip("\"'”’)")[-1:] in ".?!।"
        out.append(word | {"pause_after": pause if pause >= LONG or ends or delivery == "stress" else 0.0})
    return out


class Speaker:
    def __init__(
        self, model_dir: Path, voice: str, language: str, adapter: Path | None | str = "chosen", expressive: bool | None = None
    ):
        chosen = Voice(model_dir, voice) if adapter == "chosen" else Voice(model_dir, voice, adapter, trained=bool(adapter))
        self.voice, self.language = chosen, language
        expressive = language in expression.LANGUAGES if expressive is None else expressive
        self.expressive = expressive and expression.possible()
        if expressive and not self.expressive:
            print("This ffmpeg has no rubberband, so the voice speaks without expression.", flush=True)
        self.rate = self.voice.rate
        self.doubts = model_dir / "voices" / voice / "doubtful_lines.jsonl"

    def liveliness(self, audio: np.ndarray) -> float:
        from compare import pitch_of

        size = self.rate // 50
        level = np.sqrt(np.mean(audio[: len(audio) // size * size].reshape(-1, size) ** 2, axis=1))
        level = 20 * np.log10(level + 1e-6)
        return expression.lively(pitch_of(audio, self.rate), level[level > level.max() - 35])

    def speak(self, line: dict) -> tuple[np.ndarray, list[dict]]:
        words = flowing(line["words"], line["delivery"]) if self.expressive else line["words"]
        words = natural_pauses(words, line["id"], openers=not self.expressive)
        text = prompt(words, line["delivery"], self.voice.learned)
        if self.expressive:
            feel = expression.feel(line["delivery"], self.language)
            text = " ".join([prompt(words, ""), feel]).strip()
        letters = sum(len(word["text"]) for word in words)
        seconds = min(LONGEST, 4 + letters * 0.16)
        best = None
        for _ in range(3):
            for audio, finished in self.voice.takes(
                text, TAKES * (2 if self.expressive else 1), seconds, temperature=0.95 if self.expressive else 0.8
            ):
                try:
                    times, sure = self.voice.aligner.words(audio, self.rate, [word["text"] for word in words])
                except ValueError:  # much too short: words are missing
                    continue
                score = judge(audio, self.rate, words, times, sure, finished)
                if self.expressive and score >= GOOD:  # of the clear takes, the liveliest
                    score += self.liveliness(audio)
                if best is None or score > best[0]:
                    best = score, audio, times
            if best and best[0] >= GOOD:
                break
        if best is None:
            raise RuntimeError(f"The voice could not say this line: {text[:80]}")
        score, audio, times = best
        if score < GOOD:
            note(self.doubts, line=line["id"], language=self.language, score=round(score, 2), text=text)
        if self.expressive:
            audio, times = expression.shape(audio, self.rate, words, times, line["delivery"])
        marks = [(int(start * self.rate), int(end * self.rate)) for start, end in times]
        return set_pauses(audio, words, marks, self.rate, runs_on=self.expressive)


if __name__ == "__main__":
    run(Speaker)
