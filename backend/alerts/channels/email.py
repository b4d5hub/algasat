from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.urls import reverse

from portal.ui import tr

OPT_OUT_SALT = "algasat.recipient"


def deliver(request, workspace, subject, text):
    ok = send_mail(subject, text, settings.DEFAULT_FROM_EMAIL, [workspace.user.email]) == 1
    for recipient in workspace.recipients.all():
        token = signing.dumps(recipient.pk, salt=OPT_OUT_SALT)
        link = request.build_absolute_uri(reverse("unsubscribe", args=[token]))
        body = f"{text}\n\n{tr(workspace.language, 'alerts.optout')}: {link}"
        ok = (send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient.email]) == 1) and ok
    return "sent" if ok else "failed"
