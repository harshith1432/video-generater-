"""Tests and activities, from the teacher's side."""

from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from campus import files
from campus import marks as marking
from campus.access import class_for, classes_of, from_class, note, staff
from campus.forms import ActivityForm, ClassworkForm, ExtensionForm, QuizForm, first_problem
from campus.models import (
    Activity,
    Answer,
    Assessment,
    AssessmentItem,
    Enrolment,
    Extension,
    MarkEntry,
    Question,
    RubricRow,
    Submission,
    SubmissionFile,
)  # fmt: skip
from campus.views.common import back, decimal, page


@staff
def new_quiz(request, pk):
    group = class_for(request.user, pk)
    form = QuizForm(request.POST or None, group=group)
    questions = Question.objects.filter(topic__module__course=group.course_id, state="approved").select_related("topic__module")
    questions = questions.order_by("topic__module__position", "topic__position", "id")
    if request.method == "POST":
        chosen = list(questions.filter(pk__in=[value for value in request.POST.getlist("question") if value.isdigit()]))
        try:
            values = {question.pk: decimal(request.POST.get(f"marks_{question.pk}", "1")) for question in chosen}
            if any(not Decimal("0.01") <= value <= 1000 for value in values.values()):
                raise ValueError("Each question needs marks above 0.")
        except ValueError as problem:
            form.add_error(None, str(problem))
        if not chosen:
            form.add_error(None, "Choose at least one question.")
        if form.is_valid():
            with transaction.atomic():
                form.instance.group, form.instance.assigned = group, True
                quiz = form.save()
                AssessmentItem.objects.bulk_create(
                    [AssessmentItem(assessment=quiz, question=question, marks=values[question.pk]) for question in chosen]
                )
                note(request.user, "quiz assigned", quiz.title, id=quiz.id)
            return back(request, "Students can see the quiz. It opens at the time you chose.", "assessment", quiz.pk)
        messages.error(request, first_problem(form))
    return page(request, "quiz_new", group=group, form=form, questions=questions, chosen=request.POST.getlist("question"))


@staff
def new_classwork(request, pk):
    group = class_for(request.user, pk)
    form = ClassworkForm(request.POST or None, group=group)
    if request.method == "POST" and form.is_valid():
        form.instance.group, form.instance.kind, form.instance.assigned = group, "classwork", True
        item = form.save()
        return redirect(f"/tests/{item.pk}/?max={form.cleaned_data['max_marks']}")
    return page(request, "classwork_new", group=group, form=form)


@staff
def new_activity(request, pk):
    group = class_for(request.user, pk)
    form = ActivityForm(request.POST or None, group=group)
    names, points = request.POST.getlist("row"), request.POST.getlist("row_marks")
    if request.method == "POST":
        rubric = []
        try:
            for name, value in zip(names, points, strict=False):
                if name.strip():
                    rubric.append(RubricRow(text=name.strip()[:200], max_marks=decimal(value)))
            if not rubric or any(not Decimal("0.01") <= row.max_marks <= 1000 for row in rubric):
                raise ValueError("Say what gives marks, with marks above 0 for each line.")
        except ValueError as problem:
            form.add_error(None, str(problem))
        if form.is_valid():
            with transaction.atomic():
                form.instance.group, form.instance.assigned = group, True
                item = form.save()
                for row in rubric:
                    row.activity = item
                RubricRow.objects.bulk_create(rubric)
                note(request.user, "activity assigned", item.title, id=item.id)
            return back(request, "Students can see the activity.", "activity", item.pk)
        messages.error(request, first_problem(form))
    rows = list(zip(names, points, strict=False)) or [
        ("The task is complete", "10"),
        ("It is explained clearly", "5"),
        ("", ""),
        ("", ""),
    ]
    return page(request, "activity_new", group=group, form=form, rows=rows)


def people_of(group):
    return list(group.enrolments.filter(active=True).select_related("student"))


def quiz_marks(attempt) -> tuple[Decimal, bool]:
    answers = list(attempt.answers.all())
    return sum((answer.marks or Decimal(0) for answer in answers), Decimal(0)), all(
        answer.marks is not None for answer in answers
    )


