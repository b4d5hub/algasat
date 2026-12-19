"""Site reports (B3, per-unit offer): historical statistics for a zone or any drawn polygon.

Runs in the worker, never in a web request. Per layer: monthly median and spread, seasonal
curve, share of days above the period's own monthly Q95, data coverage per month; for SST,
marine-heatwave days and the longest event (Hobday et al. 2016 on the area series).
Outputs a CSV and a PDF in object storage. The report measures neither toxins nor the
bacteriological quality of bathing water.
"""
import csv
import io
import logging
import tempfile
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

import numpy as np
from django.utils import timezone
from shapely.geometry import mapping, shape

from . import layers as L
from .core import geo
from .core import heatwave as mhw
from .core.decode import DecodeError, Grid
from .models import SiteReport
from .services import conf, decode, history_assets
from .storage import fetch_verified, report_prefix, store
from .zones import aoi_for

log = logging.getLogger("algasat.reports")
DISCLAIMER = ("Ce rapport décrit des indicateurs satellitaires historiques. Il ne mesure ni les toxines "
              "ni la qualité bactériologique des eaux de baignade. Seule une analyse en laboratoire fait foi.")
LABELS_FR = {"chl": ("Chlorophylle-a", "mg/m³"), "sst": ("Température de surface de la mer", "°C"),
             "spm": ("Matières en suspension", "g/m³")}
MONTHS_FR = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def daily_series(polygon, aoi, layer, start, end, c):
    """[(date, values_inside_zone)] from historical and NRT assets (latest revision per date)."""
    st, out = store(), []
    assets = [a for a in history_assets(aoi, layer, end + timedelta(days=1)) if a.observation_date >= start]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for asset in assets:
            path = Path(tmp) / "a.nc"
            fetch_verified(st, asset.object_key, asset.sha256, path)
            try:
                field = decode(path, layer, c)
            except DecodeError:
                continue
            window = geo.window_slices(field.grid, polygon.bounds)
            if window is None:
                continue
            rows, cols = window
            sub = Grid(lat=field.grid.lat[rows], lon=field.grid.lon[cols])
            mask = geo.zone_mask(sub, mapping(polygon))
            out.append((asset.observation_date, field.values[rows, cols][mask], asset.synthetic))
    return out


def summarise(series, layer, min_coverage):
    if not series:
        return {"days": [], "monthly": [], "seasonal": [], "share_above_q95": None, "valid_days": 0}
    water = None
    for _, values, _ in series:
        finite = np.isfinite(values)
        water = finite if water is None else (water | finite)
    n_water = int(water.sum()) if water is not None else 0
    days = []
    for day, values, synthetic in series:
        valid = values[np.isfinite(values)]
        coverage = valid.size / n_water if n_water else None
        ok = coverage is not None and coverage >= min_coverage
        days.append({"date": day, "coverage": coverage, "valid": ok, "synthetic": synthetic,
                     "median": float(np.median(valid)) if ok else None,
                     "mean": float(np.mean(valid)) if ok else None})
    valid_days = [d for d in days if d["valid"]]
    by_month = defaultdict(list)
    for d in valid_days:
        by_month[d["date"].month].append(d["median"])
    q95 = {m: float(np.quantile(v, 0.95, method="linear")) for m, v in by_month.items() if len(v) >= 5}
    for d in days:
        d["above_q95"] = bool(d["valid"] and d["date"].month in q95 and d["median"] > q95[d["date"].month])
    monthly = defaultdict(list)
    for d in days:
        monthly[(d["date"].year, d["date"].month)].append(d)
    monthly_rows = []
    for (y, m), items in sorted(monthly.items()):
        values = [d["median"] for d in items if d["valid"]]
        monthly_rows.append({"month": f"{y}-{m:02d}", "valid_days": len(values), "days": len(items),
                             "coverage": len(values) / len(items),
                             "median": float(np.median(values)) if values else None,
                             "p25": float(np.quantile(values, .25)) if values else None,
                             "p75": float(np.quantile(values, .75)) if values else None})
    seasonal = []
    for m in range(1, 13):
        v = by_month.get(m, [])
        seasonal.append({"month": m, "n": len(v), "median": float(np.median(v)) if v else None,
                         "p25": float(np.quantile(v, .25)) if v else None,
                         "p75": float(np.quantile(v, .75)) if v else None})
    result = {"days": days, "monthly": monthly_rows, "seasonal": seasonal, "valid_days": len(valid_days),
              "share_above_q95": (sum(d["above_q95"] for d in valid_days) / len(valid_days)) if valid_days else None}
    if layer.heatwave and valid_days:
        dates = [d["date"] for d in valid_days]
        clim = mhw.climatology_p90(dates, np.array([d["mean"] for d in valid_days], np.float32)[:, None])[:, 0]
        series_mean = {d["date"]: d["mean"] for d in valid_days}
        thresholds = {day: float(clim[mhw.doy(day) - 1]) for day in dates}
        found = mhw.events(series_mean, thresholds)
        for d in days:
            d["heatwave"] = any(s <= d["date"] <= e for s, e in found)
        result.update(heatwave_days=mhw.heatwave_days(found), longest_heatwave_days=mhw.longest(found),
                      heatwave_events=[[s.isoformat(), e.isoformat()] for s, e in found],
                      heatwave_years=len({d.year for d in dates}))
    return result


