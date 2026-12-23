"""Subtitles timed to the spoken words. They stay outside the picture, so viewers can switch them off."""

import json
import re
from pathlib import Path

from videogen.lesson import Lesson

WIDEST = 42  # letters in one line of a subtitle
SHORTEST = 1.0  # seconds on screen


def sized(text: str) -> int:
    """Length as seen: Indian vowel signs and joiners sit on the letter before them."""
    import unicodedata

    return sum(unicodedata.category(char) not in ("Mn", "Mc", "Cf") for char in text)


def spoken(steps: list[dict]) -> list[dict]:
    """Subtitles in the language of the voice."""
    found = []
    for step in steps:
        for line in step["lines"]:
            if line["show"]:
                found += spread(line["show"], step["start"] + line["start"], step["start"] + line["end"])
                continue
            group = []
            for word in line["words"]:
                if group and too_long(group, word):
                    found.append(pack(group, step["start"]))
                    group = []
                group.append(word)
                if word["pause_after"] >= 0.5 or (word["text"][-1] in ".?!" and sized(joined(group)) > 14):
                    found.append(pack(group, step["start"]))
                    group = []
            if group:
                found.append(pack(group, step["start"]))
    return tidy(found)


def translated(lesson: Lesson, steps: list[dict], language: str) -> list[dict]:
    """Subtitles in another language, spread over the time each line is spoken."""
    found = []
    for plan, step in zip(lesson.steps, steps, strict=True):
        if plan.own_lines:  # the lines do not match one to one, so share out the whole time of the step
            text = " ".join(line.subtitle(language) for line in plan.spoken(language))
            found += spread(text, step["start"] + step["lines"][0]["start"], step["start"] + step["lines"][-1]["end"])
            continue
        for line, timed in zip(plan.lines, step["lines"], strict=True):
            found += spread(line.subtitle(language), step["start"] + timed["start"], step["start"] + timed["end"])
    return tidy(found)


def joined(words: list[dict]) -> str:
    return " ".join(word["text"] for word in words)


def too_long(group: list[dict], word: dict) -> bool:
    return sized(joined(group)) + 1 + sized(word["text"]) > WIDEST * 1.5


def pack(words: list[dict], shift: float) -> dict:
    return {"start": shift + words[0]["start"], "end": shift + words[-1]["end"], "text": joined(words)}


def spread(text: str, start: float, end: float) -> list[dict]:
    parts = []
    for sentence in re.findall(r"[^.?!।]+[.?!।]*\s*", text):
        current = ""
        for word in sentence.split():
            if current and sized(current) + 1 + sized(word) > WIDEST * 1.5:
                parts.append(current)
                current = word
            else:
                current = f"{current} {word}".strip()
        if current:
            parts.append(current)
    total, clock, found = sum(map(sized, parts)), start, []
    for part in parts:
        length = (end - start) * sized(part) / total
        found.append({"start": clock, "end": clock + length, "text": part})
        clock += length
    return found


def tidy(items: list[dict]) -> list[dict]:
    """Hold short subtitles a little longer, never over the next one, and break long ones in two lines."""
    for index, item in enumerate(items):
        limit = items[index + 1]["start"] - 0.04 if index + 1 < len(items) else item["end"] + 1
        item["end"] = round(min(max(item["end"] + 0.25, item["start"] + SHORTEST), limit), 3)
        item["start"] = round(item["start"], 3)
        words = item["text"].split()
        if sized(item["text"]) > WIDEST and len(words) > 1:
            cut = min(range(1, len(words)), key=lambda k: abs(sized(" ".join(words[:k])) - sized(" ".join(words[k:]))))
            item["text"] = " ".join(words[:cut]) + "\n" + " ".join(words[cut:])
    return items


def clock(seconds: float, mark: str) -> str:
    total = round(seconds * 1000)
    return f"{total // 3600000:02d}:{total // 60000 % 60:02d}:{total // 1000 % 60:02d}{mark}{total % 1000:03d}"


def write_srt(items: list[dict], path: Path) -> None:
    blocks = [f"{n}\n{clock(i['start'], ',')} --> {clock(i['end'], ',')}\n{i['text']}\n" for n, i in enumerate(items, 1)]
    path.write_text("\n".join(blocks), encoding="utf-8")


def write_player(video: Path, tracks: list[tuple[str, str, list[dict]]], title: str, path: Path) -> None:
    """A page that plays the video, with a subtitle switch. It works by opening the file, with no server."""
    page = (Path(__file__).parent / "player.html").read_text(encoding="utf-8")
    data = json.dumps(
        {"title": title, "video": video.name, "tracks": [{"code": c, "name": n, "items": i} for c, n, i in tracks]},
        ensure_ascii=False,
    )
    path.write_text(page.replace("/*DATA*/null", data.replace("</", "<\\/")), encoding="utf-8")
