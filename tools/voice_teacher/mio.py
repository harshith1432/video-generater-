"""Our voice model: Indic-Mio writes sound codes for a line of text, and MioCodec turns them into sound in a chosen voice."""

import itertools
import json
import os
from pathlib import Path

import numpy as np

# transformers would otherwise fetch extra program code (kernels-community) from Hugging Face and run it on its own.
os.environ["USE_HUB_KERNELS"] = "NO"
PUNCTUATION = ".,;:!?…—\"'“”‘’()।॥"
CODES = 12800
PER_SECOND = 25
# The feelings the untrained model knows. Training on the recorded lines adds a tag for each way of speaking.
KNOWN = {"excited": "<happy>", "wonder": "<surprise>"}


def split_word(text: str) -> tuple[str, str, str]:
    """Punctuation before, the word, punctuation after. \\w cannot be used: it breaks Indian vowel signs."""
    core = text.strip(PUNCTUATION)
    if not core:
        return "", text, ""
    start = text.index(core)
    return text[:start], core, text[start + len(core) :]


def prompt(words: list[dict], delivery: str, learned: frozenset[str] = frozenset()) -> str:
    """The line as the model reads it: *stress* on words, a comma where a pause comes, the feeling at the end.

    `learned` holds the deliveries this version was trained on.
    """
    parts = []
    for word in words:
        before, core, after = split_word(word["text"])
        shown = f"{before}*{core}*{after}" if word.get("stress") else word["text"]
        if word.get("pause_after") and shown[-1] not in ".,;:!?…।":
            shown += ","
        parts.append(shown)
    tag = f"<{delivery}>" if delivery in learned else KNOWN.get(delivery, "")
    return " ".join(parts) + (f" {tag}" if tag else "")


def chat(tokenizer, text: str) -> list[int]:
    shown = tokenizer.apply_chat_template([{"role": "user", "content": text}], tokenize=False, add_generation_prompt=True)
    return tokenizer(shown, add_special_tokens=False).input_ids


def code_ids(tokenizer) -> list[int]:
    ids = tokenizer.convert_tokens_to_ids([f"<|s_{number}|>" for number in range(CODES)])
    if len(set(ids)) != CODES:
        raise RuntimeError("This model does not have the sound codes of MioCodec")
    return ids


def end_id(tokenizer) -> int:
    end = tokenizer.convert_tokens_to_ids("<|im_end|>")
    return end if end is not None and end != tokenizer.unk_token_id else tokenizer.eos_token_id


def load_codec(folder: Path, device: str):
    from miocodec import MioCodecModel

    codec = MioCodecModel.from_pretrained(config_path=str(folder / "config.yaml"), weights_path=str(folder / "model.safetensors"))
    return codec.eval().to(device)


def load_writer(folder: Path, adapter: Path | None, device: str):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(folder)
    kind = torch.bfloat16 if device == "cuda" else torch.float32
    model = AutoModelForCausalLM.from_pretrained(folder, dtype=kind, attn_implementation="sdpa").to(device)
    if adapter:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, adapter).merge_and_unload()
    return tokenizer, model.eval()


class Voice:
    """model_dir holds indic-mio, codec, aligner and voices/NAME (speaker.pt and, after training, adapter)."""

    def __init__(self, model_dir: Path, name: str, adapter: Path | None = None, trained: bool | None = None):
        import torch
        from align import Aligner

        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        home = model_dir / "voices" / name
        own = home / "adapter"
        self.adapter = adapter or (own if (own / "adapter_config.json").exists() and trained is not False else None)
        tags = self.adapter / "tags.json" if self.adapter else None
        self.learned = frozenset(json.loads(tags.read_text(encoding="utf-8"))) if tags and tags.exists() else frozenset()
        self.tokenizer, self.writer = load_writer(model_dir / "indic-mio", self.adapter, self.device)
        self.codec = load_codec(model_dir / "codec", self.device)
        self.aligner = Aligner(model_dir / "aligner", self.device)
        self.speaker = torch.load(home / "speaker.pt", weights_only=True).to(self.device)
        self.rate = self.codec.config.sample_rate
        self.codes = torch.tensor(code_ids(self.tokenizer), device=self.device)
        self.end = end_id(self.tokenizer)
        self.number = {token: number for number, token in enumerate(self.codes.tolist())}

    def takes(self, text: str, count: int, seconds: float, temperature: float = 0.8) -> list[tuple[np.ndarray, bool]]:
        """Speak the text `count` times. Each take comes with whether the model finished by itself."""
        from transformers import LogitsProcessor, LogitsProcessorList

        torch, allowed = self.torch, torch_index(self.torch, self.codes, self.end)

        class OnlySound(LogitsProcessor):
            def __call__(self, ids, scores):
                kept = torch.full_like(scores, -torch.inf)
                kept[:, allowed] = scores[:, allowed]
                return kept

        ids = torch.tensor([chat(self.tokenizer, text)] * count, device=self.device)
        with torch.inference_mode():
            out = self.writer.generate(
                input_ids=ids, attention_mask=torch.ones_like(ids), do_sample=True, temperature=temperature, top_k=0, top_p=1.0,
                max_new_tokens=int(seconds * PER_SECOND), eos_token_id=self.end, pad_token_id=self.end,
                logits_processor=LogitsProcessorList([OnlySound()]),
            )[:, ids.shape[1] :]  # fmt: skip
        results = []
        for row in out.tolist():
            codes = [self.number[token] for token in row if token in self.number]
            if len(codes) < 5:
                continue
            made = self.codec.decode(global_embedding=self.speaker, content_token_indices=torch.tensor(codes, device=self.device))
            results.append((made.float().cpu().numpy().astype(np.float64), self.end in row))
        return results


def torch_index(torch, codes, end: int):
    return torch.cat([codes, torch.tensor([end], device=codes.device)])


def judge(
    audio: np.ndarray, rate: int, words: list[dict], times: list[tuple[float, float]], sure: np.ndarray, finished: bool
) -> float:
    """How good a take is: every word was heard, nothing was added, and the stressed words stand out."""
    heard = sure[~np.isnan(sure)]
    score = float(heard.mean() + 0.5 * heard.min()) if len(heard) else -9.0
    if not finished:
        score -= 3.0
    extra = len(audio) / rate - times[-1][1] + times[0][0]
    score -= max(0.0, extra - 0.8)  # talking or noise after the last word
    longest = max((b[0] - a[1] for a, b in itertools.pairwise(times)), default=0.0)
    score -= max(0.0, longest - 1.2)
    loud = np.array(
        [np.sqrt(np.mean(audio[int(a * rate) : max(int(a * rate) + 1, int(b * rate))] ** 2) + 1e-9) for a, b in times]
    )
    slow = np.array([(b - a) / max(1, len(split_word(word["text"])[1])) for word, (a, b) in zip(words, times)])
    marked = np.array([bool(word.get("stress")) for word in words])
    if marked.any() and not marked.all():
        louder = np.log2(loud[marked].mean() / loud[~marked].mean())
        slower = np.log2(slow[marked].mean() / max(slow[~marked].mean(), 1e-3))
        score += 0.25 * float(np.clip(louder + slower, -1.0, 1.0))
    return score


def note(path: Path, **facts) -> None:
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(facts, ensure_ascii=False) + "\n")
