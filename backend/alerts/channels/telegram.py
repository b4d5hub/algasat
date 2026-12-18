import json
from urllib.request import Request, urlopen

from django.conf import settings


def deliver(workspace, subject, text):
    body = json.dumps({"chat_id": workspace.telegram_chat_id, "text": f"{subject}\n{ text }"}).encode()
    message = Request(f"https://api.telegram.org/bot{settings.TELEGRAM_TOKEN}/sendMessage",
                      data=body, headers={"Content-Type": "application/json"})
    with urlopen(message, timeout=6) as response:
        return "sent" if json.load(response).get("ok") else "failed"
