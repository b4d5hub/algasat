"""Public illustrative data only; never persisted to customer observations."""
from datetime import date
from types import SimpleNamespace

DEMO_DATE = date(2026, 12, 1)
BULLETIN_FR = "La chlorophylle dépasse sa plage saisonnière habituelle. Vérifiez les conditions sur votre zone et organisez une observation sur le terrain."
BULLETIN_AR = "يتجاوز الكلوروفيل نطاقه الموسمي المعتاد. تحققوا من الظروف في منطقتكم ونظموا معاينة ميدانية."
SAMPLE = SimpleNamespace(date=DEMO_DATE, quality=.92, chlorophyll=2.7, median=1.5,
                         bulletin_fr=BULLETIN_FR, bulletin_ar=BULLETIN_AR)
