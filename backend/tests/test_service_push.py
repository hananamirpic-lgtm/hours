"""Browser push, below the API: the endpoint and key checks, the configuration, the key generator, the
message, the sender and the subscription service (task 30.32, Requirement 32).

No real push service is contacted: the sender takes a fake transport, and the database is the SQLite of the
other service tests.
"""

from __future__ import annotations

import io
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr
from service_push_support import AUTH, ENDPOINT, ENDPOINT_2, ENDPOINT_3, P256DH
from service_push_support import config as push_config
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.service_tickets import maintenance, push
from app.service_tickets.models import PushSubscription
from app.service_tickets.notify import NewTicketNotice
from app.service_tickets.services import push_subscriptions as service

NOW = datetime(2026, 3, 1, 8, 0, tzinfo=UTC)


def make_notice(**overrides: Any) -> NewTicketNotice:
    values: dict[str, Any] = {
        "ticket_number": 12345,
        "urgent": False,
        "city": "Haifa",
        "apartment": "12",
        "category_he": "אינסטלציה",
        "category_en": "Plumbing",
        "description": "The kitchen tap leaks.",
        "recipients": (),
        "push": True,
    }
    values.update(overrides)
    return NewTicketNotice(**values)


class FakeTransport:
    """Records each send; a target whose endpoint is in `gone` raises `SubscriptionGone`, one in `failing`
    raises an error whose text holds the endpoint and the keys, like a real HTTP library's would."""

    def __init__(self, gone: set[str] = frozenset(), failing: set[str] = frozenset()) -> None:  # type: ignore[assignment]
        self.gone = set(gone)
        self.failing = set(failing)
        self.sent: list[tuple[str, str, bool]] = []

    def send(self, target: push.PushTarget, payload: str, *, urgent: bool) -> None:
        if target.endpoint in self.gone:
            raise push.SubscriptionGone
        if target.endpoint in self.failing:
            raise OSError(
                f"POST {target.endpoint} failed p256dh={target.p256dh} auth={target.auth} {payload}"
            )
        self.sent.append((target.endpoint, payload, urgent))


@pytest.fixture
def factory(session: Session) -> sessionmaker[Session]:
    return sessionmaker(bind=session.get_bind(), autoflush=False, expire_on_commit=False, future=True)


def add_subscription(
    session: Session, endpoint: str, username: str = "dana", created_at: datetime = NOW
) -> PushSubscription:
    row = PushSubscription(
        username=username,
        role="technician",
        endpoint=endpoint,
        p256dh=P256DH,
        auth=AUTH,
        created_at=created_at,
    )
    session.add(row)
    session.commit()
    return row


# --------------------------------------------------------------------------- the endpoint check


@pytest.mark.parametrize("endpoint", [ENDPOINT, ENDPOINT_2, ENDPOINT_3])
def test_a_known_push_service_endpoint_is_accepted(endpoint: str) -> None:
    assert push.check_endpoint(endpoint) == endpoint


@pytest.mark.parametrize(
    "host",
    [
        "fcm.googleapis.com",
        "updates.push.services.mozilla.com",
        "web.push.apple.com",
        "push.apple.com",
        "wns2-par02p.notify.windows.com",
        "FCM.GOOGLEAPIS.COM",
    ],
)
def test_every_allowed_suffix_and_its_subdomains_are_accepted(host: str) -> None:
    assert push.check_endpoint(f"https://{host}/x") is not None
    assert push.check_endpoint(f"https://{host}:443/x") is not None


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/abc",  # not https
        "https://localhost/x",
        "https://127.0.0.1/x",
        "https://[::1]/x",
        "https://10.0.0.5/x",
        "https://169.254.169.254/latest/meta-data",
        "https://2130706433/x",
        "https://user:pw@fcm.googleapis.com/x",  # user information
        "https://user@fcm.googleapis.com/x",
        "https://fcm.googleapis.com@evil.example.com/x",
        "https://evil.example.com/x",
        "https://evilfcm.googleapis.com/x",  # a suffix without the dot
        "https://fcm.googleapis.com.evil.example.com/x",
        "https://fcm.googleapis.com:8443/x",
        "https://fcm.googleapis.com:80/x",
        "https://fcm.googleapis.com:99999/x",
        "https://fcm.googleapis.com/x#fragment",
        "https://fcm.googleapis.com/x y",
        "https://fcm.googleapis.com/x\r\nHost: evil",
        "https://fcm.googleapis.com\\@evil.example.com/x",
        "ftp://fcm.googleapis.com/x",
        "//fcm.googleapis.com/x",
        "fcm.googleapis.com/x",
        "https://",
        "",
        "https://fcm.googleapis.com/" + "a" * 500,  # over 512 characters
        None,
        123,
        ["https://fcm.googleapis.com/x"],
    ],
)
def test_an_endpoint_the_server_must_not_post_to_is_refused(endpoint: Any) -> None:
    assert push.check_endpoint(endpoint) is None


