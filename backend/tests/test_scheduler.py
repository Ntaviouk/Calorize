"""Water reminders: time windows, time zones, DST, intervals, goals, dead subscriptions; plus the push plumbing."""
import json
from datetime import datetime, timezone

import pytest
from freezegun import freeze_time
from pywebpush import WebPushException
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import NotificationPreference, PushSubscription, User
from app.services import push
from tests.conftest import register, setup_profile
from tests.factories import make_water

UTC = timezone.utc


def utc(*args):
    return datetime(*args, tzinfo=UTC)


class Sent(list):
    """Recorded (endpoint, payload) pushes; `state["outcome"]` controls what `_send` reports."""

    def __init__(self):
        super().__init__()
        self.state = {"outcome": True}


@pytest.fixture()
def sent(monkeypatch):
    """Capture pushes instead of sending them."""
    calls = Sent()
    state = calls.state

    def fake_send(sub, payload):
        calls.append((sub.endpoint, payload))
        return state["outcome"]

    monkeypatch.setattr(push, "_send", fake_send)
    return calls


def enable(client, user, *, start=9, end=21, interval=60, endpoint="https://push.example.com/e1", enabled=True):
    r = client.put("/api/notifications/preferences", json={
        "water_enabled": enabled, "interval_minutes": interval, "start_hour": start, "end_hour": end})
    assert r.status_code == 200
    with SessionLocal() as db:
        db.add(PushSubscription(user_id=user["id"], endpoint=endpoint, p256dh="p", auth="a"))
        db.commit()


def remind(now):
    with SessionLocal() as db:
        return push.send_water_reminders(db, now)


def last_sent(user_id):
    with SessionLocal() as db:
        return db.get(NotificationPreference, user_id).last_sent_at


# ----------------------------------------------------------------- time window (Europe/Kyiv, winter = UTC+2)
@pytest.mark.parametrize(
    ("utc_hour", "utc_minute", "expected"),
    [
        (6, 59, 0),   # 08:59 Kyiv: before the window
        (7, 0, 1),    # 09:00 Kyiv: window start is inclusive
        (12, 30, 1),
        (18, 59, 1),  # 20:59 Kyiv
        (19, 0, 0),   # 21:00 Kyiv: window end is exclusive
        (23, 30, 0),  # 01:30 Kyiv the next day: quiet hours
        (0, 0, 0),
    ],
)
def test_only_sends_inside_the_users_local_window(client, user, sent, utc_hour, utc_minute, expected):
    setup_profile(client)
    enable(client, user)
    assert remind(utc(2026, 11, 28, utc_hour, utc_minute)) == expected
    assert len(sent) == expected


@pytest.mark.parametrize(
    ("tz", "now", "expected"),
    [
        ("Europe/Kyiv", utc(2026, 7, 1, 5, 59), 0),    # summer UTC+3: 08:59
        ("Europe/Kyiv", utc(2026, 7, 1, 6, 0), 1),     # 09:00
        ("Europe/Kyiv", utc(2026, 7, 1, 17, 59), 1),   # 20:59
        ("Europe/Kyiv", utc(2026, 7, 1, 18, 0), 0),    # 21:00
        ("America/New_York", utc(2026, 7, 1, 12, 59), 0),  # UTC-4: 08:59
        ("America/New_York", utc(2026, 7, 1, 13, 0), 1),
        ("America/New_York", utc(2026, 11, 28, 14, 0), 1),  # UTC-5 in winter: 09:00
        ("America/New_York", utc(2026, 11, 28, 13, 59), 0),
        ("Asia/Tokyo", utc(2026, 11, 28, 0, 0), 1),    # 09:00 JST
        ("Asia/Tokyo", utc(2026, 11, 28, 12, 0), 0),   # 21:00 JST
        ("Pacific/Auckland", utc(2026, 11, 27, 20, 0), 1),  # 09:00 NZDT (UTC+13)
    ],
)
def test_window_follows_the_users_timezone_including_dst(client, user, sent, tz, now, expected):
    setup_profile(client)
    client.patch("/api/me", json={"timezone": tz})
    enable(client, user)
    assert remind(now) == expected


def test_dst_transition_day_still_uses_the_wall_clock(client, user, sent):
    """Kyiv switches to winter time on 2026-10-25 at 04:00 local; the 09:00 start is still 09:00 wall time."""
    setup_profile(client)
    enable(client, user)
    assert remind(utc(2026, 10, 25, 5, 59)) == 0  # 07:59 EET, before the window
    assert remind(utc(2026, 10, 25, 7, 0)) == 1   # 09:00 EET (UTC+2 after the change)


