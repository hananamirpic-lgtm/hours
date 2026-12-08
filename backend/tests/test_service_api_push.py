"""Browser push through the API: the three staff endpoints and the send after a resident ticket (task 30.32).

The application is the real one (`create_app`, flag on), built like `test_service_api_notify_ticket.py`. The
VAPID configuration is a dependency override, and the sender of the customer router is replaced by one that
runs the real `push.deliver_push` over a fake transport, so no push service is contacted. SQLite has no
sequence, so the ticket-number allocator is an override.
"""

from __future__ import annotations

import itertools
import logging
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from service_push_support import AUTH, ENDPOINT, ENDPOINT_2, ENDPOINT_3, P256DH, body
from service_push_support import config as push_config
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session, sessionmaker
from test_service_api_photo import FakePhotoStore, Numbers

from app.core.security import create_access_token, hash_password
from app.db.session import get_db
from app.main import create_app
from app.models.user import UserRole
from app.service_tickets import notify, push
from app.service_tickets.api import customer_router, staff_router
from app.service_tickets.customer_token import mint_customer_token
from app.service_tickets.models import Category, Customer, PushSubscription, ServiceSettings, Ticket
from app.service_tickets.photo_store import get_photo_store

API = "/api/service"
SUBSCRIBE = f"{API}/staff/push/subscribe"
UNSUBSCRIBE = f"{API}/staff/push/unsubscribe"
CONFIG = f"{API}/staff/push/config"
PHONE = "0505556677"


