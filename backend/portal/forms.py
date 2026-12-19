from datetime import date

from django import forms
from django.utils import timezone

from monitor.services.zones import placement
from .ui import tr


class PilotEnquiryForm(forms.Form):
    name = forms.CharField(max_length=120, widget=forms.TextInput(attrs={"autocomplete": "name"}))
    email = forms.EmailField(max_length=254, widget=forms.EmailInput(attrs={"autocomplete": "email", "dir": "ltr"}))
    organisation = forms.CharField(max_length=160, required=False, widget=forms.TextInput(attrs={"autocomplete": "organization"}))
    message = forms.CharField(max_length=3000, widget=forms.Textarea(attrs={"rows": 5}))


class ReportQuoteForm(forms.Form):
    zone = forms.ChoiceField()
    latitude = forms.FloatField(min_value=-85, max_value=85, required=False)
    longitude = forms.FloatField(min_value=-180, max_value=180, required=False)
    size = forms.FloatField(min_value=8, max_value=50, step_size=.5, required=False)
    start = forms.DateField(widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    end = forms.DateField(widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    layers = forms.MultipleChoiceField(widget=forms.CheckboxSelectMultiple)

    def __init__(self, request, zones):
        self.lang = request.language
        self.saved = {str(z.pk): z for z in zones}
        selected = request.GET.get("zone")
        self.today = timezone.localdate()
        year = self.today.year - 1
        layers = ["chl", "sst", "spm"]
        initial = {"zone": selected if selected in self.saved else next(iter(self.saved), "new"),
                   "size": 15, "start": date(year, 1, 1), "end": date(year, 12, 31), "layers": layers}
        if all(key in request.GET for key in ("lat", "lon", "size")):
            try:
                lat, lon, size = (float(request.GET[key]) for key in ("lat", "lon", "size"))
                if -85 <= lat <= 85 and -180 <= lon <= 180 and 8 <= size <= 50:
                    initial.update(zone="new", latitude=lat, longitude=lon, size=size)
            except ValueError:
                pass
        super().__init__(request.POST if request.method == "POST" else None, initial=initial)
        self.fields["zone"].choices = [(pk, z.name) for pk, z in self.saved.items()] + [("new", tr(self.lang, "order.new"))]
        self.fields["layers"].choices = [(key, tr(self.lang, "order." + key)) for key in layers]
        for key in ("start", "end"):
            self.fields[key].widget.attrs["max"] = self.today.isoformat()
        self.locations = {pk: {"lat": z.latitude, "lon": z.longitude, "size": z.size,
                               "geometry": getattr(z, "geometry", None)} for pk, z in self.saved.items()}

    def clean(self):
        data = super().clean()
        if data.get("start") and data.get("end") and not data["start"] <= data["end"] <= self.today:
            raise forms.ValidationError(tr(self.lang, "order.dates"))
        if data.get("start") and data.get("end") and (data["end"] - data["start"]).days > 366 * 15:
            raise forms.ValidationError(tr(self.lang, "order.limit"))
        if data.get("zone") == "new":
            coords = [data.get(k) for k in ("latitude", "longitude", "size")]
            if None in coords:
                raise forms.ValidationError(tr(self.lang, "order.pick"))
            issue = placement(*coords)
            if issue:
                raise forms.ValidationError(tr(self.lang, "zone." + issue))
        return data

    def description(self):
        data = self.cleaned_data
        zone = self.saved.get(data["zone"])
        title = f"{zone.name} (#{zone.pk})" if zone else tr(self.lang, "order.new")
        lat, lon, size = ((zone.latitude, zone.longitude, zone.size) if zone else
                          (data["latitude"], data["longitude"], data["size"]))
        indicators = ", ".join(tr(self.lang, "order." + key) for key in data["layers"])
        return (f"{tr(self.lang, 'order.title')} — PDF ({self.lang})\n{title} · {lat}, {lon} · {size} km\n"
                f"{data['start']} – {data['end']}\n{indicators}")
