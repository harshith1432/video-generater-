"""What waits for a teacher."""

from django.db.models import Count, Exists, OuterRef

from campus import videos
from campus.access import classes_of, courses_of
from campus.models import Answer, MarkEntry, MarkQuestion, Question, Submission, Topic, User


def unmarked_submissions(groups):
    marked = MarkEntry.objects.filter(enrolment=OuterRef("enrolment"), activity=OuterRef("activity"))
    newer = Submission.objects.filter(
        enrolment=OuterRef("enrolment"), activity=OuterRef("activity"), version__gt=OuterRef("version")
    )  # fmt: skip
    return Submission.objects.filter(~Exists(marked), ~Exists(newer), activity__group__in=groups, enrolment__active=True)


def inbox(user: User) -> dict:
    groups = classes_of(user)
    topics = Topic.objects.filter(module__course__in=courses_of(user))
    drafts = (
        Question.objects.filter(topic__in=topics, state="draft").values("topic_id", "topic__title", "topic__module__course__code")
        .annotate(number=Count("id")).order_by("topic__module__course__code", "topic__title")
    )  # fmt: skip
    return {
        "videos": videos.waiting_for_review(topics),
        "drafts": list(drafts),
        "submissions": list(
            unmarked_submissions(groups).select_related("activity__group__course", "enrolment__student").order_by("handed_in_at")
        ),
        "answers": list(
            Answer.objects.filter(marks__isnull=True, attempt__handed_in_at__isnull=False, item__assessment__group__in=groups)
            .values("item__assessment_id", "item__assessment__title", "item__assessment__group__course__code")
            .annotate(number=Count("id")).order_by("item__assessment__title")
        ),
        "questions": list(
            MarkQuestion.objects.filter(answered_at=None, entry__enrolment__group__in=groups)
            .select_related("entry__enrolment__student", "entry__enrolment__group__course", "entry__assessment", "entry__activity")
        ),
    }  # fmt: skip
