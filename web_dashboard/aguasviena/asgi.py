"""ASGI config for Águas Viena project."""
import os
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "aguasviena.settings")
application = get_asgi_application()
