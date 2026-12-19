import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()

# The local SQLite demo needs a writable, initialized database on cold start.
if os.getenv("VERCEL") == "1" and not os.getenv("ALGASAT_DB"):
    from django.core.management import call_command

    call_command("migrate", interactive=False, verbosity=0)
