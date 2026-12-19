from django.conf import settings

from portal.models import AlertLog
from portal.ui import tr
from .channels import email, telegram, whatsapp


def send_test(request, workspace):
    subject = tr(workspace.language, "alerts.test_subject")
    text = tr(workspace.language, "alerts.test_body")
    results = {}
    for channel in workspace.channels:
        outcome = "unavailable"
        try:
            if channel == "email" and settings.EMAIL_HOST and settings.DEFAULT_FROM_EMAIL:
                outcome = email.deliver(request, workspace, subject, text)
            if channel == "telegram" and settings.TELEGRAM_TOKEN and workspace.telegram_chat_id:
                outcome = telegram.deliver(workspace, subject, text)
            if channel == "whatsapp" and whatsapp.configured() and workspace.whatsapp_number:
                outcome = whatsapp.deliver(workspace.whatsapp_number, f"{subject}\n{text}", workspace.language)
        except (OSError, ValueError):
            outcome = "failed"
        AlertLog.objects.create(workspace=workspace, channel=channel, outcome=outcome)
        results[channel] = "alerts." + outcome
    return results
