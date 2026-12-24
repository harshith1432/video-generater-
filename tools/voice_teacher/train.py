"""Teaches the voice model how our speaker talks (LoRA). Run the same command again after a stop, and it continues.

python train.py --name teacher --run v1
python train.py --name teacher --run test --max-steps 20      a short test of memory and speed
"""

import argparse
import json
import math
import os
import random
import re
import shutil
import time
from pathlib import Path

# transformers would otherwise fetch extra program code (kernels-community) from Hugging Face and run it on its own.
os.environ["USE_HUB_KERNELS"] = "NO"
HERE = Path(__file__).parent


def split(rows: list[dict], home: Path) -> tuple[list[dict], list[dict]]:
    """One line of every twelve is kept for checking.

    split.json remembers which. A line kept from one version must not teach a later one, or the two cannot be compared.
    """
    target = home / "split.json"
    known: dict[str, bool] = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    new = [row["id"] for row in rows if row["id"] not in known]
    if new:
        known |= {name: number % 12 == 5 for number, name in enumerate(new)}
        half = target.with_suffix(".part")
        half.write_text(json.dumps(known), encoding="utf-8")
        half.replace(target)
    return [row for row in rows if not known[row["id"]]], [row for row in rows if known[row["id"]]]


def read_rows(home: Path) -> list[dict]:
    """The recorded lines and the pieces from videos, whichever are there."""
    files = [home / name for name in ("data.jsonl", "video_data.jsonl") if (home / name).exists()]
    rows = [json.loads(line) for file in files for line in file.read_text(encoding="utf-8").splitlines()]
    if not rows:
        raise SystemExit(f"There is no training data in {home}. Run the step data or videos first.")
    return rows


def tags_in(rows: list[dict]) -> list[str]:
    """The ways of speaking that the data teaches."""
    return sorted({found[1] for row in rows if (found := re.search(r"<(\w+)>$", row["text"]))})


def order_of(count: int, epochs: int) -> list[int]:
    """The same mixed order every time, so that a stopped run continues with the right line."""
    chance, order = random.Random(0), []
    for _ in range(epochs):
        part = list(range(count))
        chance.shuffle(part)
        order += part
    return order


def newest(run: Path) -> Path | None:
    """The newest save that was finished. `done` is written last."""
    saves = [folder for folder in run.glob("step_*") if (folder / "done").exists()]
    return max(saves, key=lambda folder: int(folder.name[5:]), default=None)


def save(run: Path, step: int, model, optimizer, facts: dict) -> None:
    import torch

    target = run / f"step_{step:05d}"
    shutil.rmtree(target, ignore_errors=True)  # a half-written one
    model.save_pretrained(target)
    torch.save({"optimizer": optimizer.state_dict(), "step": step}, target / "state.pt")
    (target / "tags.json").write_text(json.dumps(facts.pop("tags")), encoding="utf-8")
    for file in target.iterdir():
        with file.open("r+b") as handle:
            os.fsync(handle.fileno())
    (target / "done").write_text(json.dumps(facts), encoding="utf-8")
    for old in sorted(run.glob("step_*"))[:-2]:  # the adapters stay for listening, the big training states go
        (old / "state.pt").unlink(missing_ok=True)