class FakeTransport:
    """Records each send; the first `fail_times` sends of an endpoint in `failing` raise."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, dict[str, Any], bool]] = []

    def send(self, target: push.PushTarget, payload: str, *, urgent: bool) -> None:
        import json

        self.sent.append((target.endpoint, json.loads(payload), urgent))


@pytest.fixture(autouse=True)
def numbered() -> Iterator[None]:
    counter = itertools.count(1)

    def assign(_mapper: Any, _connection: Any, target: Category) -> None:
        if target.seq is None:
            target.seq = next(counter)

    event.listen(Category, "before_insert", assign)
    try:
        yield
    finally:
        event.remove(Category, "before_insert", assign)


@pytest.fixture
def transport() -> FakeTransport:
    return FakeTransport()


@pytest.fixture
def vapid() -> push.PushConfig:
    return push_config()


def _build(
    settings,
    session: Session,
    transport: FakeTransport,
    vapid: push.PushConfig | None,
    *,
    enabled: bool = True,
) -> FastAPI:
    changes = {
        "service_tickets_enabled": "true" if enabled else "",
        "service_accessibility_contact": "a@example.test",
        "api_prefix": "/api",
    }
    application = create_app(settings.model_copy(update=changes))
    factory = sessionmaker(bind=session.get_bind(), autoflush=False, expire_on_commit=False, future=True)

    def request_session() -> Iterator[Session]:
        with factory() as per_request:
            yield per_request

    def sender() -> Callable[[notify.NewTicketNotice], None]:
        def send(notice: notify.NewTicketNotice) -> None:
            if notice.push:  # the same shape as `notify.send_with_app_settings`
                push.deliver_push(notice, config=vapid, session_factory=factory, transport=transport)

        return send

    application.dependency_overrides[get_db] = request_session
    numbers, photos = Numbers(), FakePhotoStore()
    application.dependency_overrides[customer_router.get_ticket_allocator] = lambda: numbers
    application.dependency_overrides[get_photo_store] = lambda: photos
    application.dependency_overrides[customer_router.get_notice_sender] = sender
    application.dependency_overrides[staff_router.get_push_config] = lambda: vapid
    return application


@pytest.fixture
def client(settings, session: Session, transport: FakeTransport, vapid: push.PushConfig) -> TestClient:
    return TestClient(_build(settings, session, transport, vapid), raise_server_exceptions=False)


@pytest.fixture
def client_push_off(settings, session: Session, transport: FakeTransport) -> TestClient:
    return TestClient(_build(settings, session, transport, None), raise_server_exceptions=False)


@pytest.fixture
def staff(make_user):
    """`staff(role)` is a committed staff user and the headers of their access token."""

    def _staff(role: UserRole = UserRole.TECHNICIAN) -> tuple[Any, dict[str, str]]:
        user = make_user(role=role, is_2fa_enabled=True, must_change_password=False)
        token = create_access_token(user_id=user.id, token_version=user.token_version, role=user.role.value)
        return user, {"Authorization": f"Bearer {token}"}

    return _staff


def _rows(session: Session) -> list[PushSubscription]:
    session.rollback()
    return list(session.execute(select(PushSubscription).order_by(PushSubscription.created_at)).scalars())


def _code(response) -> str:
    return response.json()["detail"]["error"]["code"]


def _fields(response) -> dict[str, str]:
    return response.json()["detail"]["error"].get("fields", {})


# --------------------------------------------------------------------------- the config


def test_the_config_gives_the_public_key_and_no_secret(client: TestClient, vapid, staff) -> None:
    _user, headers = staff()

    response = client.get(CONFIG, headers=headers)

    assert response.status_code == 200
    assert response.json() == {"enabled": True, "public_key": vapid.public_key}
    assert vapid.private_key not in response.text and vapid.subject not in response.text
    assert response.headers["cache-control"] == "no-store"


def test_the_config_says_off_with_an_empty_key_while_the_server_has_no_keys(client_push_off, staff) -> None:
    _user, headers = staff()

    response = client_push_off.get(CONFIG, headers=headers)

    assert (response.status_code, response.json()) == (200, {"enabled": False, "public_key": ""})


# --------------------------------------------------------------------------- subscribe and unsubscribe


@pytest.mark.parametrize("role", [UserRole.TECHNICIAN, UserRole.OPERATIONS_ADMIN, UserRole.ADMIN])
def test_every_ticket_staff_role_may_subscribe_and_unsubscribe(
    client: TestClient, session: Session, staff, role: UserRole
) -> None:
    user, headers = staff(role)

    created = client.post(SUBSCRIBE, json=body(), headers={**headers, "User-Agent": "TestBrowser/1.0"})

    assert created.status_code == 204 and created.content == b""
    (row,) = _rows(session)
    assert (row.username, row.role, row.endpoint, row.p256dh, row.auth) == (
        user.username,
        role.value,
        ENDPOINT,
        P256DH,
        AUTH,
    )
    assert row.user_agent == "TestBrowser/1.0" and row.last_success_at is None

    removed = client.post(UNSUBSCRIBE, json={"endpoint": ENDPOINT}, headers=headers)

    assert removed.status_code == 204
    assert _rows(session) == []


def test_the_owner_comes_from_the_token_never_from_the_body(
    client: TestClient, session: Session, staff
) -> None:
    user, headers = staff()

    response = client.post(SUBSCRIBE, json=body(username="someone-else", role="admin"), headers=headers)

    assert response.status_code == 422 and _code(response) == "unknown_field"
    assert _rows(session) == []
    assert client.post(SUBSCRIBE, json=body(), headers=headers).status_code == 204
    assert [r.username for r in _rows(session)] == [user.username]


def test_an_endpoint_registered_by_another_user_is_reassigned_to_the_caller(
    client: TestClient, session: Session, staff
) -> None:
    first, first_headers = staff(UserRole.TECHNICIAN)
    second, second_headers = staff(UserRole.ADMIN)
    assert client.post(SUBSCRIBE, json=body(), headers=first_headers).status_code == 204

    assert client.post(SUBSCRIBE, json=body(), headers=second_headers).status_code == 204

    (row,) = _rows(session)
    assert (row.username, row.role) == (second.username, "admin")


def test_a_user_cannot_remove_another_users_subscription(client: TestClient, session: Session, staff) -> None:
    owner, owner_headers = staff(UserRole.TECHNICIAN)
    _other, other_headers = staff(UserRole.OPERATIONS_ADMIN)
    assert client.post(SUBSCRIBE, json=body(), headers=owner_headers).status_code == 204

    answer = client.post(UNSUBSCRIBE, json={"endpoint": ENDPOINT}, headers=other_headers)

    assert answer.status_code == 204  # the same answer whether or not a row was removed
    assert [r.username for r in _rows(session)] == [owner.username]


def test_unsubscribing_an_unknown_endpoint_is_204(client: TestClient, staff) -> None:
    _user, headers = staff()
    assert client.post(UNSUBSCRIBE, json={"endpoint": ENDPOINT_2}, headers=headers).status_code == 204


def test_at_most_ten_per_user_and_the_oldest_is_dropped(client: TestClient, session: Session, staff) -> None:
    user, headers = staff()
    endpoints = [f"https://fcm.googleapis.com/fcm/send/{n:03d}" for n in range(11)]

    for endpoint in endpoints:
        assert client.post(SUBSCRIBE, json=body(endpoint), headers=headers).status_code == 204

    assert [r.endpoint for r in _rows(session)] == endpoints[1:]
    assert all(r.username == user.username for r in _rows(session))


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/abc",
        "https://localhost/x",
        "https://127.0.0.1/x",
        "https://10.1.2.3/x",
        "https://[::1]/x",
        "https://user:pw@fcm.googleapis.com/x",
        "https://evil.example.com/x",
        "https://fcm.googleapis.com:8443/x",
        "https://fcm.googleapis.com/" + "a" * 600,
        "",
        None,
        42,
    ],
)
def test_an_endpoint_the_server_must_not_post_to_is_refused_and_nothing_is_stored(
    client: TestClient, session: Session, staff, endpoint: Any
) -> None:
    _user, headers = staff()

    response = client.post(SUBSCRIBE, json=body(endpoint), headers=headers)

    assert (response.status_code, _code(response)) == (422, "invalid_push_subscription")
    assert _fields(response) == {"endpoint": "invalid_push_subscription"}
    assert _rows(session) == []
    assert "evil.example" not in response.text and "127.0.0.1" not in response.text


@pytest.mark.parametrize(
    "bad_keys",
    [
        None,
        {},
        {"p256dh": P256DH},
        {"p256dh": "short", "auth": AUTH},
        {"p256dh": P256DH, "auth": "x"},
        {"p256dh": P256DH, "auth": AUTH, "more": "y"},
        {"p256dh": P256DH + "A" * 100, "auth": AUTH},
    ],
)
def test_malformed_keys_are_refused(client: TestClient, session: Session, staff, bad_keys: Any) -> None:
    _user, headers = staff()

    response = client.post(SUBSCRIBE, json=body(keys=bad_keys), headers=headers)

    assert (response.status_code, _code(response)) == (422, "invalid_push_subscription")
    assert _fields(response) == {"keys": "invalid_push_subscription"}
    assert _rows(session) == []


def test_subscribing_while_push_is_off_is_409_and_unsubscribing_still_works(
    client_push_off: TestClient, session: Session, staff
) -> None:
    user, headers = staff()
    session.add(
        PushSubscription(
            username=user.username, role="technician", endpoint=ENDPOINT, p256dh=P256DH, auth=AUTH
        )
    )
    session.commit()

    refused = client_push_off.post(SUBSCRIBE, json=body(ENDPOINT_2), headers=headers)

    assert (refused.status_code, _code(refused)) == (409, "push_not_enabled")
    assert [r.endpoint for r in _rows(session)] == [ENDPOINT]
    assert client_push_off.post(UNSUBSCRIBE, json={"endpoint": ENDPOINT}, headers=headers).status_code == 204
    assert _rows(session) == []


def test_unsubscribe_needs_an_endpoint_string(client: TestClient, staff) -> None:
    _user, headers = staff()
    for bad in ({}, {"endpoint": 5}, {"endpoint": ""}, {"endpoint": "e" * 513}):
        response = client.post(UNSUBSCRIBE, json=bad, headers=headers)
        assert (response.status_code, _code(response)) == (422, "invalid_push_subscription")


# --------------------------------------------------------------------------- who may call


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [("GET", CONFIG, None), ("POST", SUBSCRIBE, body()), ("POST", UNSUBSCRIBE, {"endpoint": ENDPOINT})],
)
def test_a_customer_token_is_refused_and_nothing_is_stored(
    client: TestClient, session: Session, method: str, path: str, payload: Any
) -> None:
    customer = Customer(
        phone=PHONE,
        full_name="Avi Cohen",
        full_name_key="avi cohen",
        password_hash=hash_password("4321"),
        must_change_password=False,
        token_version=1,
    )
    session.add(customer)
    session.commit()
    headers = {"Authorization": f"Bearer {mint_customer_token(customer.id, customer.token_version)}"}

    response = client.request(method, path, json=payload, headers=headers)

    assert (response.status_code, _code(response)) == (403, "customer_token_not_accepted")
    assert _rows(session) == []


@pytest.mark.parametrize(("method", "path"), [("GET", CONFIG), ("POST", SUBSCRIBE), ("POST", UNSUBSCRIBE)])
def test_no_token_is_401_and_a_role_the_tickets_do_not_serve_is_403(
    client: TestClient, make_user, method: str, path: str
) -> None:
    assert client.request(method, path, json={}).status_code == 401
    user = make_user(role=UserRole.SITE_MANAGER, is_2fa_enabled=True, must_change_password=False)
    token = create_access_token(user_id=user.id, token_version=user.token_version, role=user.role.value)

    response = client.request(method, path, json={}, headers={"Authorization": f"Bearer {token}"})

    assert (response.status_code, _code(response)) == (403, "insufficient_role")


@pytest.mark.parametrize(("method", "path"), [("GET", CONFIG), ("POST", SUBSCRIBE), ("POST", UNSUBSCRIBE)])
def test_flag_off_the_push_routes_are_unknown(
    settings, session: Session, transport: FakeTransport, vapid, staff, method: str, path: str
) -> None:
    off = TestClient(
        _build(settings, session, transport, vapid, enabled=False), raise_server_exceptions=False
    )
    _user, headers = staff()

    assert off.request(method, path, json=body(), headers=headers).status_code == 404


# --------------------------------------------------------------------------- the send after a ticket


@pytest.fixture
def customer(session: Session) -> Customer:
    created = Customer(
        phone=PHONE,
        full_name="Avi Cohen",
        full_name_key="avi cohen",
        city="Haifa",
        apartment="12",
        password_hash=hash_password("4321"),
        must_change_password=False,
        token_version=1,
    )
    session.add(created)
    session.commit()
    return created


@pytest.fixture
def category(session: Session) -> Category:
    created = Category(
        name_he="אינסטלציה", name_en="Plumbing", name_he_key="אינסטלציה", name_en_key="plumbing"
    )
    session.add(created)
    session.commit()
    return created


@pytest.fixture
def mode(session: Session):
    def _set(value: str) -> None:
        row = session.get(ServiceSettings, 1, populate_existing=True)
        if row is None:
            row = ServiceSettings(id=1, description_required=True, photo_upload_enabled=True)
            session.add(row)
        row.notify_mode = value
        session.commit()

    return _set


def _submit(client: TestClient, owner: Customer, category: Category, *, urgent: bool) -> Any:
    fields = {
        "city": "Haifa",
        "apartment": "12",
        "phone": PHONE,
        "category_id": str(category.id),
        "description": "The kitchen tap leaks.",
        "urgent": "true" if urgent else "false",
    }
    headers = {"Authorization": f"Bearer {mint_customer_token(owner.id, owner.token_version)}"}
    return client.post(f"{API}/tickets", files=[(k, (None, v)) for k, v in fields.items()], headers=headers)


def _subscribe(client: TestClient, headers: dict[str, str], endpoint: str = ENDPOINT) -> None:
    assert client.post(SUBSCRIBE, json=body(endpoint), headers=headers).status_code == 204


def test_a_resident_ticket_pushes_to_every_subscription_with_the_small_payload(
    client: TestClient, transport: FakeTransport, customer, category, staff
) -> None:
    _a, first = staff(UserRole.TECHNICIAN)
    _b, second = staff(UserRole.ADMIN)
    _subscribe(client, first, ENDPOINT)
    _subscribe(client, second, ENDPOINT_2)

    response = _submit(client, customer, category, urgent=False)

    assert response.status_code == 201
    number = response.json()["ticket_number"]
    assert [endpoint for endpoint, _p, _u in transport.sent] == [ENDPOINT, ENDPOINT_2]
    payload = transport.sent[0][1]
    assert payload == {
        "title": f"קריאת שירות חדשה {number} / New service ticket {number}",
        "body": "אינסטלציה · Haifa · 12",
        "url": f"/tickets/list/{number}",
        "tag": f"ticket-{number}",
        "urgent": False,
    }
    assert [urgent for _e, _p, urgent in transport.sent] == [False, False]
    text = str(transport.sent)
    for private in (PHONE, "Avi", "Cohen", "kitchen tap"):
        assert private not in text


def test_mode_urgent_pushes_only_for_an_urgent_ticket_and_marks_it(
    client: TestClient, transport: FakeTransport, customer, category, staff, mode
) -> None:
    _user, headers = staff()
    _subscribe(client, headers)
    mode("urgent")

    ordinary = _submit(client, customer, category, urgent=False)
    urgent = _submit(client, customer, category, urgent=True)

    assert (ordinary.status_code, urgent.status_code) == (201, 201)
    ((endpoint, payload, flagged),) = transport.sent
    assert endpoint == ENDPOINT and flagged is True and payload["urgent"] is True
    assert payload["title"].startswith("[דחוף / URGENT]")


def test_mode_all_pushes_for_every_ticket(
    client: TestClient, transport: FakeTransport, customer, category, staff, mode
) -> None:
    _user, headers = staff()
    _subscribe(client, headers)
    mode("all")

    assert _submit(client, customer, category, urgent=False).status_code == 201
    assert _submit(client, customer, category, urgent=True).status_code == 201

    assert len(transport.sent) == 2


def test_no_subscription_sends_nothing(
    client: TestClient, transport: FakeTransport, customer, category
) -> None:
    assert _submit(client, customer, category, urgent=True).status_code == 201
    assert transport.sent == []


def test_push_off_sends_nothing_even_with_subscriptions_left_over(
    client_push_off: TestClient, session: Session, transport: FakeTransport, customer, category, staff
) -> None:
    user, _headers = staff()
    session.add(
        PushSubscription(
            username=user.username, role="technician", endpoint=ENDPOINT, p256dh=P256DH, auth=AUTH
        )
    )
    session.commit()

    assert _submit(client_push_off, customer, category, urgent=True).status_code == 201

    assert transport.sent == []


def test_a_ticket_opened_by_staff_sends_nothing(
    client: TestClient, transport: FakeTransport, session: Session, customer, category, staff
) -> None:
    _user, headers = staff()
    _subscribe(client, headers)
    fields = {
        "customer_id": str(customer.id),
        "city": "Haifa",
        "apartment": "12",
        "phone": PHONE,
        "category_id": str(category.id),
        "description": "The kitchen tap leaks.",
        "urgent": "true",
    }

    response = client.post(
        f"{API}/staff/tickets", files=[(k, (None, v)) for k, v in fields.items()], headers=headers
    )

    assert response.status_code == 201
    session.rollback()
    assert session.execute(select(func.count()).select_from(Ticket)).scalar_one() == 1
    assert transport.sent == []
    # Control: the same ticket from the resident does push.
    assert _submit(client, customer, category, urgent=True).status_code == 201
    assert len(transport.sent) == 1


def test_an_expired_subscription_is_removed_after_the_ticket_and_the_response_is_201(
    settings, session: Session, vapid, customer, category, staff
) -> None:
    class Gone:
        def send(self, target: push.PushTarget, payload: str, *, urgent: bool) -> None:
            raise push.SubscriptionGone

    client = TestClient(_build(settings, session, Gone(), vapid), raise_server_exceptions=False)  # type: ignore[arg-type]
    _user, headers = staff()
    _subscribe(client, headers)
    _subscribe(client, headers, ENDPOINT_3)

    response = _submit(client, customer, category, urgent=False)

    assert response.status_code == 201
    assert _rows(session) == []


def test_a_transport_that_raises_with_the_endpoint_cannot_fail_the_response_or_reach_the_log(
    settings, session: Session, vapid, customer, category, staff, caplog: pytest.LogCaptureFixture
) -> None:
    class Leaky:
        def send(self, target: push.PushTarget, payload: str, *, urgent: bool) -> None:
            raise RuntimeError(f"POST {target.endpoint} keys {target.p256dh} {target.auth}")

    client = TestClient(_build(settings, session, Leaky(), vapid), raise_server_exceptions=False)  # type: ignore[arg-type]
    _user, headers = staff()
    _subscribe(client, headers)

    with caplog.at_level(logging.DEBUG):
        response = _submit(client, customer, category, urgent=True)

    assert response.status_code == 201
    assert len(_rows(session)) == 1  # a failure other than 404/410 keeps the subscription
    assert "new-ticket push failed" in caplog.text and "RuntimeError" in caplog.text
    for secret in (ENDPOINT, "fcm.googleapis.com", P256DH, AUTH, vapid.private_key):
        assert secret not in caplog.text


def test_the_default_sender_is_the_one_that_reads_the_application_settings() -> None:
    assert customer_router.get_notice_sender() is notify.send_with_app_settings


def test_should_notify_counts_a_push_subscription_as_a_reason_to_send() -> None:
    assert notify.should_notify((), "all", False) is False
    assert notify.should_notify((), "all", False, (), True) is True
    assert notify.should_notify((), "urgent", False, (), True) is False
    assert notify.should_notify((), "urgent", True, (), True) is True
