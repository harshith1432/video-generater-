"""The queue between topics and the video maker, and the teacher's approval."""

import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from campus.access import note
from campus.models import Topic, User, Video, VideoJob, VideoReview, Worker

State = VideoJob.State


def request_video(topic: Topic, priority: int = 0) -> Video:
    """Puts the topic's text in the queue, unless a video of exactly this text exists or is on its way."""
    if not topic.lesson_text.strip():
        raise ValueError("Write the lesson text first. The video is made from it.")
    video, _ = Video.objects.get_or_create(
        key=topic.video_key,
        defaults=dict(
            text=topic.lesson_text, title=topic.title, language=topic.module.course.language, voice=settings.VIDEO_VOICE
        ),
    )
    job, new = VideoJob.objects.get_or_create(video=video, defaults={"priority": priority})
    if not new and job.state == State.FAILED:
        VideoJob.objects.filter(pk=job.pk).update(state=State.QUEUED, attempts=0, error="", step="", not_before=timezone.now())
    return video


def request_many(topics) -> int:
    """The same for thousands of topics at once."""
    now = timezone.now()
    wanted = {}
    for topic in topics:
        if topic.lesson_text.strip():
            wanted[topic.video_key] = Video(
                key=topic.video_key, text=topic.lesson_text, title=topic.title, language=topic.module.course.language,
                voice=settings.VIDEO_VOICE,
            )  # fmt: skip
    with transaction.atomic():
        Video.objects.bulk_create(wanted.values(), ignore_conflicts=True, batch_size=500)
        keys, count = list(wanted), 0
        for start in range(0, len(keys), 500):
            ids = Video.objects.filter(key__in=keys[start : start + 500], job__isnull=True).values_list("id", flat=True)
            jobs = [VideoJob(video_id=pk, priority=-1, not_before=now) for pk in ids]
            count += len(VideoJob.objects.bulk_create(jobs, ignore_conflicts=True))
    return count


def current_video(topic: Topic) -> Video | None:
    """The video of the text as it is now, whether finished or not."""
    if not topic.lesson_text.strip():
        return None
    return Video.objects.filter(key=topic.video_key).select_related("job").prefetch_related("parts").first()


def return_lost_jobs() -> None:
    now = timezone.now()
    lost = VideoJob.objects.filter(state=State.RUNNING, lease_until__lt=now)
    lost.filter(attempts__gte=settings.JOB_ATTEMPTS).update(
        state=State.FAILED, lease="", error="The video PC stopped answering several times while it worked on this video."
    )
    lost.update(state=State.QUEUED, lease="", step="The video PC stopped answering, so this waits again")


@transaction.atomic
def lease(worker: Worker) -> VideoJob | None:
    return_lost_jobs()
    now = timezone.now()
    waiting = VideoJob.objects.filter(state=State.QUEUED, not_before__lte=now).order_by("-priority", "id")
    job = waiting.select_for_update(skip_locked=True, of=("self",)).select_related("video").first()
    if not job:
        return None
    job.state, job.leased_by, job.lease = State.RUNNING, worker, secrets.token_urlsafe(32)
    job.lease_until = now + timedelta(minutes=settings.LEASE_MINUTES)
    job.attempts += 1
    job.step, job.error = "Starting", ""
    job.save()
    return job


def leased(job_id: int, lease: str, worker: Worker) -> VideoJob | None:
    if not lease:
        return None
    return VideoJob.objects.filter(pk=job_id, state=State.RUNNING, lease=lease, leased_by=worker).select_related("video").first()


def failed(job: VideoJob, error: str, *, later: bool, final: bool = False) -> None:
    """`later`: nothing is wrong with the text, the PC was only busy. `final`: trying again can't help."""
    job.lease, job.error = "", error[:2000]
    if later:
        job.attempts -= 1
        job.state, job.not_before = State.QUEUED, timezone.now() + timedelta(minutes=10)
        job.step = "The video PC is busy, so this waits 10 minutes"
    elif final or job.attempts >= settings.JOB_ATTEMPTS:
        job.state, job.step = State.FAILED, ""
    else:
        job.state, job.not_before = State.QUEUED, timezone.now() + timedelta(minutes=1)
        job.step = "Something went wrong, so this is tried again"
    job.save()


def finished(job: VideoJob, *, stand_in: bool, model_versions: str, notes: str) -> None:
    from campus.questions import draft_for

    with transaction.atomic():
        video = job.video
        video.stand_in, video.model_versions, video.notes, video.made_at = (
            stand_in,
            model_versions[:200],
            notes[:5000],
            timezone.now(),
        )
        video.save()
        job.state, job.step, job.lease = State.MADE, "", ""
        job.save()
    for topic in Topic.objects.filter(lesson_text=video.text, title=video.title).select_related("module__course"):
        if topic.video_key == video.key and not topic.questions.exists():
            draft_for(topic)


@transaction.atomic
def review(topic: Topic, video: Video, teacher: User, approve: bool, text: str = "") -> None:
    """Approves exactly this video with exactly this text, or sends it back to be made again."""
    topic = Topic.objects.select_for_update().select_related("module__course").get(pk=topic.pk)
    if topic.video_key != video.key or video.made_at is None:
        raise ValueError("The lesson text has changed since this page was opened. Look at the new video first.")
    if not approve and not text.strip():
        raise ValueError("Say what is wrong with the video.")
    decision = VideoReview.Decision.APPROVED if approve else VideoReview.Decision.SENT_BACK
    VideoReview.objects.create(topic=topic, video=video, teacher=teacher, decision=decision, note=text.strip())
    if approve:
        topic.video, topic.published_text = video, topic.lesson_text
        topic.published_at = topic.published_at or timezone.now()
    else:
        topic.take += 1
    topic.save()
    note(teacher, f"video {decision}", topic, video=video.id, note=text.strip())
    if not approve:
        request_video(topic, priority=1)


def waiting_for_review(topics) -> list[Topic]:
    """Topics whose newest video is finished and has not been looked at."""
    rows = list(topics.exclude(lesson_text="").select_related("module__course"))
    keys = {topic.video_key: topic for topic in rows}
    names, made = list(keys), {}
    for start in range(0, len(names), 500):
        made |= Video.objects.filter(made_at__isnull=False, key__in=names[start : start + 500]).in_bulk(field_name="key")
    return [topic for topic in rows if topic.video_key in made and made[topic.video_key].id != topic.video_id]
