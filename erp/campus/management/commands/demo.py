"""Fills the try-out database with a university that does not exist. All names and marks are made up."""

import random
import shutil
import sys
import tempfile
import threading
import uuid
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from campus import marks, questions, videos
from campus.models import (
    Activity,
    Answer,
    Assessment,
    AssessmentItem,
    Attempt,
    Class,
    Course,
    Enrolment,
    MarkQuestion,
    Module,
    Question,
    RubricRow,
    Submission,
    Topic,
    User,
    Video,
    VideoPart,
    WatchEvent,
    WatchSummary,
    Worker,
    end_of,
)  # fmt: skip

STUDENTS = ["Asha Demo", "Bilal Demo", "Chitra Demo", "Dev Demo", "Esha Demo", "Farhan Demo", "Gita Demo", "Hari Demo"]
PHYSICS = [
    ("Light", [
        ("Why a straw looks bent in water",
         "A straw in a glass of water looks broken at the surface. The straw is still straight. Light travels more slowly in water than in air. "
         "When light leaves the water at an angle, it changes direction. This change of direction is called refraction. "
         "Your eye assumes that light always travels in a straight line. So your brain places the lower part of the straw where it is not."),
        ("How a mirror makes an image",
         "A flat mirror sends light back in an ordered way. This is called reflection. The angle at which light arrives equals the angle at which it leaves. "
         "Your brain follows the reflected light backwards in straight lines. The lines meet behind the glass, so the image appears behind the mirror. "
         "The image is as far behind the mirror as the object is in front of it. Paper scatters light in all directions, so paper shows no image."),
    ]),
    ("Motion", [
        ("Speed and velocity",
         "Speed tells how fast something moves. Velocity tells how fast it moves and in which direction. "
         "A car that drives 100 metres in 5 seconds has an average speed of 20 metres per second. "
         "On a round track the speed can stay the same while the direction changes all the time. Then the velocity changes, although the speed does not. "
         "Displacement is the straight distance from start to finish, with its direction."),
        ("Why a bus pushes you forward when it brakes",
         "When a bus brakes, passengers seem to fly forward. Nothing pushes them. Their bodies keep moving as before, because no force has stopped them yet. "
         "This habit of matter is called inertia. A heavier passenger has more inertia than a lighter one. "
         "The seat belt gives the force that slows the passenger together with the bus. Newton described this in his first law of motion."),
    ]),
    ("Sound", [
        ("How sound travels",
         "A drum skin that vibrates pushes the air next to it. That air pushes the air further away, and the vibration travels as a wave. "
         "The air itself does not travel from the drum to your ear. Sound needs a material such as air, water or steel. "
         "In empty space there is no material, so there is no sound. Sound travels faster in water than in air, and faster still in steel."),
        ("High and low notes", ""),
    ]),
]  # fmt: skip
BIOLOGY = [
    ("Plants", [
        ("How a leaf makes food",
         "A green leaf makes sugar from water and carbon dioxide. The energy comes from sunlight. This process is called photosynthesis. "
         "The green substance that catches the light is called chlorophyll. Carbon dioxide enters through tiny openings called stomata. "
         "The leaf releases oxygen, which animals and people breathe. The plant uses the sugar for energy and for growing."),
        ("How water climbs a tree", ""),
    ]),
    ("Blood", [("What the heart does", "")]),
]  # fmt: skip


