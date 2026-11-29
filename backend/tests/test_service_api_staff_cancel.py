"""Staff cancel a ticket with a required reason, and the resident sees it (task 30.22; R13, R14, R16).

`POST /staff/tickets/{n}/status` with the target `cancelled` carries `cancellation: {reason}`. The status
and a history entry of kind `cancellation` are stored in one transaction. The owning customer reads the
reason as `cancellation_reason` of their ticket detail, and nothing else of the history.

The application is the real one for the ticket routers (`mount`, flag on), with `get_db` overridden to give
each request its own session on the in-memory test database, as in `test_service_api_staff_resolution.py`.
Because requests use their own sessions, what a test reads afterwards is what the routers committed.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import create_access_token
from app.db.session import get_db
from app.models.user import User, UserRole
from app.service_tickets.api import customer_router
from app.service_tickets.config import ServiceConfig
from app.service_tickets.customer_token import mint_customer_token
from app.service_tickets.models import Category, Customer, HistoryEntry, Ticket
from app.service_tickets.mount import mount

LONG_AGO = datetime(2025, 1, 1, 12, 0, tzinfo=UTC)
STAFF = "/api/service/staff"
CUSTOMER = "/api/service"
REASON = "The resident moved out before the visit"

_numbers = itertools.count(40000)
_seq = itertools.count(1)
_phones = itertools.count(1)


# --------------------------------------------------------------------------------- app and fixtures


def _config(enabled: str) -> ServiceConfig:
    names = (
        "service_customer_token_ttl_seconds service_signin_rate_max service_signin_rate_window_seconds "
        "service_submit_rate_max service_submit_rate_window_seconds service_request_rate_max "
        "service_request_rate_window_seconds service_signin_lock_attempts service_signin_lock_seconds "
        "service_client_ip_header service_trusted_proxy_cidrs service_accessibility_contact"
    ).split()
    values = dict.fromkeys(names, "") | {"service_tickets_enabled": enabled}
    return ServiceConfig.from_settings(SimpleNamespace(**values))  # type: ignore[arg-type]


def _build_app(session: Session, enabled: str) -> FastAPI:
    factory = sessionmaker(bind=session.get_bind(), autoflush=False, expire_on_commit=False, future=True)

    def request_session() -> Iterator[Session]:
        with factory() as per_request:
            yield per_request

    config = _config(enabled)
    app = FastAPI()
    mount(app, config, "/api")
    app.dependency_overrides[get_db] = request_session
    app.dependency_overrides[customer_router.get_service_config] = lambda: config
    return app


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    with TestClient(_build_app(session, "true"), raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def staff(make_user):
    def _staff(role: UserRole = UserRole.TECHNICIAN) -> tuple[User, dict[str, str]]:
        user = make_user(role=role, is_2fa_enabled=True, must_change_password=False)
        token = create_access_token(user_id=user.id, token_version=user.token_version, role=role.value)
        return user, {"Authorization": f"Bearer {token}"}

    return _staff


@pytest.fixture
def headers(staff) -> dict[str, str]:
    return staff()[1]


@pytest.fixture
def make_customer(session: Session):
    def _make() -> Customer:
        row = Customer(
            phone=f"05{next(_phones):08d}",
            full_name="Dana Levi",
            full_name_key="dana levi",
            password_hash="x",
            token_version=1,
            must_change_password=False,
        )
        session.add(row)
        session.commit()
        return row

    return _make


@pytest.fixture
def owner(make_customer) -> Customer:
    return make_customer()


@pytest.fixture
def category(session: Session) -> Category:
    row = Category(
        seq=next(_seq), name_he="חשמל", name_en="Electric", name_he_key="חשמל", name_en_key="electric"
    )
    session.add(row)
    session.commit()
    return row


@pytest.fixture
def make_ticket(session: Session, owner: Customer, category: Category):
    def _make(status: str = "received", *, customer: Customer | None = None, name: str = "Moshe") -> Ticket:
        ticket = Ticket(
            ticket_number=next(_numbers),
            customer_id=(customer or owner).id,
            category_id=category.id,
            city="Haifa",
            city_key="haifa",
            apartment="12",
            phone="0501234567",
            description="leaking tap",
            status=status,
            assigned_technician_name=name,
            created_at=LONG_AGO,
            created_date=LONG_AGO.date(),
            updated_at=LONG_AGO,
        )
        session.add(ticket)
        session.commit()
        return ticket

    return _make


# --------------------------------------------------------------------------------- helpers


def _status_url(ticket: Ticket) -> str:
    return f"{STAFF}/tickets/{ticket.ticket_number}/status"


def _cancel(
    client: TestClient,
    headers: dict[str, str],
    ticket: Ticket,
    reason: Any = REASON,
    *,
    expected: str = "received",
    extra: dict[str, Any] | None = None,
) -> Any:
    body: dict[str, Any] = {
        "expected_status": expected,
        "target_status": "cancelled",
        "cancellation": {"reason": reason},
    }
    body.update(extra or {})
    return client.post(_status_url(ticket), json=body, headers=headers)


def _bearer(customer: Customer) -> dict[str, str]:
    return {"Authorization": f"Bearer {mint_customer_token(customer.id, customer.token_version)}"}


def _code(response: Any) -> str:
    return response.json()["detail"]["error"]["code"]


def _fields(response: Any) -> dict[str, str]:
    return response.json()["detail"]["error"]["fields"]


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _state(session: Session, number: int) -> tuple[Any, ...]:
    """Status, assigned name, last-modified time and every history entry, read from the database."""
    session.rollback()
    row = session.execute(
        select(Ticket.id, Ticket.status, Ticket.assigned_technician_name, Ticket.updated_at).where(
            Ticket.ticket_number == number
        )
    ).one()
    entries = session.execute(
        select(HistoryEntry.entry_text, HistoryEntry.technician_name, HistoryEntry.kind)
        .where(HistoryEntry.ticket_id == row.id)
        .order_by(HistoryEntry.created_at, HistoryEntry.id)
    ).all()
    return (
        row.status,
        row.assigned_technician_name,
        _utc(row.updated_at),
        tuple(tuple(entry) for entry in entries),
    )


def _detail(client: TestClient, headers: dict[str, str], ticket: Ticket) -> dict[str, Any]:
    response = client.get(f"{STAFF}/tickets/{ticket.ticket_number}", headers=headers)
    assert response.status_code == 200
    return response.json()


def _customer_detail(client: TestClient, customer: Customer, ticket: Ticket) -> Any:
    return client.get(f"{CUSTOMER}/tickets/{ticket.ticket_number}", headers=_bearer(customer))


# --------------------------------------------------------------------------------- success


@pytest.mark.parametrize("role", [UserRole.ADMIN, UserRole.OPERATIONS_ADMIN, UserRole.TECHNICIAN])
@pytest.mark.parametrize("stored", ["received", "in_progress"])
def test_every_staff_role_may_cancel_a_received_or_in_progress_ticket(
    client: TestClient, session: Session, staff, make_ticket, role: UserRole, stored: str
) -> None:
    user, role_headers = staff(role)
    ticket = make_ticket(stored)

    response = _cancel(client, role_headers, ticket, f"  {REASON}  ", expected=stored)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "cancelled"
    assert body["assigned_technician_name"] == "Moshe"  # a cancel never touches the name
    (entry,) = body["history"]
    assert (entry["entry_text"], entry["technician_name"], entry["kind"]) == (
        REASON,  # stored trimmed
        user.username,  # the acting user, as for every staff entry
        "cancellation",
    )
    assert entry["edited_at"] is None
    status, name, updated_at, entries = _state(session, ticket.ticket_number)
    assert (status, name) == ("cancelled", "Moshe")
    assert updated_at > LONG_AGO
    assert entries == ((REASON, user.username, "cancellation"),)


def test_the_cancellation_shows_in_the_staff_detail_with_the_reason(
    client: TestClient, headers, make_ticket
) -> None:
    ticket = make_ticket("received")
    assert _cancel(client, headers, ticket).status_code == 200

    detail = _detail(client, headers, ticket)

    assert detail["status"] == "cancelled"
    assert [(e["entry_text"], e["kind"]) for e in detail["history"]] == [(REASON, "cancellation")]


def test_other_history_entries_are_notes_and_keep_their_place(
    client: TestClient, headers, make_ticket
) -> None:
    ticket = make_ticket("in_progress")
    note = client.post(
        f"{STAFF}/tickets/{ticket.ticket_number}/history",
        json={"entry_text": "Called the resident", "technician_name": "Dana"},
        headers=headers,
    )
    assert note.status_code == 201
    assert note.json()["kind"] == "note"

    assert _cancel(client, headers, ticket, expected="in_progress").status_code == 200

    kinds = [e["kind"] for e in _detail(client, headers, ticket)["history"]]
    assert kinds == ["note", "cancellation"]


def test_a_reason_of_one_and_of_a_thousand_characters_is_accepted(
    client: TestClient, headers, make_ticket
) -> None:
    short, long = make_ticket("received"), make_ticket("received")
    assert _cancel(client, headers, short, "x").status_code == 200
    assert _cancel(client, headers, long, "y" * 1000).status_code == 200


# --------------------------------------------------------------------------------- refusals


@pytest.mark.parametrize(
    "reason", [None, "", "   ", "\n\t", 5, True, ["x"], {"a": 1}, "x" * 1001, " " + "x" * 1001 + " "]
)
def test_a_missing_blank_or_over_long_reason_is_422_on_the_reason_field_and_changes_nothing(
    client: TestClient, session: Session, headers, make_ticket, reason: Any
) -> None:
    ticket = make_ticket("received")
    before = _state(session, ticket.ticket_number)

    response = _cancel(client, headers, ticket, reason)

    assert response.status_code == 422
    assert _code(response) == "invalid_history_text"
    assert _fields(response) == {"reason": "invalid_history_text"}
    assert _state(session, ticket.ticket_number) == before


def test_a_cancel_without_the_cancellation_object_is_422_on_the_reason_field(
    client: TestClient, session: Session, headers, make_ticket
) -> None:
    ticket = make_ticket("received")
    before = _state(session, ticket.ticket_number)

    for body in (
        {"expected_status": "received", "target_status": "cancelled"},
        {"expected_status": "received", "target_status": "cancelled", "cancellation": None},
        {"expected_status": "received", "target_status": "cancelled", "cancellation": {}},
    ):
        response = client.post(_status_url(ticket), json=body, headers=headers)
        assert (response.status_code, _fields(response)) == (422, {"reason": "invalid_history_text"}), body

    assert _state(session, ticket.ticket_number) == before


def test_an_unknown_key_inside_the_cancellation_is_422_unknown_field(
    client: TestClient, session: Session, headers, make_ticket
) -> None:
    ticket = make_ticket("received")
    before = _state(session, ticket.ticket_number)
    body = {
        "expected_status": "received",
        "target_status": "cancelled",
        "cancellation": {"reason": REASON, "notify": True},
    }

    response = client.post(_status_url(ticket), json=body, headers=headers)

    assert (response.status_code, _code(response)) == (422, "unknown_field")
    assert _state(session, ticket.ticket_number) == before


def test_a_resolution_with_the_target_cancelled_is_422_unknown_field(
    client: TestClient, session: Session, headers, make_ticket
) -> None:
    ticket = make_ticket("in_progress")
    before = _state(session, ticket.ticket_number)
    resolution = {"entry_text": "Done", "technician_name": "Dana", "parts_replaced": False, "part_ids": []}

    response = _cancel(client, headers, ticket, expected="in_progress", extra={"resolution": resolution})

    assert (response.status_code, _code(response)) == (422, "unknown_field")
    assert _fields(response) == {"resolution": "unknown_field"}
    assert _state(session, ticket.ticket_number) == before


@pytest.mark.parametrize(
    ("stored", "target"),
    [("received", "in_progress"), ("in_progress", "closed"), ("closed", "in_progress")],
)
def test_a_cancellation_with_any_other_target_is_422_unknown_field(
    client: TestClient, session: Session, headers, make_ticket, stored: str, target: str
) -> None:
    ticket = make_ticket(stored)
    before = _state(session, ticket.ticket_number)
    body: dict[str, Any] = {
        "expected_status": stored,
        "target_status": target,
        "cancellation": {"reason": REASON},
    }
    if target == "closed":
        body["resolution"] = {
            "entry_text": "Done",
            "technician_name": "Dana",
            "parts_replaced": False,
            "part_ids": [],
        }

    response = client.post(_status_url(ticket), json=body, headers=headers)

    assert (response.status_code, _code(response)) == (422, "unknown_field")
    assert _fields(response) == {"cancellation": "unknown_field"}
    assert _state(session, ticket.ticket_number) == before


def test_a_resolved_ticket_cannot_be_cancelled(
    client: TestClient, session: Session, headers, make_ticket
) -> None:
    ticket = make_ticket("closed")
    before = _state(session, ticket.ticket_number)

    response = _cancel(client, headers, ticket, expected="closed")

    assert (response.status_code, _code(response)) == (409, "invalid_transition")
    assert _state(session, ticket.ticket_number) == before


@pytest.mark.parametrize("target", ["received", "in_progress", "closed", "cancelled"])
def test_a_cancelled_ticket_is_final_for_staff(
    client: TestClient, session: Session, headers, make_ticket, target: str
) -> None:
    ticket = make_ticket("received")
    assert _cancel(client, headers, ticket).status_code == 200
    after_cancel = _state(session, ticket.ticket_number)
    body: dict[str, Any] = {"expected_status": "cancelled", "target_status": target}
    if target == "cancelled":
        body["cancellation"] = {"reason": "again"}
    if target == "closed":
        body["resolution"] = {
            "entry_text": "Done",
            "technician_name": "Dana",
            "parts_replaced": False,
            "part_ids": [],
        }

    response = client.post(_status_url(ticket), json=body, headers=headers)

    assert (response.status_code, _code(response)) == (409, "invalid_transition")
    assert _state(session, ticket.ticket_number) == after_cancel


def test_a_stale_expected_status_is_409_and_stores_nothing(
    client: TestClient, session: Session, headers, make_ticket
) -> None:
    ticket = make_ticket("in_progress")
    before = _state(session, ticket.ticket_number)

    response = _cancel(client, headers, ticket, expected="received")

    assert (response.status_code, _code(response)) == (409, "ticket_status_changed")
    assert _state(session, ticket.ticket_number) == before


def test_a_cancel_of_a_missing_or_malformed_ticket_is_404(client: TestClient, headers) -> None:
    for raw in ("99999", "abc", "0"):
        response = client.post(
            f"{STAFF}/tickets/{raw}/status",
            json={
                "expected_status": "received",
                "target_status": "cancelled",
                "cancellation": {"reason": REASON},
            },
            headers=headers,
        )
        assert (response.status_code, _code(response)) == (404, "ticket_not_found"), raw


# --------------------------------------------------------------------------------- atomicity


def _before_statement(session: Session, matches: Callable[[str], bool], action: Callable[[Any], None]):
    """Run `action(connection)` just before the first statement that `matches`; return the remover."""
    engine = session.get_bind()
    fired: list[str] = []

    def hook(conn, cursor, statement, parameters, context, executemany) -> None:  # noqa: ANN001
        if not fired and matches(statement.lstrip().upper()):
            fired.append(statement)
            action(conn)

    event.listen(engine, "before_cursor_execute", hook)

    def remove() -> list[str]:
        event.remove(engine, "before_cursor_execute", hook)
        return fired

    return remove


def test_a_concurrent_status_change_leaves_no_cancellation_entry(
    client: TestClient, session: Session, headers, make_ticket
) -> None:
    ticket = make_ticket("received")
    number = ticket.ticket_number

    def interloper(conn: Any) -> None:  # staff approve the ticket between the read and the guarded UPDATE
        conn.exec_driver_sql(
            "UPDATE svc_tickets SET status = ? WHERE ticket_number = ?", ("in_progress", number)
        )

    executed: list[str] = []
    engine = session.get_bind()

    def record(conn, cursor, statement, parameters, context, executemany) -> None:  # noqa: ANN001
        executed.append(statement.lstrip().upper())

    event.listen(engine, "before_cursor_execute", record)
    remove = _before_statement(session, lambda sql: sql.startswith("UPDATE SVC_TICKETS"), interloper)
    try:
        response = _cancel(client, headers, ticket)
    finally:
        fired = remove()
        event.remove(engine, "before_cursor_execute", record)

    assert fired, "the interloper never ran, so the guarded UPDATE was not exercised"
    assert (response.status_code, _code(response)) == (409, "ticket_status_changed")
    # The interloper shares the request's connection, so the refused request's rollback takes its change
    # back too: the end state cannot tell a leaked write from a refused one. The statements can.
    assert [sql for sql in executed if sql.startswith("INSERT INTO SVC_HISTORY")] == []
    status, _, _, entries = _state(session, number)
    assert (status, entries) == ("received", ())


def test_a_failure_after_the_status_change_stores_neither_the_status_nor_the_entry(
    client: TestClient, session: Session, headers, make_ticket
) -> None:
    ticket = make_ticket("received")
    before = _state(session, ticket.ticket_number)

    def fail(_conn: Any) -> None:
        raise RuntimeError("forced failure")

    remove = _before_statement(session, lambda sql: sql.startswith("INSERT INTO SVC_HISTORY"), fail)
    try:
        response = _cancel(client, headers, ticket)
    finally:
        fired = remove()

    assert fired, "the forced failure never ran"
    assert response.status_code >= 500
    assert _state(session, ticket.ticket_number) == before


# --------------------------------------------------------------------------------- the resident


def test_the_owner_sees_the_reason_and_nothing_else_of_the_history(
    client: TestClient, headers, owner: Customer, make_ticket
) -> None:
    ticket = make_ticket("in_progress")
    client.post(
        f"{STAFF}/tickets/{ticket.ticket_number}/history",
        json={"entry_text": "Internal: neighbour complained", "technician_name": "Dana"},
        headers=headers,
    )
    assert _cancel(client, headers, ticket, expected="in_progress").status_code == 200

    response = _customer_detail(client, owner, ticket)

    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["cancellation_reason"]) == ("cancelled", REASON)
    assert "Internal" not in response.text  # the other entries stay hidden
    assert "history" not in body
    assert "technician" not in response.text


def test_the_reason_is_the_edited_text_when_staff_edit_the_entry(
    client: TestClient, headers, owner: Customer, make_ticket
) -> None:
    ticket = make_ticket("received")
    assert _cancel(client, headers, ticket).status_code == 200
    (entry,) = _detail(client, headers, ticket)["history"]

    edit = client.put(
        f"{STAFF}/tickets/{ticket.ticket_number}/history/{entry['id']}",
        json={"entry_text": "Corrected reason", "technician_name": "Dana"},
        headers=headers,
    )

    assert edit.status_code == 200
    assert edit.json()["kind"] == "cancellation"  # an edit keeps the kind
    assert _customer_detail(client, owner, ticket).json()["cancellation_reason"] == "Corrected reason"


def test_another_customer_gets_404_and_never_the_reason(
    client: TestClient, headers, make_customer, make_ticket
) -> None:
    ticket = make_ticket("received")
    assert _cancel(client, headers, ticket).status_code == 200
    stranger = make_customer()

    response = _customer_detail(client, stranger, ticket)

    assert (response.status_code, _code(response)) == (404, "ticket_not_found")
    assert REASON not in response.text


@pytest.mark.parametrize("status", ["received", "in_progress", "closed"])
def test_a_ticket_staff_did_not_cancel_has_no_reason(
    client: TestClient, owner: Customer, make_ticket, status: str
) -> None:
    ticket = make_ticket(status)

    assert _customer_detail(client, owner, ticket).json()["cancellation_reason"] is None


def test_a_customer_cancel_keeps_working_and_has_no_reason(
    client: TestClient, session: Session, owner: Customer, make_ticket
) -> None:
    ticket = make_ticket("received")

    response = client.post(
        f"{CUSTOMER}/tickets/{ticket.ticket_number}/cancel",
        json={"expected_status": "received"},
        headers=_bearer(owner),
    )

    assert response.status_code == 200
    assert (response.json()["status"], response.json()["cancellation_reason"]) == ("cancelled", None)
    assert _state(session, ticket.ticket_number)[3] == ()  # no history entry
    assert _customer_detail(client, owner, ticket).json()["cancellation_reason"] is None


def test_the_customer_cancel_response_and_the_list_rows_stay_as_they_were(
    client: TestClient, headers, owner: Customer, make_ticket
) -> None:
    ticket = make_ticket("received")
    assert _cancel(client, headers, ticket).status_code == 200

    page = client.get(f"{CUSTOMER}/tickets", headers=_bearer(owner)).json()

    assert page["items"][0]["status"] == "cancelled"
    assert "cancellation_reason" not in page["items"][0]  # the list rows carry six fields only


# --------------------------------------------------------------------------------- access


def test_a_customer_token_cannot_call_the_staff_status_endpoint(
    client: TestClient, session: Session, owner: Customer, make_ticket
) -> None:
    ticket = make_ticket("received")
    before = _state(session, ticket.ticket_number)

    response = client.post(
        _status_url(ticket),
        json={
            "expected_status": "received",
            "target_status": "cancelled",
            "cancellation": {"reason": REASON},
        },
        headers=_bearer(owner),
    )

    assert (response.status_code, _code(response)) == (403, "customer_token_not_accepted")
    assert _state(session, ticket.ticket_number) == before


def test_an_unauthenticated_cancel_is_401(client: TestClient, make_ticket) -> None:
    ticket = make_ticket("received")

    response = client.post(
        _status_url(ticket),
        json={"expected_status": "received", "target_status": "cancelled", "cancellation": {"reason": "x"}},
    )

    assert response.status_code == 401


def test_with_the_flag_off_the_cancel_route_does_not_exist(
    session: Session, headers, make_ticket
) -> None:
    ticket = make_ticket("received")
    before = _state(session, ticket.ticket_number)

    with TestClient(_build_app(session, "false"), raise_server_exceptions=False) as off:
        response = _cancel(off, headers, ticket)

    assert response.status_code == 404
    assert _state(session, ticket.ticket_number) == before
