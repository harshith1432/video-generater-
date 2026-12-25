from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import redirect, render


def page(request, template: str, **context) -> HttpResponse:
    return render(request, f"campus/{template}.html", context, status=context.pop("status", 200))


def paged(request, rows, size: int = 50):
    return Paginator(rows, size).get_page(request.GET.get("page"))


def back(request, text: str, *to, problem: bool = False, **kwargs) -> HttpResponse:
    (messages.error if problem else messages.success)(request, text)
    return redirect(*to, **kwargs)


def decimal(text: str) -> Decimal:
    try:
        value = Decimal(text.strip().replace(",", "."))
    except InvalidOperation:
        value = Decimal("NaN")
    if not value.is_finite():
        raise ValueError("Type the marks as a number, for example 7.5")
    return value
