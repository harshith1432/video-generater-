from datetime import timedelta
from decimal import Decimal

import pytest
from conftest import signed_in
from django.utils import timezone

from campus import marks, watching
from campus.models import (
    Assessment,
    FinalMark,
    MarkEntry,
    ModulePlan,
    StudyCredit,
    Submission,
    Topic,
    WatchEvent,
    WatchSummary,
)  # fmt: skip


def result(school, person=None):
    school.group.refresh_from_db()
    person = person or school.a
    return marks.class_marks(school.group)[person.id]


def watch(enrolment, part, seconds, finished=None):
    WatchSummary.objects.create(enrolment=enrolment, part=part, ranges=[[0, seconds]], seconds=seconds, finished_at=finished)


def test_ranges_join():
    assert watching.join([[10, 20], [0, 5], [15, 30], [30.3, 31]]) == [[0, 5], [10, 31]]


def test_each_second_counts_once_and_time_can_not_be_invented(school):
    part = school.published()
    watching.record(school.a, part, 0, 10)
    WatchEvent.objects.update(at=timezone.now() - timedelta(seconds=10))
    assert watching.record(school.a, part, 0, 10).seconds == 10  # the same seconds again
    row = watching.record(school.a, part, 10, 100)  # the whole rest at once, right after the last report
    assert row.seconds < 15 and row.finished_at is None
    WatchEvent.objects.update(at=timezone.now() - timedelta(seconds=10))
    assert watching.record(school.a, part, 50, 100).seconds < 40


def test_a_video_is_finished_at_90_percent(school):
    part, now = school.published(), timezone.now()
    for second in range(0, 91, 10):
        WatchEvent.objects.update(at=now - timedelta(seconds=60))
        row = watching.record(school.a, part, second, min(second + 10, 91))
    assert row.finished_at


def test_nothing_counts_before_it_is_due(school):
    ModulePlan.objects.update(due_on=school.today + timedelta(days=3))
    school.published()
    school.activity()
    row = result(school)
    assert row.possible == 0 and row.total == 0


def test_watching_is_70_percent_how_much_and_30_percent_in_time(school):
    part = school.published()  # the first module was due yesterday
    due = marks.end_of(school.group.plans.first().due_on)
    assert result(school).parts[0].marks == 0
    watch(school.a, part, 95, due - timedelta(days=2))
    watch(school.b, part, 95, due + timedelta(hours=5))
    assert result(school).parts[0].marks == 10
    assert result(school, school.b).parts[0].marks == 7


def test_half_a_video_gives_half_of_the_first_part(school):
    watch(school.a, school.published(), 50)
    assert result(school).parts[0].marks == Decimal("3.5")


def test_a_topic_that_is_published_late_gives_a_week(school):
    part = school.published(days_ago=2)
    assert result(school).parts[0].marks is None
    watch(school.a, part, 95, timezone.now())
    assert result(school).parts[0].marks == 10


def test_another_way_of_studying_counts_in_full(school):
    school.published()
    StudyCredit.objects.create(
        enrolment=school.a, topic=school.topic, reason="Read the text, oral check", given_by=school.teacher
    )
    assert result(school).parts[0].marks == 10


def test_what_was_seen_still_counts_after_a_new_video(school):
    watch(school.a, school.published(), 95, timezone.now() - timedelta(days=20))
    Topic.objects.filter(pk=school.topic.pk).update(lesson_text=school.topic.lesson_text + " More words about the light.")
    school.topic.refresh_from_db()
    school.published()
    assert result(school).parts[0].marks == 10


