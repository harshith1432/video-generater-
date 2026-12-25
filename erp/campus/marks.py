"""Works out the marks out of 100 from what is stored. Nothing here is saved, so every total can be traced and repeated.

- Each part (watching, teacher, activities) has a weight, 10 / 50 / 40 unless the class has others.
- Inside a part, every module that has something to count carries the same share.
- During the course only things that are over or marked count, so the total reads "31.5 of 60 so far".
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db.models import Prefetch
from django.utils import timezone

from campus.models import (
    Activity,
    Assessment,
    Class,
    Enrolment,
    Extension,
    MarkEntry,
    Module,
    StudyCredit,
    Submission,
    Topic,
    VideoReview,
    WatchSummary,
    end_of,
)  # fmt: skip

ONE = Decimal(1)
CENT = Decimal("0.01")
JOINED_LATE = timedelta(days=7)  # a late student, or a topic that was published late, gets at least this long


@dataclass
class Line:
    text: str
    got: Decimal | None  # None: does not count yet
    out_of: Decimal
    note: str = ""
    entry: MarkEntry | None = None
    kind: str = ""
    source: object = None


@dataclass
class ModuleShare:
    module: Module
    lines: list[Line]
    share: Decimal | None = None  # 0 to 1


@dataclass
class Part:
    key: str
    name: str
    weight: int
    modules: list[ModuleShare] = field(default_factory=list)

    @property
    def share(self) -> Decimal | None:
        counted = [module.share for module in self.modules if module.share is not None]
        return sum(counted) / len(counted) if counted else None

    @property
    def marks(self) -> Decimal | None:
        return None if self.share is None else self.share * self.weight

    @property
    def percent(self) -> int:
        return int((self.share or 0) * 100)


@dataclass
class Marks:
    enrolment: Enrolment
    parts: list[Part]

    @property
    def exact(self) -> Decimal:
        return sum((part.marks for part in self.parts if part.marks is not None), Decimal(0))

    @property
    def total(self) -> Decimal:
        return self.exact.quantize(CENT, ROUND_HALF_UP)

    @property
    def possible(self) -> int:
        return sum(part.weight for part in self.parts if part.marks is not None)

    @property
    def final(self) -> int:
        return int(self.exact.quantize(ONE, ROUND_HALF_UP))

    def as_data(self) -> dict:
        """Everything the total was made from, to keep with a released mark."""
        return {
            "total": str(self.total),
            "parts": [
                {
                    "part": part.key,
                    "weight": part.weight,
                    "marks": None if part.marks is None else str(part.marks.quantize(CENT, ROUND_HALF_UP)),
                    "modules": [
                        {
                            "module": share.module.position,
                            "share": None if share.share is None else str(share.share.quantize(Decimal("0.0001"))),
                            "lines": [
                                {"text": line.text, "got": None if line.got is None else str(line.got), "max": str(line.out_of),
                                 "note": line.note, "entry": line.entry and line.entry.id}
                                for line in share.lines
                            ],
                        }
                        for share in part.modules
                    ],
                }
                for part in self.parts
            ],
        }  # fmt: skip


@dataclass
class TopicSeen:
    share: float = 0.0
    finished_at: datetime | None = None
    credit: StudyCredit | None = None

    @property
    def done(self) -> bool:
        return bool(self.finished_at or self.credit)

    @property
    def percent(self) -> int:
        return 100 if self.done else int(self.share * 100)


def seen_topics(group: Class, enrolments: list[Enrolment]) -> dict[int, dict[int, TopicSeen]]:
    """enrolment id -> topic id -> what was seen. An older approved video still counts after a new one replaced it."""
    topics = Topic.objects.filter(module__course=group.course_id, published_at__isnull=False)
    parts_of: dict[int, dict[int, list]] = defaultdict(dict)  # topic -> video -> parts
    approved = VideoReview.objects.filter(topic__in=topics, decision="approved").prefetch_related("video__parts")
    for review in approved:
        parts_of[review.topic_id][review.video_id] = list(review.video.parts.all())
    ids = [enrolment.id for enrolment in enrolments]
    watched = {(row.enrolment_id, row.part_id): row for row in WatchSummary.objects.filter(enrolment__in=ids)}
    credits = {(row.enrolment_id, row.topic_id): row for row in StudyCredit.objects.filter(enrolment__in=ids)}
    result: dict[int, dict[int, TopicSeen]] = {}
    for person in ids:
        result[person] = {}
        for topic in topics:
            best = TopicSeen()
            for parts in parts_of[topic.id].values():
                rows = [watched.get((person, part.id)) for part in parts]
                length = sum(part.seconds for part in parts)
                got = sum(part.seconds if row.finished_at else row.seconds for part, row in zip(parts, rows, strict=True) if row)
                finished = max(row.finished_at for row in rows) if rows and all(row and row.finished_at for row in rows) else None
                share = got / length if length else 0.0
                earlier = finished and (not best.finished_at or finished < best.finished_at)
                if earlier or (not best.finished_at and share > best.share):
                    best = TopicSeen(share, finished)
            best.credit = credits.get((person, topic.id))
            result[person][topic.id] = best
    return result


def watch_line(topic: Topic, seen: TopicSeen, due: datetime) -> tuple[Line, bool]:
    in_time = bool(seen.credit) or bool(seen.finished_at and seen.finished_at <= due)
    if seen.credit:
        note = f"studied in another way: {seen.credit.reason}"
    elif seen.finished_at:
        note = f"finished {timezone.localtime(seen.finished_at):%d %b}, " + ("in time" if in_time else "after the module's date")
    else:
        note = f"{seen.percent}% seen"
    share = ONE if seen.done else Decimal(str(round(min(seen.share, 1.0), 4)))
    how_much = Decimal(str(settings.WATCH_SEEN_SHARE))
    got = share * how_much + (ONE - how_much if in_time else 0)
    return Line(topic.title, (got * 100).quantize(CENT), Decimal(100), note, kind="watch", source=topic), seen.done


def current_marks(enrolments) -> dict[tuple[int, str, int], MarkEntry]:
    """The entries that count: the ones no later entry has replaced."""
    entries = MarkEntry.objects.filter(enrolment__in=enrolments, replaced_by__isnull=True).select_related("given_by", "replaces")
    return {
        (entry.enrolment_id, "assessment" if entry.assessment_id else "activity", entry.assessment_id or entry.activity_id): entry
        for entry in entries
    }


def due_for(activity: Activity, enrolment: Enrolment, extension: Extension | None) -> datetime:
    return max(activity.due_at, extension.due_at if extension else activity.due_at, end_of(enrolment.joined_on))


def class_marks(group: Class, enrolments: list[Enrolment] | None = None) -> dict[int, Marks]:
    if enrolments is None:
        enrolments = list(group.enrolments.filter(active=True).select_related("student"))
    now = timezone.now()
    topics = Prefetch("topics", Topic.objects.filter(published_at__isnull=False), to_attr="ready")
    modules = list(group.course.modules.prefetch_related(topics))
    plans = {plan.module_id: plan for plan in group.plans.all()}
    seen = seen_topics(group, enrolments)
    entries = current_marks(enrolments)
    by_module: dict[str, dict[int, list]] = {"assessment": defaultdict(list), "activity": defaultdict(list)}
    for assessment in Assessment.objects.filter(group=group, assigned=True):
        by_module["assessment"][assessment.module_id].append(assessment)
    for activity in Activity.objects.filter(group=group, assigned=True).prefetch_related("rubric"):
        by_module["activity"][activity.module_id].append(activity)
    handed_in = set(Submission.objects.filter(activity__group=group).values_list("enrolment_id", "activity_id"))
    extensions = {(row.enrolment_id, row.activity_id): row for row in Extension.objects.filter(activity__group=group)}

    result = {}
    for person in enrolments:
        watch = Part("watch", "Watching", group.watch_weight)
        teacher = Part("teacher", "Teacher", group.teacher_weight)
        activities = Part("activity", "Activities", group.activity_weight)
        joined = end_of(person.joined_on) + JOINED_LATE
        for module in modules:
            plan = plans.get(module.id)
            lines, all_done, all_over = [], True, bool(plan)
            for topic in module.ready:
                due = max(end_of(plan.due_on) if plan else now, topic.published_at + JOINED_LATE, joined)
                line, done = watch_line(topic, seen[person.id][topic.id], due)
                lines.append(line)
                all_done, all_over = all_done and done, all_over and due < now
            watch.modules.append(ModuleShare(module, lines, average(lines) if lines and (all_done or all_over) else None))

            lines = []
            for item in by_module["assessment"][module.id]:
                entry = entries.get((person.id, "assessment", item.id))
                if not entry and joined_after(person, item):
                    continue
                if entry:
                    line = Line(item.title, entry.marks, entry.max_marks, entry.reason, entry)
                else:
                    line = Line(item.title, None, Decimal(0), "marks not published yet")
                line.kind, line.source = "assessment", item
                lines.append(line)
            teacher.modules.append(ModuleShare(module, lines, average(lines)))

            lines = []
            for item in by_module["activity"][module.id]:
                entry = entries.get((person.id, "activity", item.id))
                due = due_for(item, person, extensions.get((person.id, item.id)))
                if entry:
                    line = Line(item.title, entry.marks, entry.max_marks, entry.reason, entry)
                elif (person.id, item.id) in handed_in:
                    line = Line(item.title, None, item.max_marks, "handed in, waiting for marks")
                elif due < now:
                    line = Line(item.title, Decimal(0), item.max_marks, "not handed in")
                else:
                    line = Line(item.title, None, item.max_marks, f"due {timezone.localtime(due):%d %b}")
                line.kind, line.source = "activity", item
                lines.append(line)
            activities.modules.append(ModuleShare(module, lines, average(lines)))
        result[person.id] = Marks(person, [watch, teacher, activities])
    return result


def joined_after(person: Enrolment, quiz: Assessment) -> bool:
    """Someone who joined the class after a quiz was closed could not take it, so it doesn't count for them."""
    return quiz.kind == "quiz" and quiz.closes_at.astimezone(timezone.get_current_timezone()).date() < person.joined_on


