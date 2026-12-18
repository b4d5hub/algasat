"""Choose the first available language when showing a stored bulletin."""


def preferred_language(observation, language):
    if not observation:
        return None
    if observation.bulletin_ar and (language == "ar" or not observation.bulletin_fr):
        return "ar"
    return "fr" if observation.bulletin_fr else None
