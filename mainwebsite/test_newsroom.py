import hashlib
import hmac
import json
import tempfile
import time
from datetime import datetime, timedelta, timezone

from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings
from django.urls import reverse

KEY = "test-key"


def signed(body, ts=None, key=KEY):
    ts = int(time.time()) if ts is None else ts
    sig = hmac.new(key.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return {"HTTP_X_NEWSROOM_TIME": str(ts), "HTTP_X_NEWSROOM_SIGNATURE": sig}


def snapshot(**extra):
    data = {
        "boot": "abc",
        "open": {"state": {"active": "writer"}, "events": [], "board": {"queue": []}},
        "owner": {"usdToday": 1.25, "cap": 5, "problems": [{"text": "secret error"}]},
        "acks": [],
    }
    data.update(extra)
    return json.dumps(data).encode()


# Plain static storage: the manifest is only built by collectstatic at deploy time.
PLAIN_STATIC = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


@override_settings(NEWSROOM_KEY=KEY, NEWSROOM_OWNERS=[], STORAGES=PLAIN_STATIC)
class NewsroomTests(TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.settings_override = override_settings(NEWSROOM_DIR=self.dir.name)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(self.dir.cleanup)
        self.ingest = reverse("mainwebsite:newsroom_ingest")
        self.state = reverse("mainwebsite:newsroom_state")
        self.command = reverse("mainwebsite:newsroom_command")

    def push(self, body=None, **headers):
        body = body or snapshot()
        return self.client.post(
            self.ingest,
            body,
            content_type="application/json",
            **(headers or signed(body)),
        )

    def owner_client(self, superuser=True, passkey=True):
        user = User.objects.create_user(
            "tilo", "t@example.com", "pw", is_superuser=superuser
        )
        c = Client(enforce_csrf_checks=True)
        c.force_login(user)
        if passkey:
            s = c.session
            s["passkey_authenticated"] = True
            s["passkey_last_activity"] = time.time()
            s.save()
        c.get(reverse("mainwebsite:newsroom"))  # sets the CSRF cookie, like the page
        return c

    def test_signature_matches_the_mac(self):
        # the same value is pinned in the video factory's test/push.test.ts
        expected = "8889d75d783b4f7273654d592b3c6f9764377439b509e4c36f6b53be54145831"
        got = hmac.new(b"test-key", b'1766000000.{"a":1}', hashlib.sha256).hexdigest()
        self.assertEqual(got, expected)

    def test_only_signed_fresh_snapshots_are_taken(self):
        body = snapshot()
        self.assertEqual(self.push(body, **signed(body, key="wrong")).status_code, 403)
        self.assertEqual(
            self.push(body, **signed(body, ts=int(time.time()) - 3600)).status_code, 403
        )
        self.assertEqual(
            self.push(
                body, HTTP_X_NEWSROOM_TIME="x", HTTP_X_NEWSROOM_SIGNATURE="y"
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get(self.state).status_code, 204)
        self.assertEqual(self.push(body).status_code, 200)
        self.assertEqual(self.client.get(self.state).status_code, 200)

    def test_an_old_request_cannot_be_played_again(self):
        now = int(time.time())
        first, second = snapshot(boot="one"), snapshot(boot="two")
        self.assertEqual(self.push(second, **signed(second, ts=now)).status_code, 200)
        self.assertEqual(
            self.push(first, **signed(first, ts=now - 10)).status_code, 409
        )
        self.assertEqual(self.client.get(self.state).json()["boot"], "two")

    @override_settings(NEWSROOM_KEY="")
    def test_nothing_is_accepted_without_a_key(self):
        body = snapshot()
        self.assertEqual(self.push(body, **signed(body, key="")).status_code, 403)

    def test_bad_shapes_are_refused(self):
        body = b'{"open": 1}'
        self.assertEqual(self.push(body).status_code, 400)

    def test_the_public_never_sees_spend_or_problems(self):
        self.push()
        public = self.client.get(self.state).json()
        self.assertFalse(public["owner"])
        self.assertNotIn("mine", public)
        self.assertNotIn("1.25", json.dumps(public))
        self.assertNotIn("secret error", json.dumps(public))

    def test_the_owner_with_a_passkey_sees_spend(self):
        self.push()
        mine = self.owner_client().get(self.state).json()
        self.assertTrue(mine["owner"])
        self.assertEqual(mine["mine"]["usdToday"], 1.25)

    def test_no_passkey_or_not_an_owner_means_view_only(self):
        self.push()
        self.assertFalse(
            self.owner_client(passkey=False).get(self.state).json()["owner"]
        )
        User.objects.all().delete()
        self.assertFalse(
            self.owner_client(superuser=False).get(self.state).json()["owner"]
        )

    @override_settings(NEWSROOM_OWNERS=["tilo"])
    def test_named_owners_count_too(self):
        self.push()
        self.assertTrue(
            self.owner_client(superuser=False).get(self.state).json()["owner"]
        )

    def _csrf(self, c):
        return {"HTTP_X_CSRFTOKEN": c.cookies["csrftoken"].value}

    def test_commands_need_the_owner_and_csrf(self):
        anon = Client(enforce_csrf_checks=True)
        anon.get(reverse("mainwebsite:newsroom"))
        r = anon.post(
            self.command,
            '{"action": "pause"}',
            content_type="application/json",
            **self._csrf(anon),
        )
        self.assertEqual(r.status_code, 403)
        c = self.owner_client()
        no_token = c.post(
            self.command, '{"action": "pause"}', content_type="application/json"
        )
        self.assertEqual(no_token.status_code, 403)
        bad = c.post(
            self.command,
            '{"action": "rm"}',
            content_type="application/json",
            **self._csrf(c),
        )
        self.assertEqual(bad.status_code, 400)
        ok = c.post(
            self.command,
            '{"action": "publish-now"}',
            content_type="application/json",
            **self._csrf(c),
        )
        self.assertEqual(ok.status_code, 202)

    def test_the_mac_gets_each_command_once_and_reports_back(self):
        c = self.owner_client()
        cid = c.post(
            self.command,
            '{"action": "pause"}',
            content_type="application/json",
            **self._csrf(c),
        ).json()["id"]
        given = self.push().json()["commands"]
        self.assertEqual([(x["id"], x["action"]) for x in given], [(cid, "pause")])
        self.assertEqual(self.push().json()["commands"], [])
        self.push(snapshot(acks=[{"id": cid, "ok": True, "message": "Paused"}]))
        result = c.get(self.state).json()["mine"]["commands"][-1]["result"]
        self.assertEqual(result, {"ok": True, "message": "Paused"})

    def test_one_video_can_be_published_only_if_it_is_waiting(self):
        self.push(
            snapshot(
                open={
                    "state": {},
                    "events": [],
                    "board": {"queue": [{"slug": "tall-order"}]},
                }
            )
        )
        c = self.owner_client()

        def ask(body):
            return c.post(
                self.command,
                json.dumps(body),
                content_type="application/json",
                **self._csrf(c),
            )

        for bad in (
            {"action": "publish-now", "slug": "gone-video"},
            {"action": "publish-now", "slug": "../tall-order"},
            {"action": "publish-now", "slug": ["tall-order"]},
            {"action": "pause", "slug": "tall-order"},
        ):
            self.assertEqual(ask(bad).status_code, 400, bad)
        cid = ask({"action": "publish-now", "slug": "tall-order"}).json()["id"]
        given = self.push().json()["commands"]
        self.assertEqual(
            [(x["id"], x["action"], x["slug"]) for x in given],
            [(cid, "publish-now", "tall-order")],
        )

    def test_the_owner_can_answer_an_open_question(self):
        question = {"id": "0123456789", "line": "secret", "options": ["yes", "close"]}
        self.push(
            snapshot(
                open={
                    "state": {},
                    "events": [],
                    "board": {"handyman": {"needs": True}},
                },
                owner={"usdToday": 1, "cap": 5, "handyman": {"issues": [question]}},
            )
        )
        public = self.client.get(self.state)
        self.assertNotContains(public, "secret")
        self.assertTrue(public.json()["open"]["board"]["handyman"]["needs"])

        yes = {"action": "answer", "issue": "0123456789", "choice": "yes"}
        self.assertEqual(
            self.client.post(
                self.command, json.dumps(yes), content_type="application/json"
            ).status_code,
            403,
        )
        c = self.owner_client()
        self.assertContains(c.get(self.state), "secret")

        def ask(body):
            return c.post(
                self.command,
                json.dumps(body),
                content_type="application/json",
                **self._csrf(c),
            )

        for bad in (
            {**yes, "issue": "9999999999"},
            {**yes, "issue": ["0123456789"]},
            {**yes, "choice": "again"},
            {**yes, "choice": "rm -rf"},
            {**yes, "choice": ["yes"]},
            {**yes, "slug": "tall-order"},
            {"action": "answer"},
        ):
            self.assertEqual(ask(bad).status_code, 400, bad)
        cid = ask(yes).json()["id"]
        given = self.push().json()["commands"]
        self.assertEqual(
            [(x["id"], x["action"], x["issue"], x["choice"]) for x in given],
            [(cid, "answer", "0123456789", "yes")],
        )

    def test_stale_commands_are_never_given(self):
        from mainwebsite import newsroom

        c = self.owner_client()
        c.post(
            self.command,
            '{"action": "pause"}',
            content_type="application/json",
            **self._csrf(c),
        )
        cmds = newsroom._read("commands.json", [])
        cmds[0]["at"] -= 600
        newsroom._write("commands.json", cmds)
        self.assertEqual(self.push().json()["commands"], [])

    def test_commands_are_rate_limited(self):
        c = self.owner_client()
        codes = [
            c.post(
                self.command,
                '{"action": "pause"}',
                content_type="application/json",
                **self._csrf(c),
            ).status_code
            for _ in range(7)
        ]
        self.assertEqual(codes, [202] * 6 + [429])

    def test_polling_does_not_keep_the_passkey_alive(self):
        self.push()
        c = self.owner_client()
        s = c.session
        s["passkey_last_activity"] = time.time() - 100
        s.save()
        c.get(self.state)
        self.assertLess(c.session["passkey_last_activity"], time.time() - 50)

    def test_the_page_loads_for_everyone(self):
        r = Client().get(reverse("mainwebsite:newsroom"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "newsroom/newsroom.js")
        self.assertContains(r, "newsroom-config")

    def test_analytics_are_public_but_costs_are_the_owners(self):
        url = reverse("mainwebsite:newsroom_analytics_data")
        self.assertEqual(self.client.get(url).status_code, 204)
        analytics = {
            "open": {
                "videos": [
                    {
                        "slug": "hat-day",
                        "service": "tiktok",
                        "points": [[24, 5, 1, 0, 0, 20]],
                    }
                ],
                "growth": [],
            },
            "owner": {"costs": {"hat-day": {"usd": 1.23, "drafts": 4}}},
        }
        self.push(snapshot(analytics=analytics))
        public = self.client.get(url).json()
        self.assertEqual(public["open"]["videos"][0]["slug"], "hat-day")
        self.assertNotIn("owner", public)
        self.assertNotIn("1.23", json.dumps(public))
        mine = self.owner_client().get(url).json()
        self.assertEqual(mine["owner"]["costs"]["hat-day"]["usd"], 1.23)
        # a snapshot without analytics keeps the last ones
        self.push(snapshot())
        self.assertEqual(
            self.client.get(url).json()["open"]["videos"][0]["slug"], "hat-day"
        )

    def test_analytics_of_the_wrong_shape_are_ignored(self):
        self.push(snapshot(analytics={"open": "nope", "owner": {}}))
        self.assertEqual(
            self.client.get(reverse("mainwebsite:newsroom_analytics_data")).status_code,
            204,
        )

    def test_unsigned_analytics_are_refused(self):
        body = snapshot(analytics={"open": {"videos": []}, "owner": {}})
        r = self.push(
            body,
            HTTP_X_NEWSROOM_TIME=str(int(time.time())),
            HTTP_X_NEWSROOM_SIGNATURE="bad",
        )
        self.assertEqual(r.status_code, 403)
        self.assertEqual(
            self.client.get(reverse("mainwebsite:newsroom_analytics_data")).status_code,
            204,
        )

    def test_the_analytics_page_loads_for_everyone(self):
        r = Client().get(reverse("mainwebsite:newsroom_analytics"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "newsroom/analytics.js")
        self.assertContains(r, "analytics-config")
        self.assertContains(
            Client().get(reverse("mainwebsite:newsroom")),
            reverse("mainwebsite:newsroom_analytics"),
        )

    def _iso(self, **ago):
        t = datetime.now(timezone.utc) - timedelta(**ago)
        return t.isoformat().replace("+00:00", "Z")

    def _push_for_report(self, paused=False):
        def video(slug, service, days, points, lacks=()):
            return {
                "slug": slug,
                "service": service,
                "title": "A hat",
                "at": self._iso(days=days),
                "points": points,
                "lacks": list(lacks),
                "secretField": "keep out",
            }

        videos = [
            video("hat-day", "tiktok", 5, [[24, 5, 1, 0, 0, 20], [96, 9, 2, 1, 1, 21]]),
            video("hat-day", "youtube", 4, [[24, 50, 3, 0, 0, 0]], ["shares"]),
            video("new-hat", "tiktok", 0, []),
        ]
        board = {
            "syncedAt": self._iso(minutes=5),
            "paused": paused,
            "queue": [{"slug": "late-hat", "dueAt": self._iso(days=-2)}],
            "going": [
                {"slug": "hat-day", "service": "instagram", "dueAt": self._iso(days=-1)}
            ],
            "handyman": {"mood": "waiting", "needs": True},
        }
        self.push(
            snapshot(
                open={"state": {"doing": "Resting"}, "events": [], "board": board},
                analytics={
                    "open": {
                        "videos": videos,
                        "checkedAt": self._iso(hours=1),
                        "analyst": {
                            "stage": "watching",
                            "right": 2,
                            "of": 3,
                            "needed": 8,
                            "open": 4,
                            "learned": [{"claim": "Hats help", "films": ["hat-day"]}],
                            "tryNext": "A bigger hat",
                            "secretNote": "keep out",
                        },
                    },
                    "owner": {"costs": {"hat-day": {"usd": 1.23, "drafts": 4}}},
                },
            )
        )

    def test_the_report_sums_up_the_public_numbers(self):
        url = reverse("mainwebsite:newsroom_report")
        self.assertEqual(self.client.get(url).status_code, 503)
        self._push_for_report()
        r = self.client.get(url).json()
        self.assertTrue(r["factory"]["running"])
        self.assertEqual(r["totals"]["tiktok"]["views"], 9)
        self.assertEqual(r["totals"]["youtube"]["views"], 50)
        self.assertEqual([f["name"] for f in r["films"]], ["new-hat", "hat-day"])
        hat = r["films"][1]["platforms"]
        self.assertEqual(hat["tiktok"]["views_at_48h"], 5)
        self.assertEqual(hat["tiktok"]["shares"], 1)
        self.assertIsNone(hat["youtube"]["shares"])
        self.assertIsNone(hat["youtube"]["views_at_48h"])
        self.assertIsNone(r["films"][0]["platforms"]["tiktok"]["views"])
        self.assertEqual(
            [c["platform"] for c in r["coming_up"]], ["instagram", "tiktok"]
        )
        self.assertEqual(r["analyst"]["films_called_right"], 2)
        self.assertEqual(r["analyst"]["learned"][0]["claim"], "Hats help")
        self.assertEqual(r["analyst"]["wants_to_try_next"], "A bigger hat")
        days = [d["tiktok"]["views"] for d in r["daily_totals"]]
        self.assertEqual((days[0], days[-3], days[-1]), (0, 5, 9))

    def test_the_report_says_when_the_factory_is_paused(self):
        self._push_for_report(paused=True)
        r = self.client.get(reverse("mainwebsite:newsroom_report")).json()
        self.assertFalse(r["factory"]["running"])
        self.assertTrue(r["factory"]["paused"])

    def test_the_report_holds_nothing_private_even_for_the_owner(self):
        self._push_for_report()
        for c in (self.client, self.owner_client()):
            text = c.get(reverse("mainwebsite:newsroom_report")).content.decode()
            for word in ("usd", "1.23", "1.25", "secret", "handyman", "needs", 'cap"'):
                self.assertNotIn(word, text)
