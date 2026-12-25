"""The tables. See docs/DATA_MODEL.md for the reasons."""

import hashlib
import secrets
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone


def end_of(day) -> datetime:
    """The last moment of a day in the university's time zone."""
    return timezone.make_aware(datetime.combine(day, time(23, 59, 59)))


# People


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        TEACHER = "teacher", "Teacher"
        STUDENT = "student", "Student"

    first_name = last_name = None
    name = models.CharField(max_length=120)
    role = models.CharField(max_length=10, choices=Role, default=Role.STUDENT)
    must_change_password = models.BooleanField(default=False)

    REQUIRED_FIELDS = ["name"]

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return self.name or self.username

    def get_full_name(self):
        return str(self)

    get_short_name = get_full_name

    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN

    @property
    def is_teacher(self):
        return self.role == self.Role.TEACHER

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT


# Course content


class Course(models.Model):
    code = models.CharField(max_length=30, unique=True)
    title = models.CharField(max_length=200)
    department = models.CharField(max_length=120, blank=True)
    language = models.CharField(max_length=5, default="en")

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} {self.title}"


class Module(models.Model):
    course = models.ForeignKey(Course, models.CASCADE, related_name="modules")
    position = models.PositiveIntegerField()
    title = models.CharField(max_length=200)

    class Meta:
        ordering = ["position", "id"]
        constraints = [models.UniqueConstraint(fields=["course", "position"], name="one_module_per_position")]

    def __str__(self):
        return f"Module {self.position}: {self.title}"


class Video(models.Model):
    """A video belongs to a text, not to a course: topics with the same text share it."""

    key = models.CharField(max_length=64, unique=True)
    text = models.TextField()
    title = models.CharField(max_length=200)
    language = models.CharField(max_length=5)
    voice = models.CharField(max_length=40)
    model_versions = models.CharField(max_length=200, blank=True)
    stand_in = models.BooleanField(default=False)
    notes = models.TextField(blank=True, help_text="What the video maker asks a person to check")
    made_at = models.DateTimeField(null=True)

    @property
    def seconds(self):
        return sum(part.seconds for part in self.parts.all())


class VideoPart(models.Model):
    """The video maker may split a long lesson into several videos."""

    video = models.ForeignKey(Video, models.CASCADE, related_name="parts")
    number = models.PositiveIntegerField()
    file = models.CharField(max_length=200)
    sha256 = models.CharField(max_length=64)
    seconds = models.FloatField(validators=[MinValueValidator(0.1)])

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["video", "number"], name="one_file_per_part")]


class Topic(models.Model):
    """Teachers change `lesson_text`. Students see only `published_text` and `video`, which a teacher approved together."""

    module = models.ForeignKey(Module, models.CASCADE, related_name="topics")
    position = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    lesson_text = models.TextField(blank=True)
    take = models.PositiveIntegerField(default=1)  # goes up when a teacher sends a video back
    published_text = models.TextField(blank=True)
    video = models.ForeignKey(Video, models.PROTECT, null=True, blank=True, related_name="published_in")
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["position", "id"]
        constraints = [models.UniqueConstraint(fields=["module", "position"], name="one_topic_per_position")]

    def __str__(self):
        return self.title

    @property
    def video_key(self) -> str:
        """Names the exact video this text needs. Any change gives another key, so an old approval never covers it."""
        parts = [self.title, self.lesson_text, self.module.course.language, settings.VIDEO_VOICE, settings.VIDEO_MODELS]
        return hashlib.sha256("\x1f".join([*parts, str(self.take)]).encode()).hexdigest()


class Worker(models.Model):
    """A PC that makes videos. It asks for work itself, so nothing has to reach into it."""

    name = models.CharField(max_length=60, unique=True)
    token_hash = models.CharField(max_length=64, unique=True)
    active = models.BooleanField(default=True)
    last_seen = models.DateTimeField(null=True)

    @staticmethod
    def hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    @classmethod
    def new(cls, name: str) -> tuple["Worker", str]:
        token = secrets.token_urlsafe(32)
        worker, _ = cls.objects.update_or_create(name=name, defaults={"token_hash": cls.hash(token), "active": True})
        return worker, token


class VideoJob(models.Model):
    class State(models.TextChoices):
        QUEUED = "queued", "Waiting"
        RUNNING = "running", "Being made"
        MADE = "made", "Made"
        FAILED = "failed", "Stopped with a problem"

    video = models.OneToOneField(Video, models.CASCADE, related_name="job")
    state = models.CharField(max_length=10, choices=State, default=State.QUEUED)
    priority = models.IntegerField(default=0)
    attempts = models.PositiveIntegerField(default=0)
    not_before = models.DateTimeField(default=timezone.now)
    leased_by = models.ForeignKey(Worker, models.SET_NULL, null=True)
    lease_until = models.DateTimeField(null=True)
    lease = models.CharField(max_length=43, blank=True)  # a new one each time, so a late answer of an old try is refused
    step = models.CharField(max_length=300, blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["state", "-priority", "id"])]