@staff
def assessment(request, pk):
    this = from_class(request.user, Assessment.objects, pk)
    group = this.group
    people = people_of(group)
    entries = marking.current_marks(people)
    for person in people:
        person.entry = entries.get((person.id, "assessment", this.id))
    if this.kind == "classwork":
        first = next((person.entry for person in people if person.entry), None)
        try:
            most = first.max_marks if first else decimal(request.POST.get("max") or request.GET.get("max") or "10")
            if not Decimal("0.01") <= most <= 1000:
                raise ValueError
        except ValueError:
            return back(request, "The marks must be out of a number above 0.", "assessment", pk, problem=True)
        if request.method == "POST":
            try:
                count = type_marks(request, this, people, most)
            except ValueError as problem:
                return back(request, str(problem), f"/tests/{pk}/?max={most}", problem=True)
            return back(request, f"{count} marks are saved, and students can see them.", "assessment", pk)
        return page(request, "classwork", item=this, group=group, people=people, most=most)
    attempts = {attempt.enrolment_id: attempt for attempt in this.attempts.prefetch_related("answers")}
    for person in people:
        person.attempt = attempts.get(person.id)
        if person.attempt and person.attempt.handed_in_at:
            person.got, person.ready = quiz_marks(person.attempt)
    items = list(this.items.select_related("question"))
    written = Answer.objects.filter(
        item__assessment=this, item__question__kind="written", attempt__handed_in_at__isnull=False
    ).select_related("attempt__enrolment__student", "item__question").order_by("item_id", "id")  # fmt: skip
    return page(
        request, "assessment", item=this, group=group, people=people, items=items, written=written,
        out_of=sum(item.marks for item in items),
    )  # fmt: skip


@transaction.atomic
def type_marks(request, this: Assessment, people: list[Enrolment], most: Decimal) -> int:
    """Marks from an oral test, a game or a paper. Changing one that is there needs a reason."""
    Assessment.objects.select_for_update().get(pk=this.pk)
    entries = marking.current_marks(people)
    reason, count = request.POST.get("reason", "")[:300], 0
    for person in people:
        text = request.POST.get(f"marks_{person.id}", "").strip()
        old = entries.get((person.id, "assessment", this.id))
        if not text:
            continue
        value = decimal(text)
        if old and old.marks == value:
            continue
        if old and not reason.strip():
            raise ValueError(f"Say why the mark of {person.student} changes.")
        try:
            marking.give(person, request.user, value, most, assessment=this, reason=reason if old else "")
        except ValueError as problem:
            raise ValueError(f"{person.student}: {problem}") from None
        count += 1
    if count:
        this.marks_published_at = this.marks_published_at or timezone.now()
        this.save(update_fields=["marks_published_at"])
        note(request.user, "class marks typed", this.title, id=this.id, count=count, reason=reason)
    return count


@staff
@require_POST
def mark_answer(request, pk):
    answer = get_object_or_404(
        Answer.objects.select_related("item__assessment", "attempt"), pk=pk, item__question__kind="written",
        item__assessment__group__in=classes_of(request.user), attempt__handed_in_at__isnull=False,
    )  # fmt: skip
    quiz = answer.item.assessment
    if quiz.marks_published_at:
        return back(
            request, "The marks are published. Correct them on the student's marks page.", "assessment", quiz.pk, problem=True
        )
    try:
        value = decimal(request.POST.get("marks", ""))
        if not 0 <= value <= answer.item.marks:
            raise ValueError(f"The marks must be between 0 and {answer.item.marks.normalize():f}.")
    except ValueError as problem:
        return back(request, str(problem), "assessment", quiz.pk, problem=True)
    answer.marks, answer.marked_by = value, request.user
    answer.save()
    return redirect(f"/tests/{quiz.pk}/#answer{answer.pk}")


@staff
@require_POST
def publish(request, pk):
    """Puts the marks of a quiz in the ledger. Someone who did not take it gets 0, which the teacher can correct."""
    this = from_class(request.user, Assessment.objects, pk, kind="quiz")
    with transaction.atomic():
        this = Assessment.objects.select_for_update().get(pk=this.pk)
        if this.marks_published_at:
            return back(request, "The marks are already published.", "assessment", pk, problem=True)
        if not this.is_over:
            return back(request, "Wait until the quiz is closed.", "assessment", pk, problem=True)
        items = list(this.items.select_related("question"))
        out_of = sum(item.marks for item in items)
        attempts = {attempt.enrolment_id: attempt for attempt in this.attempts.prefetch_related("answers__item__question")}
        for person in people_of(this.group):
            if marking.joined_after(person, this):
                continue
            attempt = attempts.get(person.id)
            detail, got, reason = [], Decimal(0), "Did not take the quiz"
            if attempt and attempt.handed_in_at:
                got, ready = quiz_marks(attempt)
                if not ready:
                    return back(request, "Mark all written answers first.", "assessment", pk, problem=True)
                reason = ""
                detail = [
                    {"text": answer.item.question.text, "marks": str(answer.marks), "max": str(answer.item.marks)}
                    for answer in attempt.answers.all()
                ]
            elif attempt:
                reason = "Opened the quiz but did not hand it in"
            marking.give(person, request.user, got, out_of, assessment=this, detail=detail, reason=reason)
        this.marks_published_at = timezone.now()
        this.save(update_fields=["marks_published_at"])
        note(request.user, "quiz marks published", this.title, id=this.id)
    return back(request, "The marks are published. Students can see them now.", "assessment", pk)


