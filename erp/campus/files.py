"""Handed-in files and videos. They are never public: each one is sent by a page that checked who asks."""

import hashlib
import re
import uuid
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse

from campus.models import SubmissionFile

BLOCK = 256 * 1024


def check(uploads) -> None:
    if len(uploads) > 10:
        raise ValueError("Hand in at most 10 files.")
    for upload in uploads:
        if Path(upload.name).suffix.lower().lstrip(".") not in settings.HAND_IN_TYPES:
            raise ValueError(f"“{upload.name}” can't be handed in. These types can: {', '.join(settings.HAND_IN_TYPES)}.")
        if upload.size > settings.LARGEST_FILE:
            raise ValueError(f"“{upload.name}” is bigger than {settings.LARGEST_FILE // 1024**2} MB.")
        if not upload.size:
            raise ValueError(f"“{upload.name}” is empty.")


def keep(submission, upload) -> SubmissionFile:
    name = f"submissions/{submission.activity_id}/{uuid.uuid4().hex}"  # the student's own name never becomes a path
    target = settings.MEDIA_ROOT / name
    target.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with target.open("wb") as out:
        for chunk in upload.chunks():
            digest.update(chunk)
            out.write(chunk)
    return SubmissionFile.objects.create(
        submission=submission, name=Path(upload.name).name[-200:], path=name, sha256=digest.hexdigest(), size=upload.size
    )


def download(file: SubmissionFile) -> FileResponse:
    """Always as a download, so that a handed-in page can never run inside this site."""
    try:
        opened = (settings.MEDIA_ROOT / file.path).open("rb")
    except FileNotFoundError:
        raise Http404 from None
    return FileResponse(opened, as_attachment=True, filename=file.name, content_type="application/octet-stream")


def play(request, name: str) -> HttpResponse:
    """Sends the part of a video the player asks for, so that students can jump to any place."""
    path = settings.MEDIA_ROOT / name
    if not path.is_file():
        raise Http404
    size = path.stat().st_size
    start, end, status = 0, size - 1, 200
    if asked := re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("Range", "")):
        first, last = asked.groups()
        if first:
            start, end = int(first), min(int(last), size - 1) if last else size - 1
        elif last:
            start = max(size - int(last), 0)
        if start > end or start >= size:
            return HttpResponse(status=416, headers={"Content-Range": f"bytes */{size}"})
        status = 206

    def blocks():
        with path.open("rb") as file:
            file.seek(start)
            left = end - start + 1
            while left > 0 and (block := file.read(min(BLOCK, left))):
                left -= len(block)
                yield block

    response = StreamingHttpResponse(blocks(), status=status, content_type="video/mp4")
    response["Accept-Ranges"] = "bytes"
    response["Content-Length"] = end - start + 1
    response["Cache-Control"] = "private, max-age=3600"
    if status == 206:
        response["Content-Range"] = f"bytes {start}-{end}/{size}"
    return response
