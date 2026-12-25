import csv
import io

import pytest
from conftest import TEXT, signed_in
from django.core.files.uploadedfile import SimpleUploadedFile

from campus import importing, questions
from campus.models import Course, Enrolment, Module, Question, Topic, User, VideoJob


def upload(columns, *rows, name="x.csv"):
    out = io.StringIO()
    csv.writer(out).writerows([columns, *rows])
    return SimpleUploadedFile(name, out.getvalue().encode("utf-8-sig"))


ROW = ("NEW1", "New course", "Arts", "1", "First", "1", "Ámbar ಕನ್ನಡ", TEXT)


def test_courses_from_a_file(db):
    counts = importing.import_courses(upload(importing.COURSE_COLUMNS, ROW, (*ROW[:5], "2", "Second topic", "")))
    assert (counts["courses"], counts["modules"], counts["new"], counts["without_text"]) == (1, 1, 2, 1)
    assert Topic.objects.first().title == "Ámbar ಕನ್ನಡ"
    again = importing.import_courses(upload(importing.COURSE_COLUMNS, (*ROW[:6], "Better title", "")))
    assert (again["new"], again["changed"]) == (0, 1)
    topic = Topic.objects.first()
    assert topic.title == "Better title" and topic.lesson_text == TEXT  # an empty cell does not remove a text
    assert Module.objects.count() == 1


def test_an_excel_file_works_too(db):
    from openpyxl import Workbook

    book, out = Workbook(), io.BytesIO()
    book.active.append(importing.COURSE_COLUMNS)
    book.active.append(["NEW1", "New course", None, 1, "First", 1, "Topic", TEXT])
    book.save(out)
    assert importing.import_courses(SimpleUploadedFile("x.xlsx", out.getvalue()))["new"] == 1
    with pytest.raises(importing.ImportProblem):
        importing.import_courses(SimpleUploadedFile("x.xlsx", b"no Excel file"))


def test_one_wrong_row_stops_the_whole_file(db):
    rows = [ROW, ("NEW2", "", "", "one", "First", "1", "Topic", "")]
    with pytest.raises(importing.ImportProblem) as problem:
        importing.import_courses(upload(importing.COURSE_COLUMNS, *rows))
    assert "Row 3: course_title is empty" in str(problem.value) and not Course.objects.exists()
    with pytest.raises(importing.ImportProblem, match="there twice"):
        importing.import_courses(upload(importing.COURSE_COLUMNS, ROW, ROW))
    with pytest.raises(importing.ImportProblem, match="Missing: course_title"):
        importing.import_courses(upload(("course_code",), ("X",)))


def test_the_import_page_asks_for_videos(school):
    page = signed_in(school.admin).post(
        "/import/", {"kind": "courses", "videos": "1", "file": upload(importing.COURSE_COLUMNS, ROW)}
    )
    assert page.status_code == 200 and VideoJob.objects.count() == 1


def test_people_from_a_file(school):
    rows = [
        ("t9", "Teacher Nine", "teacher", "PHY", "A"),
        ("s9", "Student Nine", "student", "PHY", "A"),
        ("asha", "Asha", "student", "", ""),
    ]
    result, passwords = importing.import_people(upload(importing.PEOPLE_COLUMNS, *rows))
    assert result == {"new": 2, "known": 1, "places": 2} and [name for name, _, _ in passwords] == ["t9", "s9"]
    new = User.objects.get(username="s9")
    assert new.check_password(passwords[1][2]) and new.must_change_password
    assert (
        Enrolment.objects.filter(student=new, group=school.group).exists()
        and school.group.teachers.filter(username="t9").exists()
    )
    for bad in (("x", "X", "admin", "", ""), ("asha", "Asha", "teacher", "", ""), ("x", "X", "student", "PHY", "Z")):
        with pytest.raises(importing.ImportProblem):
            importing.import_people(upload(importing.PEOPLE_COLUMNS, bad))


def test_drafted_questions_have_one_right_answer_from_the_text():
    drafts = questions.write_drafts(TEXT)
    assert drafts == questions.write_drafts(TEXT) and len(drafts) >= 2
    for draft in drafts:
        assert draft["answer"] in draft["options"] and len(set(draft["options"])) == 4
        assert draft["answer"].lower() not in draft["text"].lower() and draft["source"] in TEXT
        others = set(draft["options"]) - {draft["answer"]}
        assert not any(option in draft["source"].lower().split() for option in others)
    assert questions.write_drafts("Too short.") == []


def test_students_get_only_checked_questions(school):
    questions.draft_for(school.topic)
    draft = Question.objects.first()
    teacher = signed_in(school.teacher)
    page = f"/classes/{school.group.pk}/quizzes/new/"
    data = {"title": "Quiz", "module": school.modules[0].pk, "opens_at": "2026-01-01T10:00", "closes_at": "2036-01-01T10:00",
            "question": draft.pk, f"marks_{draft.pk}": "1"}  # fmt: skip
    teacher.post(page, data)
    assert not school.group.assessments.exists()
    teacher.post(f"/questions/{draft.pk}/", {"do": "approve"})
    teacher.post(page, data)
    assert school.group.assessments.get().items.get().question == draft


def test_a_changed_question_is_a_new_one(school):
    old = Question.objects.create(topic=school.topic, kind="number", text="g?", answer="9.8", state="approved")
    signed_in(school.teacher).post(f"/questions/{old.pk}/", {"kind": "number", "text": "What is g?", "answer": "9.81"})
    old.refresh_from_db()
    assert old.text == "g?" and old.state == "retired" and old.replaced_by.text == "What is g?"


@pytest.mark.parametrize("right,response,expected", [("9.8", "9.8", True), ("9.8", "9.7", False), ("0", "0", True), ("100", "100.5", True),
                                                     ("5", "five", False), ("5", "nan", False), ("5", "", False)])  # fmt: skip
def test_numbers(right, response, expected):
    assert questions.is_right(Question(kind="number", answer=right), response) is expected


def test_new_modules_reach_running_classes(school):
    signed_in(school.teacher).post(f"/courses/{school.course.pk}/modules/", {"title": "Extra"})
    assert school.group.plans.count() == 3
