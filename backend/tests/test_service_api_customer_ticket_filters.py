"""Filters on the customer's own ticket list (task 30.21; R12.12, R12.9, R12.1).

`GET /service/tickets` with a customer token takes `status` (repeatable or comma-separated),
`category_id`, `apartment`, `date_from` and `date_to`. They are parsed by the same grammar functions as
the staff list, so the codes are the same (`invalid_filter`, `invalid_date_range`), and they only narrow
the caller's own tickets: the ownership scope stays the first WHERE condition.

The application is the real one (`create_app` with the flag on); each request gets its own session on the
in-memory test database and tokens are real.
"""

from __future__ import annotations

import itertools
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import create_access_token, hash_password
from app.db.session import get_db
from app.main import create_app
from app.models.user import UserRole
from app.service_tickets.customer_token import mint_customer_token
from app.service_tickets.models import Category, Customer, Ticket

URL = "/api/service/tickets"
PAGE_KEYS = {"items", "page", "page_size", "total"}
ROW_KEYS = {"ticket_number", "category", "created_date", "apartment", "status", "urgent"}


# --------------------------------------------------------------------------- harness


@pytest.fixture(autouse=True)
def numbered() -> Iterator[None]:
    """Number `Category.seq` on insert, as PostgreSQL's identity column does."""
    counter = itertools.count(1)

    def assign(_mapper: Any, _connection: Any, target: Category) -> None:
        if target.seq is None:
            target.seq = next(counter)

    event.listen(Category, "before_insert", assign)
    try:
        yield
    finally:
        event.remove(Category, "before_insert", assign)


def _app(settings: Any, session: Session, *, enabled: bool = True) -> FastAPI:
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

    application.dependency_overrides[get_db] = request_session
    return application


@pytest.fixture
def client(settings: Any, session: Session) -> TestClient:
    return TestClient(_app(settings, session), raise_server_exceptions=False)


@pytest.fixture(scope="module")
def password_hash() -> str:
    return hash_password("4321")


_phones = itertools.count(1)


