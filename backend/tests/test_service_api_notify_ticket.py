"""The new-ticket e-mail through the API: when a submission sends it, and what it holds (task 30.27, R32).

The application is the real one (`create_app`, flag on), like `test_service_api_staff_open_ticket.py`. The
sender of the customer router is replaced through `get_notice_sender` by the real `notify.deliver` over a fake
transport, so the tests read the message that would have gone out. SQLite has no sequence, so the
ticket-number allocator is an override.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Iterator, Sequence
from email.message import EmailMessage
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session, sessionmaker
from test_service_api_photo import FakePhotoStore, Numbers

from app.core.security import create_access_token, hash_password
from app.db.session import get_db
from app.main import create_app
from app.models.user import UserRole
from app.service_tickets import notify
from app.service_tickets.api import customer_router
from app.service_tickets.customer_token import mint_customer_token
from app.service_tickets.models import Category, Customer, ServiceSettings, Ticket
from app.service_tickets.photo_store import get_photo_store

API = "/api/service"
RESIDENT_PHONE = "0505556677"
RESIDENT_PHONE_AS_TYPED = "050-555-6677"
RESIDENT_NAME = "Avi Cohen"
RECIPIENT = "staff@example.com"


class FakeTransport:
    """Records each message with its recipients; the first `fail_times` sends raise."""

    def __init__(self, fail_times: int = 0) -> None:
        self.fail_times = fail_times
        self.attempts = 0
        self.sent: list[tuple[EmailMessage, list[str]]] = []

    def send(self, message: EmailMessage, recipients: Sequence[str]) -> None:
        self.attempts += 1
        if self.attempts <= self.fail_times:
            raise OSError("connection refused")
        self.sent.append((message, list(recipients)))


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
def client(settings, session: Session, transport: FakeTransport) -> Iterator[TestClient]:
    application = _build(settings, session, transport, enabled=True)
    yield TestClient(application, raise_server_exceptions=False)


def _build(settings, session: Session, transport: FakeTransport, *, enabled: bool) -> FastAPI:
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
            notify.deliver(
                notice,
                from_address="no-reply@hours.local",
                transport=transport,
                sleep=lambda _seconds: None,
            )

        return send

    application.dependency_overrides[get_db] = request_session
    numbers, photos = Numbers(), FakePhotoStore()
    application.dependency_overrides[customer_router.get_ticket_allocator] = lambda: numbers
    application.dependency_overrides[get_photo_store] = lambda: photos
    application.dependency_overrides[customer_router.get_notice_sender] = sender
    return application


@pytest.fixture(scope="module")
def password_hash() -> str:
    return hash_password("4321")


@pytest.fixture
def customer(session: Session, password_hash: str) -> Customer:
    created = Customer(
        phone=RESIDENT_PHONE,
        full_name=RESIDENT_NAME,
        full_name_key="avi cohen",
        city="Haifa",
        apartment="12",
        password_hash=password_hash,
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
def notify_to(session: Session):
    """`notify_to(emails, mode)` stores the notification settings."""

    def _set(emails: str, mode: str = "all") -> None:
        row = session.get(ServiceSettings, 1, populate_existing=True)
        if row is None:
            row = ServiceSettings(id=1, description_required=True, photo_upload_enabled=True)
            session.add(row)
        row.notify_emails = emails
        row.notify_mode = mode
        session.commit()

    return _set


def _parts(fields: dict[str, Any]) -> list[Any]:
    return [(name, (None, value)) for name, value in fields.items()]


def _good(category: Category, **overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "city": "Haifa",
        "apartment": "12",
        "phone": RESIDENT_PHONE_AS_TYPED,
        "category_id": str(category.id),
        "description": "The kitchen tap leaks.",
        "urgent": "false",
    }
    fields.update(overrides)
    return fields


def _submit(client: TestClient, owner: Customer, category: Category, **overrides: Any) -> Any:
    headers = {"Authorization": f"Bearer {mint_customer_token(owner.id, owner.token_version)}"}
    return client.post(f"{API}/tickets", files=_parts(_good(category, **overrides)), headers=headers)


def _ticket_count(session: Session) -> int:
    session.rollback()
    return session.execute(select(func.count()).select_from(Ticket)).scalar_one()


# --------------------------------------------------------------------------- when it is sent


def test_nothing_is_sent_while_no_address_is_set(
    client: TestClient, transport: FakeTransport, customer: Customer, category: Category
) -> None:
    for urgent in ("false", "true"):
        assert _submit(client, customer, category, urgent=urgent).status_code == 201

    assert transport.attempts == 0


def test_mode_all_sends_for_every_ticket_urgent_or_not(
    client: TestClient, transport: FakeTransport, customer: Customer, category: Category, notify_to
) -> None:
    notify_to(RECIPIENT, "all")

    first = _submit(client, customer, category, urgent="false")
    second = _submit(client, customer, category, urgent="true")

    assert (first.status_code, second.status_code) == (201, 201)
    assert len(transport.sent) == 2
    numbers = [str(first.json()["ticket_number"]), str(second.json()["ticket_number"])]
    assert [str(message["Subject"]).split()[-1] for message, _ in transport.sent] == numbers


def test_mode_urgent_sends_only_for_an_urgent_ticket(
    client: TestClient, transport: FakeTransport, customer: Customer, category: Category, notify_to
) -> None:
    notify_to(RECIPIENT, "urgent")

    ordinary = _submit(client, customer, category, urgent="false")
    urgent = _submit(client, customer, category, urgent="true")

    assert (ordinary.status_code, urgent.status_code) == (201, 201)
    assert len(transport.sent) == 1
    message, _recipients = transport.sent[0]
    assert str(urgent.json()["ticket_number"]) in str(message["Subject"])
    assert "URGENT" in str(message["Subject"])


def test_up_to_three_recipients_all_get_the_one_message(
    client: TestClient, transport: FakeTransport, customer: Customer, category: Category, notify_to
) -> None:
    notify_to("a@example.com,b@example.com,c@example.com")

    assert _submit(client, customer, category).status_code == 201

    ((_message, recipients),) = transport.sent
    assert recipients == ["a@example.com", "b@example.com", "c@example.com"]


# --------------------------------------------------------------------------- what it holds


def test_the_message_has_the_fault_and_the_place_but_not_the_phone_or_the_name(
    client: TestClient, transport: FakeTransport, customer: Customer, category: Category, notify_to
) -> None:
    notify_to(RECIPIENT)

    response = _submit(client, customer, category, description="The kitchen tap leaks.")

    assert response.status_code == 201
    ((message, _recipients),) = transport.sent
    body = message.get_content()
    for expected in (
        str(response.json()["ticket_number"]),
        "Haifa",
        "12",
        "Plumbing",
        "אינסטלציה",
        "The kitchen tap leaks.",
    ):
        assert expected in body
    everything = str(message) + body
    for private in (
        RESIDENT_PHONE,
        RESIDENT_PHONE_AS_TYPED,
        "050-555",
        "5556677",
        RESIDENT_NAME,
        "Avi",
        "Cohen",
    ):
        assert private not in everything


def test_a_long_description_is_cut_to_500_characters(
    client: TestClient, transport: FakeTransport, customer: Customer, category: Category, notify_to
) -> None:
    notify_to(RECIPIENT)

    assert _submit(client, customer, category, description="z" * 1500).status_code == 201

    ((message, _recipients),) = transport.sent
    body = message.get_content()
    assert "z" * 500 + "\u2026" in body
    assert "z" * 501 not in body


# --------------------------------------------------------------------------- failure and isolation


def test_a_failing_transport_leaves_the_ticket_created_and_the_answer_201(
    settings, session: Session, customer: Customer, category: Category, notify_to
) -> None:
    broken = FakeTransport(fail_times=99)
    client = TestClient(_build(settings, session, broken, enabled=True), raise_server_exceptions=False)
    notify_to(RECIPIENT)

    response = _submit(client, customer, category)

    assert response.status_code == 201
    assert response.json()["ticket_number"] == 10000
    assert _ticket_count(session) == 1
    assert broken.attempts == 2  # one attempt plus one retry
    assert broken.sent == []


def test_a_sender_that_raises_cannot_fail_the_response(
    settings, session: Session, customer: Customer, category: Category, notify_to
) -> None:
    application = _build(settings, session, FakeTransport(), enabled=True)

    def raising_sender() -> Callable[[notify.NewTicketNotice], None]:
        def send(_notice: notify.NewTicketNotice) -> None:
            raise RuntimeError("the sender is broken")

        return send

    application.dependency_overrides[customer_router.get_notice_sender] = raising_sender
    notify_to(RECIPIENT)
    client = TestClient(application, raise_server_exceptions=False)

    response = _submit(client, customer, category)

    assert response.status_code == 201
    assert _ticket_count(session) == 1


def test_a_refused_submission_sends_nothing(
    client: TestClient,
    transport: FakeTransport,
    session: Session,
    customer: Customer,
    category: Category,
    notify_to,
) -> None:
    notify_to(RECIPIENT)

    response = _submit(client, customer, category, description="")  # the description is required

    assert response.status_code == 422
    assert transport.attempts == 0
    assert _ticket_count(session) == 0


def test_a_ticket_opened_by_staff_sends_nothing(
    client: TestClient,
    transport: FakeTransport,
    session: Session,
    customer: Customer,
    category: Category,
    notify_to,
    make_user,
) -> None:
    notify_to(RECIPIENT, "all")
    user = make_user(role=UserRole.TECHNICIAN, is_2fa_enabled=True, must_change_password=False)
    token = create_access_token(user_id=user.id, token_version=user.token_version, role=user.role.value)
    fields = {"customer_id": str(customer.id), **_good(category, urgent="true")}

    response = client.post(
        f"{API}/staff/tickets", files=_parts(fields), headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 201
    assert _ticket_count(session) == 1
    assert transport.attempts == 0

    # Control: the same settings and the same fields from the resident do send.
    assert _submit(client, customer, category, urgent="true").status_code == 201
    assert len(transport.sent) == 1


def test_the_default_sender_is_the_one_that_reads_the_application_settings() -> None:
    assert customer_router.get_notice_sender() is notify.send_with_app_settings


def test_flag_off_the_settings_route_is_unknown(
    settings, session: Session, transport: FakeTransport, make_user
) -> None:
    client = TestClient(_build(settings, session, transport, enabled=False), raise_server_exceptions=False)
    user = make_user(role=UserRole.ADMIN, is_2fa_enabled=True, must_change_password=False)
    token = create_access_token(user_id=user.id, token_version=user.token_version, role=user.role.value)

    response = client.get(f"{API}/staff/notification-settings", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 404
