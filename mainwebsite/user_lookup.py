"""
Finding a user by primary key, in a way that also works on Aurora DSQL.

aurora_dsql_fixes makes ``User._meta.pk`` a UUIDField, but ``User._meta.get_field("id")``
still resolves to the original AutoField (see the note in patch_user_pk_field). Every
ORM lookup by ``pk`` or ``id`` goes through get_field, so in production
``User.objects.get(pk=<uuid>)`` raises "Field 'id' expected a number". That includes
the lookup Django's ModelBackend runs on every request to load the signed-in user,
and the one behind ``some_passkey.user``.

On Aurora this matches the id column with plain SQL instead. Elsewhere (SQLite, tests)
it is the ordinary ORM lookup.
"""

import uuid

from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User
from django.db import models


def uuid_users():
    return isinstance(User._meta.pk, models.UUIDField)


def get_user_by_pk(pk):
    """The user with this primary key. Raises User.DoesNotExist, also for a value
    that cannot be a key at all."""
    if uuid_users():
        try:
            key = str(uuid.UUID(str(pk)))
        except (TypeError, ValueError, AttributeError):
            raise User.DoesNotExist(f"{pk!r} is not a user id")
        return User.objects.extra(where=["auth_user.id = %s"], params=[key]).get()
    try:
        return User.objects.get(pk=pk)
    except (TypeError, ValueError):
        raise User.DoesNotExist(f"{pk!r} is not a user id")


class AuroraSafeModelBackend(ModelBackend):
    """ModelBackend whose per-request user lookup works with UUID ids on Aurora."""

    def get_user(self, user_id):
        try:
            user = get_user_by_pk(user_id)
        except User.DoesNotExist:
            return None
        return user if self.user_can_authenticate(user) else None