@pytest.fixture
def make_customer(session: Session, password_hash: str):
    def _make() -> Customer:
        created = Customer(
            phone=f"05077{next(_phones):05d}",
            full_name="Avi Cohen",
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

    return _make


@pytest.fixture
def make_category(session: Session):
    def _make(name_en: str, *, active: bool = True) -> Category:
        created = Category(
            name_he=f"{name_en}-he",
            name_en=name_en,
            name_he_key=f"{name_en}-he".casefold(),
            name_en_key=name_en.casefold(),
            is_active=active,
        )
        session.add(created)
        session.commit()
        return created

    return _make


@pytest.fixture
def make_ticket(session: Session):
    counter = itertools.count(10000)

    def _make(
        owner: Customer,
        category: Category,
        *,
        day: int = 1,
        status: str = "received",
        apartment: str = "12",
        commit: bool = True,
    ) -> int:
        number = next(counter)
        created_at = datetime(2025, 3, day, 8, 0, tzinfo=UTC)
        session.add(
            Ticket(
                ticket_number=number,
                customer_id=owner.id,
                category_id=category.id,
                city="Haifa",
                city_key="haifa",
                apartment=apartment,
                phone=owner.phone,
                description="",
                status=status,
                assigned_technician_name="",
                created_at=created_at,
                created_date=created_at.date(),
                updated_at=created_at,
            )
        )
        if commit:
            session.commit()
        return number

    return _make


def _bearer(owner: Customer, version: int | None = None) -> dict[str, str]:
    token = mint_customer_token(owner.id, owner.token_version if version is None else version)
    return {"Authorization": f"Bearer {token}"}


def _list(client: TestClient, owner: Customer, params: Any = None) -> Any:
    return client.get(URL, headers=_bearer(owner), params=params)


def _numbers(response: Any) -> list[int]:
    assert response.status_code == 200, response.text
    return [row["ticket_number"] for row in response.json()["items"]]


def _code(response: Any) -> str:
    return response.json()["detail"]["error"]["code"]


@pytest.fixture
def world(make_customer, make_category, make_ticket) -> SimpleWorld:
    """Two customers with tickets that differ in day, status, category and apartment."""
    mine, other = make_customer(), make_customer()
    plumbing, electric = make_category("Plumbing"), make_category("Electric")
    retired = make_category("Retired", active=False)
    t = {
        "a": make_ticket(mine, plumbing, day=1, status="received", apartment="12"),
        "b": make_ticket(mine, electric, day=2, status="in_progress", apartment="7B"),
        "c": make_ticket(mine, plumbing, day=3, status="closed", apartment="Apt 7b-East"),
        "d": make_ticket(mine, retired, day=4, status="cancelled", apartment="50%"),
        "e": make_ticket(mine, electric, day=5, status="received", apartment="5_0"),
        # The other customer's tickets match every filter used below.
        "x": make_ticket(other, plumbing, day=3, status="closed", apartment="7B"),
        "y": make_ticket(other, electric, day=2, status="in_progress", apartment="7b"),
    }
    return SimpleWorld(mine, other, plumbing, electric, retired, t)


class SimpleWorld:
    def __init__(self, mine, other, plumbing, electric, retired, tickets) -> None:
        self.mine = mine
        self.other = other
        self.plumbing = plumbing
        self.electric = electric
        self.retired = retired
        self.t = tickets

    def n(self, *keys: str) -> list[int]:
        """Ticket numbers newest first (each ticket here has its own day)."""
        return sorted((self.t[key] for key in keys), reverse=True)


# --------------------------------------------------------------------------- each filter


def test_no_filter_is_todays_list_of_own_tickets(client: TestClient, world: SimpleWorld) -> None:
    response = _list(client, world.mine)

    assert _numbers(response) == world.n("a", "b", "c", "d", "e")
    body = response.json()
    assert set(body) == PAGE_KEYS and set(body["items"][0]) == ROW_KEYS
    assert (body["page"], body["page_size"], body["total"]) == (1, 50, 5)


def test_blank_filters_are_no_filter(client: TestClient, world: SimpleWorld) -> None:
    params = {"status": "", "category_id": " ", "apartment": "  ", "date_from": "", "date_to": ""}
    assert _numbers(_list(client, world.mine, params)) == world.n("a", "b", "c", "d", "e")


@pytest.mark.parametrize(
    ("params", "keys"),
    [
        ({"status": "received"}, ("a", "e")),
        ({"status": "cancelled"}, ("d",)),
        ({"status": "in_progress,closed"}, ("b", "c")),
        ([("status", "closed"), ("status", "received")], ("a", "c", "e")),
    ],
)
def test_status_filter(client: TestClient, world: SimpleWorld, params: Any, keys: tuple[str, ...]) -> None:
    response = _list(client, world.mine, params)
    assert _numbers(response) == world.n(*keys)
    assert response.json()["total"] == len(keys)


def test_category_filter(client: TestClient, world: SimpleWorld) -> None:
    assert _numbers(_list(client, world.mine, {"category_id": str(world.plumbing.id)})) == world.n("a", "c")
    # An inactive category is no error; the own tickets stored with it are still found.
    assert _numbers(_list(client, world.mine, {"category_id": str(world.retired.id)})) == world.n("d")
    unknown = _list(client, world.mine, {"category_id": str(uuid.uuid4())})
    assert _numbers(unknown) == [] and unknown.json()["total"] == 0


@pytest.mark.parametrize(
    ("text", "keys"),
    [
        ("7b", ("b", "c")),  # case-insensitive contains
        ("  7B ", ("b", "c")),  # trimmed
        ("east", ("c",)),
        ("%", ("d",)),  # a literal percent sign, not a wildcard
        ("_", ("e",)),  # a literal underscore, not a wildcard
        ("nothing", ()),
    ],
)
def test_apartment_filter(client: TestClient, world: SimpleWorld, text: str, keys: tuple[str, ...]) -> None:
    assert _numbers(_list(client, world.mine, {"apartment": text})) == world.n(*keys)


@pytest.mark.parametrize(
    ("params", "keys"),
    [
        ({"date_from": "2025-03-03"}, ("c", "d", "e")),
        ({"date_to": "2025-03-02"}, ("a", "b")),
        ({"date_from": "2025-03-02", "date_to": "2025-03-04"}, ("b", "c", "d")),
        ({"date_from": "2025-03-04", "date_to": "2025-03-04"}, ("d",)),  # one day, inclusive
    ],
)
def test_date_filter_is_inclusive(
    client: TestClient, world: SimpleWorld, params: dict[str, str], keys: tuple[str, ...]
) -> None:
    assert _numbers(_list(client, world.mine, params)) == world.n(*keys)


# --------------------------------------------------------------------------- combinations and paging


def test_filters_combine_with_and(client: TestClient, world: SimpleWorld) -> None:
    params = {
        "status": "in_progress,closed",
        "category_id": str(world.plumbing.id),
        "apartment": "7b",
        "date_from": "2025-03-01",
        "date_to": "2025-03-03",
    }
    response = _list(client, world.mine, params)
    assert _numbers(response) == world.n("c")
    assert response.json()["total"] == 1


def test_paging_and_total_follow_the_filter(
    client: TestClient, session: Session, make_customer, make_category, make_ticket
) -> None:
    mine, other = make_customer(), make_customer()
    category = make_category("Plumbing")
    matching = [make_ticket(mine, category, day=1 + i % 28, status="closed", commit=False) for i in range(53)]
    for i in range(7):
        make_ticket(mine, category, day=1 + i, status="received", commit=False)
        make_ticket(other, category, day=1 + i, status="closed", commit=False)
    session.commit()

    first = _list(client, mine, {"status": "closed", "page": "1"})
    second = _list(client, mine, {"status": "closed", "page": "2"})
    past = _list(client, mine, {"status": "closed", "page": "3"})

    assert len(_numbers(first)) == 50 and first.json()["total"] == 53
    assert len(_numbers(second)) == 3 and second.json()["total"] == 53
    assert set(_numbers(first)) | set(_numbers(second)) == set(matching)
    assert _numbers(past) == [] and past.json()["total"] == 53  # past the end: the second count query
    assert all(row["status"] == "closed" for row in first.json()["items"] + second.json()["items"])


# --------------------------------------------------------------------------- isolation


def test_another_customers_tickets_never_appear_even_when_they_match(
    client: TestClient, world: SimpleWorld
) -> None:
    foreign = {world.t["x"], world.t["y"]}
    for params in (
        {"status": "closed"},
        {"status": "in_progress"},
        {"apartment": "7b"},
        {"category_id": str(world.plumbing.id)},
        {"date_from": "2025-03-02", "date_to": "2025-03-03"},
        {"status": "closed", "apartment": "7B", "category_id": str(world.plumbing.id)},
    ):
        assert not foreign & set(_numbers(_list(client, world.mine, params))), params
    # And the other customer sees only their own two.
    own = _numbers(_list(client, world.other, {"apartment": "7"}))
    assert own == [world.t["x"], world.t["y"]]  # created on day 3 and day 2: newest first


# --------------------------------------------------------------------------- refusals


@pytest.mark.parametrize(
    ("params", "code"),
    [
        ({"status": "pending"}, "invalid_filter"),
        ({"status": "Received"}, "invalid_filter"),
        ({"status": "received,"}, "invalid_filter"),
        ({"category_id": "not-a-uuid"}, "invalid_filter"),
        ({"category_id": "{12345678-1234-1234-1234-123456789012}"}, "invalid_filter"),
        ({"apartment": "x" * 21}, "invalid_filter"),
        ({"date_from": "2025-02-30"}, "invalid_date_range"),
        ({"date_to": "yesterday"}, "invalid_date_range"),
        ({"date_from": " 2025-03-01"}, "invalid_date_range"),
        ({"date_from": "2025-03-10", "date_to": "2025-03-09"}, "invalid_date_range"),
        ({"page": "0", "status": "received"}, "invalid_page"),
    ],
)
def test_invalid_values_are_422_with_the_staff_list_codes(
    client: TestClient, world: SimpleWorld, params: dict[str, str], code: str
) -> None:
    response = _list(client, world.mine, params)

    assert (response.status_code, _code(response)) == (422, code)
    assert response.json() == {"detail": {"error": {"code": code}}}
    assert "ticket_number" not in response.text


def test_apartment_of_exactly_the_field_length_is_accepted(client: TestClient, world: SimpleWorld) -> None:
    assert _numbers(_list(client, world.mine, {"apartment": "x" * 20})) == []


def test_flag_off_the_route_is_an_unknown_path(settings: Any, session: Session, make_customer) -> None:
    owner = make_customer()
    with TestClient(_app(settings, session, enabled=False), raise_server_exceptions=False) as off:
        response = off.get(URL, headers=_bearer(owner), params={"status": "received"})
        unknown = off.get("/api/no-such-path")

    assert response.status_code == 404
    assert (response.status_code, response.json()) == (unknown.status_code, unknown.json())


def test_token_checks(client: TestClient, world: SimpleWorld, make_user) -> None:
    params = {"status": "received"}
    missing = client.get(URL, params=params)
    garbage = client.get(URL, params=params, headers={"Authorization": "Bearer not-a-token"})
    stale = client.get(URL, params=params, headers=_bearer(world.mine, version=9))
    staff = make_user(role=UserRole.ADMIN)
    staff_token = create_access_token(user_id=staff.id, token_version=1, role="admin")
    refused = client.get(URL, params=params, headers={"Authorization": f"Bearer {staff_token}"})

    assert (missing.status_code, _code(missing)) == (401, "not_authenticated")
    assert garbage.status_code == 401
    assert (stale.status_code, _code(stale)) == (401, "invalid_token")
    assert (refused.status_code, _code(refused)) == (403, "staff_token_not_accepted")
    for response in (missing, garbage, stale, refused):
        assert "ticket_number" not in response.text