def test_an_endpoint_of_exactly_512_characters_is_accepted() -> None:
    endpoint = "https://fcm.googleapis.com/" + "a" * (512 - len("https://fcm.googleapis.com/"))
    assert len(endpoint) == 512
    assert push.check_endpoint(endpoint) == endpoint


# --------------------------------------------------------------------------- the whole subscription


def test_a_valid_subscription_is_accepted() -> None:
    clean = push.validate_subscription(ENDPOINT, {"p256dh": P256DH, "auth": AUTH})
    assert (clean.endpoint, clean.p256dh, clean.auth) == (ENDPOINT, P256DH, AUTH)
    assert P256DH not in repr(clean) and AUTH not in repr(clean)


@pytest.mark.parametrize(
    ("keys", "failing"),
    [
        (None, "keys"),
        ({}, "keys"),
        ({"p256dh": P256DH}, "keys"),
        ({"p256dh": P256DH, "auth": AUTH, "extra": "x"}, "keys"),
        ({"p256dh": "short", "auth": AUTH}, "keys"),
        ({"p256dh": P256DH, "auth": "short"}, "keys"),
        ({"p256dh": push.b64url_encode(bytes([3]) + bytes(64)), "auth": AUTH}, "keys"),  # not 0x04
        ({"p256dh": push.b64url_encode(bytes([4]) + bytes(63)), "auth": AUTH}, "keys"),  # 64 bytes
        ({"p256dh": P256DH + "=", "auth": AUTH}, "keys"),  # padded
        ({"p256dh": P256DH.replace("A", "+", 1) + "/", "auth": AUTH}, "keys"),  # not base64url
        ({"p256dh": 5, "auth": AUTH}, "keys"),
        ({"p256dh": P256DH, "auth": "a" * 200}, "keys"),
        ("not a dict", "keys"),
    ],
)
def test_malformed_keys_are_refused_under_keys(keys: Any, failing: str) -> None:
    with pytest.raises(push.PushError) as caught:
        push.validate_subscription(ENDPOINT, keys)
    assert caught.value.code == "invalid_push_subscription"
    assert caught.value.fields == {failing: "invalid_push_subscription"}


def test_both_failing_parts_are_named() -> None:
    with pytest.raises(push.PushError) as caught:
        push.validate_subscription("http://x", None)
    assert caught.value.fields == {
        "endpoint": "invalid_push_subscription",
        "keys": "invalid_push_subscription",
    }
    assert "http://x" not in str(caught.value)


def test_the_user_agent_is_one_clean_line_of_at_most_200_characters() -> None:
    assert push.clean_user_agent(None) == ""
    assert push.clean_user_agent("Mozilla/5.0\r\n(X11)\tLinux") == "Mozilla/5.0 (X11) Linux"
    assert len(push.clean_user_agent("u" * 500)) == 200


# --------------------------------------------------------------------------- configuration and keys


def settings_with(private: str, public: str, subject: str) -> Any:
    return SimpleNamespace(
        service_vapid_private_key=SecretStr(private),
        service_vapid_public_key=public,
        service_vapid_subject=subject,
    )


