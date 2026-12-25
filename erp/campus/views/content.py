from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from campus import files, questions, videos
from campus.access import classes_of, course_for, courses_of, note, staff, topic_for
from campus.forms import CourseForm, first_problem
from campus.models import Module, ModulePlan, Question, Topic, Video, VideoPart
from campus.views.common import back, page, paged


@staff
def courses(request):
    form = CourseForm(request.POST or None)
    if request.method == "POST" and request.user.is_admin:
        if form.is_valid():
            return redirect("course", form.save().pk)
        messages.error(request, first_problem(form))
    rows = courses_of(request.user)
    if words := request.GET.get("q", "").strip():
        rows = rows.filter(Q(code__icontains=words) | Q(title__icontains=words) | Q(department__icontains=words))
    shown = paged(request, rows)
    ids = [row.pk for row in shown]
    counts = {
        row["course"]: row
        for row in Module.objects.filter(course__in=ids).order_by().values("course").annotate(
            modules_n=Count("id", distinct=True), topics_n=Count("topics"), ready_n=Count("topics__published_at")
        )
    }  # fmt: skip
    for row in shown:
        row.numbers = counts.get(row.pk)
    return page(request, "courses", rows=shown, words=words, form=form)


def state_of(topic: Topic, video: Video | None) -> tuple[str, str]:
    """What a teacher sees next to a topic: a colour and a few words."""
    if not topic.lesson_text.strip():
        return "off", "Needs a lesson text"
    if topic.video_id and video and video.id == topic.video_id:
        return "good", "Students can see it"
    if video is None:
        return "off", "Text changed, no new video asked for" if topic.video_id else "No video asked for"
    if video.made_at:
        return "you", "Video waits for your check"
    if video.job.state == "failed":
        return "bad", "The video stopped with a problem"
    return "busy", "Video is being made" if video.job.state == "running" else "Video waits in the queue"


@staff
def course(request, pk):
    this = course_for(request.user, pk)
    modules = list(this.modules.prefetch_related("topics"))
    topics = [topic for module in modules for topic in module.topics.all()]
    for module in modules:
        for topic in module.topics.all():
            topic.module = module
            module.course = this
    keys = {topic.pk: topic.video_key for topic in topics}
    found = Video.objects.filter(key__in=keys.values()).select_related("job").in_bulk(field_name="key")
    drafts = dict(
        Question.objects.filter(topic__in=topics, state="draft").order_by().values_list("topic").annotate(Count("id"))
    )  # fmt: skip
    approved = dict(
        Question.objects.filter(topic__in=topics, state="approved").order_by().values_list("topic").annotate(Count("id"))
    )  # fmt: skip
    for topic in topics:
        topic.colour, topic.state = state_of(topic, found.get(keys[topic.pk]))
        topic.drafts, topic.approved = drafts.get(topic.pk, 0), approved.get(topic.pk, 0)
    return page(request, "course", course=this, modules=modules, classes=classes_of(request.user).filter(course=this))


@staff
@require_POST
def add_module(request, pk):
    this = course_for(request.user, pk)
    title = request.POST.get("title", "").strip()[:200]
    if not title:
        return back(request, "Write the title of the module.", "course", pk, problem=True)
    with transaction.atomic():
        last = this.modules.aggregate(last=Max("position"))["last"] or 0
        module = Module.objects.create(course=this, position=last + 1, title=title)
        for group in this.classes.all():  # a module added during a class gets the time that is left
            opens = max(group.starts_on, min(timezone.localdate(), group.ends_on))
            ModulePlan.objects.create(group=group, module=module, opens_on=opens, due_on=group.ends_on)
    return back(request, "The module is added.", "course", pk)


@staff
@require_POST
def add_topic(request, pk):
    module = get_object_or_404(Module, pk=pk, course__in=courses_of(request.user))
    title = request.POST.get("title", "").strip()[:200]
    if not title:
        return back(request, "Write the title of the topic.", "course", module.course_id, problem=True)
    last = module.topics.aggregate(last=Max("position"))["last"] or 0
    topic = Topic.objects.create(module=module, position=last + 1, title=title)
    return redirect("topic", topic.pk)


