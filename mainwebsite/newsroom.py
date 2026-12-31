"""
Almost Plausible newsroom: a live view of the video factory that runs on Tilo's Mac.

The Mac pushes; this site only stores and serves. Nothing here can reach the Mac.

* ``/projects/video-factory/``          the page (public, view only)
* ``/projects/video-factory/state``     what the page polls. The owner also gets spend
                                        and problems, which the public never sees.
* ``/projects/video-factory/ingest``    the Mac sends its snapshot here, signed with
                                        HMAC-SHA256 under ``NEWSROOM_KEY``. The answer
                                        carries any command the owner has given.
* ``/projects/video-factory/command``   the owner's buttons: publish the queue, pause,
                                        resume, and answers to the Handyman's questions.
                                        Passkey session + owner account + CSRF.
* ``/projects/video-factory/analytics/``      how every video does on every platform
                                              (public). The Mac sends it with a snapshot
                                              only when the numbers change.
* ``/projects/video-factory/analytics/data``  what that page reads. The owner also gets
                                              what each video cost.
* ``/projects/video-factory/report``    the same public numbers summed up in one plain
                                        JSON page, for a reader that cannot run scripts
                                        (see newsroom_report.py). The same for everyone.

Storage is two small JSON files on the server's disk (``NEWSROOM_DIR``), not the
database: there is nothing worth keeping across a restart, because the Mac sends the
whole picture again within seconds, and it avoids a schema migration on Aurora DSQL.
"""

import fcntl
import hashlib
import hmac
import json
import os
import re
import tempfile
import time
import uuid
from contextlib import contextmanager

from django.conf import settings
from django.contrib.staticfiles import finders
from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .newsroom_report import report

ACTIONS = ("publish-now", "pause", "resume", "answer")
CHOICES = ("yes", "again", "close")  # what the Handyman's questions can offer
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")  # how the factory names a video
MAX_BODY = 512 * 1024  # a snapshot is a few tens of KB
CLOCK_SKEW = 300  # seconds a signed request may be early or late
COMMAND_TTL = 120  # the Mac ignores anything older, and so does this side
COMMAND_LIMIT = (6, 600)  # at most 6 commands in 10 minutes


def _dir():
    d = getattr(settings, "NEWSROOM_DIR", "") or os.path.join(
        tempfile.gettempdir(), "newsroom"
    )
    os.makedirs(d, exist_ok=True)
    return d