def test_a_generated_pair_is_in_the_formats_the_setting_and_the_browser_need() -> None:
    private_key, public_key = push.generate_vapid_keys()

    assert len(push.b64url_encode(b"x" * 32)) == 43  # the raw 32-byte secret, unpadded
    assert len(private_key) == 43 and push.is_valid_public_key(public_key)
    assert all(ch.isalnum() or ch in "-_" for ch in private_key + public_key)
    assert push.derive_public_key(private_key) == public_key
    assert push.generate_vapid_keys() != (private_key, public_key)


def test_the_configuration_is_on_only_with_both_keys_and_a_subject_that_belong_together() -> None:
    private_key, public_key = push.generate_vapid_keys()
    other_public = push.generate_vapid_keys()[1]
    subject = "mailto:ops@example.com"

    on = push.PushConfig.from_settings(settings_with(private_key, public_key, subject))
    assert on is not None and (on.public_key, on.subject) == (public_key, subject)
    assert private_key not in repr(on)

    assert push.PushConfig.from_settings(settings_with("", public_key, subject)) is None
    assert push.PushConfig.from_settings(settings_with("  ", public_key, subject)) is None
    assert push.PushConfig.from_settings(settings_with(private_key, "", subject)) is None
    assert push.PushConfig.from_settings(settings_with(private_key, other_public, subject)) is None
    assert push.PushConfig.from_settings(settings_with(private_key, "not-a-key", subject)) is None
    assert push.PushConfig.from_settings(settings_with("not-a-key", public_key, subject)) is None
    assert push.PushConfig.from_settings(settings_with("", "", "")) is None


@pytest.mark.parametrize(
    ("subject", "valid"),
    [
        ("mailto:ops@example.com", True),
        ("https://example.com/contact", True),
        ("", False),
        ("ops@example.com", False),
        ("mailto:ops", False),
        ("mailto:a b@example.com", False),
        ("http://example.com", False),
        ("https://user:pw@example.com", False),
        ("https://", False),
        ("mailto:ops@example.com\r\nX: y", False),
        ("mailto:" + "a" * 250 + "@example.com", False),
    ],
)
def test_the_subject_must_be_a_mailto_address_or_an_https_url(subject: str, valid: bool) -> None:
    private_key, public_key = push.generate_vapid_keys()
    config = push.PushConfig.from_settings(settings_with(private_key, public_key, subject))
    assert (config is not None) is valid


def test_a_missing_setting_object_means_push_off() -> None:
    assert push.PushConfig.from_settings(SimpleNamespace()) is None  # type: ignore[arg-type]


def test_the_gen_vapid_keys_command_prints_a_usable_pair_and_says_the_private_key_is_secret() -> None:
    out, err = io.StringIO(), io.StringIO()

    code = maintenance.main(["gen-vapid-keys"], stdout=out, stderr=err)

    assert code == 0 and err.getvalue() == ""
    text = out.getvalue()
    assert "SECRET" in text and "private key" in text
    values = dict(line.split("=", 1) for line in text.splitlines() if line.startswith("SERVICE_VAPID_"))
    assert set(values) == {"SERVICE_VAPID_PUBLIC_KEY", "SERVICE_VAPID_PRIVATE_KEY", "SERVICE_VAPID_SUBJECT"}
    assert push.derive_public_key(values["SERVICE_VAPID_PRIVATE_KEY"]) == values["SERVICE_VAPID_PUBLIC_KEY"]
    assert push.is_valid_public_key(values["SERVICE_VAPID_PUBLIC_KEY"])
    # Two runs give two different pairs: nothing is stored or reused.
    again = io.StringIO()
    maintenance.main(["gen-vapid-keys"], stdout=again, stderr=io.StringIO())
    assert again.getvalue() != text


# --------------------------------------------------------------------------- the message


def test_the_payload_has_the_five_fields_and_no_resident_data() -> None:
    payload = json.loads(push.build_payload(make_notice()))

    assert set(payload) == {"title", "body", "url", "tag", "urgent"}
    assert payload["url"] == "/tickets/list/12345" and payload["tag"] == "ticket-12345"
    assert payload["urgent"] is False and "URGENT" not in payload["title"]
    assert "12345" in payload["title"] and "New service ticket" in payload["title"]
    assert payload["body"] == "אינסטלציה · Haifa · 12"
    assert "kitchen tap" not in json.dumps(payload, ensure_ascii=False)  # the description is not in the push


