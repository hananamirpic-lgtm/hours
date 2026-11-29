"""`GET` and `PUT /staff/notification-settings`: the recipients and the mode of the new-ticket e-mail
(task 30.27, R32.2, R32.3).

Same harness as `test_service_api_staff_config.py`: a small application mounts `staff_router.router`, each
request gets its own session on the in-memory test database, and tokens are real staff access tokens. The
tests read the stored row after each request, so they see what a later request would see.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import create_access_token
from app.db.session import get_db
from app.models.user import User, UserRole
from app.service_tickets.api import staff_router
from app.service_tickets.customer_token import mint_customer_token
from app.service_tickets.models import Customer, ServiceSettings

URL = "/api/service/staff/notification-settings"
GOOD = {"notify_emails": ["staff@example.com"], "notify_mode": "all"}


def _build_app(session: Session) -> FastAPI:
    factory = sessionmaker(bind=session.get_bind(), autoflush=False, expire_on_commit=False, future=True)

    def request_session() -> Iterator[Session]:
        with factory() as per_request:
            yield per_request

    app = FastAPI()
    app.include_router(staff_router.router, prefix="/api/service")
    app.dependency_overrides[get_db] = request_session
    return app


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    with TestClient(_build_app(session), raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def staff(make_user):
    def _staff(role: UserRole = UserRole.OPERATIONS_ADMIN) -> tuple[User, dict[str, str]]:
        user = make_user(role=role, is_2fa_enabled=True, must_change_password=False)
        token = create_access_token(user_id=user.id, token_version=user.token_version, role=role.value)
        return user, {"Authorization": f"Bearer {token}"}

    return _staff


@pytest.fixture
def headers(staff) -> dict[str, str]:
    return staff(UserRole.OPERATIONS_ADMIN)[1]


@pytest.fixture
def settings_row(session: Session) -> ServiceSettings:
    row = ServiceSettings(id=1, description_required=True, photo_upload_enabled=True)
    session.add(row)
    session.commit()
    return row


def _code(response: Any) -> str:
    return response.json()["detail"]["error"]["code"]


def _fields(response: Any) -> dict[str, str]:
    return response.json()["detail"]["error"]["fields"]


def _stored(session: Session) -> tuple[Any, ...] | None:
    session.rollback()
    session.expire_all()
    row = session.get(ServiceSettings, 1)
    if row is None:
        return None
    return (
        row.description_required,
        row.photo_upload_enabled,
        row.notify_emails,
        row.notify_mode,
    )


# --------------------------------------------------------------------------------- read


def test_get_reads_no_address_and_mode_all_when_no_row_exists(client: TestClient, headers) -> None:
    response = client.get(URL, headers=headers)

    assert response.status_code == 200
    assert response.json() == {"notify_emails": [], "notify_mode": "all"}


def test_get_reads_the_stored_values(client: TestClient, session: Session, headers, settings_row) -> None:
    settings_row.notify_emails = "a@example.com,b@example.com"
    settings_row.notify_mode = "urgent"
    session.commit()

    response = client.get(URL, headers=headers)

    assert response.json() == {"notify_emails": ["a@example.com", "b@example.com"], "notify_mode": "urgent"}


# --------------------------------------------------------------------------------- write


def test_put_stores_the_values_and_get_reads_them_back(
    client: TestClient, session: Session, headers, settings_row
) -> None:
    body = {"notify_emails": ["a@example.com", "b@example.com", "c@example.com"], "notify_mode": "urgent"}

    response = client.put(URL, json=body, headers=headers)

    assert response.status_code == 200
    assert response.json() == body
    assert _stored(session) == (True, True, "a@example.com,b@example.com,c@example.com", "urgent")
    assert client.get(URL, headers=headers).json() == body


def test_put_creates_the_row_when_there_is_none(client: TestClient, session: Session, headers) -> None:
    assert _stored(session) is None

    assert client.put(URL, json=GOOD, headers=headers).status_code == 200

    assert _stored(session) == (True, True, "staff@example.com", "all")


def test_put_trims_lower_cases_and_removes_duplicates_and_blank_entries(
    client: TestClient, session: Session, headers, settings_row
) -> None:
    body = {
        "notify_emails": ["  Staff@Example.COM ", "", "   ", "staff@example.com", "Other@Example.com"],
        "notify_mode": "all",
    }

    response = client.put(URL, json=body, headers=headers)

    assert response.status_code == 200
    assert response.json() == {
        "notify_emails": ["staff@example.com", "other@example.com"],
        "notify_mode": "all",
    }
    assert _stored(session) == (True, True, "staff@example.com,other@example.com", "all")


def test_an_empty_list_clears_the_recipients(
    client: TestClient, session: Session, headers, settings_row
) -> None:
    client.put(URL, json=GOOD, headers=headers)

    response = client.put(URL, json={"notify_emails": [], "notify_mode": "urgent"}, headers=headers)

    assert response.json() == {"notify_emails": [], "notify_mode": "urgent"}
    assert _stored(session) == (True, True, "", "urgent")


def test_four_addresses_that_differ_are_refused_but_four_that_collapse_to_three_are_not(
    client: TestClient, session: Session, headers, settings_row
) -> None:
    four = [f"user{n}@example.com" for n in range(4)]
    before = _stored(session)

    refused = client.put(URL, json={"notify_emails": four, "notify_mode": "all"}, headers=headers)

    assert (refused.status_code, _code(refused)) == (422, "too_many_notify_emails")
    assert _fields(refused) == {"notify_emails": "too_many_notify_emails"}
    assert _stored(session) == before

    collapsing = [*four[:3], "USER0@example.com"]
    accepted = client.put(URL, json={"notify_emails": collapsing, "notify_mode": "all"}, headers=headers)

    assert accepted.status_code == 200
    assert accepted.json()["notify_emails"] == four[:3]


@pytest.mark.parametrize(
    "bad",
    [
        "a@b",
        "not an address",
        "a@example.com,b@example.com",
        "Name <a@example.com>",
        "a@example.com\r\nBcc: evil@example.com",
        "a" * 65 + "@example.com",
        "a@" + "b" * 250 + ".com",
        5,
        None,
        ["nested@example.com"],
    ],
)
def test_a_bad_address_is_refused_and_nothing_is_stored(
    client: TestClient, session: Session, headers, settings_row, bad: Any
) -> None:
    before = _stored(session)

    response = client.put(
        URL, json={"notify_emails": ["ok@example.com", bad], "notify_mode": "all"}, headers=headers
    )

    assert (response.status_code, _code(response)) == (422, "invalid_notify_email")
    assert _fields(response) == {"notify_emails": "invalid_notify_email"}
    assert _stored(session) == before


@pytest.mark.parametrize("bad", ["a@example.com", None, 7, {"a": 1}])
def test_the_addresses_must_be_a_list(client: TestClient, headers, settings_row, bad: Any) -> None:
    response = client.put(URL, json={"notify_emails": bad, "notify_mode": "all"}, headers=headers)

    assert (response.status_code, _code(response)) == (422, "invalid_notify_email")


@pytest.mark.parametrize("bad", ["", "ALL", "Urgent", "none", "every", None, 1, True, ["all"]])
def test_a_bad_mode_is_refused_and_nothing_is_stored(
    client: TestClient, session: Session, headers, settings_row, bad: Any
) -> None:
    before = _stored(session)

    response = client.put(
        URL, json={"notify_emails": ["ok@example.com"], "notify_mode": bad}, headers=headers
    )

    assert (response.status_code, _code(response)) == (422, "invalid_notify_mode")
    assert _fields(response) == {"notify_mode": "invalid_notify_mode"}
    assert _stored(session) == before


def test_every_failing_field_is_reported_together(
    client: TestClient, session: Session, headers, settings_row
) -> None:
    before = _stored(session)

    response = client.put(URL, json={"notify_emails": ["bad"], "notify_mode": "x"}, headers=headers)

    assert _code(response) == "invalid_notify_email"
    assert _fields(response) == {
        "notify_emails": "invalid_notify_email",
        "notify_mode": "invalid_notify_mode",
    }
    assert _stored(session) == before


def test_a_missing_field_is_refused_with_its_own_code(client: TestClient, headers, settings_row) -> None:
    assert _fields(client.put(URL, json={}, headers=headers)) == {
        "notify_emails": "invalid_notify_email",
        "notify_mode": "invalid_notify_mode",
    }
    assert _fields(client.put(URL, json={"notify_emails": []}, headers=headers)) == {
        "notify_mode": "invalid_notify_mode"
    }


def test_an_unknown_field_is_refused(client: TestClient, session: Session, headers, settings_row) -> None:
    before = _stored(session)

    response = client.put(URL, json={**GOOD, "x": 1}, headers=headers)

    assert (response.status_code, _code(response)) == (422, "unknown_field")
    assert _stored(session) == before


def test_the_other_settings_are_not_touched_and_the_form_settings_do_not_show_the_addresses(
    client: TestClient, session: Session, headers, settings_row
) -> None:
    client.put(
        "/api/service/staff/settings",
        json={"description_required": False, "photo_upload_enabled": False},
        headers=headers,
    )
    client.put(URL, json=GOOD, headers=headers)

    assert _stored(session) == (False, False, "staff@example.com", "all")
    form = client.get("/api/service/staff/settings", headers=headers).json()
    assert form == {"settings": {"description_required": False, "photo_upload_enabled": False}}
    assert "staff@example.com" not in client.get("/api/service/staff/form-config", headers=headers).text


def test_a_settings_save_does_not_reset_the_notification_values(
    client: TestClient, session: Session, headers, settings_row
) -> None:
    client.put(URL, json={"notify_emails": ["a@example.com"], "notify_mode": "urgent"}, headers=headers)

    client.put(
        "/api/service/staff/settings",
        json={"description_required": False, "photo_upload_enabled": True},
        headers=headers,
    )

    assert _stored(session) == (False, True, "a@example.com", "urgent")


# --------------------------------------------------------------------------------- access


@pytest.mark.parametrize("role", [UserRole.ADMIN, UserRole.OPERATIONS_ADMIN])
def test_the_two_configuration_roles_read_and_write(
    client: TestClient, staff, settings_row, role: UserRole
) -> None:
    auth = staff(role)[1]

    assert client.put(URL, json=GOOD, headers=auth).status_code == 200
    assert client.get(URL, headers=auth).json() == GOOD


def test_a_technician_is_refused_before_the_body_is_looked_at_and_nothing_changes(
    client: TestClient, session: Session, staff, settings_row
) -> None:
    tech = staff(UserRole.TECHNICIAN)[1]
    before = _stored(session)

    read = client.get(URL, headers=tech)
    write = client.put(URL, json=GOOD, headers=tech)
    bad_body = client.put(URL, json={"notify_emails": "x", "bogus": 1}, headers=tech)

    for response in (read, write, bad_body):
        assert (response.status_code, _code(response)) == (403, "insufficient_role")
        assert "fields" not in response.json()["detail"]["error"]
        assert "example.com" not in response.text
    assert _stored(session) == before


def test_other_roles_a_customer_and_an_anonymous_caller_are_refused(
    client: TestClient, session: Session, staff, settings_row
) -> None:
    customer = Customer(phone="0509998877", full_name="C", full_name_key="c", password_hash="x")
    session.add(customer)
    session.commit()
    as_customer = {"Authorization": f"Bearer {mint_customer_token(customer.id, customer.token_version)}"}

    for method in ("GET", "PUT"):
        body = GOOD if method == "PUT" else None
        anonymous = client.request(method, URL, json=body)
        assert (anonymous.status_code, _code(anonymous)) == (401, "not_authenticated")
        customer_response = client.request(method, URL, json=body, headers=as_customer)
        assert (customer_response.status_code, _code(customer_response)) == (
            403,
            "customer_token_not_accepted",
        )
        accounting = client.request(method, URL, json=body, headers=staff(UserRole.ACCOUNTING)[1])
        assert (accounting.status_code, _code(accounting)) == (403, "insufficient_role")
