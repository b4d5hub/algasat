"""Public illustrative data only; never persisted to customer observations."""
from datetime import date, timedelta
from random import Random
from types import SimpleNamespace

DEMO_DATE = date(2026, 12, 1)
BULLETIN_FR = "La chlorophylle dépasse sa plage saisonnière habituelle. Prévoyez une vérification sur le terrain."
BULLETIN_AR = "يتجاوز الكلوروفيل نطاقه الموسمي المعتاد. تحققوا من الظروف في منطقتكم ونظموا معاينة ميدانية."
SAMPLE = SimpleNamespace(date=DEMO_DATE, quality=.92, chlorophyll=2.7, median=1.5,
                         bulletin_fr=BULLETIN_FR, bulletin_ar=BULLETIN_AR)


DEMO_REPORTS = [
    SimpleNamespace(site=site, date=date(2026, month, day), period=period,
                    pdf=f"demo/{slug}.pdf" if slug else "", tile=tile)
    for site, month, day, period, slug, tile in [
        ("Baie d’Agadir", 12, 18, "2021 – 2025", "agadir", 2),
        ("Imsouane", 12, 16, "2021 – 2025", "imsouane", 3),
        ("Taghazout", 12, 19, "2021 – 2025", "", 1),
        ("Essaouira", 11, 8, "2020 – 2024", "essaouira", 4),
        ("Sidi Ifni", 10, 23, "2021 – 2025", "sidi-ifni", 5),
        ("Dakhla", 9, 12, "2020 – 2024", "dakhla", 6),
    ]
]


def dashboard_items(session=None):
    """Illustrative data for the development preview, independent of the database."""
    end = date(2026, 12, 19)
    rng = Random(18)
    items = []
    for name, lat, lon, status, level, quality in [
        ("Tifnit", 30.20, -9.74, "priority", 3.8, .94),
        ("Sidi R’bat", 30.085, -9.80, "watch", 2.4, .89),
        ("Aglou", 29.805, -9.93, "normal", 1.3, .96),
    ]:
        zone = SimpleNamespace(name=name, latitude=lat, longitude=lon, size=15 if name == "Tifnit" else 8, pk=len(items) + 1)
        if session is not None:
            vars(zone).update(session.get(f"demo_zone_{zone.pk}", {}))
            zone.alerts_enabled = session.get(f"demo_alerts_{zone.pk}", True)
        values = []
        for offset in range(59, -1, -1):
            base = rng.uniform(1.25, 1.8)
            value = base + (level - base) * max(0, 1 - offset / 9) ** 2
            if name == "Tifnit" and offset < 8:
                value = {7: 1.9, 4: 2.4, 2: 2.9, 0: 3.8}.get(offset)
            elif name == "Sidi R’bat" and offset == 2:
                value = 1.9
            signal = status if offset == 0 else "watch" if value and value > 2 else "normal"
            values.append({"date": end - timedelta(days=offset), "value": round(value, 2) if value else None, "status": signal,
                           "low": 1, "high": 2})
        items.append({"zone": zone, "status": status, "age": 0, "values": values,
                      "last": SimpleNamespace(date=end, chlorophyll=level, quality=quality, lower=1, upper=2)})
    return items