def test_an_urgent_ticket_is_marked_in_the_title_and_the_flag() -> None:
    payload = json.loads(push.build_payload(make_notice(urgent=True)))
    assert payload["urgent"] is True and payload["title"].startswith("[דחוף / URGENT]")


def test_control_characters_and_length_cannot_spoil_the_message() -> None:
    notice = make_notice(city="Hai\nfa\x00", apartment="9" * 400)
    payload = json.loads(push.build_payload(notice))
    assert "\n" not in payload["body"] and "\x00" not in payload["body"]
    assert len(payload["body"]) <= push.BODY_MAX_CHARS


# --------------------------------------------------------------------------- the sender


def test_every_subscription_gets_the_payload_and_urgency_is_passed_on(
    session: Session, factory: sessionmaker[Session]
) -> None:
    add_subscription(session, ENDPOINT, created_at=NOW)
    add_subscription(session, ENDPOINT_2, "moshe", NOW + timedelta(minutes=1))
    transport = FakeTransport()

    delivered = push.deliver_push(
        make_notice(urgent=True), config=push_config(), session_factory=factory, transport=transport
    )

    assert delivered == 2
    assert [endpoint for endpoint, _payload, _urgent in transport.sent] == [ENDPOINT, ENDPOINT_2]
    assert all(urgent for _endpoint, _payload, urgent in transport.sent)
    assert {payload for _e, payload, _u in transport.sent} == {push.build_payload(make_notice(urgent=True))}
    session.expire_all()
    stamps = session.execute(select(PushSubscription.last_success_at)).scalars().all()
    assert all(stamp is not None for stamp in stamps)


def test_a_normal_ticket_is_not_sent_as_urgent(session: Session, factory: sessionmaker[Session]) -> None:
    add_subscription(session, ENDPOINT)
    transport = FakeTransport()

    push.deliver_push(make_notice(), config=push_config(), session_factory=factory, transport=transport)

    assert [urgent for _e, _p, urgent in transport.sent] == [False]


def test_an_expired_subscription_is_removed_and_the_others_still_get_the_push(
    session: Session, factory: sessionmaker[Session]
) -> None:
    add_subscription(session, ENDPOINT, created_at=NOW)
    add_subscription(session, ENDPOINT_2, created_at=NOW + timedelta(minutes=1))
    transport = FakeTransport(gone={ENDPOINT})

    delivered = push.deliver_push(
        make_notice(), config=push_config(), session_factory=factory, transport=transport
    )

    assert delivered == 1
    session.expire_all()
    assert session.execute(select(PushSubscription.endpoint)).scalars().all() == [ENDPOINT_2]


def test_a_failing_subscription_is_kept_and_does_not_block_the_next_one(
    session: Session, factory: sessionmaker[Session]
) -> None:
    add_subscription(session, ENDPOINT, created_at=NOW)
    add_subscription(session, ENDPOINT_2, created_at=NOW + timedelta(minutes=1))
    transport = FakeTransport(failing={ENDPOINT})

    delivered = push.deliver_push(
        make_notice(), config=push_config(), session_factory=factory, transport=transport
    )

    assert delivered == 1 and [e for e, _p, _u in transport.sent] == [ENDPOINT_2]
    session.expire_all()
    assert session.execute(
        select(PushSubscription.endpoint).order_by(PushSubscription.created_at)
    ).scalars().all() == [
        ENDPOINT,
        ENDPOINT_2,
    ]


def test_without_a_configuration_nothing_is_sent(session: Session, factory: sessionmaker[Session]) -> None:
    add_subscription(session, ENDPOINT)
    transport = FakeTransport()

    assert push.deliver_push(make_notice(), config=None, session_factory=factory, transport=transport) == 0
    assert transport.sent == []


def test_an_unreadable_database_is_swallowed(caplog: pytest.LogCaptureFixture) -> None:
    def broken() -> Session:
        raise RuntimeError(f"cannot connect to {ENDPOINT}")

    with caplog.at_level(logging.DEBUG):
        delivered = push.deliver_push(
            make_notice(), config=push_config(), session_factory=broken, transport=FakeTransport()
        )

    assert delivered == 0
    assert "ticket=12345" in caplog.text and "RuntimeError" in caplog.text
    assert ENDPOINT not in caplog.text