def test_a_quiz_from_start_to_marks(school):
    quiz = school.quiz()
    student, teacher = signed_in(school.asha), signed_in(school.teacher)
    items = list(quiz.items.all())
    page = f"/tests/{quiz.pk}/take/"
    answers = {f"item_{items[0].pk}": "two", f"item_{items[1].pk}": "9,81".replace(",", "."), f"item_{items[2].pk}": "Because"}
    student.post(page, answers)
    assert not quiz.attempts.exists()  # it must be started first
    student.post(page, {"do": "start"})
    student.post(page, answers)
    student.post(page, {f"item_{items[0].pk}": "one"})  # a second try changes nothing
    given = list(quiz.attempts.get().answers.values_list("marks", flat=True))
    assert given == [2, 3, None]
    teacher.post(f"/tests/{quiz.pk}/publish/")
    assert not MarkEntry.objects.exists()  # still open
    Assessment.objects.update(closes_at=timezone.now() - timedelta(hours=1))
    teacher.post(f"/tests/{quiz.pk}/publish/")
    assert not MarkEntry.objects.exists()  # the written answer has no marks
    written = quiz.attempts.get().answers.get(marks=None)
    teacher.post(f"/answers/{written.pk}/", {"marks": "6"})
    written.refresh_from_db()
    assert written.marks is None  # more than the question gives
    teacher.post(f"/answers/{written.pk}/", {"marks": "4"})
    teacher.post(f"/tests/{quiz.pk}/publish/")
    teacher.post(f"/tests/{quiz.pk}/publish/")
    assert MarkEntry.objects.count() == 2
    assert result(school).parts[1].marks == 45  # 9 of 10
    assert result(school, school.b).parts[1].marks == 0
    assert "Right answer" in student.get(page).content.decode()


def test_the_right_answers_are_not_in_the_page_before(school):
    quiz = school.quiz()
    student = signed_in(school.asha)
    student.post(f"/tests/{quiz.pk}/take/", {"do": "start"})
    page = student.get(f"/tests/{quiz.pk}/take/").content.decode()
    assert "How many?" in page and "9.8" not in page and "Right answer" not in page


def test_an_activity_on_time_late_and_missing(school):
    item = school.activity(due_in=-1)
    assert result(school).parts[2].marks == 0  # nothing handed in
    signed_in(school.asha).post(f"/activities/{item.pk}/hand-in/", {"text": "My work"})
    work = Submission.objects.get()
    assert work.late and result(school).parts[2].marks is None  # waits for the teacher
    row = item.rubric.get()
    teacher = signed_in(school.teacher)
    teacher.post(f"/submissions/{work.pk}/", {f"row_{row.pk}": "11"})
    assert not MarkEntry.objects.exists()
    teacher.post(f"/submissions/{work.pk}/", {f"row_{row.pk}": "8"})
    assert result(school).parts[2].marks == 16  # 8 of 10, half because late, of 40
    signed_in(school.asha).post(f"/activities/{item.pk}/hand-in/", {"text": "Another"})
    assert Submission.objects.count() == 1


