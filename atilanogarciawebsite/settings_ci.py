"""
Production settings for the browser tests in .github/workflows/checks.yml.

Everything is as on the live site (hashed static files, security headers, real error
pages), except for what cannot exist on a test machine: the Aurora database and HTTPS.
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

# The test server speaks plain HTTP
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
