"""Questions the ERP drafts itself. A teacher checks every one before students can see it.

This first version hides a word of the lesson text. It is a stand-in: when a trained question model is ready, it only has
to replace `write_drafts`.
"""

import random
import re

from django.db import transaction
from django.utils import timezone

from campus.access import note
from campus.models import Question, Topic, User

COMMON = set(
    """about above after again also although always among another because become becomes been before being below between both
    called cannot change changes could does doing done down during each either enough even every example first from give given gives
    goes have having here however into itself just keep keeps kind know large last later less like likely little made make makes
    many might more most much must near never next number often only other others over part parts people place reason same second
    several shall should since small some something still such takes than that their them then there therefore these they thing
    things this those three through together turn turns under until upon used uses using usually very want well were what when
    where whether which while will with within without would your always""".split()
)


def key_words(text: str) -> list[str]:
    """Words that carry the lesson: long, not common, and used more than once first."""
    found: dict[str, int] = {}
    for word in re.findall(r"[^\W\d_]{5,}", text):
        if word.lower() not in COMMON:
            found[word.lower()] = found.get(word.lower(), 0) + 1
    return sorted(found, key=lambda word: (-found[word], -len(word), word))


def write_drafts(text: str, count: int = 5) -> list[dict]:
    words = key_words(text)
    if len(words) < 4:
        return []
    chance = random.Random(text)  # the same text always gives the same questions
    drafts, used = [], set()
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", text.replace("\n", " ")) if 6 <= len(part.split()) <= 35]
    for sentence in sentences:
        inside = [word for word in words if word not in used and re.search(rf"\b{word}\b", sentence, re.IGNORECASE)]
        if not inside:
            continue
        right = inside[0]
        there = {word.lower() for word in re.findall(r"\w+", sentence)}
        ending = right[-2:]
        others = sorted((word for word in words if word not in there), key=lambda word: (word[-2:] != ending, chance.random()))[
            :3
        ]
        if len(others) < 3:
            continue
        used.add(right)
        options = [right, *others]
        chance.shuffle(options)
        drafts.append(
            dict(
                kind=Question.Kind.CHOICE,
                text=re.sub(rf"\b{right}\b", "_____", sentence, flags=re.IGNORECASE),
                options=options,
                answer=right,
                explanation=sentence,
                source=sentence,
            )
        )
        if len(drafts) == count:
            break
    return drafts


def draft_for(topic: Topic) -> int:
    old = set(topic.questions.values_list("text", flat=True))
    new = [
        Question(topic=topic, by_system=True, **draft) for draft in write_drafts(topic.lesson_text) if draft["text"] not in old
    ]
    Question.objects.bulk_create(new)
    return len(new)


def cleaned(kind: str, text: str, options: list[str], answer: str, explanation: str) -> dict:
    """Checks what a teacher typed. Raises ValueError with a message for them."""
    text, answer = text.strip(), answer.strip()
    options = [option.strip() for option in options if option.strip()]
    if kind not in Question.Kind.values:
        raise ValueError("Choose a kind of question.")
    if not text:
        raise ValueError("Write the question.")
    if kind == Question.Kind.CHOICE:
        if len(options) < 2 or len(set(options)) != len(options):
            raise ValueError("Write at least two different answers.")
        if answer not in options:
            raise ValueError("Mark which answer is right.")
    else:
        options = []
    if kind == Question.Kind.NUMBER:
        number(answer)
    if kind == Question.Kind.WRITTEN:
        answer = ""
    return dict(kind=kind, text=text, options=options, answer=answer, explanation=explanation.strip())


def number(text: str) -> float:
    try:
        value = float(text.strip().replace(",", ""))
    except ValueError:
        value = float("inf")
    if abs(value) == float("inf") or value != value:
        raise ValueError("Type a number, for example 9.8")
    return value


def is_right(question: Question, response: str) -> bool:
    if question.kind == Question.Kind.CHOICE:
        return response == question.answer
    try:
        right = number(question.answer)
        return abs(number(response) - right) <= max(abs(right) * 0.01, 1e-9)  # 1% room for rounding
    except ValueError:
        return False


@transaction.atomic
def change(question: Question, teacher: User, fields: dict) -> Question:
    """A checked question never changes: the new wording is a new question, and the old one is retired."""
    if question.replaced_by_or_none:
        raise ValueError("This question has already been replaced.")
    new = Question.objects.create(
        topic=question.topic, source=question.source, by_system=question.by_system, author=teacher, replaces=question,
        state=Question.State.APPROVED, reviewed_by=teacher, reviewed_at=timezone.now(), **fields,
    )  # fmt: skip
    question.state = Question.State.RETIRED
    question.save(update_fields=["state"])
    note(teacher, "question changed", question.topic, old=question.id, new=new.id)
    return new