def test_invalid_user_timezone_falls_back_to_kyiv(client, user, sent):
    setup_profile(client)
    enable(client, user)
    with SessionLocal() as db:
        db.get(User, user["id"]).timezone = "Not/AZone"
        db.commit()
    assert remind(utc(2026, 11, 28, 12, 0)) == 1  # 14:00 Kyiv
    assert remind(utc(2026, 11, 28, 2, 0)) == 0   # 04:00 Kyiv


@pytest.mark.parametrize(("start", "end", "utc_hour", "expected"), [
    (0, 24, 22, 1), (0, 24, 0, 1), (6, 7, 4, 1), (6, 7, 5, 0), (6, 7, 3, 0), (22, 24, 21, 1), (22, 24, 22, 0)])
def test_custom_windows(client, user, sent, start, end, utc_hour, expected):
    setup_profile(client)
    enable(client, user, start=start, end=end)
    assert remind(utc(2026, 11, 28, utc_hour, 30)) == expected


# ----------------------------------------------------------------- interval / goal / switches
def test_respects_the_interval_between_reminders(client, user, sent):
    setup_profile(client)
    enable(client, user, interval=90)
    t0 = utc(2026, 11, 28, 8, 0)
    assert remind(t0) == 1 and last_sent(user["id"]) == t0
    assert remind(utc(2026, 11, 28, 9, 29)) == 0  # 89 min later
    assert remind(utc(2026, 11, 28, 9, 30)) == 1  # exactly 90 min later
    assert len(sent) == 2 and last_sent(user["id"]) == utc(2026, 11, 28, 9, 30)


def test_no_reminder_once_the_water_goal_is_reached(client, user, sent):
    setup_profile(client)  # goal 2800 ml
    enable(client, user)
    now = utc(2026, 11, 28, 10, 0)
    make_water(client, day="2026-11-28", ml=2799)
    assert remind(now) == 1
    assert "1 мл" in sent[0][1]["body"]
    make_water(client, day="2026-11-28", ml=1)
    assert remind(utc(2026, 11, 28, 14, 0)) == 0  # goal met exactly: nothing to remind about
    assert len(sent) == 1


def test_remaining_water_uses_the_users_local_day(client, user, sent):
    setup_profile(client)
    enable(client, user, start=0, end=24)
    make_water(client, day="2026-11-28", ml=1000)
    make_water(client, day="2026-11-27", ml=2800)  # yesterday's goal does not count
    assert remind(utc(2026, 11, 28, 10, 0)) == 1
    assert "1800 мл" in sent[0][1]["body"]
    # 22:30 UTC on the 28th is already the 29th in Kyiv: the new day starts from zero
    sent.clear()
    assert remind(utc(2026, 11, 28, 22, 30)) == 1
    assert "2800 мл" in sent[0][1]["body"]


def test_drinks_logged_as_food_count_toward_the_goal(client, user, sent):
    setup_profile(client)
    enable(client, user)
    client.post("/api/food-entries", json={"date": "2026-11-28", "meal": 4, "grams": 2800, "product": "Чай",
                                           "calories": 0, "is_drink": True})
    assert remind(utc(2026, 11, 28, 10, 0)) == 0


def test_disabled_preferences_and_missing_subscription(client, user, sent):
    setup_profile(client)
    enable(client, user, enabled=False)
    assert remind(utc(2026, 11, 28, 10, 0)) == 0 and sent == []
    client.put("/api/notifications/preferences", json={"water_enabled": True, "interval_minutes": 60, "start_hour": 9, "end_hour": 21})
    with SessionLocal() as db:
        db.query(PushSubscription).delete()
        db.commit()
    assert remind(utc(2026, 11, 28, 10, 0)) == 0  # nothing to deliver to
    assert last_sent(user["id"]) is None


def test_transient_failure_does_not_consume_the_interval(client, user, sent):
    setup_profile(client)
    enable(client, user)
    sent.state["outcome"] = None  # push service hiccup
    assert remind(utc(2026, 11, 28, 10, 0)) == 0 and last_sent(user["id"]) is None
    sent.state["outcome"] = True
    assert remind(utc(2026, 11, 28, 10, 5)) == 1


def test_dead_subscriptions_are_removed(client, user, sent):
    setup_profile(client)
    enable(client, user)
    sent.state["outcome"] = False  # 404/410 from the push service
    assert remind(utc(2026, 11, 28, 10, 0)) == 0
    with SessionLocal() as db:
        assert db.scalars(select(PushSubscription)).first() is None


