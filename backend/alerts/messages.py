"""French / Arabic alert texts. Advice per zone type belongs here, not in processing (B2.4).

Wording rule: AlgaSat never says a zone is toxic or safe. Every message says that the
indicator does not measure toxins and that laboratory analysis is the authority.
"""
STATUS = {
    "NORMAL": {"fr": "Normal", "ar": "عادي"},
    "VIGILANCE": {"fr": "Vigilance", "ar": "يقظة"},
    "PRELEVEMENT_PRIORITAIRE": {"fr": "Prélèvement prioritaire", "ar": "أخذ عينات ذو أولوية"},
    "NO_DATA": {"fr": "Pas de donnée récente", "ar": "لا توجد بيانات حديثة"},
}
LAYER = {
    "chl": {"fr": "chlorophylle", "ar": "الكلوروفيل"},
    "sst": {"fr": "température de surface de la mer", "ar": "حرارة سطح البحر"},
    "spm": {"fr": "matières en suspension (turbidité)", "ar": "المواد العالقة (العكارة)"},
}
DISCLAIMER = {
    "fr": "Indicateur satellitaire : il ne mesure pas les toxines. Seule une analyse en laboratoire fait foi.",
    "ar": "مؤشر فضائي لا يقيس السموم. التحليل المخبري وحده هو المرجع.",
}
SITUATION = {
    "NORMAL": {"fr": "Les valeurs sont revenues dans la plage saisonnière habituelle.",
               "ar": "عادت القيم إلى نطاقها الموسمي المعتاد."},
    "VIGILANCE": {"fr": "Une variation inhabituelle est observée par rapport à la normale saisonnière.",
                  "ar": "لوحظ تغير غير معتاد مقارنة بالمعدل الموسمي."},
    "PRELEVEMENT_PRIORITAIRE": {"fr": "Une anomalie marquée est observée sur une partie importante de la zone.",
                                "ar": "لوحظ شذوذ واضح على جزء مهم من المنطقة."},
}
# (zone kind, layer) -> advice for VIGILANCE / PRELEVEMENT_PRIORITAIRE
ADVICE = {
    ("farm", "chl"): {"fr": "Organisez un prélèvement et faites analyser les échantillons par un laboratoire agréé.",
                      "ar": "نظموا أخذ عينات وحللوها في مختبر معتمد."},
    ("farm", "sst"): {"fr": "Surveillez l'état des animaux et adaptez les manipulations pendant l'épisode chaud.",
                      "ar": "راقبوا حالة الحيوانات وكيّفوا العمليات خلال فترة الحرارة."},
    ("farm", "spm"): {"fr": "Eau plus turbide que d'habitude : surveillez la croissance et l'envasement.",
                      "ar": "المياه أكثر عكارة من المعتاد: راقبوا النمو وتراكم الرواسب."},
    ("desalination_intake", "spm"): {"fr": "Surveillez les filtres et la turbidité à la prise d'eau.",
                                     "ar": "راقبوا المرشحات والعكارة عند مأخذ المياه."},
    ("desalination_intake", "chl"): {"fr": "Surveillez le colmatage des filtres et la qualité de l'eau brute.",
                                     "ar": "راقبوا انسداد المرشحات وجودة المياه الخام."},
    ("desalination_intake", "sst"): {"fr": "Anticipez l'effet de la température sur le prétraitement.",
                                     "ar": "توقعوا تأثير الحرارة على المعالجة الأولية."},
}
GENERIC_ADVICE = {"fr": "Vérifiez les conditions sur le terrain.", "ar": "تحققوا من الظروف ميدانياً."}


def t(table, key, lang):
    return table[key]["ar" if lang == "ar" else "fr"]


def advice(kind, layer, lang):
    return (ADVICE.get((kind, layer)) or GENERIC_ADVICE)["ar" if lang == "ar" else "fr"]


def bulletin(zone, layer, status, lang):
    """Short bulletin shown on the zone page."""
    if status == "NO_DATA":
        return t(STATUS, "NO_DATA", lang)
    parts = [f"{t(LAYER, layer, lang).capitalize() if lang != 'ar' else t(LAYER, layer, lang)} — {t(STATUS, status, lang)}.",
             t(SITUATION, status, lang)]
    if status != "NORMAL":
        parts.append(advice(zone.kind, layer, lang))
    parts.append(t({"d": DISCLAIMER}, "d", lang))
    return " ".join(parts)


def notification(zone, layer, status, previous, day, lang):
    """(subject, body) for a status change."""
    subject = f"AlgaSat · {zone.name} · {t(STATUS, status, lang)}"
    change = (f"{t(STATUS, previous, lang)} → {t(STATUS, status, lang)}" if previous
              else t(STATUS, status, lang))
    if lang == "ar":
        head = f"المنطقة «{zone.name}» — {t(LAYER, layer, lang)} — {day.isoformat()}: {change}"
    else:
        head = f"Zone « {zone.name} » — {t(LAYER, layer, lang)} — {day.isoformat()} : {change}"
    return subject, f"{head}\n\n{bulletin(zone, layer, status, lang)}"
