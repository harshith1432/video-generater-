import hashlib
import json
from datetime import timedelta

import pytest
from conftest import TEXT, signed_in
from django.test import Client
from django.utils import timezone

from campus import videos
from campus.models import Course, Module, Topic, Video, VideoJob, Worker

FILE = b"\0\0\0\x18ftypmp42" + b"x" * 5000


def ask(key, path, data=None, lease="", **headers):
    body, kind = (data, "video/mp4") if isinstance(data, bytes) else (json.dumps(data or {}), "application/json")
    return Client().post(
        f"/worker/{path}", body, content_type=kind, headers={"Authorization": f"Bearer {key}", "X-Lease": lease, **headers}
    )


def send(key, job, content=FILE, number=1, sha=None):
    sha = sha or hashlib.sha256(content).hexdigest()
    return ask(key, f"jobs/{job['job']}/parts/{number}", content, job["lease"], **{"X-Sha256": sha, "X-Seconds": "30.5"})


def test_a_worker_makes_a_video_and_the_teacher_approves_it(school):
    signed_in(school.teacher).post(f"/topics/{school.topic.pk}/video/")
    job = ask(school.key, "lease").json()
    assert job["lesson_text"] == TEXT and "student" not in json.dumps(job)
    assert ask(school.key, f"jobs/{job['job']}/heartbeat", {"step": "Drawing"}, job["lease"]).status_code == 200
    assert VideoJob.objects.get().step == "Drawing"
    assert ask(school.key, f"jobs/{job['job']}/result", {"parts": 1}, job["lease"]).status_code == 400
    assert send(school.key, job).status_code == 200
    assert ask(school.key, f"jobs/{job['job']}/result", {"parts": 1, "stand_in": True}, job["lease"]).status_code == 200
    school.topic.refresh_from_db()
    assert school.topic.video is None and school.topic.questions.filter(state="draft").count() > 1
    video = Video.objects.get()
    signed_in(school.teacher).post(f"/topics/{school.topic.pk}/review/{video.pk}/", {"decision": "approve"})
    school.topic.refresh_from_db()
    assert school.topic.video == video and school.topic.published_text == TEXT
    assert ask(school.key, "lease").json() == {"job": None}


def test_wrong_keys_and_broken_files_are_refused(school):
    videos.request_video(school.topic)
    assert ask("wrong", "lease").status_code == 401
    assert Client().post("/worker/lease").status_code == 401
    job = ask(school.key, "lease").json()
    assert send(school.key, job, b"not a video at all").status_code == 400
    assert send(school.key, job, sha="0" * 64).status_code == 400
    _, other = Worker.new("other")
    assert send(other, job).status_code == 409
    Worker.objects.filter(name="test").update(active=False)
    assert send(school.key, job).status_code == 401


def test_a_stopped_worker_gives_its_job_back(school):
    videos.request_video(school.topic)
    old = ask(school.key, "lease").json()
    assert ask(school.key, "lease").json()["job"] is None
    VideoJob.objects.update(lease_until=timezone.now() - timedelta(seconds=1))
    new = ask(school.key, "lease").json()
    assert new["job"] == old["job"] and new["lease"] != old["lease"]
    assert send(school.key, old).status_code == 409
    assert send(school.key, new).status_code == 200


def test_a_job_that_keeps_failing_stops(school):
    videos.request_video(school.topic)
    for number in range(3):
        VideoJob.objects.update(not_before=timezone.now())
        job = ask(school.key, "lease").json()
        ask(school.key, f"jobs/{job['job']}/fail", {"error": f"problem {number}"}, job["lease"])
    job = VideoJob.objects.get()
    assert job.state == "failed" and job.error == "problem 2"
    signed_in(school.admin).post("/video-queue/")
    assert VideoJob.objects.get().state == "queued"


def test_a_busy_graphics_card_only_waits(school):
    videos.request_video(school.topic)
    for _ in range(5):
        VideoJob.objects.update(not_before=timezone.now())
        job = ask(school.key, "lease").json()
        ask(school.key, f"jobs/{job['job']}/fail", {"error": "busy", "later": True}, job["lease"])
    job = VideoJob.objects.get()
    assert job.state == "queued" and job.attempts == 0 and job.not_before > timezone.now()


def test_changing_the_text_cancels_the_approval_but_students_keep_the_approved_lesson(school):
    part = school.published()
    page = f"/topics/{school.topic.pk}/"
    signed_in(school.teacher).post(page, {"title": "Straw", "lesson_text": TEXT + " One more sentence.", "make": "1"})
    assert videos.current_video(Topic.objects.get(pk=school.topic.pk)) != part.video
    shown = signed_in(school.asha).get(f"/classes/{school.group.pk}/topics/{school.topic.pk}/").content.decode()
    assert "One more sentence" not in shown and f"/video-files/{part.pk}.mp4" in shown
    with pytest.raises(ValueError, match="has changed"):
        videos.review(Topic.objects.get(pk=school.topic.pk), part.video, school.teacher, True)


def test_a_video_that_is_sent_back_is_made_again(school):
    part = school.video()
    with pytest.raises(ValueError, match="what is wrong"):
        videos.review(school.topic, part.video, school.teacher, False)
    videos.review(school.topic, part.video, school.teacher, False, "The straw is on the wrong side")
    topic = Topic.objects.get()
    assert videos.current_video(topic).job.state == "queued" and videos.current_video(topic) != part.video
    assert videos.waiting_for_review(Topic.objects.all()) == []


def test_two_courses_with_the_same_lesson_share_the_video(school):
    other = Module.objects.create(course=Course.objects.create(code="SCI", title="Science"), position=1, title="Light")
    twin = Topic.objects.create(module=other, position=1, title="Straw", lesson_text=TEXT)
    assert videos.request_video(school.topic) == videos.request_video(twin)
    assert videos.request_many(Topic.objects.select_related("module__course")) == 0
    assert VideoJob.objects.count() == 1


def test_the_player_can_jump_to_any_place(school):
    part = school.published()
    client, url = signed_in(school.asha), f"/video-files/{part.pk}.mp4"
    for asked, status, first, length in (("bytes=10-19", 206, 10, 10), ("bytes=1000-", 206, 232, 24), ("bytes=-4", 206, 252, 4)):
        answer = client.get(url, headers={"Range": asked})
        body = b"".join(answer.streaming_content)
        assert (answer.status_code, body[0], len(body)) == (status, first, length)
    assert client.get(url, headers={"Range": "bytes=5000-"}).status_code == 416
    assert len(b"".join(client.get(url).streaming_content)) == 1024