def write_csv(results):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["layer", "units", "date", "median", "mean", "coverage", "valid", "above_monthly_q95",
                     "heatwave", "synthetic"])
    for key, r in results.items():
        for d in r["days"]:
            writer.writerow([key, L.LAYERS[key].units, d["date"].isoformat(), d["median"], d["mean"],
                             None if d["coverage"] is None else round(d["coverage"], 4), d["valid"], d["above_q95"],
                             d.get("heatwave", ""), d["synthetic"]])
    return buffer.getvalue().encode("utf-8")


def write_pdf(path, report, results):
    from xml.sax.saxutils import escape
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    story = [Paragraph(f"AlgaSat — Rapport de site : {escape(report.name)}", styles["Title"]),
             Paragraph(f"Période : {report.period_start} → {report.period_end}", styles["Normal"]),
             Paragraph(DISCLAIMER, styles["Italic"]), Spacer(1, 0.4 * cm)]
    if any(d["synthetic"] for r in results.values() for d in r["days"]):
        story.append(Paragraph("<b>Données de démonstration synthétiques — pas des observations satellitaires.</b>",
                               styles["Normal"]))
    tmpdir = Path(path).parent
    for key, r in results.items():
        layer = L.LAYERS[key]
        label, unit = LABELS_FR[key]
        story.append(Paragraph(f"{label} ({unit})", styles["Heading2"]))
        share = "n/d" if r["share_above_q95"] is None else f"{100 * r['share_above_q95']:.1f} %"
        lines = [f"Jours valides : {r['valid_days']}", f"Part des jours au-dessus du Q95 mensuel : {share}"]
        if layer.heatwave and "heatwave_days" in r:
            lines.append(f"Jours de vague de chaleur marine : {r['heatwave_days']} ; épisode le plus long : "
                         f"{r['longest_heatwave_days']} jours (climatologie calculée sur {r['heatwave_years']} année(s))")
        for line in lines:
            story.append(Paragraph(line, styles["Normal"]))
        seasonal = r["seasonal"]
        if any(s["median"] is not None for s in seasonal):
            fig, ax = plt.subplots(figsize=(6.5, 2.6), dpi=120)
            xs = [s["month"] for s in seasonal if s["median"] is not None]
            ax.plot(xs, [s["median"] for s in seasonal if s["median"] is not None], marker="o", color="#0b6e8a")
            ax.fill_between(xs, [s["p25"] for s in seasonal if s["median"] is not None],
                            [s["p75"] for s in seasonal if s["median"] is not None], alpha=.2, color="#0b6e8a")
            ax.set_xticks(range(1, 13), MONTHS_FR, fontsize=7)
            ax.set_ylabel(unit)
            ax.set_title("Courbe saisonnière (médiane, quartiles)", fontsize=9)
            fig.tight_layout()
            chart = tmpdir / f"{key}.png"
            fig.savefig(chart)
            plt.close(fig)
            story.append(Image(str(chart), width=16 * cm, height=6.4 * cm))
        rows = [["Mois", "Jours valides", "Couverture", "Médiane", "P25", "P75"]]
        for m in r["monthly"][-24:]:
            fmt = (lambda v: "—" if v is None else f"{v:.2f}")
            rows.append([m["month"], f"{m['valid_days']}/{m['days']}", f"{100 * m['coverage']:.0f} %",
                         fmt(m["median"]), fmt(m["p25"]), fmt(m["p75"])])
        table = Table(rows, repeatRows=1)
        table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6f2f5")),
                                   ("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), .25, colors.grey)]))
        story += [Spacer(1, 0.2 * cm), table, Spacer(1, 0.4 * cm)]
    SimpleDocTemplate(str(path), pagesize=A4, title=f"AlgaSat {report.name}").build(story)


def run(report):
    c = conf()
    SiteReport.objects.filter(pk=report.pk).update(status="RUNNING")
    try:
        polygon = shape(report.geometry)
        aoi = aoi_for(polygon)
        if aoi is None:
            raise ValueError("the area is outside the supported regions")
        results = {key: summarise(daily_series(polygon, aoi, L.layer(key), report.period_start, report.period_end, c),
                                  L.layer(key), L.layer(key).thresholds["min_coverage"]) for key in report.layers}
        prefix = report_prefix(report.id)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            csv_path, pdf_path = Path(tmp) / "report.csv", Path(tmp) / "report.pdf"
            csv_path.write_bytes(write_csv(results))
            write_pdf(pdf_path, report, results)
            store().put_file(prefix + "report.csv", csv_path, "text/csv")
            store().put_file(prefix + "report.pdf", pdf_path, "application/pdf")
        summary = {key: {k: v for k, v in r.items() if k not in ("days",)} for key, r in results.items()}
        SiteReport.objects.filter(pk=report.pk).update(
            status="SUCCEEDED", finished_at=timezone.now(), csv_key=prefix + "report.csv", pdf_key=prefix + "report.pdf",
            summary=summary | {"synthetic": any(d["synthetic"] for r in results.values() for d in r["days"])})
    except Exception as exc:  # noqa: BLE001
        log.exception("site report %s failed", report.pk)
        SiteReport.objects.filter(pk=report.pk).update(status="FAILED", error=f"{type(exc).__name__}: {exc}",
                                                       finished_at=timezone.now())
    report.refresh_from_db()
    return report


def run_pending(limit=10):
    return [run(r) for r in SiteReport.objects.filter(status="PENDING").order_by("created_at")[:limit]]