def test_multiple_devices_and_multiple_users(client, user, make_client, sent):
    setup_profile(client)
    enable(client, user, endpoint="https://push.example.com/phone")
    with SessionLocal() as db:
        db.add(PushSubscription(user_id=user["id"], endpoint="https://push.example.com/laptop", p256dh="p", auth="a"))
        db.commit()
    b = make_client()
    me_b = register(b, email="bee@example.com")
    b.patch("/api/me", json={"locale": "en"})
    b.put("/api/notifications/preferences", json={"water_enabled": True, "interval_minutes": 60, "start_hour": 9, "end_hour": 21})
    with SessionLocal() as db:
        db.add(PushSubscription(user_id=me_b["id"], endpoint="https://push.example.com/bee", p256dh="p", auth="a"))
        db.commit()
    assert remind(utc(2026, 11, 28, 10, 0)) == 2  # one reminder per user, not per device
    by_endpoint = {e: p for e, p in sent}
    assert set(by_endpoint) == {"https://push.example.com/phone", "https://push.example.com/laptop", "https://push.example.com/bee"}
    assert by_endpoint["https://push.example.com/bee"]["body"].startswith("Time to drink some water")
    assert by_endpoint["https://push.example.com/phone"]["body"].startswith("Час випити води")


def test_payload_shape_and_locale():
    class U:
        locale = "uk"

    assert push.reminder_payload(U(), 500) == {"title": "Calorize", "body": "Час випити води 💧 Ще 500 мл до цілі", "url": "/"}
    U.locale = "en"
    assert push.reminder_payload(U(), 500)["body"] == "Time to drink some water 💧 500 ml left to your goal"


# ----------------------------------------------------------------- scheduled job with a frozen clock
def test_scheduled_job_uses_the_current_utc_time(client, user, sent):
    setup_profile(client)
    enable(client, user)
    with freeze_time("2026-11-28 10:00:00"):
        push.scheduled_job()  # 12:00 in Kyiv: inside the window
    assert len(sent) == 1 and last_sent(user["id"]) == utc(2026, 11, 28, 10, 0)
    with freeze_time("2026-11-28 10:30:00"):
        push.scheduled_job()  # too soon
    assert len(sent) == 1
    with freeze_time("2026-11-28 21:00:00"):
        push.scheduled_job()  # 23:00 Kyiv: quiet hours
    assert len(sent) == 1
    with freeze_time("2026-11-29 07:00:00"):
        push.scheduled_job()  # next morning, 09:00 Kyiv
    assert len(sent) == 2


def test_scheduled_job_swallows_errors(monkeypatch, caplog):
    def boom(db, now=None):
        raise RuntimeError("db exploded")

    monkeypatch.setattr(push, "send_water_reminders", boom)
    push.scheduled_job()  # must not raise: an exception would kill the APScheduler job
    assert "water reminder job failed" in caplog.text


# ----------------------------------------------------------------- the real sender
class FakeResponse:
    def __init__(self, status):
        self.status_code = status


def make_sub():
    return PushSubscription(user_id=1, endpoint="https://push.example.com/x", p256dh="p", auth="a")


def test_send_reports_success_and_passes_vapid_details(monkeypatch):
    captured = {}

    def fake_webpush(**kw):
        captured.update(kw)

    monkeypatch.setattr(push, "webpush", fake_webpush)
    assert push._send(make_sub(), {"title": "T"}) is True
    assert captured["subscription_info"] == {"endpoint": "https://push.example.com/x", "keys": {"p256dh": "p", "auth": "a"}}
    assert json.loads(captured["data"]) == {"title": "T"} and captured["vapid_claims"] == {"sub": settings.vapid_subject}


@pytest.mark.parametrize(("status", "expected"), [(404, False), (410, False), (500, None), (429, None), (403, None)])
def test_send_classifies_push_service_errors(monkeypatch, status, expected):
    def fail(**kw):
        raise WebPushException("failed", response=FakeResponse(status))

    monkeypatch.setattr(push, "webpush", fail)
    assert push._send(make_sub(), {}) is expected


def test_send_survives_unexpected_errors(monkeypatch):
    monkeypatch.setattr(push, "webpush", lambda **kw: (_ for _ in ()).throw(OSError("network down")))
    assert push._send(make_sub(), {}) is None
    monkeypatch.setattr(push, "webpush", lambda **kw: (_ for _ in ()).throw(WebPushException("no response")))
    assert push._send(make_sub(), {}) is None


