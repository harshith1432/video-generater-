from datetime import timedelta

import pytest
from conftest import signed_in
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import get_resolver

from campus.models import SubmissionFile, User


def test_every_page_needs_someone_signed_in(school):
    for pattern in get_resolver().url_patterns:
        if pattern.name in ("login", "demo_login") or str(pattern.pattern).startswith("worker/"):
            continue
        route = str(pattern.pattern)
        for kind in ("int", "slug"):
            while f"<{kind}:" in route:
                start = route.index(f"<{kind}:")
                route = route[:start] + "1" + route[route.index(">", start) + 1 :]
        for method in ("get", "post"):
            answer = getattr(Client(), method)(f"/{route}")
            assert answer.status_code == 302 and "/sign-in/" in answer.url, route


def test_nobody_reaches_another_class(school):
    part, quiz, item = school.published(), school.quiz(), school.activity()
    group, topic = school.group.pk, school.topic.pk
    teaching = [
        f"/courses/{school.course.pk}/", f"/topics/{topic}/", f"/classes/{group}/", f"/classes/{group}/marks/", f"/classes/{group}/marks.csv",
        f"/classes/{group}/students/", f"/marks/{school.a.pk}/", f"/tests/{quiz.pk}/", f"/activities/{item.pk}/",
        f"/classes/{group}/quizzes/new/", f"/classes/{group}/activities/new/", f"/classes/{group}/topics/{topic}/credit/",
    ]  # fmt: skip
    learning = [
        f"/classes/{group}/topics/{topic}/",
        f"/tests/{quiz.pk}/take/",
        f"/activities/{item.pk}/hand-in/",
        f"/marks/{school.a.pk}/",
    ]
    video = f"/video-files/{part.pk}.mp4"
    for url in [*teaching, video]:
        assert signed_in(school.teacher).get(url).status_code == 200, url
        assert signed_in(school.stranger).get(url).status_code in (403, 404), url
    for url in [*learning, video]:
        assert signed_in(school.asha).get(url).status_code == 200, url
        assert signed_in(school.outsider).get(url).status_code in (403, 404), url
    for url in teaching:
        if url not in (f"/classes/{group}/", f"/marks/{school.a.pk}/"):
            assert signed_in(school.asha).get(url).status_code in (403, 404), url
    assert signed_in(school.bilal).get(f"/marks/{school.a.pk}/").status_code == 404
    for url in ("/people/", "/import/", "/video-queue/", f"/courses/{school.course.pk}/classes/"):
        assert signed_in(school.teacher).get(url).status_code == 403
        assert signed_in(school.admin).get(url).status_code == 200


def test_students_cannot_send_teacher_forms(school):
    quiz, client = school.quiz(-1), signed_in(school.asha)
    for url in (
        f"/tests/{quiz.pk}/publish/", f"/classes/{school.group.pk}/release/", f"/topics/{school.topic.pk}/video/",
        f"/topics/{school.topic.pk}/questions/", f"/classes/{school.group.pk}/weights/",
    ):  # fmt: skip
        assert client.post(url).status_code == 403, url


def test_a_student_who_was_taken_out_sees_nothing(school):
    school.a.active = False
    school.a.save()
    assert signed_in(school.asha).get(f"/classes/{school.group.pk}/").status_code == 404
    assert signed_in(school.asha).get(f"/marks/{school.a.pk}/").status_code == 404


def test_a_video_is_hidden_until_approved_and_until_its_module_opens(school):
    part = school.video()
    url = f"/video-files/{part.pk}.mp4"
    assert signed_in(school.asha).get(url).status_code == 403
    assert signed_in(school.teacher).get(url).status_code == 200
    later = school.modules[1]
    school.topic.module, school.topic.video = later, part.video
    school.topic.save()
    school.group.plans.filter(module=later).update(opens_on=school.today + timedelta(days=1))
    assert signed_in(school.asha).get(url).status_code == 403


def test_handed_in_files_are_private_and_never_open_in_the_page(school):
    item = school.activity()
    upload = SimpleUploadedFile("../../notes.txt", b"<script>alert(1)</script>", "text/html")
    signed_in(school.asha).post(f"/activities/{item.pk}/hand-in/", {"files": upload})
    file = SubmissionFile.objects.get()
    assert file.name == "notes.txt" and "notes" not in file.path
    url = f"/submissions/files/{file.pk}/"
    for reader in (school.asha, school.teacher):
        answer = signed_in(reader).get(url)
        assert answer.status_code == 200 and answer["Content-Disposition"].startswith("attachment")
        assert answer["Content-Type"] == "application/octet-stream" and answer["X-Content-Type-Options"] == "nosniff"
        assert b"".join(answer.streaming_content) == b"<script>alert(1)</script>"
    for other in (school.bilal, school.stranger, school.outsider):
        assert signed_in(other).get(url).status_code == 404


@pytest.mark.parametrize("name,content", [("run.exe", b"x"), ("page.html", b"x"), ("empty.pdf", b"")])
def test_unwanted_files_are_refused(school, name, content):
    item = school.activity()
    signed_in(school.asha).post(f"/activities/{item.pk}/hand-in/", {"files": SimpleUploadedFile(name, content)})
    assert not SubmissionFile.objects.exists() and not item.submissions.exists()


def test_sign_in_stops_after_many_wrong_tries(school):
    client = Client()
    for _ in range(10):
        assert client.post("/sign-in/", {"username": "asha", "password": "wrong"}).status_code == 200
    assert client.post("/sign-in/", {"username": "asha", "password": "a long enough word"}).status_code == 429
    assert client.post("/sign-in/", {"username": "bilal", "password": "a long enough word"}).status_code == 302


def test_sign_in_never_leads_to_another_site(school):
    data = {"username": "asha", "password": "a long enough word", "next": "https://evil.example/"}
    assert Client().post("/sign-in/", data).url == "/"


def test_first_password_must_be_changed(school):
    client = signed_in(school.admin)
    client.post("/people/", {"name": "New Person", "username": "new", "role": "student"})
    new = User.objects.get(username="new")
    client = signed_in(new)
    assert client.get("/").url == "/password/"
    client.post("/password/", {"new_password1": "seven green kites", "new_password2": "seven green kites"})
    assert client.get("/").status_code == 200


def test_the_demo_door_is_closed_in_the_real_site(school):
    assert Client().post("/sign-in/demo/", {"person": school.admin.pk}).status_code == 404


def test_forms_need_a_token_of_this_site(school):
    client = Client(enforce_csrf_checks=True)
    client.force_login(school.teacher)
    assert client.post(f"/topics/{school.topic.pk}/video/").status_code == 403


def test_pages_load_only_from_this_site(school):
    answer = signed_in(school.asha).get("/")
    assert "default-src 'self'" in answer["Content-Security-Policy"] and answer["X-Frame-Options"] == "DENY"
    assert "no-store" in answer["Cache-Control"]
