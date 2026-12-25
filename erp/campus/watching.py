"""How much of a video a student has seen.

The player reports each stretch it played. Only different seconds count, so playing one part ten times counts once.
A student can't see more video than time has passed (at the fastest speed), so made-up reports give almost nothing.
"""

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from campus.models import Enrolment, VideoPart, WatchEvent, WatchSummary

REPORT_EVERY = 10  # seconds between two reports of the player
SLACK = 3


def join(ranges: list[list[float]]) -> list[list[float]]:
    joined: list[list[float]] = []
    for start, end in sorted(ranges):
        if joined and start <= joined[-1][1] + 0.5:
            joined[-1][1] = max(joined[-1][1], end)
        else:
            joined.append([start, end])
    return joined


@transaction.atomic
def record(enrolment: Enrolment, part: VideoPart, start: float, end: float) -> WatchSummary:
    Enrolment.objects.select_for_update().get(pk=enrolment.pk)  # two open tabs wait for each other
    now = timezone.now()
    # The clock is shared by everything this person watches, in all classes.
    last = (
        WatchEvent.objects.filter(enrolment__student=enrolment.student_id, at__gte=now - timedelta(minutes=5))
        .order_by("-at")
        .first()
    )
    passed = (now - last.at).total_seconds() if last else REPORT_EVERY
    start = max(start, 0.0)
    end = min(end, part.seconds, start + min(passed, 3 * REPORT_EVERY) * settings.FASTEST_SPEED + SLACK)
    summary, _ = WatchSummary.objects.get_or_create(enrolment=enrolment, part=part)
    if end > start:
        WatchEvent.objects.create(enrolment=enrolment, part=part, from_s=start, to_s=end, at=now)
        summary.ranges = join([*summary.ranges, [start, end]])
        summary.seconds = sum(b - a for a, b in summary.ranges)
        if not summary.finished_at and summary.seconds >= settings.SEEN_IS_FULL * part.seconds:
            summary.finished_at = now
        summary.save()
    return summary
