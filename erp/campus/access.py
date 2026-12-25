"""Who may see and do what. Every page gets its rows through these functions, so no page can forget the check."""

from functools import wraps

from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404

from campus.models import AuditLog, Class, Course, Enrolment, Topic, User


def only(*roles: str):
    def decorate(view):
        @wraps(view)
        def checked(request, *args, **kwargs):
            if request.user.role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return checked

    return decorate


admins = only("admin")
staff = only("admin", "teacher")
students = only("student")


def courses_of(user: User):
    if user.is_admin:
        return Course.objects.all()
    if user.is_teacher:
        return Course.objects.filter(classes__teachers=user).distinct()
    return Course.objects.none()


def course_for(user: User, pk: int) -> Course:
    return get_object_or_404(courses_of(user), pk=pk)


def topic_for(user: User, pk: int) -> Topic:
    return get_object_or_404(Topic.objects.select_related("module__course", "video"), pk=pk, module__course__in=courses_of(user))


def classes_of(user: User):
    classes = Class.objects.select_related("course")
    if user.is_admin:
        return classes
    if user.is_teacher:
        return classes.filter(teachers=user)
    return classes.filter(enrolments__student=user, enrolments__active=True)


def class_for(user: User, pk: int) -> Class:
    return get_object_or_404(classes_of(user), pk=pk)


def from_class(user: User, rows, pk: int, **conditions):
    """A row that belongs to a class (it has `group`), only when this person teaches it or learns in it."""
    return get_object_or_404(rows.select_related("group__course"), pk=pk, group__in=classes_of(user), **conditions)


def enrolment_of(user: User, group: Class) -> Enrolment:
    enrolment = Enrolment.objects.filter(group=group, student=user, active=True).first()
    if not enrolment:
        raise Http404
    enrolment.group = group
    return enrolment


def note(user: User | None, what: str, about, **detail) -> None:
    AuditLog.objects.create(who=user, what=what, about=str(about)[:200], detail=detail)