def main() -> None:
    import torch
    from mio import chat, code_ids, end_id
    from peft import LoraConfig, PeftModel, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="teacher")
    ap.add_argument("--run", default="v1")
    ap.add_argument("--models", type=Path, default=HERE.parent.parent / "data" / "voices" / "teacher")
    ap.add_argument("--epochs", type=int, default=5)
    ap.add_argument("--max-steps", type=int)
    ap.add_argument("--batch", type=int, default=8, help="lines per update")
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--save-every", type=int, default=25)
    ap.add_argument("--only-split", action="store_true", help="only write down which lines are kept, before new ones come in")
    o = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    home = o.models / "voices" / o.name
    if o.only_split:
        train, check = split(read_rows(home), home)
        print(f"{len(train)} lines to learn from, {len(check)} kept")
        return
    run = home / "runs" / o.run
    run.mkdir(parents=True, exist_ok=True)
    tokenizer = AutoTokenizer.from_pretrained(o.models / "indic-mio")
    codes, end = code_ids(tokenizer), end_id(tokenizer)
    rows = read_rows(home)
    train, check = split(rows, home)
    steps = math.ceil(len(train) * o.epochs / o.batch)
    steps = min(steps, o.max_steps or steps)
    order = order_of(len(train), o.epochs)

    torch.manual_seed(0)
    base = AutoModelForCausalLM.from_pretrained(o.models / "indic-mio", dtype=torch.bfloat16, attn_implementation="sdpa").to(
        device
    )
    base.config.use_cache = False
    last = newest(run)
    if last and not (last / "state.pt").exists():
        raise SystemExit(f"{last} has no training state. Use a new --run name.")
    if last:
        model = PeftModel.from_pretrained(base, last, is_trainable=True)
    else:
        layers = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
        model = get_peft_model(base, LoraConfig(r=o.rank, lora_alpha=o.rank, task_type="CAUSAL_LM", target_modules=layers))
    learned = [p for p in model.parameters() if p.requires_grad]
    for p in learned:
        p.data = p.data.float()
    optimizer = torch.optim.AdamW(learned, lr=o.lr, weight_decay=0.01)
    start = 0
    if last:
        state = torch.load(last / "state.pt", weights_only=True, map_location=device)
        optimizer.load_state_dict(state["optimizer"])
        start = state["step"]
        print(f"continuing from step {start}", flush=True)

    def loss_of(row: dict):
        """The model learns only the sound codes, not the text before them."""
        asked = chat(tokenizer, row["text"])
        answer = [codes[number] for number in row["codes"]] + [end]
        ids = torch.tensor([asked + answer], device=device)
        labels = torch.tensor([[-100] * len(asked) + answer], device=device)
        with torch.autocast(device, dtype=torch.bfloat16):
            return model(input_ids=ids, labels=labels).loss

    def checked() -> float:
        model.eval()
        with torch.inference_mode():
            found = sum(loss_of(row).item() for row in check) / max(1, len(check))
        model.train()
        return round(found, 4)

    log = run / "log.jsonl"

    def write(**facts) -> None:
        with log.open("a", encoding="utf-8") as file:
            file.write(json.dumps(facts) + "\n")
        print(facts, flush=True)

    if not start:
        write(step=0, lines=len(train), steps=steps, check=checked())
    model.train()
    clock = time.time()
    for step in range(start + 1, steps + 1):
        warm = min(1.0, step / 10)
        for group in optimizer.param_groups:
            group["lr"] = o.lr * warm * (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * step / steps)))
        total, part = 0.0, order[(step - 1) * o.batch : step * o.batch]
        for index in part:
            loss = loss_of(train[index]) / len(part)
            loss.backward()
            total += loss.item()
        if not math.isfinite(total):
            raise SystemExit(f"The training went wrong at step {step} (loss {total}). The save before it is still good.")
        torch.nn.utils.clip_grad_norm_(learned, 1.0)
        optimizer.step()
        optimizer.zero_grad(set_to_none=True)
        if step % 5 == 0:
            peak = torch.cuda.max_memory_allocated() / 2**30 if device == "cuda" else 0
            write(
                step=step,
                loss=round(total, 4),
                seconds_per_step=round((time.time() - clock) / (step - start), 2),
                peak_gb=round(peak, 1),
            )
        if step % o.save_every == 0 or step == steps:
            facts = {"step": step, "check": checked()}
            save(run, step, model, optimizer, facts | {"tags": tags_in(train)})
            write(**facts, saved=True)
    print(f"Finished. Now listen: run.ps1 listen -Run {o.run}")


if __name__ == "__main__":
    main()
