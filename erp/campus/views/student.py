"""Watching, taking a quiz and handing in work."""

import json
import math
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from campus import files, watching
from campus import marks as marking
from campus.access import class_for, enrolment_of, from_class, students
from campus.models import Activity, Answer, Assessment, Attempt, Enrolment, Extension, MarkEntry, Submission, Topic, VideoPart
from campus.questions import is_right
from campus.views.common import back, page

LAST_MOMENT = timedelta(minutes=2)  # a quiz that is sent when time is up still arrives


def topic(request, pk, topic):
    group = class_for(request.user, pk)
    this = get_object_or_404(
        Topic.objects.select_related("module", "video"), pk=topic, module__course=group.course_id, published_at__isnull=False
    )
    plan = group.plans.filter(module=this.module).first()
    if request.user.is_student and not (plan and plan.is_open):
        raise Http404
    seen, ranges = None, {}
    parts = list(this.video.parts.all())
    if request.user.is_student:
        enrolment = enrolment_of(request.user, group)
        seen = marking.seen_topics(group, [enrolment])[enrolment.id][this.id]
        ranges = {row.part_id: row for row in enrolment.watched.filter(part__in=parts)}
    for part in parts:
        row = ranges.get(part.id)
        part.percent = 100 if row and row.finished_at else int(100 * row.seconds / part.seconds) if row else 0
        part.ranges = row.ranges if row else []
        part.resume = row.ranges[-1][1] if row and row.ranges and not row.finished_at else 0
    others = list(Topic.objects.filter(module=this.module, published_at__isnull=False))
    place = others.index(this)
    return page(
        request, "learn", group=group, topic=this, parts=parts, plan=plan, seen=seen, every=watching.REPORT_EVERY,
        after=others[place + 1] if place + 1 < len(others) else None,
    )  # fmt: skip


@students
@require_POST
def watched(request, pk, part):
    enrolment = enrolment_of(request.user, class_for(request.user, pk))
    this = get_object_or_404(VideoPart, pk=part)
    open_now = enrolment.group.plans.filter(opens_on__lte=timezone.localdate(), module__topics__video=this.video_id)
    if not open_now.exists():
        raise Http404
    try:
        data = json.loads(request.body)
        start, end = float(data["from"]), float(data["to"])
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"error": "from and to are needed"}, status=400)
    if not (math.isfinite(start) and math.isfinite(end)):
        return JsonResponse({"error": "from and to are needed"}, status=400)
    row = watching.record(enrolment, this, start, end)
    percent = 100 if row.finished_at else int(100 * row.seconds / this.seconds)
    return JsonResponse({"percent": percent, "ranges": row.ranges})


@students
def take(request, pk):
    quiz = from_class(request.user, Assessment.objects, pk, kind="quiz", assigned=True)
    enrolment = enrolment_of(request.user, quiz.group)
    attempt = Attempt.objects.filter(assessment=quiz, enrolment=enrolment).first()
    items = list(quiz.items.select_related("question"))
    now = timezone.now()
    if request.method == "POST" and request.POST.get("do") == "start":
        if not quiz.is_open:
            return back(request, "This quiz is not open.", "take", pk, problem=True)
        Attempt.objects.get_or_create(assessment=quiz, enrolment=enrolment)
        return back(request, "The quiz has started. Hand it in before it closes.", "take", pk)
    if request.method == "POST":
        if not attempt or now > quiz.closes_at + LAST_MOMENT:
            return back(request, "The quiz is closed.", "take", pk, problem=True)
        with transaction.atomic():
            attempt = Attempt.objects.select_for_update().get(pk=attempt.pk)
            if attempt.handed_in_at:
                return back(request, "You have already handed in this quiz.", "take", pk, problem=True)
            answers = []
            for item in items:
                response = request.POST.get(f"item_{item.id}", "").strip()[:10000]
                if item.question.kind == "written":
                    marks = None if response else Decimal(0)
                else:
                    marks = item.marks if is_right(item.question, response) else Decimal(0)
                answers.append(Answer(attempt=attempt, item=item, response=response, marks=marks))
            Answer.objects.bulk_create(answers)
            attempt.handed_in_at = now
            attempt.save()
        return back(request, "Handed in. You will see your marks when your teacher publishes them.", "take", pk)
    answers = {}
    if attempt and attempt.handed_in_at:
        answers = {answer.item_id: answer for answer in attempt.answers.all()}
    for item in items:
        item.given = answers.get(item.id)
    entry = marking.current_marks([enrolment]).get((enrolment.id, "assessment", quiz.id))
    return page(
        request, "take", quiz=quiz, group=quiz.group, attempt=attempt, items=items, entry=entry, out_of=sum(item.marks for item in items),
        answering=attempt and not attempt.handed_in_at and now <= quiz.closes_at, enrolment=enrolment,
    )  # fmt: skip


@students
def hand_in(request, pk):
    item = from_class(request.user, Activity.objects.prefetch_related("rubric"), pk, assigned=True)
    enrolment = enrolment_of(request.user, item.group)
    due = marking.due_for(item, enrolment, Extension.objects.filter(activity=item, enrolment=enrolment).first())
    entry = marking.current_marks([enrolment]).get((enrolment.id, "activity", item.id))
    if request.method == "POST":
        uploads, text = request.FILES.getlist("files"), request.POST.get("text", "").strip()[:50000]
        try:
            if not uploads and not text:
                raise ValueError("Add a file or write your answer.")
            files.check(uploads)
            with transaction.atomic():
                Enrolment.objects.select_for_update().get(pk=enrolment.pk)
                if MarkEntry.objects.filter(activity=item, enrolment=enrolment).exists():
                    raise ValueError("Your work is already marked, so it can't be replaced.")
                last = Submission.objects.filter(activity=item, enrolment=enrolment).first()
                now = timezone.now()
                new = Submission.objects.create(
                    activity=item,
                    enrolment=enrolment,
                    version=last.version + 1 if last else 1,
                    text=text,
                    handed_in_at=now,
                    late=now > due,
                )
                for upload in uploads:
                    files.keep(new, upload)
        except ValueError as problem:
            return back(request, str(problem), "hand_in", pk, problem=True)
        return back(request, "Your work is handed in" + (", late." if new.late else ", on time."), "hand_in", pk)
    versions = Submission.objects.filter(activity=item, enrolment=enrolment).prefetch_related("files")
    return page(
        request, "hand_in", item=item, group=item.group, due=due, late=timezone.now() > due, versions=versions, entry=entry,
        enrolment=enrolment,
    )  # fmt: skip
