import math
import re

from django import forms
from django.core.validators import MaxValueValidator, MinValueValidator

from .services.zones import placement, region
from portal.ui import tr


def coordinate(value):
    digits = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹−,٫", "01234567890123456789-..")
    number = float(value.translate(digits))
    if not math.isfinite(number):
        raise ValueError
    return round(number, 6)


class Coordinate(forms.Field):
    widget = forms.TextInput(attrs={"inputmode": "decimal", "dir": "ltr", "autocomplete": "off"})
    default_error_messages = {"invalid": forms.DecimalField.default_error_messages["invalid"]}

    def to_python(self, value):
        if value in self.empty_values:
            return None
        try:
            return coordinate(value)
        except (ValueError, OverflowError):
            raise forms.ValidationError(self.error_messages["invalid"], code="invalid")


class RangeInput(forms.NumberInput):
    input_type = "range"


class ZoneForm(forms.Form):
    name = forms.CharField(max_length=80)
    latitude = Coordinate()
    longitude = Coordinate()
    size = forms.IntegerField(widget=RangeInput(attrs={"aria-describedby": "size-limit"}))

    def __init__(self, payload, plan, language, initial, select_size=False):
        if payload and re.fullmatch(r"-?\d+(?:\.\d+)?;-?\d+(?:\.\d+)?", payload.get("suggestion", "")):
            payload = payload.copy()
            payload["latitude"], payload["longitude"] = payload["suggestion"].split(";")
        super().__init__(payload, initial=initial)
        self.language = language
        self.issue = None
        field = self.fields["size"]
        field.min_value, field.max_value = region()["minimum"], plan.maximum
        field.widget.attrs.update(min=field.min_value, max=field.max_value, step=1)
        field.validators.extend([MinValueValidator(field.min_value), MaxValueValidator(field.max_value)])
        if select_size:
            field.widget = forms.Select(choices=[(value, f"{value} × {value} km")
                                                 for value in range(field.min_value, field.max_value + 1)])

    def clean(self):
        data = super().clean()
        if all(key in data for key in ("latitude", "longitude", "size")):
            self.issue = placement(data["latitude"], data["longitude"], data["size"])
            if self.issue:
                self.add_error(None, tr(self.language, "zone." + self.issue))
        return data