def test_the_log_never_holds_the_endpoint_the_keys_or_the_payload(
    session: Session, factory: sessionmaker[Session], caplog: pytest.LogCaptureFixture
) -> None:
    """The fake raises with the endpoint, the keys and the payload in its message, as an HTTP error can."""
    add_subscription(session, ENDPOINT, created_at=NOW)
    add_subscription(session, ENDPOINT_2, created_at=NOW + timedelta(minutes=1))
    add_subscription(session, ENDPOINT_3, created_at=NOW + timedelta(minutes=2))
    transport = FakeTransport(gone={ENDPOINT_3}, failing={ENDPOINT, ENDPOINT_2})
    config = push_config()

    with caplog.at_level(logging.DEBUG):
        push.deliver_push(make_notice(), config=config, session_factory=factory, transport=transport)

    assert "new-ticket push failed ticket=12345 error=OSError" in caplog.text
    everything = caplog.text + " ".join(str(r.args) + str(r.exc_info) for r in caplog.records)
    for secret in (
        ENDPOINT,
        ENDPOINT_2,
        ENDPOINT_3,
        "fcm.googleapis.com",
        "mozilla.com",
        "apple.com",
        P256DH,
        AUTH,
        push.build_payload(make_notice()),
        config.private_key,
    ):
        assert secret not in everything
    assert all(record.exc_info is None for record in caplog.records)


def test_the_real_transport_and_the_targets_hide_their_secrets_from_repr() -> None:
    target = push.PushTarget(id=uuid.uuid4(), endpoint=ENDPOINT, p256dh=P256DH, auth=AUTH)
    assert ENDPOINT not in repr(target) and P256DH not in repr(target) and AUTH not in repr(target)
    assert repr(push.WebPushTransport(push_config())) == "WebPushTransport()"


# --------------------------------------------------------------------------- the real transport (offline)


class _Wire:
    """Replaces the HTTP adapter's `send`: records the request and answers with a chosen status."""

    def __init__(self, status: int, location: str | None = None) -> None:
        self.status = status
        self.location = location
        self.requests: list[Any] = []

    def __call__(self, adapter: Any, request: Any, **kwargs: Any) -> Any:
        import requests

        self.requests.append((request, kwargs))
        response = requests.Response()
        response.status_code = self.status
        response.request = request
        response.url = request.url
        if self.location:
            response.headers["Location"] = self.location
        response._content = b"push service says no"
        return response


def _install(monkeypatch: pytest.MonkeyPatch, wire: _Wire) -> None:
    import requests

    monkeypatch.setattr(
        requests.adapters.HTTPAdapter,
        "send",
        lambda adapter, request, **kwargs: wire(adapter, request, **kwargs),
    )


def _real_target(endpoint: str = ENDPOINT) -> push.PushTarget:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    browser_key = ec.generate_private_key(ec.SECP256R1())
    public = browser_key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return push.PushTarget(
        id=uuid.uuid4(),
        endpoint=endpoint,
        p256dh=push.b64url_encode(public),
        auth=push.b64url_encode(bytes(16)),
    )


@pytest.mark.parametrize(("urgent", "urgency"), [(True, "high"), (False, "normal")])
def test_the_real_transport_signs_encrypts_and_sets_ttl_and_urgency(
    monkeypatch: pytest.MonkeyPatch, urgent: bool, urgency: str
) -> None:
    wire = _Wire(201)
    _install(monkeypatch, wire)
    config = push_config()

    push.WebPushTransport(config).send(_real_target(), push.build_payload(make_notice()), urgent=urgent)

    ((request, kwargs),) = wire.requests
    assert request.url == ENDPOINT and request.method == "POST"
    assert request.headers["TTL"] == "3600" and request.headers["Urgency"] == urgency
    assert request.headers["Content-Encoding"] == "aes128gcm"
    assert request.headers["Authorization"].startswith("vapid t=")
    assert config.public_key in request.headers["Authorization"]
    assert b"New service ticket" not in request.body  # the body is encrypted
    assert kwargs["timeout"] == push.TIMEOUT_SECONDS


