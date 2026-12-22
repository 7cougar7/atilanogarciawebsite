"""
Production settings for the browser tests in .github/workflows/checks.yml.

Everything is as on the live site (HTTPS, secure cookies, hashed static files, security
headers, real error pages) except the Aurora database.
"""

import os

from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F401,F403
from .settings import BASE_DIR, DEBUG

if os.environ.get("CI") != "true":
    raise ImproperlyConfigured("settings_ci is only for the automated checks")
if DEBUG:
    raise ImproperlyConfigured("settings_ci tests production mode: set DEBUG=false")

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.path.join(BASE_DIR, "ci.sqlite3"),
    }
}