class VideoReview(models.Model):
    class Decision(models.TextChoices):
        APPROVED = "approved", "Approved"
        SENT_BACK = "sent_back", "Sent back"

    topic = models.ForeignKey(Topic, models.CASCADE, related_name="reviews")
    video = models.ForeignKey(Video, models.PROTECT, related_name="reviews")
    teacher = models.ForeignKey(User, models.PROTECT)
    decision = models.CharField(max_length=10, choices=Decision)
    note = models.TextField(blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


# Classes: one course taught to one group of students


class Class(models.Model):
    course = models.ForeignKey(Course, models.PROTECT, related_name="classes")
    name = models.CharField(max_length=80, help_text="For example: 2026, section A")
    teachers = models.ManyToManyField(User, related_name="teaches")
    starts_on = models.DateField()
    ends_on = models.DateField()
    watch_weight = models.PositiveIntegerField(default=10)
    teacher_weight = models.PositiveIntegerField(default=50)
    activity_weight = models.PositiveIntegerField(default=40)

    class Meta:
        ordering = ["course__code", "name"]
        constraints = [
            models.UniqueConstraint(fields=["course", "name"], name="one_class_name_per_course"),
            models.CheckConstraint(
                condition=Q(watch_weight=100 - models.F("teacher_weight") - models.F("activity_weight")), name="weights_make_100"
            ),
            models.CheckConstraint(condition=Q(ends_on__gte=models.F("starts_on")), name="class_ends_after_start"),
        ]

    def __str__(self):
        return f"{self.course} ({self.name})"

    def plan_modules(self) -> None:
        """Gives modules without dates their share of the time between start and end."""
        modules = list(self.course.modules.all())
        planned = set(self.plans.values_list("module_id", flat=True))
        days = (self.ends_on - self.starts_on).days + 1
        for number, module in enumerate(modules):
            if module.id not in planned:
                opens = self.starts_on + timedelta(days=days * number // len(modules))
                due = self.starts_on + timedelta(days=max(days * (number + 1) // len(modules) - 1, 0))
                ModulePlan.objects.create(group=self, module=module, opens_on=opens, due_on=max(opens, due))


class ModulePlan(models.Model):
    group = models.ForeignKey(Class, models.CASCADE, related_name="plans")
    module = models.ForeignKey(Module, models.CASCADE)
    opens_on = models.DateField()
    due_on = models.DateField()

    class Meta:
        ordering = ["module__position"]
        constraints = [
            models.UniqueConstraint(fields=["group", "module"], name="one_plan_per_module"),
            models.CheckConstraint(condition=Q(due_on__gte=models.F("opens_on")), name="module_due_after_open"),
        ]

    @property
    def is_open(self):
        return self.opens_on <= timezone.localdate()


class Enrolment(models.Model):
    group = models.ForeignKey(Class, models.CASCADE, related_name="enrolments")
    student = models.ForeignKey(User, models.PROTECT, related_name="enrolments")
    active = models.BooleanField(default=True)
    joined_on = models.DateField(default=timezone.localdate)

    class Meta:
        ordering = ["student__name", "id"]
        constraints = [models.UniqueConstraint(fields=["group", "student"], name="enrolled_once")]


# Watching


class WatchEvent(models.Model):
    """One stretch of a video that was played. Kept so that the summary can be worked out again."""

    enrolment = models.ForeignKey(Enrolment, models.CASCADE, related_name="watch_events")
    part = models.ForeignKey(VideoPart, models.CASCADE)
    from_s = models.FloatField()
    to_s = models.FloatField()
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["enrolment", "-at"])]


class WatchSummary(models.Model):
    enrolment = models.ForeignKey(Enrolment, models.CASCADE, related_name="watched")
    part = models.ForeignKey(VideoPart, models.CASCADE)
    ranges = models.JSONField(default=list)  # the different seconds that were played, joined: [[0, 41.5], [60, 82]]
    seconds = models.FloatField(default=0)
    finished_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["enrolment", "part"], name="one_summary_per_part")]


class StudyCredit(models.Model):
    """A teacher accepts another way of studying a topic, for example for a student who can't use video."""

    enrolment = models.ForeignKey(Enrolment, models.CASCADE, related_name="credits")
    topic = models.ForeignKey(Topic, models.CASCADE)
    reason = models.CharField(max_length=300)
    given_by = models.ForeignKey(User, models.PROTECT)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["enrolment", "topic"], name="one_credit_per_topic")]


