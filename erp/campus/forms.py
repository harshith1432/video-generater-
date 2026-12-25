from datetime import timedelta
from decimal import Decimal

from django import forms
from django.utils import timezone

from campus.models import Activity, Assessment, Class, Course, Extension, ModulePlan, User, end_of


class Plain:
    """Django's forms with our labels, and dates picked from a calendar."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field, forms.DateTimeField):
                field.widget = forms.DateTimeInput({"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")
                field.input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"]
            elif isinstance(field, forms.DateField):
                field.widget = forms.DateInput({"type": "date"}, format="%Y-%m-%d")


def first_problem(form) -> str:
    name, problems = next(iter(form.errors.items()))
    label = "" if name == "__all__" else f"{form.fields[name].label or name}: "
    return f"{label}{problems[0]}"


class CourseForm(Plain, forms.ModelForm):
    class Meta:
        model = Course
        fields = ["code", "title", "department"]


class ClassForm(Plain, forms.ModelForm):
    teachers = forms.ModelMultipleChoiceField(
        User.objects.filter(role="teacher", is_active=True), widget=forms.CheckboxSelectMultiple
    )

    class Meta:
        model = Class
        fields = ["name", "starts_on", "ends_on", "teachers"]
        labels = {"name": "Name of the class", "starts_on": "Starts", "ends_on": "Ends"}

    def clean(self):
        data = super().clean()
        if data.get("starts_on") and data.get("ends_on") and data["ends_on"] < data["starts_on"]:
            self.add_error("ends_on", "The class can't end before it starts.")
        return data


class WeightsForm(Plain, forms.ModelForm):
    class Meta:
        model = Class
        fields = ["watch_weight", "teacher_weight", "activity_weight"]
        labels = {"watch_weight": "Watching", "teacher_weight": "Teacher", "activity_weight": "Activities"}

    def clean(self):
        data = super().clean()
        if sum(data.get(name) or 0 for name in self.fields) != 100:
            raise forms.ValidationError("The three parts must add up to 100.")
        return data


class PlanForm(Plain, forms.ModelForm):
    class Meta:
        model = ModulePlan
        fields = ["opens_on", "due_on"]
        labels = {"opens_on": "Opens", "due_on": "Finish by"}

    def clean(self):
        data = super().clean()
        if data.get("opens_on") and data.get("due_on") and data["due_on"] < data["opens_on"]:
            raise forms.ValidationError("A module can't be due before it opens.")
        return data


class OfClass(Plain, forms.ModelForm):
    def __init__(self, *args, group, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["module"].queryset = group.course.modules.all()
        self.fields["module"].empty_label = None


class QuizForm(OfClass):
    class Meta:
        model = Assessment
        fields = ["title", "module", "opens_at", "closes_at"]
        labels = {"opens_at": "Opens", "closes_at": "Closes"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["opens_at"].required = self.fields["closes_at"].required = True
        now = timezone.now()
        self.fields["opens_at"].initial = now
        self.fields["closes_at"].initial = end_of(timezone.localdate() + timedelta(days=7))

    def clean(self):
        data = super().clean()
        if data.get("opens_at") and data.get("closes_at") and data["closes_at"] <= data["opens_at"]:
            self.add_error("closes_at", "It must close after it opens.")
        return data


class ClassworkForm(OfClass):
    max_marks = forms.DecimalField(label="Marks", min_value=Decimal("0.5"), max_value=1000, decimal_places=2, initial=10)

    class Meta:
        model = Assessment
        fields = ["title", "module"]


class ActivityForm(OfClass):
    class Meta:
        model = Activity
        fields = ["title", "module", "brief", "due_at", "late_keeps"]
        labels = {
            "brief": "What students should do and hand in",
            "due_at": "Hand in by",
            "late_keeps": "Late work keeps this percent of its marks",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["due_at"].initial = end_of(timezone.localdate() + timedelta(days=14))


class ExtensionForm(Plain, forms.ModelForm):
    class Meta:
        model = Extension
        fields = ["due_at", "reason"]
        labels = {"due_at": "New date"}


class PersonForm(Plain, forms.ModelForm):
    class Meta:
        model = User
        fields = ["name", "username", "role"]