def test_vapid_keys_come_from_env_then_file_then_are_generated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "vapid_private_key", "")
    monkeypatch.setattr(settings, "vapid_public_key", "")
    generated = push.get_vapid()
    assert len(generated["public_key"]) > 60 and (tmp_path / "vapid.json").is_file()
    assert push.get_vapid() == generated  # stable across calls: subscriptions stay valid
    (tmp_path / "vapid.json").write_text("{broken", encoding="utf-8")
    regenerated = push.get_vapid()  # a corrupt file is replaced, not fatal
    assert regenerated != generated and push.get_vapid() == regenerated
    monkeypatch.setattr(settings, "vapid_private_key", "env-private")
    monkeypatch.setattr(settings, "vapid_public_key", "env-public")
    assert push.get_vapid() == {"private_key": "env-private", "public_key": "env-public"}
    assert push.public_key() == "env-public"


# ----------------------------------------------------------------- preferences & subscription API
def test_preferences_defaults_and_validation(client, user):
    assert client.get("/api/notifications/preferences").json() == {
        "water_enabled": False, "interval_minutes": 90, "start_hour": 9, "end_hour": 21}
    bad = {"water_enabled": True, "interval_minutes": 60, "start_hour": 12, "end_hour": 12}
    r = client.put("/api/notifications/preferences", json=bad)
    assert r.status_code == 422


def test_subscribe_is_an_upsert_and_moves_between_accounts(client, user, make_client):
    sub = {"endpoint": "https://push.example.com/shared-device", "keys": {"p256dh": "k1", "auth": "a1"}}
    assert client.post("/api/notifications/subscribe", json=sub).status_code == 204
    assert client.post("/api/notifications/subscribe", json={**sub, "keys": {"p256dh": "k2", "auth": "a2"}}).status_code == 204
    other = make_client()
    other_me = register(other, email="same-browser@example.com")
    assert other.post("/api/notifications/subscribe", json=sub).status_code == 204  # same browser, new account
    with SessionLocal() as db:
        rows = list(db.scalars(select(PushSubscription)))
    assert len(rows) == 1 and rows[0].user_id == other_me["id"] and rows[0].p256dh == "k1"


def test_test_push_endpoint(client, user, sent):
    assert client.post("/api/notifications/test").status_code == 400
    sub = {"endpoint": "https://push.example.com/t1", "keys": {"p256dh": "p", "auth": "a"}}
    client.post("/api/notifications/subscribe", json=sub)
    assert client.post("/api/notifications/test").json() == {"sent": 1}
    assert sent[0][1]["body"] == "Тестове сповіщення 💧"
    client.patch("/api/me", json={"locale": "en"})
    client.post("/api/notifications/test")
    assert sent[1][1]["body"] == "Test notification 💧"
    sent.state["outcome"] = False  # dead subscription is dropped by the endpoint
    assert client.post("/api/notifications/test").json() == {"sent": 0}
    assert client.post("/api/notifications/test").status_code == 400


def test_unsubscribe_removes_only_own_endpoint(client, user):
    sub = {"endpoint": "https://push.example.com/t2", "keys": {"p256dh": "p", "auth": "a"}}
    client.post("/api/notifications/subscribe", json=sub)
    assert client.post("/api/notifications/unsubscribe", json={"endpoint": sub["endpoint"]}).status_code == 204
    assert client.post("/api/notifications/unsubscribe", json={"endpoint": sub["endpoint"]}).status_code == 204  # idempotent
    with SessionLocal() as db:
        assert db.scalars(select(PushSubscription)).first() is None


def test_lifespan_starts_and_stops_the_scheduler_unless_disabled(client, monkeypatch):
    import apscheduler.schedulers.background as bg
    from fastapi.testclient import TestClient

    from app.main import app

    events = []

    class FakeScheduler:
        def __init__(self, timezone=None):
            events.append(("init", timezone))

        def add_job(self, func, trigger, **kw):
            events.append(("job", func.__name__, trigger, kw["minutes"], kw["id"], kw["coalesce"]))

        def start(self):
            events.append(("start",))

        def shutdown(self, wait=True):
            events.append(("shutdown", wait))

    monkeypatch.setattr(bg, "BackgroundScheduler", FakeScheduler)
    monkeypatch.setattr(settings, "disable_scheduler", False)
    with TestClient(app):
        pass
    assert events == [("init", "UTC"), ("job", "scheduled_job", "interval", 5, "water_reminders", True),
                      ("start",), ("shutdown", False)]
    events.clear()
    monkeypatch.setattr(settings, "disable_scheduler", True)
    with TestClient(app):
        pass
    assert events == []
