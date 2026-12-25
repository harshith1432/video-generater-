"""Reads courses and people from a CSV or Excel file. Either every row is taken over, or none."""

import csv
import io
import secrets
import zipfile
from collections.abc import Iterator

from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.utils import timezone

from campus.models import Class, Course, Enrolment, Module, Topic, User

COURSE_COLUMNS = (
    "course_code",
    "course_title",
    "department",
    "module_no",
    "module_title",
    "topic_no",
    "topic_title",
    "lesson_text",
)
PEOPLE_COLUMNS = ("username", "name", "role", "course_code", "class_name")
MOST_PROBLEMS = 20
BATCH = 500
LONGEST = {"course_code": 30, "course_title": 200, "department": 120, "module_title": 200, "topic_title": 200, "lesson_text": 60000,
           "username": 150, "name": 120}  # fmt: skip


class ImportProblem(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems[:MOST_PROBLEMS]))
        self.problems = problems


def rows_of(upload, columns: tuple[str, ...], needed: set[str]) -> Iterator[tuple[int, dict[str, str]]]:
    """Row number in the file, and its cells as text."""
    if upload.name.lower().endswith(".xlsx"):
        from openpyxl import load_workbook

        try:
            with zipfile.ZipFile(upload) as packed:
                if sum(item.file_size for item in packed.infolist()) > 1024**3:
                    raise ImportProblem(["This Excel file is too big. Split it into smaller files."])
            upload.seek(0)
            book = load_workbook(upload, read_only=True, data_only=True)
        except (zipfile.BadZipFile, KeyError, OSError) as problem:
            raise ImportProblem(["This is not a working Excel file. Save it again as .xlsx or .csv."]) from problem
        lines = (["" if cell is None else str(cell) for cell in row] for row in book.worksheets[0].iter_rows(values_only=True))
    elif upload.name.lower().endswith(".csv"):
        try:
            text = upload.read().decode("utf-8-sig")
        except UnicodeDecodeError as problem:
            raise ImportProblem(["Save the file as “CSV UTF-8”, so that all letters are read correctly."]) from problem
        lines = csv.reader(io.StringIO(text))
    else:
        raise ImportProblem(["Choose a .csv or .xlsx file."])
    heads = [cell.strip().lower().replace(" ", "_") for cell in next(lines, [])]
    if missing := sorted(needed - set(heads)):
        raise ImportProblem([f"The first row must name the columns. Missing: {', '.join(missing)}"])
    for number, cells in enumerate(lines, 2):
        row = {name: "" for name in columns} | {
            name: cell.strip() for name, cell in zip(heads, cells, strict=False) if name in columns
        }
        if any(row.values()):
            yield number, row


def check(number: int, row: dict, needed: set[str], problems: list[str]) -> bool:
    before = len(problems)
    problems += [f"Row {number}: {name} is empty" for name in sorted(needed) if not row[name]]
    problems += [
        f"Row {number}: {name} is longer than {most} letters" for name, most in LONGEST.items() if len(row.get(name, "")) > most
    ]
    return len(problems) == before


def position(value: str, number: int, name: str, problems: list[str]) -> int:
    try:
        found = int(float(value))
        if 1 <= found <= 10000 and found == float(value):
            return found
    except (ValueError, OverflowError):
        pass
    problems.append(f"Row {number}: {name} must be a whole number from 1, not “{value[:20]}”")
    return 0