# Questions and tests


class Question(models.Model):
    """An approved question never changes. Changing it makes a new one, and the old one is retired."""

    class Kind(models.TextChoices):
        CHOICE = "choice", "Choose one answer"
        NUMBER = "number", "Type a number"
        WRITTEN = "written", "Write an answer (the teacher marks it)"

    class State(models.TextChoices):
        DRAFT = "draft", "Waiting for a check"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Not used"
        RETIRED = "retired", "Replaced"

    topic = models.ForeignKey(Topic, models.CASCADE, related_name="questions")
    kind = models.CharField(max_length=10, choices=Kind)
    text = models.TextField()
    options = models.JSONField(default=list, blank=True)
    answer = models.CharField(max_length=300, blank=True)  # the right option, or the number
    explanation = models.TextField(blank=True)
    source = models.TextField(blank=True)  # the sentence of the lesson it is based on
    by_system = models.BooleanField(default=False)
    author = models.ForeignKey(User, models.PROTECT, null=True, related_name="+")
    state = models.CharField(max_length=10, choices=State, default=State.DRAFT)
    reviewed_by = models.ForeignKey(User, models.PROTECT, null=True, related_name="+")
    reviewed_at = models.DateTimeField(null=True)
    replaces = models.OneToOneField("self", models.SET_NULL, null=True, related_name="replaced_by")

    class Meta:
        ordering = ["id"]

    @property
    def replaced_by_or_none(self):
        return getattr(self, "replaced_by", None)


MARKS = dict(max_digits=6, decimal_places=2)
ABOVE_ZERO = [MinValueValidator(Decimal("0.01")), MaxValueValidator(Decimal("1000"))]


class Assessment(models.Model):
    """Something the teacher's marks come from."""

    class Kind(models.TextChoices):
        QUIZ = "quiz", "Quiz on this site"
        CLASSWORK = "classwork", "Oral, game or class test (marks typed in)"

    group = models.ForeignKey(Class, models.CASCADE, related_name="assessments")
    module = models.ForeignKey(Module, models.PROTECT)
    kind = models.CharField(max_length=10, choices=Kind, default=Kind.QUIZ)
    title = models.CharField(max_length=200)
    opens_at = models.DateTimeField(null=True, blank=True)
    closes_at = models.DateTimeField(null=True, blank=True)
    assigned = models.BooleanField(default=False)  # students can see it
    marks_published_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["module__position", "id"]

    @property
    def is_open(self):
        now = timezone.now()
        return self.kind == "quiz" and self.assigned and self.opens_at <= now <= self.closes_at

    @property
    def is_over(self):
        return self.kind == "quiz" and self.closes_at < timezone.now()


class AssessmentItem(models.Model):
    assessment = models.ForeignKey(Assessment, models.CASCADE, related_name="items")
    question = models.ForeignKey(Question, models.PROTECT)
    marks = models.DecimalField(default=Decimal(1), validators=ABOVE_ZERO, **MARKS)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["assessment", "question"], name="question_once_per_quiz")]


class Attempt(models.Model):
    assessment = models.ForeignKey(Assessment, models.CASCADE, related_name="attempts")
    enrolment = models.ForeignKey(Enrolment, models.CASCADE)
    started_at = models.DateTimeField(auto_now_add=True)
    handed_in_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["assessment", "enrolment"], name="one_attempt")]


class Answer(models.Model):
    attempt = models.ForeignKey(Attempt, models.CASCADE, related_name="answers")
    item = models.ForeignKey(AssessmentItem, models.CASCADE)
    response = models.TextField(blank=True)
    marks = models.DecimalField(null=True, **MARKS)  # empty until the teacher has read a written answer
    marked_by = models.ForeignKey(User, models.PROTECT, null=True)

    class Meta:
        ordering = ["item_id"]
        constraints = [models.UniqueConstraint(fields=["attempt", "item"], name="one_answer_per_question")]


# Activities


class Activity(models.Model):
    group = models.ForeignKey(Class, models.CASCADE, related_name="activities")
    module = models.ForeignKey(Module, models.PROTECT)
    title = models.CharField(max_length=200)
    brief = models.TextField()
    due_at = models.DateTimeField()
    late_keeps = models.PositiveIntegerField(default=50, validators=[MaxValueValidator(100)])  # percent
    assigned = models.BooleanField(default=False)

    class Meta:
        ordering = ["module__position", "due_at", "id"]
        verbose_name_plural = "activities"

    @property
    def max_marks(self):
        return sum((row.max_marks for row in self.rubric.all()), Decimal(0))


