import csv

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from campus import marks as marking
from campus.access import admins, class_for, classes_of, enrolment_of, note, staff
from campus.access import students as only_students
from campus.forms import ClassForm, PlanForm, WeightsForm, first_problem
from campus.importing import enrol
from campus.models import Course, Enrolment, FinalMark, MarkEntry, MarkQuestion, StudyCredit, Topic, User
from campus.views.common import back, decimal, page


@admins
def new(request, pk):
    course = get_object_or_404(Course, pk=pk)
    form = ClassForm(request.POST or None)
    form.instance.course = course
    if request.method == "POST" and form.is_valid():
        if course.classes.filter(name=form.cleaned_data["name"]).exists():
            form.add_error("name", "This course already has a class with this name.")
        else:
            with transaction.atomic():
                group = form.save()
                group.plan_modules()
            note(request.user, "class added", group)
            return back(request, "The class is ready. Add its students next.", "class", group.pk)
    return page(request, "class_new", form=form, course=course)


def show(request, pk):
    group = class_for(request.user, pk)
    plans = list(group.plans.select_related("module"))
    if request.user.is_student:
        enrolment = enrolment_of(request.user, group)
        marks = marking.class_marks(group, [enrolment])[enrolment.id]
        seen = marking.seen_topics(group, [enrolment])[enrolment.id]
        for index, item in enumerate(plans):
            item.topics = list(item.module.topics.all())
            for topic in item.topics:
                topic.seen = seen.get(topic.id)
            item.tests = [line for line in marks.parts[1].modules[index].lines]
            item.work = [line for line in marks.parts[2].modules[index].lines]
        return page(request, "class_student", group=group, plans=plans, marks=marks, final=enrolment.finals.first())
    group.plan_modules()
    plans = list(group.plans.select_related("module").prefetch_related("module__topics"))
    tests, work = list(group.assessments.all()), list(group.activities.prefetch_related("rubric"))
    for item in plans:
        item.form = PlanForm(instance=item, auto_id=f"plan{item.id}_%s")
        item.tests = [test for test in tests if test.module_id == item.module_id]
        item.work = [activity for activity in work if activity.module_id == item.module_id]
        item.ready = sum(topic.published_at is not None for topic in item.module.topics.all())
    locked = MarkEntry.objects.filter(enrolment__group=group).exists()
    return page(
        request, "class_teacher", group=group, plans=plans, number=group.enrolments.filter(active=True).count(),
        weights=WeightsForm(instance=group), locked=locked, teachers=group.teachers.all(),
    )  # fmt: skip


@staff
@require_POST
def plan(request, pk, plan):
    group = class_for(request.user, pk)
    form = PlanForm(request.POST, instance=get_object_or_404(group.plans, pk=plan))
    if not form.is_valid():
        return back(request, first_problem(form), "class", pk, problem=True)
    form.save()
    note(
        request.user,
        "module dates changed",
        group,
        module=form.instance.module_id,
        **{k: str(v) for k, v in form.cleaned_data.items()},
    )
    return back(request, "The dates are saved.", "class", pk)


@staff
@require_POST
def weights(request, pk):
    group = class_for(request.user, pk)
    if MarkEntry.objects.filter(enrolment__group=group).exists():
        return back(request, "The parts can't change any more, because marks have been given.", "class", pk, problem=True)
    form = WeightsForm(request.POST, instance=group)
    if not form.is_valid():
        return back(request, first_problem(form), "class", pk, problem=True)
    form.save()
    note(request.user, "weights changed", group, **form.cleaned_data)
    return back(request, "The parts are saved.", "class", pk)


@staff
def students(request, pk):
    group = class_for(request.user, pk)
    if request.method == "POST":
        if request.POST.get("remove"):
            enrolment = get_object_or_404(group.enrolments, pk=request.POST["remove"])
            enrolment.active = False
            enrolment.save(update_fields=["active"])
            note(request.user, "student removed", group, student=enrolment.student_id)
            return back(
                request, f"{enrolment.student} is no longer in this class. The work and marks are kept.", "class_students", pk
            )
        names = request.POST.get("usernames", "").replace(",", " ").split()
        found = {person.username: person for person in User.objects.filter(username__in=names, role="student", is_active=True)}
        for person in found.values():
            enrol(group, person)
        if found:
            note(request.user, "students added", group, students=[person.id for person in found.values()])
            messages.success(request, f"{len(found)} students are in this class.")
        if unknown := [name for name in names if name not in found]:
            messages.error(request, f"There is no student account for: {', '.join(unknown[:20])}")
        return redirect("class_students", pk)
    rows = group.enrolments.filter(active=True).select_related("student")
    return page(request, "class_students", group=group, rows=rows)


@staff
def marks_table(request, pk):
    group = class_for(request.user, pk)
    rows = list(marking.class_marks(group).values())
    finals = {}
    for final in FinalMark.objects.filter(enrolment__group=group).order_by("id"):
        finals[final.enrolment_id] = final
    for row in rows:
        row.released = finals.get(row.enrolment.id)
        row.changed = row.released and row.released.total != row.final
    missing = marking.before_release(group, {row.enrolment.id: row for row in rows}) if rows else ["The class has no students."]
    return page(request, "marks", group=group, rows=rows, missing=missing, released=bool(finals))


def cell(text) -> str:
    """Excel runs a cell that starts with one of these as a formula."""
    text = str(text)
    return f"'{text}" if text[:1] in "=+-@\t\r" else text