class Command(BaseCommand):
    help = __doc__

    def handle(self, *args, **options):
        if not settings.DEMO:
            raise CommandError("Set ERP_DEMO=1 first. Made-up people never go into the real database.")
        if User.objects.exists():
            raise CommandError(f"The try-out data is already there. To start again, delete the folder {settings.DATA}")
        sys.path.insert(0, str(settings.BASE_DIR / "worker"))
        self.chance = random.Random(7)
        self.now = timezone.now()
        self.say("Making people and courses")
        admin = self.person("admin", "Nila Demo", "admin")
        self.teacher = self.person("teacher", "Prof. Rao Demo", "teacher")
        students = [self.person(f"student{number}", name, "student") for number, name in enumerate(STUDENTS, 1)]
        self.worker, _ = Worker.new("This PC")
        physics = self.course("PHY101", "Everyday Physics", "Science", PHYSICS)
        biology = self.course("BIO101", "Living Things", "Science", BIOLOGY)

        today = timezone.localdate()
        group = Class.objects.create(
            course=physics, name="2026 A", starts_on=today - timedelta(35), ends_on=today + timedelta(27)
        )
        second = Class.objects.create(
            course=biology, name="2026 A", starts_on=today - timedelta(5), ends_on=today + timedelta(60)
        )
        for item in (group, second):
            item.teachers.add(self.teacher)
            item.plan_modules()
        people = [Enrolment.objects.create(group=group, student=student, joined_on=group.starts_on) for student in students]
        for student in students[:5]:
            Enrolment.objects.create(group=second, student=student, joined_on=second.starts_on)

        self.say("Making stand-in videos, about one minute")
        topics = list(
            Topic.objects.filter(module__course=physics).exclude(lesson_text="").order_by("module__position", "position")
        )
        leaf = Topic.objects.get(title="How a leaf makes food")
        for topic in [*topics, leaf]:
            self.video(topic)
        for topic in topics[:4]:  # "How sound travels" and the leaf wait for the teacher
            videos.review(topic, videos.current_video(topic), self.teacher, True)
            Topic.objects.filter(pk=topic.pk).update(published_at=self.now - timedelta(35))
            for question in topic.questions.all():
                question.state, question.reviewed_by, question.reviewed_at = "approved", self.teacher, self.now
                question.save()
        written = Question.objects.create(
            topic=topics[0], kind="written", text="Explain in your own words why the straw looks bent.", author=self.teacher,
            state="approved", reviewed_by=self.teacher, reviewed_at=self.now,
        )  # fmt: skip

        self.say("Making five weeks of made-up work")
        plans = list(group.plans.select_related("module"))
        for index, person in enumerate(people):
            for topic in topics[:4]:
                plan = plans[0] if topic.module_id == plans[0].module_id else plans[1]
                share = 1 if index < 5 else self.chance.choice([1, 0.6, 0.3])
                when = end_of(plan.due_on) - timedelta(days=self.chance.randint(1, 8))
                if index == 4 and plan is plans[0]:
                    when += timedelta(days=10)
                if when < self.now and not (index == 0 and topic == topics[3]):
                    self.watch(person, topic, share, when)
        light, motion = plans[0], plans[1]
        quiz = self.quiz(group, light, "Light: check what you know", topics[:2], written, -14)
        self.take(quiz, people[:7], marked=True)
        open_quiz = self.quiz(group, motion, "Motion: check what you know", topics[2:4], None, 6)
        self.take(open_quiz, people[3:5], marked=True)
        oral = Assessment.objects.create(
            group=group, module=light.module, kind="classwork", title="Oral: explain a mirror", assigned=True,
            marks_published_at=self.now,
        )  # fmt: skip
        for person in people:
            marks.give(person, self.teacher, Decimal(self.chance.randint(5, 10)), Decimal(10), assessment=oral)
        self.publish(quiz, people)

        bend = self.activity(group, light, "Photograph refraction at home", -12,
                             "Put a pencil in a glass of water. Take photos from the side and from above, and explain what you see.")  # fmt: skip
        for index, person in enumerate(people[:7]):
            late = index == 3
            work = Submission.objects.create(
                activity=bend, enrolment=person, text="From the side the pencil looks broken at the surface. From above it looks shorter.",
                handed_in_at=bend.due_at + timedelta(days=1 if late else -2), late=late,
            )  # fmt: skip
            if index < 5:
                self.mark(work, "Good photos. Name the effect next time.")
        self.activity(group, motion, "Measure your walking speed", 5,
                      "Measure a distance of at least 20 metres. Walk it three times, and write down the times in a table. "
                      "Work out your average speed in metres per second.")  # fmt: skip
        entry = people[1].marks.filter(assessment=quiz).first()
        MarkQuestion.objects.create(
            entry=entry, text="I think my written answer also names the change of direction. Can you look again?"
        )
        self.say(f"Ready. The administrator is {admin}, the teacher {self.teacher}.")

    def say(self, text: str) -> None:
        self.stdout.write(text)
        self.stdout.flush()

    def person(self, username: str, name: str, role: str) -> User:
        person = User(username=username, name=name, role=role)
        person.set_unusable_password()  # the try-out page lets you in with one click
        person.save()
        return person

    def course(self, code: str, title: str, department: str, content: list) -> Course:
        course = Course.objects.create(code=code, title=title, department=department)
        for place, (name, topics) in enumerate(content, 1):
            module = Module.objects.create(course=course, position=place, title=name)
            for number, (topic, text) in enumerate(topics, 1):
                Topic.objects.create(module=module, position=number, title=topic, lesson_text=text)
        return course

    def video(self, topic: Topic) -> None:
        import makers

        video = videos.request_video(topic)
        job = videos.lease(self.worker)
        folder = Path(tempfile.mkdtemp())
        try:
            made = makers.stand_in(
                {"title": video.title, "lesson_text": video.text}, folder, lambda text: None, threading.Event()
            )
            name = f"videos/{video.id}/{uuid.uuid4().hex}.mp4"
            target = settings.MEDIA_ROOT / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(made.files[0], target)
            VideoPart.objects.create(video=video, number=1, file=name, sha256="0" * 64, seconds=makers.seconds_of(target))
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        videos.finished(job, stand_in=True, model_versions="stand-in", notes="")

    def watch(self, person: Enrolment, topic: Topic, share: float, when) -> None:
        part = Video.objects.get(key=topic.video_key).parts.get()
        seen = part.seconds * share
        WatchEvent.objects.create(enrolment=person, part=part, from_s=0, to_s=seen, at=when)
        WatchSummary.objects.create(
            enrolment=person,
            part=part,
            ranges=[[0, seen]],
            seconds=seen,
            finished_at=when if share >= settings.SEEN_IS_FULL else None,
        )

    def quiz(self, group, plan, title: str, topics, written, closes: int) -> Assessment:
        close = end_of(timezone.localdate() + timedelta(days=closes))
        quiz = Assessment.objects.create(
            group=group, module=plan.module, title=title, assigned=True, opens_at=close - timedelta(days=9), closes_at=close
        )
        chosen = [question for topic in topics for question in topic.questions.filter(kind="choice", state="approved")[:3]]
        for question in chosen:
            AssessmentItem.objects.create(assessment=quiz, question=question, marks=1)
        if written:
            AssessmentItem.objects.create(assessment=quiz, question=written, marks=4)
        return quiz

    def take(self, quiz: Assessment, people, marked: bool) -> None:
        for person in people:
            attempt = Attempt.objects.create(
                assessment=quiz, enrolment=person, handed_in_at=min(self.now, quiz.closes_at) - timedelta(hours=5)
            )
            for item in quiz.items.select_related("question"):
                question = item.question
                if question.kind == "written":
                    text, got = "The light changes direction at the surface of the water.", Decimal(self.chance.randint(2, 4))
                else:
                    text = question.answer if self.chance.random() < 0.75 else question.options[0]
                    got = item.marks if questions.is_right(question, text) else Decimal(0)
                Answer.objects.create(attempt=attempt, item=item, response=text, marks=got, marked_by=self.teacher)

    def publish(self, quiz: Assessment, people) -> None:
        out_of = sum(item.marks for item in quiz.items.all())
        for person in people:
            answers = list(
                Answer.objects.filter(attempt__assessment=quiz, attempt__enrolment=person).select_related("item__question")
            )
            detail = [{"text": a.item.question.text, "marks": str(a.marks), "max": str(a.item.marks)} for a in answers]
            reason = "" if answers else "Did not take the quiz"
            marks.give(
                person,
                self.teacher,
                sum((a.marks for a in answers), Decimal(0)),
                out_of,
                assessment=quiz,
                detail=detail,
                reason=reason,
            )
        quiz.marks_published_at = self.now
        quiz.save()

    def activity(self, group, plan, title: str, due: int, brief: str) -> Activity:
        due_at = end_of(timezone.localdate() + timedelta(days=due))
        item = Activity.objects.create(group=group, module=plan.module, title=title, brief=brief, due_at=due_at, assigned=True)
        for text, most in (("The task is complete", 10), ("It is explained clearly", 5)):
            RubricRow.objects.create(activity=item, text=text, max_marks=most)
        return item

    def mark(self, work: Submission, comment: str) -> None:
        detail, total = [], Decimal(0)
        for row in work.activity.rubric.all():
            got = row.max_marks - self.chance.randint(0, 3)
            total += got
            detail.append({"text": row.text, "marks": str(got), "max": str(row.max_marks)})
        if work.late:
            total = total * work.activity.late_keeps / 100
            detail.append({"text": f"Handed in late: keeps {work.activity.late_keeps}%", "marks": str(total), "max": ""})
        marks.give(
            work.enrolment, self.teacher, total, work.activity.max_marks, activity=work.activity, detail=detail, comment=comment
        )
