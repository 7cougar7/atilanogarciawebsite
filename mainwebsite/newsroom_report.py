"""
The video factory's report: one plain JSON page with the numbers, for a reader that can
only open a web address (it cannot sign in or run the newsroom's scripts).

It only sums up what the newsroom and its analytics page already show everyone. Every
field is picked by name from the public ("open") half of what the factory sent, so
anything new in there stays out until it is added here. It never reads the owner's half.
"""

from datetime import datetime, timedelta, timezone

PLATFORMS = ("tiktok", "youtube", "instagram")
COUNTS = ("views", "likes", "comments", "shares")  # a reading's order, after its hours
DAYS = 35  # how far back the daily totals go
FILMS = 60  # the newest films that are listed one by one
FEED_LATE = 15 * 60  # the factory's computer sends at least once a minute
FACTORY_LATE = 12 * 3600  # the factory looks at its posts every few hours

NOTES = [
    "Times are UTC. Days run from midnight to midnight UTC, and today is not over yet.",
    "Counts are running totals. Subtract two days to get what was gained between them.",
    "A platform's totals start on the day the factory began reading them there.",
    "null means the platform has not given that number, which is not the same as 0.",
    "TikTok often reports 0 views for a video's first hours.",
    "YouTube's shares and watch time come 2 to 3 days late.",
    "The Analyst predicts how a film will do before its numbers are in. Until it has "
    "been right often enough its learnings are early guesses, and nobody acts on them.",
    "views_at_48h is the fair way to compare videos of different ages.",
]


def _time(text):
    try:
        t = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _iso(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if t else None


def _videos(analytics):
    return [
        v
        for v in analytics.get("videos") or []
        if isinstance(v, dict) and v.get("slug") and v.get("service") in PLATFORMS
    ]


def _numbers(video):
    """The latest reading of one video on one platform."""
    points, lacks = video.get("points") or [], video.get("lacks") or []
    out = {
        "posted_at": _iso(_time(video.get("at"))),
        "link": video.get("link"),
        "hours_old_when_read": None,
        **dict.fromkeys(COUNTS),
        "average_seconds_watched": None,
        "views_at_48h": None,
    }
    if points:
        hours, *counts, watched = points[-1]
        out.update(zip(COUNTS, counts))
        out["hours_old_when_read"] = hours
        out["average_seconds_watched"] = watched
        if hours >= 48:
            early = [p for p in points if p[0] <= 48] or points[:1]
            out["views_at_48h"] = early[-1][1]
    if "shares" in lacks:
        out["shares"] = None
    if "watched" in lacks:
        out["average_seconds_watched"] = None
    return out


def _films(videos):
    films = {}
    for v in videos:
        film = films.setdefault(
            v["slug"],
            {
                "name": v["slug"],
                "caption": v.get("title"),
                "style": v.get("style"),
                "seconds_long": v.get("length"),
                "platforms": {},
            },
        )
        film["platforms"][v["service"]] = _numbers(v)

    def first_out(film):
        return min(p["posted_at"] or "" for p in film["platforms"].values())

    return sorted(films.values(), key=first_out, reverse=True)


def _totals(videos, until=None):
    """Every count added up per platform, from each video's last reading before then."""
    out = {p: dict.fromkeys(COUNTS, 0) for p in PLATFORMS}
    for v in videos:
        out_at, reading = _time(v.get("at")), None
        for point in v.get("points") or []:
            if until and (not out_at or out_at + timedelta(hours=point[0]) >= until):
                break
            reading = point
        if reading:
            for name, n in zip(COUNTS, reading[1:]):
                out[v["service"]][name] += n
    return out


def _analyst(notes):
    """How well the Analyst predicts, and what it thinks makes a film do well."""
    if not isinstance(notes, dict):
        return None
    return {
        "stage": notes.get("stage"),
        "films_called_right": notes.get("right"),
        "films_called": notes.get("of"),
        "films_needed_before_it_advises": notes.get("needed"),
        "predictions_open": notes.get("open"),
        "learned": [
            {"claim": c.get("claim"), "films": c.get("films")}
            for c in notes.get("learned") or []
        ],
        "wants_to_try_next": notes.get("tryNext"),
        "written_at": _iso(_time(notes.get("at"))),
    }


def _coming(board):
    rows = [{**q, "service": "tiktok"} for q in board.get("queue") or []]
    rows += board.get("going") or []
    return sorted(
        (
            {
                "name": r.get("slug"),
                "platform": r.get("service"),
                "goes_out_at": _iso(_time(r.get("dueAt"))),
            }
            for r in rows
        ),
        key=lambda r: r["goes_out_at"] or "",
    )


def report(snapshot, analytics, now):
    """``snapshot`` and ``analytics`` are the stored files, ``now`` is Unix time."""
    shown, numbers = snapshot.get("open") or {}, analytics.get("open") or {}
    state, board = shown.get("state") or {}, shown.get("board") or {}
    today = datetime.fromtimestamp(now, timezone.utc)
    videos = _videos(numbers)

    sent = snapshot.get("received")
    looked = _time(board.get("syncedAt"))
    paused = bool(board.get("paused"))
    heard = datetime.fromtimestamp(sent, timezone.utc) if sent else None
    connected = sent is not None and now - sent < FEED_LATE
    working = looked is not None and now - looked.timestamp() < FACTORY_LATE

    midnight = today.replace(hour=0, minute=0, second=0, microsecond=0)
    daily = [
        {
            "date": (midnight - timedelta(days=back)).date().isoformat(),
            **_totals(videos, midnight - timedelta(days=back - 1) if back else None),
        }
        for back in range(DAYS - 1, -1, -1)
    ]
    films = _films(videos)
    return {
        "now": _iso(today),
        "factory": {
            "running": connected and working and not paused,
            "paused": paused,
            "doing": state.get("doing"),
            "last_heard_from": _iso(heard),
            "last_checked_its_posts": _iso(looked),
        },
        "numbers_read_at": _iso(_time(numbers.get("checkedAt"))),
        "notes": NOTES,
        "totals": _totals(videos),
        "coming_up": _coming(board),
        "analyst": _analyst(numbers.get("analyst")),
        "daily_totals": daily,
        "films_in_all": len(films),
        "films": films[:FILMS],
    }
