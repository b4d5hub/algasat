"""Deliver queued status changes through the workspace's enabled channels."""
import logging

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.urls import reverse
from django.utils import timezone

from billing.services import active_plan
from portal.models import AlertLog
from .channels import telegram, whatsapp
from .channels.email import OPT_OUT_SALT
from .messages import STATUS, LAYER, notification, t
from .models import StatusNotification

log = logging.getLogger("algasat.alerts")


def _email(workspace, subject, body):
    if not (settings.EMAIL_HOST and settings.DEFAULT_FROM_EMAIL):
        return "unavailable"
    ok = send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [workspace.user.email]) == 1
    for recipient in workspace.recipients.all():
        token = signing.dumps(recipient.pk, salt=OPT_OUT_SALT)
        link = settings.SITE_URL.rstrip("/") + reverse("unsubscribe", args=[token])
        ok = (send_mail(subject, f"{body}\n\n{link}", settings.DEFAULT_FROM_EMAIL, [recipient.email]) == 1) and ok
    return "sent" if ok else "failed"


def _whatsapp(workspace, item, body):
    if not (whatsapp.configured() and workspace.whatsapp_number):
        return "unavailable"
    lang = workspace.language
    params = [item.zone.name, t(STATUS, item.status, lang), item.observation_date.isoformat(), t(LAYER, item.layer, lang)]
    return whatsapp.deliver(workspace.whatsapp_number, body, lang, params)


def send_pending(limit=200):
    sent = 0
    for item in StatusNotification.objects.filter(sent_at__isnull=True).select_related("zone__workspace__user")[:limit]:
        workspace = item.zone.workspace
        outcome = {}
        if not item.zone.alerts_enabled:
            outcome["skipped"] = "alerts_disabled"
        elif active_plan(workspace) and not item.synthetic:
            subject, body = notification(item.zone, item.layer, item.status, item.previous_status or None,
                                         item.observation_date, workspace.language)
            for channel in workspace.channels:
                try:
                    if channel == "email":
                        outcome[channel] = _email(workspace, subject, body)
                    elif channel == "whatsapp":
                        outcome[channel] = _whatsapp(workspace, item, body)
                    elif channel == "telegram":
                        outcome[channel] = (telegram.deliver(workspace, subject, body)
                                            if settings.TELEGRAM_TOKEN and workspace.telegram_chat_id else "unavailable")
                except (OSError, ValueError) as exc:
                    log.warning("alert %s via %s failed: %s", item.pk, channel, exc)
                    outcome[channel] = "failed"
                AlertLog.objects.create(workspace=workspace, channel=channel, outcome=outcome.get(channel, "unavailable"))
        else:
            outcome["skipped"] = "synthetic" if item.synthetic else "no_active_plan"
        item.outcome, item.sent_at = outcome, timezone.now()
        item.save(update_fields=["outcome", "sent_at"])
        sent += 1
    return sent