@pytest.mark.parametrize("status", [404, 410])
def test_the_real_transport_reports_a_gone_subscription(monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    _install(monkeypatch, _Wire(status))

    with pytest.raises(push.SubscriptionGone):
        push.WebPushTransport(push_config()).send(_real_target(), "{}", urgent=False)


def test_the_real_transport_does_not_follow_a_redirect_and_calls_it_a_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wire = _Wire(302, location="http://169.254.169.254/latest/meta-data")
    _install(monkeypatch, wire)

    with pytest.raises(Exception) as caught:  # noqa: PT011 - the class is the library's
        push.WebPushTransport(push_config()).send(_real_target(), "{}", urgent=False)

    assert not isinstance(caught.value, push.SubscriptionGone)
    assert len(wire.requests) == 1  # the redirect target was never requested


def test_a_server_error_is_a_failure_not_a_gone_subscription(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _Wire(503))

    with pytest.raises(Exception) as caught:  # noqa: PT011
        push.WebPushTransport(push_config()).send(_real_target(), "{}", urgent=False)

    assert not isinstance(caught.value, push.SubscriptionGone)


# --------------------------------------------------------------------------- the subscription service


def subscribe(session: Session, username: str, endpoint: str, now: datetime) -> None:
    clean = push.validate_subscription(endpoint, {"p256dh": P256DH, "auth": AUTH})
    service.subscribe(session, username=username, role="technician", clean=clean, user_agent="UA", now=now)
    session.commit()


def endpoints_of(session: Session, username: str) -> list[str]:
    session.expire_all()
    return list(
        session.execute(
            select(PushSubscription.endpoint)
            .where(PushSubscription.username == username)
            .order_by(PushSubscription.created_at)
        ).scalars()
    )


def test_subscribing_again_with_the_same_endpoint_updates_one_row(session: Session) -> None:
    subscribe(session, "dana", ENDPOINT, NOW)
    subscribe(session, "dana", ENDPOINT, NOW + timedelta(minutes=5))

    assert endpoints_of(session, "dana") == [ENDPOINT]


def test_an_endpoint_registered_by_another_user_moves_to_the_caller(session: Session) -> None:
    subscribe(session, "dana", ENDPOINT, NOW)
    subscribe(session, "moshe", ENDPOINT, NOW + timedelta(minutes=5))

    assert endpoints_of(session, "dana") == []
    assert endpoints_of(session, "moshe") == [ENDPOINT]


def test_an_eleventh_subscription_drops_the_oldest_of_that_user_only(session: Session) -> None:
    subscribe(session, "moshe", ENDPOINT_2, NOW)
    endpoints = [f"https://fcm.googleapis.com/fcm/send/{n:03d}" for n in range(11)]
    for number, endpoint in enumerate(endpoints):
        subscribe(session, "dana", endpoint, NOW + timedelta(minutes=number))

    assert endpoints_of(session, "dana") == endpoints[1:]  # the first, oldest one is gone
    assert len(endpoints_of(session, "dana")) == push.MAX_PER_USER
    assert endpoints_of(session, "moshe") == [ENDPOINT_2]


def test_unsubscribe_removes_only_the_callers_own_row(session: Session) -> None:
    subscribe(session, "dana", ENDPOINT, NOW)
    subscribe(session, "moshe", ENDPOINT_2, NOW)

    service.unsubscribe(session, username="moshe", endpoint=ENDPOINT)  # not his
    service.unsubscribe(session, username="dana", endpoint="https://fcm.googleapis.com/none")
    session.commit()
    assert endpoints_of(session, "dana") == [ENDPOINT]

    service.unsubscribe(session, username="dana", endpoint=ENDPOINT)
    session.commit()
    assert endpoints_of(session, "dana") == [] and endpoints_of(session, "moshe") == [ENDPOINT_2]


def test_has_subscriptions_reads_whether_any_row_exists(session: Session) -> None:
    assert push.has_subscriptions(session) is False
    subscribe(session, "dana", ENDPOINT, NOW)
    assert push.has_subscriptions(session) is True
