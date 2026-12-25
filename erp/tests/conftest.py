from datetime import timedelta
from decimal import Decimal

import pytest
from django.test import Client
from django.utils import timezone

from campus import videos
from campus.models import (
    Activity,
    Assessment,
    AssessmentItem,
    Class,
    Course,
    Enrolment,
    Module,
    Question,
    RubricRow,
    Topic,
    User,
    VideoPart,
    Worker,
    end_of,
)  # fmt: skip

TEXT = (
    "A straw in a glass of water looks broken at the surface. Light travels more slowly in water than in air. "
    "This change of direction is called refraction. Your brain places the lower part of the straw where it is not."
)


@pytest.fixture(autouse=True)
def own_files(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "files"
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    settings.STORAGES = settings.STORAGES | {"staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}
    from django.core.cache import cache

    cache.clear()


def person(username: str, role: str) -> User:
    return User.objects.create_user(username=username, password="a long enough word", name=username.title(), role=role)


def signed_in(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


class School:
    """One course with two modules, one class with two students, and another teacher with nothing."""

    def __init__(self):
        self.admin, self.teacher, self.stranger = (
            person("admin", "admin"),
            person("teacher", "teacher"),
            person("stranger", "teacher"),
        )
        self.asha, self.bilal, self.outsider = (person(name, "student") for name in ("asha", "bilal", "outsider"))
        self.course = Course.objects.create(code="PHY", title="Physics")
        self.modules = [Module.objects.create(course=self.course, position=n, title=f"Part {n}") for n in (1, 2)]
        self.topic = Topic.objects.create(module=self.modules[0], position=1, title="Straw", lesson_text=TEXT)
        self.today = timezone.localdate()
        self.group = Class.objects.create(
            course=self.course, name="A", starts_on=self.today - timedelta(40), ends_on=self.today + timedelta(39)
        )
        self.group.teachers.add(self.teacher)
        self.group.plan_modules()
        self.a, self.b = (
            Enrolment.objects.create(group=self.group, student=student, joined_on=self.group.starts_on)
            for student in (self.asha, self.bilal)
        )
        self.worker, self.key = Worker.new("test")

    def video(self, topic=None, seconds=100.0) -> VideoPart:
        """A finished video that nobody has checked. The file holds the numbers 0 to 255, four times."""
        from django.conf import settings

        topic = topic or self.topic
        video = videos.request_video(topic)
        job = videos.lease(self.worker)
        assert job.video == video
        name = f"videos/{video.id}/x.mp4"
        (settings.MEDIA_ROOT / name).parent.mkdir(parents=True)
        (settings.MEDIA_ROOT / name).write_bytes(bytes(range(256)) * 4)
        part = VideoPart.objects.create(video=video, number=1, file=name, sha256="0", seconds=seconds)
        videos.finished(job, stand_in=True, model_versions="", notes="")
        return VideoPart.objects.select_related("video").get(pk=part.pk)

    def published(self, topic=None, days_ago=40) -> VideoPart:
        topic = topic or self.topic
        part = self.video(topic)
        videos.review(topic, part.video, self.teacher, True)
        Topic.objects.filter(pk=topic.pk).update(published_at=timezone.now() - timedelta(days=days_ago))
        topic.refresh_from_db()
        return VideoPart.objects.select_related("video").get(pk=part.pk)

    def quiz(self, closes_in=1, module=0) -> Assessment:
        now = timezone.now()
        quiz = Assessment.objects.create(
            group=self.group, module=self.modules[module], title="Quiz", assigned=True, opens_at=now - timedelta(days=9),
            closes_at=now + timedelta(days=closes_in),
        )  # fmt: skip
        for kind, text, options, answer, value in (
            ("choice", "Pick", ["one", "two"], "two", 2), ("number", "How many?", [], "9.8", 3), ("written", "Why?", [], "", 5),
        ):  # fmt: skip
            question = Question.objects.create(
                topic=self.topic, kind=kind, text=text, options=options, answer=answer, state="approved"
            )
            AssessmentItem.objects.create(assessment=quiz, question=question, marks=value)
        return quiz

    def activity(self, due_in=5, module=0) -> Activity:
        item = Activity.objects.create(
            group=self.group, module=self.modules[module], title="Project", brief="Do it", assigned=True,
            due_at=end_of(self.today + timedelta(days=due_in)),
        )  # fmt: skip
        RubricRow.objects.create(activity=item, text="Complete", max_marks=Decimal(10))
        return item


@pytest.fixture
def school(db):
    return School()