def import_courses(upload) -> dict:
    """Adds new courses, modules and topics, and updates the ones that are there. Nothing is ever removed.

    A topic whose text changes stays as it is for students until a teacher approves its new video.
    """
    needed = {"course_code", "course_title", "module_no", "module_title", "topic_no", "topic_title"}
    problems: list[str] = []
    courses, modules, topics = {}, {}, {}
    for number, row in rows_of(upload, COURSE_COLUMNS, needed):
        if len(problems) >= MOST_PROBLEMS:
            break
        if not check(number, row, needed, problems):
            continue
        code = row["course_code"]
        module_no = position(row["module_no"], number, "module_no", problems)
        topic_no = position(row["topic_no"], number, "topic_no", problems)
        if courses.setdefault(code, (row["course_title"], row["department"]))[0] != row["course_title"]:
            problems.append(f"Row {number}: course {code} has another title in an earlier row")
        if modules.setdefault((code, module_no), row["module_title"]) != row["module_title"]:
            problems.append(f"Row {number}: module {module_no} of {code} has another title in an earlier row")
        if (code, module_no, topic_no) in topics:
            problems.append(f"Row {number}: topic {topic_no} of module {module_no} in {code} is there twice")
        topics[code, module_no, topic_no] = (row["topic_title"], row["lesson_text"])
    if problems:
        raise ImportProblem(problems)
    if not topics:
        raise ImportProblem(["The file has no rows below the column names."])

    with transaction.atomic():
        Course.objects.bulk_create(
            [Course(code=code, title=title, department=department) for code, (title, department) in courses.items()],
            batch_size=BATCH, update_conflicts=True, unique_fields=["code"], update_fields=["title", "department"],
        )  # fmt: skip
        course_ids = {}
        for codes in batches(list(courses)):
            course_ids |= dict(Course.objects.filter(code__in=codes).values_list("code", "id"))
        Module.objects.bulk_create(
            [Module(course_id=course_ids[code], position=place, title=title) for (code, place), title in modules.items()],
            batch_size=BATCH, update_conflicts=True, unique_fields=["course", "position"], update_fields=["title"],
        )  # fmt: skip
        module_ids, old = {}, {}
        for ids in batches(list(course_ids.values())):
            for pk, course, place in Module.objects.filter(course__in=ids).values_list("id", "course_id", "position"):
                module_ids[course, place] = pk
            for topic in Topic.objects.filter(module__course__in=ids):
                old[topic.module_id, topic.position] = topic
        new, changed = [], []
        for (code, module_no, topic_no), (title, text) in topics.items():
            module = module_ids[course_ids[code], module_no]
            topic = old.get((module, topic_no))
            if not topic:
                new.append(Topic(module_id=module, position=topic_no, title=title, lesson_text=text))
            elif topic.title != title or (text and topic.lesson_text != text):
                topic.title, topic.lesson_text = title, text or topic.lesson_text
                changed.append(topic)
        Topic.objects.bulk_create(new, batch_size=BATCH)
        Topic.objects.bulk_update(changed, ["title", "lesson_text"], batch_size=BATCH)
        for group in Class.objects.filter(course__in=course_ids.values()) if len(course_ids) < BATCH else Class.objects.all():
            group.plan_modules()
    return {"courses": len(courses), "modules": len(modules), "new": len(new), "changed": len(changed),
            "without_text": sum(not text for _, text in topics.values()), "course_ids": list(course_ids.values())}  # fmt: skip


def batches(items: list) -> Iterator[list]:
    return (items[start : start + BATCH] for start in range(0, len(items), BATCH))


def import_people(upload) -> tuple[dict, list[tuple[str, str, str]]]:
    """Adds people, and puts them in classes. Returns the first passwords of the new ones, which are not kept anywhere."""
    needed = {"username", "name", "role"}
    problems: list[str] = []
    people, places = {}, []
    classes = {(group.course.code, group.name): group for group in Class.objects.select_related("course")}
    for number, row in rows_of(upload, PEOPLE_COLUMNS, needed):
        if len(problems) >= MOST_PROBLEMS:
            break
        if not check(number, row, needed, problems):
            continue
        role = row["role"].lower()
        if role not in ("teacher", "student"):
            problems.append(f"Row {number}: role must be teacher or student. Administrators are added by hand.")
        try:
            User.username_validator(row["username"])
        except Exception:  # noqa: BLE001 - Django's ValidationError has its own wording
            problems.append(f"Row {number}: a username has only letters, numbers and @ . + - _")
        if people.setdefault(row["username"], (row["name"], role)) != (row["name"], role):
            problems.append(f"Row {number}: {row['username']} has another name or role in an earlier row")
        if row["course_code"] or row["class_name"]:
            group = classes.get((row["course_code"], row["class_name"]))
            if group:
                places.append((row["username"], group))
            else:
                problems.append(f"Row {number}: there is no class “{row['class_name']}” of course {row['course_code']}")
    known = {}
    for names in batches(list(people)):
        known |= User.objects.filter(username__in=names).in_bulk(field_name="username")
    problems += [
        f"{name} is already here with the role {known[name].role}" for name, (_, role) in people.items()
        if name in known and known[name].role != role
    ]  # fmt: skip
    if problems:
        raise ImportProblem(problems)
    if not people:
        raise ImportProblem(["The file has no rows below the column names."])
    passwords, new = [], []
    for username, (name, role) in people.items():
        if username not in known:
            password = first_password()
            passwords.append((username, name, password))
            new.append(User(username=username, name=name, role=role, password=make_password(password), must_change_password=True))
    with transaction.atomic():
        User.objects.bulk_create(new, batch_size=BATCH)
        for names in batches(list(people)):
            known |= User.objects.filter(username__in=names).in_bulk(field_name="username")
        for username, group in places:
            person = known[username]
            if person.is_teacher:
                group.teachers.add(person)
            else:
                enrol(group, person)
    return {"new": len(new), "known": len(people) - len(new), "places": len(places)}, passwords


def first_password() -> str:
    return "-".join(secrets.token_hex(2) for _ in range(3))


def enrol(group: Class, student: User) -> None:
    enrolment, new = Enrolment.objects.get_or_create(
        group=group, student=student, defaults={"joined_on": max(group.starts_on, timezone.localdate())}
    )
    if not new and not enrolment.active:
        enrolment.active = True
        enrolment.save(update_fields=["active"])
