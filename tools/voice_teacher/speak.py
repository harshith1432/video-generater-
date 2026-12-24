"""Speak lesson lines with our own voice model: `python speak.py job.json`.

Each line is spoken several times. The take where every word is heard clearly
and the stressed words stand out is kept.
"""

import sys
from pathlib import Path

import numpy as np
from mio import Voice, judge, note, prompt

sys.path.insert(0, str(Path(__file__).parent.parent))
from voice_shared import run, set_pauses

TAKES = 4
GOOD = -1.0  # a take below this is spoken again, up to three rounds
LONGEST = 40  # seconds for one line


class Speaker:
    def __init__(self, model_dir: Path, voice: str, language: str, adapter: Path | None | str = "chosen"):
        chosen = Voice(model_dir, voice) if adapter == "chosen" else Voice(model_dir, voice, adapter, trained=bool(adapter))
        self.voice, self.language = chosen, language
        self.rate = self.voice.rate
        self.doubts = model_dir / "voices" / voice / "doubtful_lines.jsonl"

    def speak(self, line: dict) -> tuple[np.ndarray, list[dict]]:
        words = line["words"]
        text = prompt(words, line["delivery"], self.voice.learned)
        letters = sum(len(word["text"]) for word in words)
        seconds = min(LONGEST, 4 + letters * 0.16)
        best = None
        for _ in range(3):
            for audio, finished in self.voice.takes(text, TAKES, seconds):
                try:
                    times, sure = self.voice.aligner.words(audio, self.rate, [word["text"] for word in words])
                except ValueError:  # much too short: words are missing
                    continue
                score = judge(audio, self.rate, words, times, sure, finished)
                if best is None or score > best[0]:
                    best = score, audio, times
            if best and best[0] >= GOOD:
                break
        if best is None:
            raise RuntimeError(f"The voice could not say this line: {text[:80]}")
        score, audio, times = best
        if score < GOOD:
            note(self.doubts, line=line["id"], language=self.language, score=round(score, 2), text=text)
        marks = [(int(start * self.rate), int(end * self.rate)) for start, end in times]
        return set_pauses(audio, words, marks, self.rate)


if __name__ == "__main__":
    run(Speaker)