class RubricRow(models.Model):
    activity = models.ForeignKey(Activity, models.CASCADE, related_name="rubric")
    text = models.CharField(max_length=200)
    max_marks = models.DecimalField(validators=ABOVE_ZERO, **MARKS)

    class Meta:
        ordering = ["id"]


class Extension(models.Model):
    activity = models.ForeignKey(Activity, models.CASCADE, related_name="extensions")
    enrolment = models.ForeignKey(Enrolment, models.CASCADE)
    due_at = models.DateTimeField()
    reason = models.CharField(max_length=300)
    given_by = models.ForeignKey(User, models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["activity", "enrolment"], name="one_extension")]


class Submission(models.Model):
    """Handing in again adds a version. The newest one is marked, and the older ones are kept."""

    activity = models.ForeignKey(Activity, models.CASCADE, related_name="submissions")
    enrolment = models.ForeignKey(Enrolment, models.CASCADE)
    version = models.PositiveIntegerField(default=1)
    text = models.TextField(blank=True)
    handed_in_at = models.DateTimeField(default=timezone.now)
    late = models.BooleanField(default=False)

    class Meta:
        ordering = ["-version"]
        constraints = [models.UniqueConstraint(fields=["activity", "enrolment", "version"], name="one_submission_per_version")]


class SubmissionFile(models.Model):
    submission = models.ForeignKey(Submission, models.CASCADE, related_name="files")
    name = models.CharField(max_length=200)
    path = models.CharField(max_length=200)
    sha256 = models.CharField(max_length=64)
    size = models.PositiveBigIntegerField()


# Marks


class MarkEntry(models.Model):
    """The marks ledger. Entries are only added. A correction is a new entry that replaces the old one, with a reason."""

    enrolment = models.ForeignKey(Enrolment, models.PROTECT, related_name="marks")
    assessment = models.ForeignKey(Assessment, models.PROTECT, null=True, related_name="marks")
    activity = models.ForeignKey(Activity, models.PROTECT, null=True, related_name="marks")
    marks = models.DecimalField(**MARKS)
    max_marks = models.DecimalField(**MARKS)
    detail = models.JSONField(default=list)  # [{"text", "marks", "max"}], how the marks were made up
    comment = models.TextField(blank=True)
    reason = models.CharField(max_length=300, blank=True)
    given_by = models.ForeignKey(User, models.PROTECT)
    at = models.DateTimeField(default=timezone.now)
    replaces = models.OneToOneField("self", models.PROTECT, null=True, related_name="replaced_by")

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(assessment__isnull=True, activity__isnull=False) | Q(assessment__isnull=False, activity__isnull=True),
                name="mark_has_one_source",
            ),
            models.CheckConstraint(condition=Q(marks__gte=0, marks__lte=models.F("max_marks")), name="marks_in_range"),
            models.UniqueConstraint(
                fields=["enrolment", "assessment"], condition=Q(replaces__isnull=True), name="one_first_assessment_mark"
            ),
            models.UniqueConstraint(
                fields=["enrolment", "activity"], condition=Q(replaces__isnull=True), name="one_first_activity_mark"
            ),
        ]

    @property
    def replaced_by_or_none(self):
        return getattr(self, "replaced_by", None)

    def save(self, *args, **kwargs):
        if self.pk:
            raise TypeError("Marks are never changed. Add a new entry that replaces this one.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError("Marks are never deleted. Add a new entry that replaces this one.")


class MarkQuestion(models.Model):
    """A student asks for a second look at a mark."""

    entry = models.ForeignKey(MarkEntry, models.PROTECT, related_name="questions")
    text = models.TextField()
    asked_at = models.DateTimeField(auto_now_add=True)
    answer = models.TextField(blank=True)
    answered_by = models.ForeignKey(User, models.PROTECT, null=True)
    answered_at = models.DateTimeField(null=True)


class FinalMark(models.Model):
    """The total a teacher released, with everything it was worked out from at that moment. The newest one counts."""

    enrolment = models.ForeignKey(Enrolment, models.PROTECT, related_name="finals")
    total = models.PositiveIntegerField()
    detail = models.JSONField()
    released_by = models.ForeignKey(User, models.PROTECT)
    released_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-id"]


class AuditLog(models.Model):
    at = models.DateTimeField(auto_now_add=True)
    who = models.ForeignKey(User, models.PROTECT, null=True)
    what = models.CharField(max_length=60)
    about = models.CharField(max_length=200)
    detail = models.JSONField(default=dict)

    class Meta:
        ordering = ["-id"]