@staff
def topic(request, pk):
    this = topic_for(request.user, pk)
    if request.method == "POST":
        title, text = (
            request.POST.get("title", "").strip()[:200],
            request.POST.get("lesson_text", "").strip().replace("\r\n", "\n"),
        )
        if not title:
            return back(request, "The topic needs a title.", "topic", pk, problem=True)
        if len(text) > 60000:
            return back(request, "The lesson text is too long. Split it into several topics.", "topic", pk, problem=True)
        changed = (title, text) != (this.title, this.lesson_text)
        this.title, this.lesson_text = title, text
        this.save()
        if changed:
            note(request.user, "topic changed", this)
        if request.POST.get("make") and text:
            videos.request_video(this)
            return back(request, "Saved. The video waits in the queue, and you will be asked to check it.", "topic", pk)
        return back(request, "Saved.", "topic", pk)
    video = videos.current_video(this)
    colour, state = state_of(this, video)
    rows = this.questions.exclude(state__in=["retired", "rejected"])
    return page(
        request, "topic", topic=this, video=video, colour=colour, state=state,
        drafts=rows.filter(state="draft"), approved=rows.filter(state="approved"),
        reviews=this.reviews.select_related("teacher")[:10], kinds=Question.Kind.choices,
        waiting=video and not video.made_at and video.job.state != "failed", empty_options=[""] * 4,
    )  # fmt: skip


@staff
@require_POST
def make_video(request, pk):
    this = topic_for(request.user, pk)
    try:
        videos.request_video(this)
    except ValueError as problem:
        return back(request, str(problem), "topic", pk, problem=True)
    return back(request, "The video waits in the queue.", "topic", pk)


@staff
@require_POST
def review(request, pk, video):
    this = topic_for(request.user, pk)
    approve = request.POST.get("decision") == "approve"
    try:
        videos.review(this, get_object_or_404(Video, pk=video), request.user, approve, request.POST.get("note", "")[:2000])
    except ValueError as problem:
        return back(request, str(problem), "topic", pk, problem=True)
    return back(request, "Students can now watch this video." if approve else "The video will be made again.", "topic", pk)


def typed(request) -> dict:
    options = request.POST.getlist("option")
    right = request.POST.get("right", "")
    kind = request.POST.get("kind", "")
    answer = request.POST.get("answer", "")
    if kind == "choice":
        answer = options[int(right)] if right.isdigit() and int(right) < len(options) else ""
    return questions.cleaned(kind, request.POST.get("text", ""), options, answer, request.POST.get("explanation", ""))


@staff
@require_POST
def add_question(request, pk):
    this = topic_for(request.user, pk)
    try:
        fields = typed(request)
    except ValueError as problem:
        return back(request, str(problem), "topic", pk, problem=True)
    now = timezone.now()
    Question.objects.create(
        topic=this, author=request.user, state="approved", reviewed_by=request.user, reviewed_at=now, **fields
    )
    return back(request, "Your question is added.", "topic", pk)


@staff
@require_POST
def draft_questions(request, pk):
    count = questions.draft_for(topic_for(request.user, pk))
    if not count:
        return back(
            request, "No new questions could be made from this text. A longer text gives more.", "topic", pk, problem=True
        )
    return back(request, f"{count} questions wait for your check.", "topic", pk)


@staff
def question(request, pk):
    this = get_object_or_404(
        Question.objects.select_related("topic__module__course"), pk=pk, topic__module__course__in=courses_of(request.user)
    )
    if request.method != "POST":
        options = [*this.options, *[""] * (4 - len(this.options))] if this.kind == "choice" else []
        return page(request, "question", question=this, options=options, topic=this.topic)
    do = request.POST.get("do")
    if this.state in ("retired", "rejected"):
        return back(request, "This question is no longer used.", "topic", this.topic_id, problem=True)
    if do in ("approve", "reject"):
        if do == "approve" and this.state != "draft":
            return back(request, "This question is already approved.", "topic", this.topic_id, problem=True)
        this.state = "approved" if do == "approve" else "rejected"
        this.reviewed_by, this.reviewed_at = request.user, timezone.now()
        this.save()
        note(request.user, f"question {this.state}", this.topic, question=this.id)
        text = "The question is approved." if do == "approve" else "The question is not used."
        return back(request, text, "topic", this.topic_id)
    try:
        questions.change(this, request.user, typed(request))
    except ValueError as problem:
        return back(request, str(problem), "question", pk, problem=True)
    return back(request, "The changed question is approved.", "topic", this.topic_id)


def video_file(request, pk):
    part = get_object_or_404(VideoPart, pk=pk)
    user = request.user
    if user.is_student:
        # Only published videos, and only in a module that is open in one of the student's classes.
        allowed = ModulePlan.objects.filter(
            group__in=classes_of(user), opens_on__lte=timezone.localdate(), module__topics__video=part.video_id
        ).exists()
    else:
        allowed = user.is_admin or any(
            topic.video_id == part.video_id or topic.video_key == part.video.key
            for topic in Topic.objects.filter(title=part.video.title, module__course__in=courses_of(user)).select_related("module__course")
        ) or Topic.objects.filter(video=part.video_id, module__course__in=courses_of(user)).exists()  # fmt: skip
    if not allowed:
        raise PermissionDenied
    return files.play(request, part.file)
