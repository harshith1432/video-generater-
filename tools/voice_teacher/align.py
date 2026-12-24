"""Finds when each word is said, by matching the known text to the sound (CTC forced alignment)."""

import itertools
import os
from pathlib import Path

import numpy as np

# transformers would otherwise fetch extra program code (kernels-community) from Hugging Face and run it on its own.
os.environ["USE_HUB_KERNELS"] = "NO"
PUNCTUATION = " .,;:!?…—–-\"'“”‘’()[]।॥*|"
RATE = 16000


def viterbi(scores: np.ndarray, targets: list[int], blank: int) -> tuple[list[tuple[int, int]], np.ndarray]:
    """The best path through `scores` (frames x symbols, log probabilities) that says all targets in order.

    Returns the first and last frame of each target, and the mean score of its frames.
    """
    frames, count = len(scores), len(targets)
    states = np.full(2 * count + 1, blank)
    states[1::2] = targets
    repeated = sum(a == b for a, b in itertools.pairwise(targets))  # a doubled letter needs a blank between
    if not count or frames < count + repeated:
        raise ValueError("The sound is too short for its text")
    may_skip = np.zeros(len(states), bool)  # from one letter straight to the next, when they differ
    may_skip[3::2] = states[3::2] != states[1:-2:2]
    best = np.full(len(states), -np.inf)
    best[:2] = scores[0, states[:2]]
    steps = np.zeros((frames, len(states)), np.int8)
    for t in range(1, frames):
        one = np.concatenate([[-np.inf], best[:-1]])
        two = np.where(may_skip, np.concatenate([[-np.inf, -np.inf], best[:-2]]), -np.inf)
        options = np.stack([best, one, two])
        steps[t] = options.argmax(axis=0)
        best = options.max(axis=0) + scores[t, states]
    state = len(states) - 1 if best[-1] >= best[-2] else len(states) - 2
    path = np.zeros(frames, int)
    for t in range(frames - 1, -1, -1):
        path[t] = state
        state -= int(steps[t, state])  # an int8 cannot be taken from a place above 127
    spans, quality = [], np.zeros(count)
    for index in range(count):
        found = np.flatnonzero(path == 2 * index + 1)
        spans.append((int(found[0]), int(found[-1])))
        quality[index] = scores[found, targets[index]].mean()
    return spans, quality


def tidy_edges(audio: np.ndarray, rate: int, times: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Move word edges to where the sound really starts and stops. CTC marks only the middle of a letter."""
    step = rate // 100
    level = np.sqrt(np.mean(audio[: len(audio) // step * step].reshape(-1, step) ** 2, axis=1))
    loud = level > np.percentile(level, 98) * 0.02
    out: list[tuple[float, float]] = []
    for index, (start, end) in enumerate(times):
        first = min(int(start * 100), len(loud) - 1)
        limit = max(0, first - 12, int(out[-1][1] * 100) if out else 0)
        while first > limit and loud[first - 1]:
            first -= 1
        following = times[index + 1][0] if index + 1 < len(times) else len(loud) / 100
        last = min(int(end * 100), len(loud) - 1)
        while last + 1 < min(len(loud), int(following * 100)) and loud[last + 1]:
            last += 1
        # Between two words without a gap, the next word begins a little before its first letter is recognised.
        out.append((first / 100 if first < start * 100 - 1 else start, max(end, (last + 1) / 100)))
    for index in range(len(out) - 1):
        out[index] = (out[index][0], max(out[index][0] + 0.01, min(out[index][1], out[index + 1][0])))
    return out


class Aligner:
    def __init__(self, folder: Path, device: str):
        import torch
        from transformers import AutoModelForCTC, AutoProcessor

        self.torch, self.device = torch, device
        self.processor = AutoProcessor.from_pretrained(folder)
        self.model = AutoModelForCTC.from_pretrained(folder).to(device).eval()
        self.letters = self.processor.tokenizer.get_vocab()
        self.blank = self.model.config.pad_token_id
        self.gap = self.letters.get("|")

    def scores(self, audio: np.ndarray, rate: int) -> np.ndarray:
        import torchaudio.functional as F

        sound = self.torch.from_numpy(np.asarray(audio, np.float32))
        sound = F.resample(sound, rate, RATE) if rate != RATE else sound
        values = self.processor(sound.numpy(), sampling_rate=RATE, return_tensors="pt").input_values
        with self.torch.inference_mode():
            return self.model(values.to(self.device)).logits[0].float().log_softmax(-1).cpu().numpy()

    def spell(self, words: list[str]) -> tuple[list[int], list[int]]:
        """The letters of all words, and which word each belongs to (-1 for the gap between words)."""
        ids, owner = [], []
        for index, word in enumerate(words):
            known = [self.letters[char] for char in word.lower().strip(PUNCTUATION) if char in self.letters]
            if known and ids and self.gap is not None:
                ids.append(self.gap)
                owner.append(-1)
            ids += known
            owner += [index] * len(known)
        return ids, owner

    def words(self, audio: np.ndarray, rate: int, words: list[str]) -> tuple[list[tuple[float, float]], np.ndarray]:
        """Start and end of each word in seconds, and how surely each was heard (0 is best, below -2 is doubtful)."""
        ids, owner = self.spell(words)
        scores = self.scores(audio, rate)
        spans, quality = viterbi(scores, ids, self.blank)
        second = len(audio) / rate / len(scores)
        return word_times(spans, quality, owner, len(words), second, len(audio) / rate, audio, rate)


def word_times(spans, quality, owner, count, second, length, audio, rate):
    times: list[tuple[float, float] | None] = [None] * count
    sure = np.full(count, np.nan)
    owner = np.array(owner)
    for index in range(count):
        mine = np.flatnonzero(owner == index)
        if len(mine):
            times[index] = (spans[mine[0]][0] * second, (spans[mine[-1]][1] + 1) * second)
            sure[index] = quality[mine].mean()
    for index in range(count):  # a word without known letters, such as a digit, sits between its neighbours
        if times[index] is None:
            before = times[index - 1][1] if index else 0.0
            after = next((t[0] for t in times[index + 1 :] if t), length)
            times[index] = (before, max(before, after))
    return tidy_edges(audio, rate, times), sure
