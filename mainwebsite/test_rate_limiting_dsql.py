from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase

from mainwebsite.models import MagicLinkRequest
from mainwebsite.rate_limiting import MagicLinkRateLimiter


class MagicLinkLimiterOnAuroraTests(TestCase):
    """On Aurora DSQL, User ids are UUIDs but the MagicLinkRequest foreign key still
    expects integers. The limiter must neither look up nor insert through it there."""

    def setUp(self):
        self.user = User.objects.create_user("tilo", "tilo@example.com")

    def test_the_raw_insert_records_the_request(self):
        limiter = MagicLinkRateLimiter()
        with mock.patch("mainwebsite.rate_limiting._uuid_users", return_value=True):
            limiter.record_request(self.user, self.user.email, "10.0.0.1", "ua")
        self.assertEqual(
            MagicLinkRequest.objects.filter(email="tilo@example.com").count(), 1
        )

    def test_requests_are_counted_by_email_not_the_user_key(self):
        limiter = MagicLinkRateLimiter()
        with mock.patch("mainwebsite.rate_limiting._uuid_users", return_value=True):
            for _ in range(limiter.per_user_limit):
                limiter.record_request(self.user, self.user.email, "10.0.0.2")
        with mock.patch.object(
            MagicLinkRequest.objects, "filter", wraps=MagicLinkRequest.objects.filter
        ) as spy:
            limited, reason, retry = limiter.is_rate_limited(self.user, "10.0.0.3")
        self.assertTrue(limited)
        self.assertGreater(retry, 0)
        for call in spy.call_args_list:
            self.assertNotIn("user", call.kwargs)
