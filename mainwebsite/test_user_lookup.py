from unittest import mock

from django.contrib.auth.models import User
from django.test import Client, TestCase

from mainwebsite.user_lookup import AuroraSafeModelBackend, get_user_by_pk


class UserLookupTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("tilo", "tilo@example.com")

    def test_finds_a_user_by_pk(self):
        self.assertEqual(get_user_by_pk(self.user.pk), self.user)
        self.assertEqual(get_user_by_pk(str(self.user.pk)), self.user)

    def test_junk_is_not_found_rather_than_an_error(self):
        for junk in ["not-a-number", None, "", 99999]:
            with self.assertRaises(User.DoesNotExist):
                get_user_by_pk(junk)

    def test_on_aurora_the_lookup_is_plain_sql_and_rejects_non_uuids(self):
        with mock.patch("mainwebsite.user_lookup.uuid_users", return_value=True):
            with self.assertRaises(User.DoesNotExist):
                get_user_by_pk("da961730-f952-4226-bc94-56ae4932e494")  # runs the SQL
            with self.assertRaises(User.DoesNotExist):
                get_user_by_pk("1 OR 1=1")

    def test_the_backend_loads_the_signed_in_user(self):
        backend = AuroraSafeModelBackend()
        self.assertEqual(backend.get_user(self.user.pk), self.user)
        self.assertIsNone(backend.get_user("nope"))
        self.user.is_active = False
        self.user.save()
        self.assertIsNone(backend.get_user(self.user.pk))

    def test_a_signed_in_session_survives_the_next_request(self):
        c = Client()
        c.force_login(self.user)
        r = c.get("/projects/video-factory/state")  # JSON, so no static files needed
        self.assertEqual(r.wsgi_request.user, self.user)