@staff
def marks_csv(request, pk):
    group = class_for(request.user, pk)
    response = HttpResponse(
        content_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="marks_{group.pk}.csv"'}
    )
    response.write("\ufeff")
    out = csv.writer(response)
    out.writerow(["Username", "Name", f"Watching ({group.watch_weight})", f"Teacher ({group.teacher_weight})",
                  f"Activities ({group.activity_weight})", "Total so far", "Out of", "Released"])  # fmt: skip
    for row in marking.class_marks(group).values():
        final = row.enrolment.finals.first()
        parts = ["" if part.marks is None else f"{part.marks:.2f}" for part in row.parts]
        person = row.enrolment.student
        out.writerow([cell(person.username), cell(person.name), *parts, row.total, row.possible, final.total if final else ""])
    note(request.user, "marks downloaded", group)
    return response


@staff
@require_POST
def release(request, pk):
    """Only when nothing is missing, and always by a person."""
    group = class_for(request.user, pk)
    with transaction.atomic():
        rows = marking.class_marks(group)
        if not rows or marking.before_release(group, rows):
            return back(request, "Some marks are still missing. They are listed on this page.", "marks", pk, problem=True)
        for row in rows.values():
            FinalMark.objects.create(enrolment=row.enrolment, total=row.final, detail=row.as_data(), released_by=request.user)
        note(request.user, "final marks released", group, students=len(rows))
    return back(request, "The final marks are released. Students can see them now.", "marks", pk)


def enrolment_for(user, pk) -> Enrolment:
    """A student sees only their own marks."""
    rows = Enrolment.objects.select_related("group__course", "student").filter(group__in=classes_of(user))
    if user.is_student:
        rows = rows.filter(student=user, active=True)
    return get_object_or_404(rows, pk=pk)


def student_marks(request, pk):
    enrolment = enrolment_for(request.user, pk)
    row = marking.class_marks(enrolment.group, [enrolment])[enrolment.id]
    history = enrolment.marks.select_related("assessment", "activity", "given_by", "replaced_by").order_by("-id")
    asked = MarkQuestion.objects.filter(entry__enrolment=enrolment).select_related(
        "entry__assessment", "entry__activity", "answered_by"
    )
    return page(
        request, "student_marks", enrolment=enrolment, group=enrolment.group, marks=row, history=history,
        asked=asked, final=enrolment.finals.select_related("released_by").first(),
    )  # fmt: skip


def entry_for(user, pk) -> MarkEntry:
    entry = get_object_or_404(MarkEntry.objects.select_related("enrolment__group"), pk=pk)
    enrolment_for(user, entry.enrolment_id)
    return entry


@staff
@require_POST
def correct(request, pk):
    entry = entry_for(request.user, pk)
    try:
        with transaction.atomic():
            Enrolment.objects.select_for_update().get(pk=entry.enrolment_id)
            if MarkEntry.objects.filter(replaces=entry).exists():
                raise ValueError("Someone else has just changed this mark. Look at it again.")
            new = marking.give(
                entry.enrolment, request.user, decimal(request.POST.get("marks", "")), entry.max_marks,
                assessment=entry.assessment, activity=entry.activity, reason=request.POST.get("reason", "")[:300],
                detail=entry.detail, comment=entry.comment,
            )  # fmt: skip
            note(request.user, "mark corrected", entry.enrolment, old=str(entry.marks), new=str(new.marks), reason=new.reason)
    except ValueError as problem:
        return back(request, str(problem), "student_marks", entry.enrolment_id, problem=True)
    return back(request, "The mark is corrected. The old one stays in the history.", "student_marks", entry.enrolment_id)


@only_students
@require_POST
def ask(request, pk):
    entry = entry_for(request.user, pk)
    text = request.POST.get("text", "").strip()[:2000]
    if not text:
        return back(request, "Write what the teacher should look at.", "student_marks", entry.enrolment_id, problem=True)
    if entry.questions.filter(answered_at=None).exists():
        return back(request, "You have already asked about this mark.", "student_marks", entry.enrolment_id, problem=True)
    MarkQuestion.objects.create(entry=entry, text=text)
    return back(request, "Your teacher will see your question.", "student_marks", entry.enrolment_id)


@staff
@require_POST
def answer(request, pk):
    question = get_object_or_404(MarkQuestion.objects.select_related("entry"), pk=pk)
    entry = entry_for(request.user, question.entry_id)
    text = request.POST.get("answer", "").strip()[:2000]
    if not text or question.answered_at:
        return back(request, "Write an answer.", "student_marks", entry.enrolment_id, problem=True)
    question.answer, question.answered_by, question.answered_at = text, request.user, timezone.now()
    question.save()
    return back(request, "The student can see your answer.", "student_marks", entry.enrolment_id)


@staff
def credit(request, pk, topic):
    """Accepts another way of studying, for example the lesson text and an oral check."""
    group = class_for(request.user, pk)
    this = get_object_or_404(Topic, pk=topic, module__course=group.course_id, published_at__isnull=False)
    if request.method == "POST":
        enrolment = get_object_or_404(group.enrolments, pk=request.POST.get("student") or 0, active=True)
        reason = request.POST.get("reason", "").strip()[:300]
        if not reason:
            return back(request, "Say how the student studied this topic.", "credit", pk, topic, problem=True)
        StudyCredit.objects.get_or_create(enrolment=enrolment, topic=this, defaults={"reason": reason, "given_by": request.user})
        note(request.user, "study credit", this, student=enrolment.student_id, reason=reason)
        return back(request, f"{enrolment.student} gets the watching marks for this topic.", "credit", pk, topic)
    rows = list(group.enrolments.filter(active=True).select_related("student"))
    seen = marking.seen_topics(group, rows)
    for row in rows:
        row.seen = seen[row.id][this.id]
    return page(request, "topic_progress", group=group, topic=this, rows=rows)
