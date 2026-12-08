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


class FakeTelegram:
    """Records each (chat id, text); a chat id in `failing` always raises, with a message that holds a URL."""

    def __init__(self, failing: Sequence[str] = ()) -> None:
        self.failing = set(failing)
        self.attempts: list[str] = []
        self.sent: list[tuple[str, str]] = []

    def send(self, chat_id: str, text: str) -> None:
        self.attempts.append(chat_id)
        if chat_id in self.failing:
            raise OSError("https://api.telegram.org/bot123456:SECRET-TOKEN-VALUE/sendMessage failed")
        self.sent.append((chat_id, text))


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
def telegram() -> FakeTelegram:
    return FakeTelegram()


@pytest.fixture
def client(
    settings, session: Session, transport: FakeTransport, telegram: FakeTelegram
) -> Iterator[TestClient]:
    application = _build(settings, session, transport, enabled=True, telegram=telegram)
    yield TestClient(application, raise_server_exceptions=False)


def _build(
    settings,
    session: Session,
    transport: FakeTransport,
    *,
    enabled: bool,
    telegram: FakeTelegram | None = None,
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
            # The same shape as `notify.send_with_app_settings`: e-mail when an address is set, then Telegram.
            if notice.recipients:
                notify.deliver(
                    notice,
                    from_address="no-reply@hours.local",
                    transport=transport,
                    sleep=lambda _seconds: None,
                )
            if notice.telegram_chat_ids:
                notify.deliver_telegram(
                    notice, transport=telegram or FakeTelegram(), sleep=lambda _seconds: None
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
    """`notify_to(emails, mode, chats)` stores the notification settings."""

    def _set(emails: str, mode: str = "all", chats: str = "") -> None:
        row = session.get(ServiceSettings, 1, populate_existing=True)
        if row is None:
            row = ServiceSettings(id=1, description_required=True, photo_upload_enabled=True)
            session.add(row)
        row.notify_emails = emails
        row.notify_mode = mode
        row.telegram_chat_ids = chats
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


# --------------------------------------------------------------------------- Telegram (task 30.31)


def test_nothing_is_sent_to_telegram_while_no_chat_is_set(
    client: TestClient, telegram: FakeTelegram, customer: Customer, category: Category, notify_to
) -> None:
    notify_to(RECIPIENT, "all", chats="")

    assert _submit(client, customer, category).status_code == 201

    assert telegram.attempts == []


def test_a_chat_without_any_address_still_gets_the_message(
    client: TestClient,
    transport: FakeTransport,
    telegram: FakeTelegram,
    customer: Customer,
    category: Category,
    notify_to,
) -> None:
    notify_to("", "all", chats="-1001234567890")

    response = _submit(client, customer, category)

    assert response.status_code == 201
    assert transport.attempts == 0
    ((chat, text),) = telegram.sent
    assert chat == "-1001234567890"
    assert str(response.json()["ticket_number"]) in text
    assert "Haifa" in text and "Plumbing" in text and "The kitchen tap leaks." in text


def test_telegram_mode_all_sends_for_every_ticket_and_urgent_only_for_an_urgent_one(
    client: TestClient, telegram: FakeTelegram, customer: Customer, category: Category, notify_to
) -> None:
    notify_to("", "all", chats="42")
    assert _submit(client, customer, category, urgent="false").status_code == 201
    assert _submit(client, customer, category, urgent="true").status_code == 201
    assert len(telegram.sent) == 2

    notify_to("", "urgent", chats="42")
    assert _submit(client, customer, category, urgent="false").status_code == 201
    assert len(telegram.sent) == 2
    assert _submit(client, customer, category, urgent="true").status_code == 201
    assert len(telegram.sent) == 3
    assert telegram.sent[-1][1].startswith("[דחוף / URGENT]")


def test_three_chats_each_get_the_one_message_and_the_email_is_sent_too(
    client: TestClient,
    transport: FakeTransport,
    telegram: FakeTelegram,
    customer: Customer,
    category: Category,
    notify_to,
) -> None:
    notify_to(RECIPIENT, "all", chats="1,-2,3")

    assert _submit(client, customer, category).status_code == 201

    assert [chat for chat, _text in telegram.sent] == ["1", "-2", "3"]
    assert len({text for _chat, text in telegram.sent}) == 1
    assert len(transport.sent) == 1


def test_one_failing_chat_does_not_block_the_others_or_the_ticket(
    settings, session: Session, transport: FakeTransport, customer: Customer, category: Category, notify_to
) -> None:
    telegram = FakeTelegram(failing=["-2"])
    client = TestClient(
        _build(settings, session, transport, enabled=True, telegram=telegram), raise_server_exceptions=False
    )
    notify_to("", "all", chats="1,-2,3")

    response = _submit(client, customer, category)

    assert response.status_code == 201
    assert _ticket_count(session) == 1
    assert [chat for chat, _text in telegram.sent] == ["1", "3"]
    assert telegram.attempts == ["1", "-2", "-2", "3"]  # the failing chat is tried twice, the rest once


def test_the_telegram_text_has_no_phone_and_no_name(
    client: TestClient, telegram: FakeTelegram, customer: Customer, category: Category, notify_to
) -> None:
    notify_to("", "all", chats="42")

    assert _submit(client, customer, category).status_code == 201

    ((_chat, text),) = telegram.sent
    for private in (RESIDENT_PHONE, RESIDENT_PHONE_AS_TYPED, "5556677", RESIDENT_NAME, "Avi", "Cohen"):
        assert private not in text


def test_a_ticket_opened_by_staff_sends_nothing_to_telegram(
    client: TestClient,
    telegram: FakeTelegram,
    session: Session,
    customer: Customer,
    category: Category,
    notify_to,
    make_user,
) -> None:
    notify_to(RECIPIENT, "all", chats="42")
    user = make_user(role=UserRole.TECHNICIAN, is_2fa_enabled=True, must_change_password=False)
    token = create_access_token(user_id=user.id, token_version=user.token_version, role=user.role.value)
    fields = {"customer_id": str(customer.id), **_good(category, urgent="true")}

    response = client.post(
        f"{API}/staff/tickets", files=_parts(fields), headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 201
    assert telegram.attempts == []

    assert _submit(client, customer, category, urgent="true").status_code == 201  # control
    assert len(telegram.sent) == 1


def test_a_failing_telegram_leaves_the_log_without_the_token_the_url_or_the_chat_ids(
    settings,
    session: Session,
    transport: FakeTransport,
    customer: Customer,
    category: Category,
    notify_to,
    caplog: pytest.LogCaptureFixture,
) -> None:
    telegram = FakeTelegram(failing=["-1009876543210", "555000111"])
    client = TestClient(
        _build(settings, session, transport, enabled=True, telegram=telegram), raise_server_exceptions=False
    )
    notify_to("", "all", chats="-1009876543210,555000111")

    with caplog.at_level("DEBUG"):
        response = _submit(client, customer, category, description="a secret description text")

    assert response.status_code == 201
    logged = "\n".join(
        record.getMessage() + str(record.exc_info) + str(record.args)
        for record in caplog.records
        if record.name == notify.__name__
    )
    assert "new-ticket telegram" in logged  # the failure is logged ...
    for secret in (
        "SECRET-TOKEN-VALUE",
        "123456:",
        "api.telegram.org",
        "sendMessage",
        "-1009876543210",
        "555000111",
        "a secret description text",
        "Haifa",
    ):
        assert secret not in logged  # ... without any of these
    assert "OSError" in logged