@contextmanager
def _locked():
    """One writer at a time, across all workers on this machine."""
    with open(os.path.join(_dir(), ".lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _read(name, default):
    try:
        with open(os.path.join(_dir(), name)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(name, data):
    path = os.path.join(_dir(), name)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def is_owner(request):
    """The owner: signed in with a passkey in this session, and a superuser or named in
    NEWSROOM_OWNERS. A magic-link sign-in alone is not enough."""
    user = request.user
    if not (user.is_authenticated and request.session.get("passkey_authenticated")):
        return False
    return user.is_superuser or user.get_username() in getattr(
        settings, "NEWSROOM_OWNERS", []
    )


def _signature_ok(request, body):
    key = getattr(settings, "NEWSROOM_KEY", "")
    if not key:
        return False
    try:
        ts = int(request.headers.get("X-Newsroom-Time", ""))
    except ValueError:
        return False
    if abs(time.time() - ts) > CLOCK_SKEW:
        return False
    expected = hmac.new(
        key.encode(), f"{ts}.".encode() + body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(
        expected, request.headers.get("X-Newsroom-Signature", "")
    )


def _importmap():
    """three.js, pinned with integrity hashes. Written by the video factory's build
    script next to the bundle, so the version always matches the code."""
    path = finders.find("newsroom/importmap.json")
    with open(path) as f:
        return json.dumps(json.load(f))  # re-encoded: only JSON goes into the page


@require_GET
def page(request):
    config = {
        "state": reverse("mainwebsite:newsroom_state"),
        "command": reverse("mainwebsite:newsroom_command"),
        "analytics": reverse("mainwebsite:newsroom_analytics"),
        "csrf": get_token(
            request
        ),  # the CSRF cookie is HttpOnly, so the page gets it here
    }
    return render(
        request,
        "newsroom.html",
        {
            "newsroom_config": config,
            "owner": is_owner(request),
            "importmap": _importmap(),
        },
    )


@never_cache
@require_GET
def state(request):
    # Polling every few seconds must not count as activity, or an open tab would keep
    # the passkey session (and with it the owner's buttons) alive forever.
    request.newsroom_poll = True
    snap = _read("snapshot.json", None)
    if not snap:
        return HttpResponse(status=204)
    owner = is_owner(request)
    out = {
        "boot": snap.get("boot", ""),
        "age": max(0, round(time.time() - snap.get("received", 0))),
        "owner": owner,
        "open": snap.get("open", {}),
    }
    if owner:
        mine = dict(snap.get("owner", {}))
        mine["commands"] = [
            {k: c.get(k) for k in ("action", "slug", "at", "taken", "result")}
            for c in _read("commands.json", [])[-5:]
        ]
        out["mine"] = mine
    return JsonResponse(out)


@csrf_exempt  # the Mac is not a browser: it proves itself with the signature instead
@require_POST
def ingest(request):
    if int(request.META.get("CONTENT_LENGTH") or 0) > MAX_BODY:
        return HttpResponse(status=413)
    body = request.body
    if len(body) > MAX_BODY:
        return HttpResponse(status=413)
    if not _signature_ok(request, body):
        return HttpResponse(status=403)
    try:
        data = json.loads(body)
    except ValueError:
        return HttpResponse(status=400)
    if not (
        isinstance(data, dict)
        and isinstance(data.get("open"), dict)
        and isinstance(data.get("owner"), dict)
        and isinstance(data.get("boot"), str)
    ):
        return HttpResponse(status=400)

    now = time.time()
    ts = int(request.headers["X-Newsroom-Time"])
    with _locked():
        last = _read("snapshot.json", {})
        if ts < last.get("ts", 0):  # an old request played again
            return HttpResponse(status=409)
        _write(
            "snapshot.json",
            {
                "boot": data["boot"][:40],
                "open": data["open"],
                "owner": data["owner"],
                "ts": ts,
                "received": now,
            },
        )
        analytics = data.get("analytics")
        if (
            isinstance(analytics, dict)
            and isinstance(analytics.get("open"), dict)
            and isinstance(analytics.get("owner"), dict)
        ):
            _write(
                "analytics.json",
                {
                    "open": analytics["open"],
                    "owner": analytics["owner"],
                    "received": now,
                },
            )
        commands = _read("commands.json", [])
        acks = {a.get("id"): a for a in data.get("acks") or [] if isinstance(a, dict)}
        for c in commands:
            a = acks.get(c["id"])
            if a:
                c["result"] = {
                    "ok": bool(a.get("ok")),
                    "message": str(a.get("message", ""))[:200],
                }
        give = []
        for c in commands:
            if not c.get("taken") and now - c["at"] <= COMMAND_TTL:
                c["taken"] = now
                g = {"id": c["id"], "action": c["action"], "age": round(now - c["at"])}
                for k in ("slug", "issue", "choice"):
                    if c.get(k):
                        g[k] = c[k]
                give.append(g)
        _write("commands.json", commands[-20:])
    return JsonResponse({"commands": give})


@require_GET
def analytics_page(request):
    config = {
        "data": reverse("mainwebsite:newsroom_analytics_data"),
        "newsroom": reverse("mainwebsite:newsroom"),
    }
    return render(
        request,
        "newsroom_analytics.html",
        {"analytics_config": config, "owner": is_owner(request)},
    )


@never_cache
@require_GET
def analytics_data(request):
    request.newsroom_poll = True  # like the newsroom's polling, not activity
    saved = _read("analytics.json", None)
    if not saved:
        return HttpResponse(status=204)
    out = {
        "open": saved.get("open", {}),
        "age": max(0, round(time.time() - saved.get("received", 0))),
    }
    if is_owner(request):
        out["owner"] = saved.get("owner", {})  # what each video cost: never public
    return JsonResponse(out)


@never_cache
@require_GET
def report_data(request):
    request.newsroom_poll = True  # like the newsroom's polling, not activity
    snap, numbers = _read("snapshot.json", None), _read("analytics.json", None)
    if not snap or not numbers:  # just restarted: the factory sends both again soon
        return JsonResponse({"error": "No numbers yet. Try again soon"}, status=503)
    return JsonResponse(report(snap, numbers, time.time()))


def _open_question(issue, choice):
    """Whether the Mac last said this question is open and offers this choice. The Mac
    checks again before it does anything."""
    if not isinstance(issue, str) or choice not in CHOICES:
        return False
    mine = (_read("snapshot.json", None) or {}).get("owner", {}).get("handyman") or {}
    return any(
        i.get("id") == issue
        and choice in (i.get("options") or [])
        and not i.get("answer")
        for i in mine.get("issues") or []
        if isinstance(i, dict)
    )


@require_POST
def command(request):
    if not is_owner(request):
        return JsonResponse(
            {"error": "Sign in with your passkey to use the controls"}, status=403
        )
    try:
        body = json.loads(request.body or b"{}")
        action, slug = body.get("action"), body.get("slug")
        issue, choice = body.get("issue"), body.get("choice")
    except (ValueError, AttributeError):
        action, slug, issue, choice = None, None, None, None
    if action not in ACTIONS:
        return JsonResponse({"error": "Not something the newsroom can do"}, status=400)
    if action == "answer" and not _open_question(issue, choice):
        return JsonResponse({"error": "That is already settled"}, status=400)
    if slug is not None:
        # Publishing one video: it must be one the Mac last said is waiting in Buffer.
        # The Mac checks again before it does anything.
        queue = (
            (_read("snapshot.json", None) or {})
            .get("open", {})
            .get("board", {})
            .get("queue", [])
        )
        if (
            action != "publish-now"
            or not isinstance(slug, str)
            or not SLUG.fullmatch(slug)
            or slug not in {q.get("slug") for q in queue if isinstance(q, dict)}
        ):
            return JsonResponse(
                {"error": "That video is not waiting in Buffer"}, status=400
            )
    now = time.time()
    with _locked():
        commands = _read("commands.json", [])
        recent = [c for c in commands if now - c["at"] < COMMAND_LIMIT[1]]
        if len(recent) >= COMMAND_LIMIT[0]:
            return JsonResponse(
                {"error": "Too many commands. Wait a few minutes"}, status=429
            )
        cid = uuid.uuid4().hex
        c = {"id": cid, "action": action, "at": now, "by": request.user.get_username()}
        if slug is not None:
            c["slug"] = slug
        if action == "answer":
            c["issue"], c["choice"] = issue, choice
        commands.append(c)
        _write("commands.json", commands[-20:])
    return JsonResponse({"id": cid}, status=202)
