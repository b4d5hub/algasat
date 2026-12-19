"""Workspace-scoped bulletin archive and downloads."""
import unicodedata
from datetime import timedelta
from types import SimpleNamespace

from django.conf import settings
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.utils import timezone
from django.utils.formats import date_format

from monitor.services.bulletin import preferred_language
from monitor.services.ingest import usable
from .templatetags.ui import decimal, percent
from .ui import tr

LABELS = {"priority": "dash.priority", "watch": "status.watch", "normal": "status.normal"}


def demo_rows(items, language):
    for item in items:
        for point in item["values"]:
            day = point["date"]
            if day.day not in (1, 3, 5, 7, 9, 11, 13, 15, 17, 19) or point["value"] is None:
                continue
            status = point["status"]
            key = "notes.normal" if status == "normal" else "notes.high"
            yield SimpleNamespace(zone=item["zone"], date=day, status=status,
                                  quality=item["last"].quality, chlorophyll=point["value"],
                                  lower=point["low"], upper=point["high"], text=tr(language, key))


def stored_rows(request):
    rows = usable().filter(zone__workspace=request.workspace, zone__baseline="ready").exclude(
        bulletin_fr="", bulletin_ar="").select_related("zone").order_by("-date", "zone_id")
    if request.plan.history:
        rows = rows.filter(date__gte=timezone.localdate() - timedelta(days=59))
    else:
        from django.db.models import OuterRef, Subquery
        latest = rows.filter(zone_id=OuterRef("zone_id")).values("pk")[:1]
        rows = rows.filter(pk=Subquery(latest))
    for row in rows:
        language = preferred_language(row, request.language)
        row.text = getattr(row, f"bulletin_{language}", "")
        yield row


def normalize(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold().replace("’", "'"))
                   if not unicodedata.combining(c)).strip()


def archive_context(request, items, demo):
    query = request.GET
    oldest = query.get("order") == "asc"
    rows = sorted(demo_rows(items, request.language) if demo else stored_rows(request),
                  key=lambda row: row.date, reverse=not oldest)
    months = {}
    for row in rows:
        row.key = f"{row.zone.pk}-{row.date.isoformat()}"
        row.month = row.date.strftime("%Y-%m")
        months[row.month] = date_format(row.date, "F Y").capitalize()
        row.label = LABELS[row.status]
        row.advice = tr(request.language, "advice." + row.status)
    if "pdf" in query:
        selected = next((row for row in rows if row.key == query["pdf"]), None)
        if not selected:
            raise Http404
        return {"selected": selected}

    search = normalize(query.get("q", ""))
    month = query.get("month", max(months, default=""))
    status = query.get("status", "")
    matches = [row for row in rows if (not month or month == row.month)
               and (not status or status == row.status) and search in normalize(row.zone.name)]
    number = query.get("page")
    if not number and query.get("item"):
        number = next((i // 5 + 1 for i, row in enumerate(matches) if row.key == query["item"]), 1)
    page = Paginator(matches, 5).get_page(number)
    selected = next((row for row in page if row.key == query.get("item")), page[0] if page else None)
    return {"page": page, "selected": selected, "oldest": oldest, "month": month,
            "months": sorted(months.items(), reverse=True), "labels": LABELS, "status": status}


def bulletin_pdf(language, row, demo):
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_margins(18, 18, 18)
    pdf.add_page()
    fonts = settings.FRONTEND / "assets" / "fonts"
    pdf.add_font("DM", fname=fonts / "dm-sans.ttf")
    pdf.add_font("Arabic", fname=fonts / "arabic.woff2")
    pdf.set_fallback_fonts(["Arabic"])
    pdf.set_text_shaping(True)
    align = "R" if language == "ar" else "L"

    def line(text, size=13, color="#073C30"):
        pdf.set_font("DM", size=size)
        pdf.set_text_color(color)
        pdf.multi_cell(0, size * .55, text, align=align, new_x="LMARGIN", new_y="NEXT")

    pdf.set_fill_color("#003b28")
    pdf.rect(0, 0, 210, 39, "F")
    line("AlgaSat   /   " + tr(language, "zone.bulletin"), 20, "#ccfa56")
    pdf.set_y(49)
    if demo:
        line(tr(language, "dash.demo"))
    line(row.zone.name, 26)
    line(date_format(row.date, "j F Y") + "   ·   " + tr(language, row.label))
    pdf.ln(8)
    line(tr(language, "dash.chl") + "   " + decimal(row.chlorophyll) + " mg/m³", 17)
    if row.lower is not None and row.upper is not None:
        line(tr(language, "home.chart_band") + f"   {decimal(row.lower)} – {decimal(row.upper)} mg/m³")
    line(tr(language, "notes.coverage") + "   " + percent(row.quality))
    for heading, text in [("notes.observation", row.text), ("notes.action", row.advice)]:
        pdf.ln(10)
        line(tr(language, heading), 17)
        line(text, color="#263739")
    pdf.ln(15)
    line(tr(language, "footer.decision"), 10)
    return HttpResponse(bytes(pdf.output()), content_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="AlgaSat-{row.key}.pdf"'})
