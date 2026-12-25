"""What a video PC talks to. It gets lesson texts only, never anything about a student."""

import hashlib
import json
import math
import re
import uuid
from datetime import timedelta

from django.conf import settings
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from campus import videos
from campus.models import VideoPart, Worker


def for_workers(view):
    @csrf_exempt  # a key in the header, no cookies
    @require_POST
    def checked(request: HttpRequest, job: int | None = None, **more):
        kind, _, token = request.headers.get("Authorization", "").partition(" ")
        worker = Worker.objects.filter(token_hash=Worker.hash(token), active=True).first() if kind == "Bearer" and token else None
        if not worker:
            return JsonResponse({"error": "This key is not known"}, status=401)
        Worker.objects.filter(pk=worker.pk).update(last_seen=timezone.now())
        if job is None:
            return view(request, worker)
        found = videos.leased(job, request.headers.get("X-Lease", ""), worker)
        if not found:
            return JsonResponse({"error": "This job belongs to someone else now"}, status=409)
        return view(request, found, **more)

    return checked


def data_of(request) -> dict:
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


@for_workers
def lease(request, worker):
    job = videos.lease(worker)
    if not job:
        return JsonResponse({"job": None})
    video = job.video
    return JsonResponse(
        {
            "job": job.id, "lease": job.lease, "title": video.title, "lesson_text": video.text, "language": video.language,
            "voice": video.voice, "key": video.key, "heartbeat_seconds": 30,
        }
    )  # fmt: skip


@for_workers
def heartbeat(request, job):
    job.lease_until = timezone.now() + timedelta(minutes=settings.LEASE_MINUTES)
    job.step = str(data_of(request).get("step", ""))[:300] or job.step
    job.save(update_fields=["lease_until", "step"])
    return JsonResponse({"ok": True})


@for_workers
def part(request, job, number):
    """The file itself is the body, so that a big video never has to fit in memory."""
    try:
        seconds = float(request.headers.get("X-Seconds", ""))
    except ValueError:
        seconds = 0
    if not 1 <= number <= 50 or not math.isfinite(seconds) or not 0.1 <= seconds <= 4 * 3600:
        return JsonResponse({"error": "The number or the length of this part is wrong"}, status=400)
    name = f"videos/{job.video_id}/{uuid.uuid4().hex}.mp4"
    file = settings.MEDIA_ROOT / name
    file.parent.mkdir(parents=True, exist_ok=True)
    digest, size, first = hashlib.sha256(), 0, b""
    try:
        with file.open("wb") as out:
            while chunk := request.read(1024 * 1024):
                first = first or chunk[:12]
                size += len(chunk)
                if size > settings.LARGEST_VIDEO:
                    raise ValueError("This video is too big")
                digest.update(chunk)
                out.write(chunk)
        if first[4:8] != b"ftyp":
            raise ValueError("This is not an .mp4 file")
        if (
            not re.fullmatch("[0-9a-f]{64}", request.headers.get("X-Sha256", ""))
            or digest.hexdigest() != request.headers["X-Sha256"]
        ):
            raise ValueError("The file did not arrive complete")
    except (ValueError, OSError) as problem:
        file.unlink(missing_ok=True)
        return JsonResponse({"error": str(problem)}, status=400)
    old = VideoPart.objects.filter(video=job.video, number=number).first()
    VideoPart.objects.update_or_create(
        video=job.video, number=number, defaults={"file": name, "sha256": digest.hexdigest(), "seconds": seconds}
    )
    if old:
        (settings.MEDIA_ROOT / old.file).unlink(missing_ok=True)
    return JsonResponse({"ok": True})


@for_workers
def result(request, job):
    data = data_of(request)
    numbers = list(job.video.parts.values_list("number", flat=True))
    count = data.get("parts")
    if not isinstance(count, int) or count < 1 or not set(range(1, count + 1)) <= set(numbers):
        return JsonResponse({"error": "Not all parts of the video have arrived"}, status=400)
    job.video.parts.filter(number__gt=count).delete()  # left from an earlier try
    videos.finished(
        job, stand_in=data.get("stand_in") is True, model_versions=str(data.get("models", "")), notes=str(data.get("notes", ""))
    )
    return JsonResponse({"ok": True})


@for_workers
def fail(request, job):
    data = data_of(request)
    videos.failed(job, str(data.get("error", "No message")), later=data.get("later") is True, final=data.get("final") is True)
    return JsonResponse({"ok": True})
