import os

from django.conf import settings
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()

# The local SQLite demo needs a writable, initialized database on cold start.
if settings.VERCEL_TEMP_DB:
    from django.core.management import call_command

    call_command("migrate", interactive=False, verbosity=0)
