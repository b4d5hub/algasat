"""WhatsApp Business Cloud API (Meta). Business-initiated messages outside the 24-hour
customer window need an approved template: set WHATSAPP_TEMPLATE (body parameters:
1 = zone name, 2 = status, 3 = date, 4 = layer). Without a template a plain text
message is sent, which Meta only delivers inside an open conversation window."""
import json
from urllib.request import Request, urlopen

from django.conf import settings


def configured():
    return bool(settings.WHATSAPP_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID)


def payload(number, text, lang, params=None):
    to = number.lstrip("+").replace(" ", "")
    if settings.WHATSAPP_TEMPLATE and params:
        return {"messaging_product": "whatsapp", "to": to, "type": "template", "template": {
            "name": settings.WHATSAPP_TEMPLATE, "language": {"code": "ar" if lang == "ar" else "fr"},
            "components": [{"type": "body", "parameters": [{"type": "text", "text": str(p)} for p in params]}]}}
    return {"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text[:4000]}}


def deliver(number, text, lang, params=None):
    url = f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    request = Request(url, data=json.dumps(payload(number, text, lang, params)).encode(), method="POST",
                      headers={"Content-Type": "application/json", "Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"})
    with urlopen(request, timeout=8) as response:
        return "sent" if json.load(response).get("messages") else "failed"
