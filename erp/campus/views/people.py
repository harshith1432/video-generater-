import csv
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.forms import AuthenticationForm, SetPasswordForm
from django.core.cache import cache
from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from campus import importing, videos
from campus.access import admins, classes_of, note
from campus.forms import PersonForm, first_problem
from campus.inbox import inbox
from campus.models import Activity, Assessment, Class, Course, Module, Topic, User, VideoJob, Worker
from campus.views.common import back, page, paged

TRIES, WINDOW = 10, 15 * 60


def login_page(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = AuthenticationForm(request, request.POST or None)
    if request.method == "POST":
        name = request.POST.get("username", "").strip().lower()[:150]
        keys = [f"tries:name:{hash(name)}", f"tries:from:{request.META.get('REMOTE_ADDR')}"]
        limits = [TRIES, TRIES * 20]  # a whole classroom may share one address
        for key in keys:
            cache.add(key, 0, WINDOW)
        if any(cache.get(key, 0) >= limit for key, limit in zip(keys, limits, strict=True)):
            form.errors.clear()
            messages.error(request, "Too many wrong tries. Wait 15 minutes, or ask the administrator for a new password.")
            return page(request, "login", form=AuthenticationForm(request), status=429)
        if form.is_valid():
            cache.delete(keys[0])
            login(request, form.get_user())
            wanted = request.POST.get("next", "")
            safe = url_has_allowed_host_and_scheme(wanted, {request.get_host()}, request.is_secure())
            return redirect(wanted if safe else "home")
        for key in keys:
            try:
                cache.incr(key)
            except ValueError:
                cache.set(key, 1, WINDOW)
    people = User.objects.filter(is_active=True).order_by("role", "id") if settings.DEMO else []
    return page(request, "login", form=form, people=people)


@require_POST
def demo_login(request):
    if not settings.DEMO:
        raise Http404
    login(request, get_object_or_404(User, pk=request.POST.get("person")), "django.contrib.auth.backends.ModelBackend")
    return redirect("home")


def password(request):
    form = SetPasswordForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        person = form.save(commit=False)
        person.must_change_password = False
        person.save()
        update_session_auth_hash(request, person)
        note(person, "password changed", person)
        return back(request, "Your new password is saved.", "home")
    return page(request, "password", form=form)


def home(request):
    if request.user.is_admin:
        jobs = dict(VideoJob.objects.values_list("state").annotate(Count("id")))
        numbers = {
            "Courses": Course.objects.count(), "Modules": Module.objects.count(), "Topics": Topic.objects.count(),
            "Topics students can see": Topic.objects.filter(published_at__isnull=False).count(),
            "Classes": Class.objects.count(), "Teachers": User.objects.filter(role="teacher", is_active=True).count(),
            "Students": User.objects.filter(role="student", is_active=True).count(),
        }  # fmt: skip
        return page(request, "home_admin", numbers=numbers, jobs=jobs)
    if request.user.is_teacher:
        classes = classes_of(request.user).annotate(number=Count("enrolments", filter=Q(enrolments__active=True), distinct=True))
        waiting = inbox(request.user)
        return page(request, "home_teacher", classes=classes, waiting=waiting, nothing=not any(waiting.values()))
    from campus.marks import class_marks

    groups = list(classes_of(request.user))
    now = timezone.now()
    cards = []
    for group in groups:
        enrolment = group.enrolments.get(student=request.user)
        final = enrolment.finals.first()
        cards.append((group, class_marks(group, [enrolment])[enrolment.id], final))
    quizzes = Assessment.objects.filter(
        group__in=groups, assigned=True, kind="quiz", opens_at__lte=now, closes_at__gt=now
    ).exclude(attempts__in=request.user.enrolments.values("attempt")).select_related("group__course")  # fmt: skip
    activities = Activity.objects.filter(group__in=groups, assigned=True, due_at__gt=now).exclude(
        submissions__enrolment__student=request.user
    ).select_related("group__course")  # fmt: skip
    todo = sorted(
        [(quiz.closes_at, "Quiz", quiz.title, quiz.group, "take", quiz.id) for quiz in quizzes]
        + [(item.due_at, "Activity", item.title, item.group, "hand_in", item.id) for item in activities],
        key=lambda row: row[0],
    )
    return page(request, "home_student", cards=cards, todo=todo)


@admins
def people(request):
    form = PersonForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            person, word = form.save(commit=False), importing.first_password()
            person.set_password(word)
            person.must_change_password = True
            person.save()
            note(request.user, "person added", person, role=person.role)
            return page(request, "first_password", person=person, word=word)
        messages.error(request, first_problem(form))
    rows = User.objects.all()
    if words := request.GET.get("q", "").strip():
        rows = rows.filter(Q(name__icontains=words) | Q(username__icontains=words))
    if (role := request.GET.get("role")) in User.Role.values:
        rows = rows.filter(role=role)
    return page(request, "people", rows=paged(request, rows), form=form, words=words, role=role, roles=User.Role.choices)


@admins
def person(request, pk):
    who = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        if who == request.user:
            return back(request, "Use “Password” in the menu for your own account.", "person", pk, problem=True)
        if request.POST.get("do") == "password":
            word = importing.first_password()
            who.set_password(word)
            who.must_change_password = True
            who.save()
            note(request.user, "password reset", who)
            return page(request, "first_password", person=who, word=word)
        if request.POST.get("do") == "active":
            who.is_active = not who.is_active
            who.save()
            note(request.user, "account opened" if who.is_active else "account closed", who)
            return back(request, "The account is open." if who.is_active else "The account is closed.", "person", pk)
    return page(request, "person", who=who, classes=classes_of(who) if not who.is_admin else [])


@admins
def import_page(request):
    if request.method != "POST":
        return page(request, "import")
    upload = request.FILES.get("file")
    if not upload:
        return back(request, "Choose a file first.", "import", problem=True)
    try:
        if request.POST.get("kind") == "people":
            result, passwords = importing.import_people(upload)
            note(request.user, "people imported", upload.name, **result)
            return page(request, "imported_people", result=result, passwords=passwords)
        result = importing.import_courses(upload)
        ids = result.pop("course_ids")
        note(request.user, "courses imported", upload.name, **result)
        asked = None
        if request.POST.get("videos"):
            asked = 0
            for some in importing.batches(ids):
                topics = Topic.objects.filter(module__course__in=some, video=None).select_related("module__course")
                asked += videos.request_many(topics)
        return page(request, "imported_courses", result=result, asked=asked)
    except importing.ImportProblem as problem:
        return page(request, "import", problems=problem.problems[: importing.MOST_PROBLEMS], status=400)


EXAMPLES = {
    "courses": [
        importing.COURSE_COLUMNS,
        ("PHY101", "Everyday Physics", "Science", 1, "Light", 1, "Why a straw looks bent in water",
         "Light travels more slowly in water than in air. When light leaves the water it changes direction. This is called refraction."),
        ("PHY101", "Everyday Physics", "Science", 1, "Light", 2, "How a rainbow forms", ""),
    ],
    "people": [
        importing.PEOPLE_COLUMNS,
        ("asha.example", "Asha Example", "teacher", "PHY101", "2026 A"),
        ("s001", "Ravi Example", "student", "PHY101", "2026 A"),
    ],
}  # fmt: skip


@admins
def example(request, kind):
    if kind not in EXAMPLES:
        raise Http404
    response = HttpResponse(
        content_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{kind}.csv"'}
    )
    response.write("\ufeff")
    csv.writer(response).writerows(EXAMPLES[kind])
    return response


@admins
def queue(request):
    if request.method == "POST":
        count = VideoJob.objects.filter(state="failed").update(
            state="queued", attempts=0, error="", step="", not_before=timezone.now()
        )
        return back(request, f"{count} videos are tried again.", "queue")
    videos.return_lost_jobs()
    states = [(label, VideoJob.objects.filter(state=state).count()) for state, label in VideoJob.State.choices]
    order = VideoJob.objects.select_related("video", "leased_by")
    return page(
        request, "queue", states=states, workers=Worker.objects.all(), running=order.filter(state="running"),
        failed=order.filter(state="failed")[:50], waiting=order.filter(state="queued").order_by("-priority", "id")[:20],
        silent=timezone.now() - timedelta(minutes=2),
    )  # fmt: skip