def average(lines: list[Line]) -> Decimal | None:
    counted = [line for line in lines if line.got is not None]
    out_of = sum((line.out_of for line in counted), Decimal(0))
    return sum((line.got for line in counted), Decimal(0)) / out_of if out_of else None


def before_release(group: Class, marks: dict[int, Marks]) -> list[str]:
    """What still has to happen before the final marks can be released."""
    missing = []
    now = timezone.now()
    if any(end_of(plan.due_on) >= now for plan in group.plans.all()):
        missing.append("The dates of some modules are not over yet.")
    for item in Assessment.objects.filter(group=group, assigned=True, marks_published_at__isnull=True):
        missing.append(f"The marks of “{item.title}” are not published.")
    people = list(marks.values())
    for index, key in enumerate(("video lessons", "tests or class work", "activities")):
        without = [person for person in people if person.parts[index].marks is None and person.parts[index].weight]
        if without and len(without) == len(people):
            missing.append(f"There are no marks for {key} yet.")
        elif without:
            missing.append(f"Students without marks for {key}: {len(without)}.")
    waiting = sum(
        line.got is None
        for person in people for module in person.parts[2].modules for line in module.lines
    )  # fmt: skip
    if waiting:
        missing.append(f"Activities that are not due yet or wait for marks: {waiting}.")
    unmarked = sum(
        line.got is None and line.source.marks_published_at is not None
        for person in people for module in person.parts[1].modules for line in module.lines
    )  # fmt: skip
    if unmarked:
        missing.append(f"Missing marks for tests or class work: {unmarked}.")
    questions = MarkEntry.objects.filter(enrolment__group=group, questions__isnull=False, questions__answered_at=None).count()
    if questions:
        missing.append(f"Questions from students about their marks that are not answered: {questions}.")
    return missing


def give(enrolment: Enrolment, by, marks: Decimal, max_marks: Decimal, *, assessment=None, activity=None, reason="",
         detail=None, comment="") -> MarkEntry:  # fmt: skip
    """Adds an entry to the ledger. When there is one already, the new one replaces it and needs a reason."""
    old = MarkEntry.objects.filter(
        enrolment=enrolment, assessment=assessment, activity=activity, replaced_by__isnull=True
    ).first()
    if old and not reason.strip():
        raise ValueError("Say why the mark changes.")
    if not marks.is_finite() or not 0 <= marks <= max_marks:
        raise ValueError(f"The marks must be between 0 and {max_marks.normalize():f}.")
    return MarkEntry.objects.create(
        enrolment=enrolment, assessment=assessment, activity=activity, marks=marks.quantize(CENT, ROUND_HALF_UP), max_marks=max_marks,
        reason=reason.strip(), detail=detail or [], comment=comment, given_by=by, replaces=old,
    )  # fmt: skip
