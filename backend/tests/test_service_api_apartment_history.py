"""Apartment issue history for staff (task 30.37, Requirement 33).

`GET /staff/apartments/history` (settlement id OR city text, apartment, page) and
`GET /staff/tickets/{n}/apartment-history` (the earlier tickets of the same apartment, newest first, at most
50). The application is the real one (flag on), rows are seeded directly through `service_report_support`.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from service_report_support import BASE_TIME, STAFF, TICKET_STAFF_ROLES, Seeder, bearer, code, make_client
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.main import create_app
from app.models.change_log import ChangeLog
from app.models.user import UserRole
from app.service_tickets.customer_token import mint_customer_token
from app.service_tickets.models import Category, Customer, HistoryEntry, Locality, Ticket, TicketPart

BY_APARTMENT = f"{STAFF}/apartments/history"
ROW_KEYS = {
    "ticket_number",
    "created_date",
    "category",
    "status",
    "urgent",
    "city",
    "locality",
    "apartment",
    "parts",
}


def history_url(ticket: Ticket) -> str:
    return f"{STAFF}/tickets/{ticket.ticket_number}/apartment-history"


@pytest.fixture
def client(settings, session: Session) -> TestClient:
    return make_client(settings, session)


@pytest.fixture
def headers(make_user) -> dict[str, str]:
    user = make_user(role=UserRole.TECHNICIAN, is_2fa_enabled=True, must_change_password=False)
    return bearer(user, UserRole.TECHNICIAN)


@pytest.fixture
def seed(session: Session) -> Seeder:
    return Seeder(session)


@pytest.fixture
def cat(seed: Seeder) -> Category:
    return seed.category("Plumbing", "אינסטלציה")


def _numbers(response: Any) -> list[int]:
    assert response.status_code == 200, response.text
    return [item["ticket_number"] for item in response.json()["items"]]


# --------------------------------------------------------------------------- matching


def test_match_by_locality_id_and_not_by_another_settlement(client, headers, seed: Seeder, cat) -> None:
    haifa = seed.locality("Haifa")
    akko = seed.locality("Akko")
    mine = seed.ticket(cat, city="Haifa", apartment="12", locality=haifa)
    seed.ticket(cat, city="Akko", apartment="12", locality=akko)  # same number, other settlement
    seed.ticket(cat, city="Haifa", apartment="13", locality=haifa)  # same settlement, other number

    response = client.get(
        BY_APARTMENT, params={"locality_id": str(haifa.id), "apartment": "12"}, headers=headers
    )

    assert _numbers(response) == [mine.ticket_number]
    body = response.json()
    assert (body["page"], body["page_size"], body["total"]) == (1, 25, 1)
    assert body["items"][0]["locality"] == {"id": str(haifa.id), "name_he": "Haifa-he", "name_en": "Haifa"}


def test_match_by_city_text_normalised_and_not_by_another_city(client, headers, seed: Seeder, cat) -> None:
    old = seed.ticket(cat, city="Haifa", apartment="7")
    seed.ticket(cat, city="Akko", apartment="7")

    response = client.get(BY_APARTMENT, params={"city": "  hAIFA ", "apartment": "7"}, headers=headers)

    assert _numbers(response) == [old.ticket_number]
    assert response.json()["items"][0]["locality"] is None


def test_apartment_is_case_insensitive_and_legacy_values_are_searchable(
    client, headers, seed: Seeder, cat
) -> None:
    lower = seed.ticket(cat, apartment="12a")
    upper = seed.ticket(cat, apartment="12A")
    hebrew = seed.ticket(cat, apartment="12א")
    long_value = seed.ticket(cat, apartment="Building 3 Floor 12")  # 19 characters
    seed.ticket(cat, apartment="12")

    def found(value: str) -> list[int]:
        return sorted(
            _numbers(client.get(BY_APARTMENT, params={"city": "Haifa", "apartment": value}, headers=headers))
        )

    assert found(" 12A ") == sorted([lower.ticket_number, upper.ticket_number])
    assert found("12א") == [hebrew.ticket_number]
    assert found("building 3 floor 12") == [long_value.ticket_number]


def test_locality_id_wins_over_city_when_both_are_given(client, headers, seed: Seeder, cat) -> None:
    haifa = seed.locality("Haifa")
    in_settlement = seed.ticket(cat, city="Elsewhere", apartment="5", locality=haifa)
    seed.ticket(cat, city="Haifa", apartment="5")

    response = client.get(
        BY_APARTMENT,
        params={"locality_id": str(haifa.id), "city": "Haifa", "apartment": "5"},
        headers=headers,
    )

    assert _numbers(response) == [in_settlement.ticket_number]


# --------------------------------------------------------------------------- order, paging, rows


def test_newest_first_with_ticket_number_as_the_tie_break(client, headers, seed: Seeder, cat) -> None:
    oldest = seed.ticket(cat, created_at=BASE_TIME, number=20010)
    tie_low = seed.ticket(cat, created_at=BASE_TIME + timedelta(hours=1), number=20011)
    tie_high = seed.ticket(cat, created_at=BASE_TIME + timedelta(hours=1), number=20012)
    newest = seed.ticket(cat, created_at=BASE_TIME + timedelta(hours=2), number=20009)

    response = client.get(BY_APARTMENT, params={"city": "Haifa", "apartment": "12"}, headers=headers)

    assert _numbers(response) == [
        newest.ticket_number,
        tie_high.ticket_number,
        tie_low.ticket_number,
        oldest.ticket_number,
    ]


def test_paging_and_total(client, headers, seed: Seeder, cat) -> None:
    made = [seed.ticket(cat) for _ in range(27)]  # an hour apart, oldest first
    expected = [t.ticket_number for t in reversed(made)]
    params = {"city": "Haifa", "apartment": "12"}

    first = client.get(BY_APARTMENT, params=params, headers=headers).json()
    second = client.get(BY_APARTMENT, params={**params, "page": "2"}, headers=headers).json()
    beyond = client.get(BY_APARTMENT, params={**params, "page": "3"}, headers=headers).json()

    assert [i["ticket_number"] for i in first["items"]] == expected[:25]
    assert [i["ticket_number"] for i in second["items"]] == expected[25:]
    assert (first["total"], second["total"], beyond["total"]) == (27, 27, 27)
    assert (second["page"], second["page_size"]) == (2, 25)
    assert beyond["items"] == []


def test_row_has_exactly_the_agreed_fields_and_nothing_about_the_resident(
    client, headers, seed: Seeder, cat, session: Session
) -> None:
    haifa = seed.locality("Haifa")
    ticket = seed.ticket(cat, locality=haifa, urgent=True, status="closed")
    session.add(
        HistoryEntry(ticket_id=ticket.id, entry_text="secret note", technician_name="Tech", kind="note")
    )
    session.commit()

    for response in (
        client.get(BY_APARTMENT, params={"locality_id": str(haifa.id), "apartment": "12"}, headers=headers),
        client.get(history_url(seed.ticket(cat, locality=haifa)), headers=headers),
    ):
        assert response.status_code == 200
        row = response.json()["items"][0]
        assert set(row) == ROW_KEYS
        assert set(row["category"]) == {"id", "name_he", "name_en"}
        assert row["category"]["name_he"] == "אינסטלציה"
        assert (row["status"], row["urgent"], row["city"], row["apartment"]) == (
            "closed",
            True,
            "Haifa",
            "12",
        )
        assert row["created_date"] == ticket.created_date.isoformat()
        text = response.text
        assert "Dana Levi" not in text and "0501234567" not in text
        assert "leaking tap" not in text and "secret note" not in text


def test_parts_names_with_two_parts_in_part_sequence(client, headers, seed: Seeder, cat) -> None:
    first = seed.part("Seal", "אטם")
    second = seed.part("Valve", "ברז", active=False)  # inactive parts are still named
    seed.ticket(cat, parts=(second, first))
    seed.ticket(cat)  # no parts

    items = client.get(BY_APARTMENT, params={"city": "Haifa", "apartment": "12"}, headers=headers).json()[
        "items"
    ]

    with_parts, without = items[1], items[0]  # the one with parts is the older
    assert [(p["name_he"], p["name_en"]) for p in with_parts["parts"]] == [("אטם", "Seal"), ("ברז", "Valve")]
    assert without["parts"] == []


def test_parts_are_loaded_with_one_statement_for_the_page(
    client, headers, seed: Seeder, cat, session: Session
) -> None:
    from sqlalchemy import event

    part = seed.part("Seal")
    for _ in range(5):
        seed.ticket(cat, parts=(part,))
    statements: list[str] = []

    def record(_conn, _cursor, statement, *_args) -> None:
        if "svc_ticket_parts" in statement:
            statements.append(statement)

    engine = session.get_bind()
    event.listen(engine, "before_cursor_execute", record)
    try:
        response = client.get(BY_APARTMENT, params={"city": "Haifa", "apartment": "12"}, headers=headers)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert response.status_code == 200 and len(response.json()["items"]) == 5
    assert len(statements) == 1


# --------------------------------------------------------------------------- the ticket's own history


def test_ticket_history_excludes_the_ticket_and_matches_by_locality(
    client, headers, seed: Seeder, cat
) -> None:
    haifa = seed.locality("Haifa")
    akko = seed.locality("Akko")
    older = seed.ticket(cat, city="Haifa", locality=haifa)
    other_settlement = seed.ticket(cat, city="Haifa", locality=akko)  # same city text, other settlement
    other_apartment = seed.ticket(cat, locality=haifa, apartment="99")
    current = seed.ticket(cat, city="Haifa", locality=haifa)

    response = client.get(history_url(current), headers=headers)

    assert _numbers(response) == [older.ticket_number]
    assert set(response.json()) == {"items"}
    assert other_settlement.ticket_number not in _numbers(response)
    assert other_apartment.ticket_number not in _numbers(response)


def test_ticket_history_without_a_settlement_matches_by_city_key_and_case_insensitive_apartment(
    client, headers, seed: Seeder, cat
) -> None:
    older = seed.ticket(cat, city="Haifa", apartment="12a")
    seed.ticket(cat, city="Akko", apartment="12a")
    current = seed.ticket(cat, city=" HAIFA ".strip(), apartment="12A")

    assert _numbers(client.get(history_url(current), headers=headers)) == [older.ticket_number]


def test_ticket_history_shows_every_ticket_of_the_apartment_newer_ones_too(
    client, headers, seed: Seeder, cat
) -> None:
    middle = seed.ticket(cat)
    newer = seed.ticket(cat)

    # "earlier tickets" means the other tickets of the apartment, newest first, whichever side of it they fall
    assert _numbers(client.get(history_url(middle), headers=headers)) == [newer.ticket_number]


def test_ticket_history_is_capped_at_fifty_newest_first(client, headers, seed: Seeder, cat) -> None:
    made = [seed.ticket(cat) for _ in range(53)]
    current = made[-1]

    numbers = _numbers(client.get(history_url(current), headers=headers))

    assert numbers == [t.ticket_number for t in reversed(made[:-1])][:50]
    assert len(numbers) == 50


def test_ticket_history_of_a_lone_ticket_is_empty(client, headers, seed: Seeder, cat) -> None:
    only = seed.ticket(cat)

    response = client.get(history_url(only), headers=headers)

    assert (response.status_code, response.json()) == (200, {"items": []})


def test_ticket_history_reads_across_customers(client, headers, seed: Seeder, cat) -> None:
    other = seed.new_customer("Someone Else")
    theirs = seed.ticket(cat, customer=other)
    mine = seed.ticket(cat)

    assert _numbers(client.get(history_url(mine), headers=headers)) == [theirs.ticket_number]


# --------------------------------------------------------------------------- errors


@pytest.mark.parametrize(
    "params",
    [
        {"apartment": "12"},  # neither settlement nor city
        {"city": "   ", "apartment": "12"},
        {"locality_id": "not-a-uuid", "apartment": "12"},
        {"locality_id": "not-a-uuid", "city": "not-a-uuid", "apartment": "12"},  # both unusable
        {"locality_id": str(uuid.uuid4()), "apartment": "12"},  # no such settlement
        {"city": "Haifa"},  # apartment missing
        {"city": "Haifa", "apartment": "   "},
    ],
)
def test_invalid_filter(client, headers, params: dict[str, str]) -> None:
    response = client.get(BY_APARTMENT, params=params, headers=headers)

    assert (response.status_code, code(response)) == (422, "invalid_filter")


@pytest.mark.parametrize("page", ["0", "-1", "abc", "", "%D9%A1"])
def test_invalid_page(client, headers, page: str) -> None:
    response = client.get(f"{BY_APARTMENT}?city=Haifa&apartment=12&page={page}", headers=headers)

    assert (response.status_code, code(response)) == (422, "invalid_page")


def test_ticket_not_found_for_a_missing_and_a_malformed_number(client, headers) -> None:
    # the other ticket routes answer a malformed number exactly as a missing one: 404 ticket_not_found
    for raw in ("99999", "abc", "1234", "0"):
        response = client.get(f"{STAFF}/tickets/{raw}/apartment-history", headers=headers)
        assert (response.status_code, code(response)) == (404, "ticket_not_found"), raw


# --------------------------------------------------------------------------- access and read-only


@pytest.mark.parametrize("role", TICKET_STAFF_ROLES)
def test_every_ticket_staff_role_is_allowed(client, make_user, seed: Seeder, cat, role: UserRole) -> None:
    user = make_user(role=role, is_2fa_enabled=True, must_change_password=False)
    auth = bearer(user, role)
    ticket = seed.ticket(cat)

    first = client.get(BY_APARTMENT, params={"city": "Haifa", "apartment": "12"}, headers=auth)
    second = client.get(history_url(ticket), headers=auth)

    assert (first.status_code, second.status_code) == (200, 200)


def test_a_customer_token_is_refused_403(client, session: Session, seed: Seeder, cat) -> None:
    customer = session.get(Customer, seed.customer.id)
    auth = {"Authorization": f"Bearer {mint_customer_token(customer.id, customer.token_version)}"}
    ticket = seed.ticket(cat)

    for url, params in ((BY_APARTMENT, {"city": "Haifa", "apartment": "12"}), (history_url(ticket), {})):
        response = client.get(url, params=params, headers=auth)
        assert (response.status_code, code(response)) == (403, "customer_token_not_accepted")


def test_no_token_is_401(client, seed: Seeder, cat) -> None:
    ticket = seed.ticket(cat)

    for url, params in ((BY_APARTMENT, {"city": "Haifa", "apartment": "12"}), (history_url(ticket), {})):
        response = client.get(url, params=params)
        assert (response.status_code, code(response)) == (401, "not_authenticated")


def test_an_accounting_user_is_refused(client, make_user) -> None:
    user = make_user(role=UserRole.ACCOUNTING, is_2fa_enabled=True, must_change_password=False)

    response = client.get(
        BY_APARTMENT, params={"city": "Haifa", "apartment": "12"}, headers=bearer(user, UserRole.ACCOUNTING)
    )

    assert (response.status_code, code(response)) == (403, "insufficient_role")


def test_flag_off_both_routes_are_unknown_paths(settings) -> None:
    app = create_app(settings.model_copy(update={"service_tickets_enabled": ""}))
    with TestClient(app, raise_server_exceptions=False) as off:
        unknown = off.get("/api/no-such-path")
        for url in (BY_APARTMENT, f"{STAFF}/tickets/20000/apartment-history"):
            response = off.get(url)
            assert response.status_code == 404
            assert response.json() == unknown.json()


def test_both_reads_write_nothing(client, headers, seed: Seeder, cat, session: Session) -> None:
    part = seed.part("Seal")
    ticket = seed.ticket(cat, parts=(part,))
    seed.ticket(cat)

    def snapshot() -> tuple[Any, ...]:
        session.rollback()
        session.expire_all()
        tickets = session.execute(
            select(Ticket.ticket_number, Ticket.status, Ticket.updated_at).order_by(Ticket.ticket_number)
        ).all()
        counts = tuple(
            session.execute(select(func.count()).select_from(model)).scalar_one()
            for model in (HistoryEntry, TicketPart, ChangeLog, Locality)
        )
        return tuple(tuple(row) for row in tickets), counts

    before = snapshot()

    assert (
        client.get(BY_APARTMENT, params={"city": "Haifa", "apartment": "12"}, headers=headers).status_code
        == 200
    )
    assert client.get(history_url(ticket), headers=headers).status_code == 200

    assert snapshot() == before