@staff
def activity(request, pk):
    this = from_class(request.user, Activity.objects.prefetch_related("rubric"), pk)
    people = people_of(this.group)
    entries = marking.current_marks(people)
    newest = {}
    for item in this.submissions.order_by("version"):
        newest[item.enrolment_id] = item
    extensions = {row.enrolment_id: row for row in this.extensions.all()}
    for person in people:
        person.entry = entries.get((person.id, "activity", this.id))
        person.submission = newest.get(person.id)
        person.extension = extensions.get(person.id)
    return page(request, "activity", item=this, group=this.group, people=people, form=ExtensionForm())


@staff
@require_POST
def extend(request, pk, enrolment):
    this = from_class(request.user, Activity.objects, pk)
    person = get_object_or_404(this.group.enrolments, pk=enrolment)
    old = Extension.objects.filter(activity=this, enrolment=person).first()
    form = ExtensionForm(request.POST, instance=old or Extension(activity=this, enrolment=person))
    form.instance.given_by = request.user
    if not form.is_valid():
        return back(request, first_problem(form), "activity", pk, problem=True)
    form.save()
    # Work that is already here and not marked is judged by the new date.
    if not MarkEntry.objects.filter(activity=this, enrolment=person).exists():
        for item in this.submissions.filter(enrolment=person):
            item.late = item.handed_in_at > marking.due_for(this, person, form.instance)
            item.save(update_fields=["late"])
    note(
        request.user,
        "more time given",
        this.title,
        student=person.student_id,
        until=str(form.instance.due_at),
        reason=form.instance.reason,
    )
    return back(request, f"{person.student} has more time.", "activity", pk)


@staff
def submission(request, pk):
    this = get_object_or_404(
        Submission.objects.select_related("activity__group__course", "enrolment__student").prefetch_related("files"),
        pk=pk, activity__group__in=classes_of(request.user),
    )  # fmt: skip
    item, person = this.activity, this.enrolment
    newest = Submission.objects.filter(activity=item, enrolment=person).first()
    rubric = list(item.rubric.all())
    if request.method == "POST":
        try:
            if newest != this:
                raise ValueError("The student has handed in a newer version. Mark that one.")
            detail, total = [], Decimal(0)
            for row in rubric:
                value = decimal(request.POST.get(f"row_{row.id}", ""))
                if not 0 <= value <= row.max_marks:
                    raise ValueError(f"“{row.text}” gives 0 to {row.max_marks.normalize():f} marks.")
                total += value
                detail.append({"text": row.text, "marks": str(value), "max": str(row.max_marks)})
            reason = request.POST.get("reason", "")[:200].strip()
            if this.late and item.late_keeps < 100:
                total = total * item.late_keeps / 100
                detail.append({"text": f"Handed in late: keeps {item.late_keeps}%", "marks": str(total), "max": ""})
            with transaction.atomic():
                Enrolment.objects.select_for_update().get(pk=person.pk)
                marking.give(person, request.user, total, item.max_marks, activity=item, detail=detail, reason=reason,
                             comment=request.POST.get("comment", "").strip()[:5000])  # fmt: skip
                note(request.user, "activity marked", item.title, student=person.student_id, marks=str(total), reason=reason)
        except ValueError as problem:
            return back(request, str(problem), "submission", pk, problem=True)
        return back(request, f"The marks of {person.student} are saved.", "activity", item.pk)
    entry = marking.current_marks([person]).get((person.id, "activity", item.id))
    for row, old in zip(rubric, entry.detail if entry else [], strict=False):
        row.given = old["marks"]
    versions = Submission.objects.filter(activity=item, enrolment=person)
    return page(
        request,
        "submission",
        this=this,
        item=item,
        group=item.group,
        rubric=rubric,
        entry=entry,
        versions=versions,
        newest=newest,
    )


def submission_file(request, pk):
    file = get_object_or_404(SubmissionFile.objects.select_related("submission__enrolment"), pk=pk,
                             submission__activity__group__in=classes_of(request.user))  # fmt: skip
    if request.user.is_student and file.submission.enrolment.student_id != request.user.id:
        from django.http import Http404

        raise Http404
    return files.download(file)