def test_more_time_makes_late_work_punctual(school):
    item = school.activity(due_in=-1)
    signed_in(school.asha).post(f"/activities/{item.pk}/hand-in/", {"text": "My work"})
    until = (timezone.localtime() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
    signed_in(school.teacher).post(f"/activities/{item.pk}/extend/{school.a.pk}/", {"due_at": until, "reason": "Ill"})
    assert not Submission.objects.get().late


def test_every_module_counts_the_same(school):
    small = Assessment.objects.create(
        group=school.group, module=school.modules[0], kind="classwork", title="Small", assigned=True
    )
    big = Assessment.objects.create(group=school.group, module=school.modules[1], kind="classwork", title="Big", assigned=True)
    marks.give(school.a, school.teacher, Decimal(5), Decimal(5), assessment=small)
    marks.give(school.a, school.teacher, Decimal(0), Decimal(100), assessment=big)
    assert result(school).parts[1].marks == 25


def test_the_ledger_only_grows(school):
    item = Assessment.objects.create(group=school.group, module=school.modules[0], kind="classwork", title="Oral", assigned=True)
    entry = marks.give(school.a, school.teacher, Decimal(5), Decimal(10), assessment=item)
    teacher = signed_in(school.teacher)
    teacher.post(f"/marks/entries/{entry.pk}/correct/", {"marks": "7", "reason": ""})
    assert MarkEntry.objects.count() == 1
    teacher.post(f"/marks/entries/{entry.pk}/correct/", {"marks": "7", "reason": "Added up wrongly"})
    teacher.post(f"/marks/entries/{entry.pk}/correct/", {"marks": "9", "reason": "From an old page"})
    assert [float(row.marks) for row in MarkEntry.objects.all()] == [5, 7]
    assert result(school).parts[1].marks == 35
    with pytest.raises(TypeError):
        entry.delete()
    with pytest.raises(TypeError):
        entry.save()


def test_class_marks_are_all_saved_or_none(school):
    item = Assessment.objects.create(group=school.group, module=school.modules[0], kind="classwork", title="Oral", assigned=True)
    teacher = signed_in(school.teacher)
    teacher.post(f"/tests/{item.pk}/", {"max": "10", f"marks_{school.a.pk}": "8", f"marks_{school.b.pk}": "12"})
    assert not MarkEntry.objects.exists()
    teacher.post(f"/tests/{item.pk}/", {"max": "10", f"marks_{school.a.pk}": "8", f"marks_{school.b.pk}": ""})
    assert MarkEntry.objects.get().marks == 8


def test_final_marks_wait_until_everything_is_there(school):
    teacher, release = signed_in(school.teacher), f"/classes/{school.group.pk}/release/"
    part = school.published()
    teacher.post(release)
    assert not FinalMark.objects.exists()
    yesterday = school.today - timedelta(days=1)
    ModulePlan.objects.update(opens_on=yesterday - timedelta(days=5), due_on=yesterday)
    watch(school.a, part, 95, timezone.now() - timedelta(days=20))
    item = school.activity(due_in=-1)
    test = Assessment.objects.create(
        group=school.group,
        module=school.modules[0],
        kind="classwork",
        title="Oral",
        assigned=True,
        marks_published_at=timezone.now(),
    )
    for person, got in ((school.a, 9), (school.b, 5)):
        marks.give(person, school.teacher, Decimal(got), Decimal(10), assessment=test)
    marks.give(school.a, school.teacher, Decimal("7.5"), Decimal(10), activity=item)
    teacher.post(release)
    # 10 + 45 + 30, and 0 + 25 + 0
    assert dict(FinalMark.objects.values_list("enrolment", "total")) == {school.a.id: 85, school.b.id: 25}
    assert FinalMark.objects.first().detail["parts"]
    assert "85" in signed_in(school.asha).get("/").content.decode()


def test_weights_can_change_only_before_the_first_mark(school):
    teacher, url = signed_in(school.teacher), f"/classes/{school.group.pk}/weights/"
    teacher.post(url, {"watch_weight": 20, "teacher_weight": 50, "activity_weight": 40})
    school.group.refresh_from_db()
    assert school.group.watch_weight == 10
    teacher.post(url, {"watch_weight": 20, "teacher_weight": 40, "activity_weight": 40})
    school.group.refresh_from_db()
    assert school.group.watch_weight == 20
    marks.give(school.a, school.teacher, Decimal(1), Decimal(1), activity=school.activity())
    teacher.post(url, {"watch_weight": 10, "teacher_weight": 50, "activity_weight": 40})
    school.group.refresh_from_db()
    assert school.group.watch_weight == 20


def test_a_table_of_marks_never_runs_a_formula(school):
    school.asha.name = "=HYPERLINK(1)"
    school.asha.save()
    assert "'=HYPERLINK(1)" in signed_in(school.teacher).get(f"/classes/{school.group.pk}/marks.csv").content.decode()


def test_a_quiz_before_someone_joined_does_not_count(school):
    quiz = school.quiz(closes_in=-3)
    school.b.joined_on = school.today
    school.b.save()
    signed_in(school.teacher).post(f"/tests/{quiz.pk}/publish/")
    assert result(school).parts[1].marks == 0
    assert result(school, school.b).parts[1].marks is None
