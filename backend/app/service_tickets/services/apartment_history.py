"""Apartment issue history for staff (task 30.37, Requirement 33).

An apartment is identified by its settlement (or, for a ticket from before the settlement list, its city
text) plus the apartment number. There is no building or street field. Two read-only queries:

* `get_apartment_history`: one page (25, `STAFF_PAGE_SIZE`) of every ticket of one apartment, for a
  settlement id OR a city text, newest first with the ticket number descending as the tie-breaker.
* `get_ticket_apartment_history`: the earlier tickets of the same apartment as one ticket, excluding that
  ticket, newest first, at most 50 (`HISTORY_LIMIT`), no paging. A ticket with a settlement matches by
  `locality_id`; one without matches by `city_key`.

Matching. The apartment is an exact, trimmed, case-insensitive match (`lower()` on both sides), so legacy
values up to 20 characters such as `12a` or `12א` stay searchable. The city is compared on `city_key`, the
NFC, trimmed and case-folded city, with the filter folded the same way as the ticket list does. A settlement
that does not exist is `InvalidFilter`; a request with neither a settlement nor a non-blank city is too.

A row carries the ticket number, the creation time, the category names, the status, urgent, the city text,
the settlement, the apartment and the replaced parts (current names, active or not, ordered by part
sequence). The row type has no field for a resident name or phone, a description, history text or photo,
so none of them can reach a response from here. The parts of the whole page come from one statement.

The module only reads, never commits, and raises no HTTP errors (`InvalidFilter`, `InvalidPage`,
`TicketNotFound`).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.service_tickets.grammars import STAFF_PAGE_SIZE, InvalidFilter, InvalidPage, fold_key
from app.service_tickets.models import Category, Locality, Ticket, TicketPart
from app.service_tickets.services.reports import ReportPart, load_parts
from app.service_tickets.services.ticket_queries import (
    TicketCategory,
    TicketLocality,
    TicketNotFound,
    _check_page,
    _ticket_number,
)

__all__ = [
    "HISTORY_LIMIT",
    "ApartmentHistoryPageView",
    "ApartmentHistoryRowView",
    "InvalidFilter",
    "InvalidPage",
    "get_apartment_history",
    "get_ticket_apartment_history",
]

#: The most rows `get_ticket_apartment_history` returns.
HISTORY_LIMIT = 50


@dataclass(frozen=True, slots=True)
class ApartmentHistoryRowView:
    """One earlier ticket of an apartment: exactly these values, nothing about the resident."""

    ticket_number: int
    created_date: date
    category: TicketCategory
    status: str
    urgent: bool
    city: str
    apartment: str
    locality: TicketLocality | None = None
    parts: tuple[ReportPart, ...] = ()


@dataclass(frozen=True, slots=True)
class ApartmentHistoryPageView:
    items: tuple[ApartmentHistoryRowView, ...]
    page: int
    page_size: int
    total: int


def _apartment_condition(apartment: object) -> ColumnElement[bool]:
    if not isinstance(apartment, str):
        raise InvalidFilter
    text = apartment.strip()
    if not text:
        raise InvalidFilter
    return func.lower(Ticket.apartment) == text.lower()


_ORDER = (Ticket.created_at.desc(), Ticket.ticket_number.desc())


def _rows(session: Session, conditions: list[ColumnElement[bool]], *, limit: int, offset: int):
    query = (
        select(
            Ticket.id.label("ticket_id"),
            Ticket.ticket_number,
            Ticket.created_date,
            Ticket.status,
            Ticket.urgent,
            Ticket.city,
            Ticket.apartment,
            Category.id.label("category_id"),
            Category.name_he,
            Category.name_en,
            Locality.id.label("locality_id"),
            Locality.name_he.label("locality_name_he"),
            Locality.name_en.label("locality_name_en"),
            func.count().over().label("total"),
        )
        .join(Category, Category.id == Ticket.category_id)
        .outerjoin(Locality, Locality.id == Ticket.locality_id)
        .where(*conditions)
        .order_by(*_ORDER)
        .limit(limit)
        .offset(offset)
    )
    return session.execute(query).all()


def _views(session: Session, rows: list) -> tuple[ApartmentHistoryRowView, ...]:
    parts = load_parts(session, TicketPart.ticket_id.in_([row.ticket_id for row in rows])) if rows else {}
    return tuple(
        ApartmentHistoryRowView(
            ticket_number=row.ticket_number,
            created_date=row.created_date,
            category=TicketCategory(id=row.category_id, name_he=row.name_he, name_en=row.name_en),
            status=row.status,
            urgent=row.urgent,
            city=row.city,
            apartment=row.apartment,
            locality=(
                None
                if row.locality_id is None
                else TicketLocality(row.locality_id, row.locality_name_he, row.locality_name_en)
            ),
            parts=parts.get(row.ticket_id, ()),
        )
        for row in rows
    )


def get_apartment_history(
    session: Session,
    *,
    locality_id: uuid.UUID | None,
    city: str | None,
    apartment: object,
    page: int = 1,
) -> ApartmentHistoryPageView:
    """One page of all tickets of the apartment, newest first. A page past the end is an empty list.

    With a `locality_id` the settlement decides and `city` is ignored; otherwise `city` is matched on
    `city_key`. Neither, an unknown settlement or a blank apartment raises `InvalidFilter`.
    """
    page = _check_page(page)
    conditions: list[ColumnElement[bool]] = []
    if locality_id is not None:
        if session.get(Locality, locality_id) is None:
            raise InvalidFilter
        conditions.append(Ticket.locality_id == locality_id)
    else:
        city_key = fold_key(city) if city is not None else ""
        if not city_key:
            raise InvalidFilter
        conditions.append(Ticket.city_key == city_key)
    conditions.append(_apartment_condition(apartment))

    offset = (page - 1) * STAFF_PAGE_SIZE
    rows = _rows(session, conditions, limit=STAFF_PAGE_SIZE, offset=offset)
    if rows:
        total = int(rows[0].total)
    elif offset == 0:
        total = 0
    else:
        total = int(session.execute(select(func.count()).select_from(Ticket).where(*conditions)).scalar_one())
    return ApartmentHistoryPageView(
        items=_views(session, rows), page=page, page_size=STAFF_PAGE_SIZE, total=total
    )


def get_ticket_apartment_history(
    session: Session, ticket_number: object
) -> tuple[ApartmentHistoryRowView, ...]:
    """The other tickets of the apartment of ticket `ticket_number`, newest first, at most 50.

    A missing ticket and a malformed number both raise `TicketNotFound`.
    """
    number = _ticket_number(ticket_number)
    origin = session.execute(
        select(Ticket.id, Ticket.locality_id, Ticket.city_key, Ticket.apartment).where(
            Ticket.ticket_number == number
        )
    ).one_or_none()
    if origin is None:
        raise TicketNotFound
    conditions: list[ColumnElement[bool]] = [
        Ticket.locality_id == origin.locality_id
        if origin.locality_id is not None
        else Ticket.city_key == origin.city_key,
        func.lower(Ticket.apartment) == origin.apartment.strip().lower(),
        Ticket.id != origin.id,
    ]
    return _views(session, _rows(session, conditions, limit=HISTORY_LIMIT, offset=0))
