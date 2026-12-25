from decimal import Decimal

from django import template

register = template.Library()


@register.filter
def num(value) -> str:
    """7.50 becomes 7.5 and 10.00 becomes 10."""
    if value is None or value == "":
        return "–"
    return f"{Decimal(str(value)).quantize(Decimal('0.01')).normalize():f}"


@register.filter
def clock(seconds) -> str:
    seconds = int(seconds or 0)
    return f"{seconds // 60}:{seconds % 60:02d}"


@register.filter
def size(count) -> str:
    return f"{count / 1024**2:.1f} MB" if count >= 1024**2 else f"{max(count // 1024, 1)} KB"


@register.inclusion_tag("campus/bits/marks_bar.html")
def marks_bar(marks, final=None):
    """The 100 marks as one bar: the width of each part is its weight, and the filled share is what was earned."""
    return {"marks": marks, "final": final}


@register.inclusion_tag("campus/bits/field.html")
def field(bound):
    return {"field": bound}
