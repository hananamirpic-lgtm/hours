"""Ticket list and detail queries, for customers and for staff.

Requirements 12.1, 12.2, 12.3, 12.9 (customer list and detail), 15.1 to 15.3, 15.5, 15.6, 15.8 (staff
list) and 16.1, 16.9 (staff detail); design.md, "Staff routes".

Customer side
-------------
* `list_customer_tickets`: only the tickets of the given customer, newest creation time first with the
  ticket number descending as the tie-breaker, 50 per page. Optional filters (task 30.21: status set,
  category, apartment substring, `created_date` range) are ANDed after the ownership scope, which is
  always the first WHERE condition.
* `get_customer_ticket`: one own ticket. A ticket that belongs to someone else, a ticket that does not
  exist and a number that is not a ticket number at all (including `None` and text that is not five ASCII
  digits in range) raise the same `TicketNotFound`, so a customer cannot tell them apart (R12.3).

The customer result types are declared without history, technician name, last-modified time, customer id
or photo key, so none of them can reach a customer response from here (R12.4).

Staff side
----------
* `list_staff_tickets`: all tickets of all customers, 25 per page. Filters are combined with AND: a status
  set, one category (active or inactive), the city (compared on `city_key`, the NFC, trimmed, case-folded
  city, so the match is exact, trimmed and case-insensitive), urgent only, and an inclusive `created_date`
  range. An exact ticket-number search replaces every filter (R15.3); the filter values are still checked,
  so a request with an impossible range or an unknown category fails the same way with and without a
  search (R15.6). `urgent_first` orders the whole result with open urgent tickets first (R15.8).
* `get_staff_ticket`: one ticket by number, with the owning customer's current name, the history,
  oldest entry first, and the replaced parts of its resolution ordered by part sequence (R29.7), with their
  current names whether active or not. Three queries in all: the ticket, the history, the parts.

`total` comes from `count(*) OVER ()` in the same statement as the page, so it describes the same
snapshot as the rows. Only a page that starts past the last row has no row to read it from; that case
(and only that case, and never page 1) runs a second `count(*)` over the same conditions, and answers an
empty list with the right total (R12.9).

The module only reads, never commits, and raises no HTTP errors. A failure is an exception carrying the
API code: `TicketNotFound` (from the lifecycle module, so the router has one mapping for it) and
`InvalidDateRange`, `InvalidFilter`, `InvalidPage` (from `app.service_tickets.grammars`). Query
parameters arrive already parsed by the pure functions of that module.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from sqlalchemy import ColumnElement, and_, case, func, select
from sqlalchemy.orm import Session

from app.service_tickets.grammars import (
    CUSTOMER_PAGE_SIZE,
    STAFF_PAGE_SIZE,
    STATUS_VALUES,
    TICKET_NUMBER_MAX,
    TICKET_NUMBER_MIN,
    InvalidDateRange,
    InvalidFilter,
    InvalidPage,
    fold_key,
    parse_ticket_number_path,
)
from app.service_tickets.models import Category, Customer, HistoryEntry, Locality, Part, Ticket, TicketPart
from app.service_tickets.services.lifecycle import TicketNotFound

__all__ = [
    "CustomerTicketDetailView",
    "CustomerTicketPageView",
    "CustomerTicketRowView",
    "ReplacedPart",
    "StaffTicketDetailView",
    "StaffTicketPageView",
    "StaffTicketRowView",
    "TicketCategory",
    "TicketLocality",
    "TicketNotFound",
    "get_customer_ticket",
    "get_staff_ticket",
    "list_customer_tickets",
    "list_staff_tickets",
]

#: The statuses of an open ticket; the urgent-first ordering puts urgent tickets in these first (R15.8).
_OPEN_STATUSES = ("received", "in_progress")


@dataclass(frozen=True, slots=True)
class TicketCategory:
    """The category of a ticket, active or not: id and the two names, nothing about its state."""

    id: uuid.UUID
    name_he: str
    name_en: str


@dataclass(frozen=True, slots=True)
class TicketLocality:
    """The settlement of a ticket with its current names, active or not: id and the two names."""

    id: uuid.UUID
    name_he: str
    name_en: str


@dataclass(frozen=True, slots=True)
class ReplacedPart:
    """A part recorded by the resolution of a ticket, with its current names, active or not (R29.7)."""

    id: uuid.UUID
    name_he: str
    name_en: str


@dataclass(frozen=True, slots=True)
class CustomerTicketRowView:
    """A row of the customer list (R12.1): exactly these six values.

    `apartment` is the value stored on the ticket, not the one on the customer record.
    """

    ticket_number: int
    category: TicketCategory
    created_date: date
    apartment: str
    status: str
    urgent: bool


@dataclass(frozen=True, slots=True)
class CustomerTicketDetailView(CustomerTicketRowView):
    """An own ticket in full (R12.2): the values stored on the ticket, not the customer record.

    The row already carries `apartment`; the detail adds the city, phone, description and photo flag.
    """

    city: str
    phone: str
    description: str
    has_photo: bool
    locality: TicketLocality | None = None
    #: The text of the ticket's cancellation history entry, when staff cancelled it (task 30.22).
    cancellation_reason: str | None = None


@dataclass(frozen=True, slots=True)
class CustomerTicketPageView:
    items: tuple[CustomerTicketRowView, ...]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class StaffTicketRowView:
    """A row of the staff list (R15.2). `customer_name` is the owning customer's current name."""

    ticket_number: int
    created_at: datetime
    customer_name: str
    city: str
    apartment: str
    category: TicketCategory
    status: str
    assigned_technician_name: str
    urgent: bool
    #: Keyword-only so that the detail view, which adds required fields, can extend this class.
    locality: TicketLocality | None = field(default=None, kw_only=True)


@dataclass(frozen=True, slots=True)
class StaffTicketDetailView(StaffTicketRowView):
    """A ticket as staff open it (R16.1): the row plus contact data, history and last-modified time.

    `history` holds the entries oldest creation time first (R16.9).
    """

    phone: str
    description: str
    has_photo: bool
    history: tuple[HistoryEntry, ...]
    updated_at: datetime
    opened_by_username: str | None = None
    #: The recorded replaced parts ordered by part sequence (R29.7); empty when none.
    parts_replaced: tuple[ReplacedPart, ...] = ()


@dataclass(frozen=True, slots=True)
class StaffTicketPageView:
    items: tuple[StaffTicketRowView, ...]
    page: int
    page_size: int
    total: int


def _check_page(page: object) -> int:
    if isinstance(page, bool) or not isinstance(page, int) or page < 1:
        raise InvalidPage
    return page


def _ticket_number(value: object) -> int:
    """The ticket number named by `value`, or `TicketNotFound` for anything that is not one.

    Accepts the number itself or the raw path text. `None`, a bool, text that is not five ASCII digits
    and a number outside 10000 to 99999 are all the same outcome as a ticket that does not exist.
    """
    number: int | None
    if isinstance(value, bool):
        number = None
    elif isinstance(value, int):
        number = value
    elif isinstance(value, str):
        number = parse_ticket_number_path(value)
    else:
        number = None
    if number is None or not TICKET_NUMBER_MIN <= number <= TICKET_NUMBER_MAX:
        raise TicketNotFound
    return number


def _category(category_id: uuid.UUID, name_he: str, name_en: str) -> TicketCategory:
    return TicketCategory(id=category_id, name_he=name_he, name_en=name_en)


def _locality(row: Any) -> TicketLocality | None:
    """The settlement of a query row that selected the three `locality_*` columns of an outer join."""
    if row.locality_id is None:
        return None
    return TicketLocality(id=row.locality_id, name_he=row.locality_name_he, name_en=row.locality_name_en)


#: The three columns of the settlement the queries below add, with an outer join on `Ticket.locality_id`.
_LOCALITY_COLUMNS = (
    Locality.id.label("locality_id"),
    Locality.name_he.label("locality_name_he"),
    Locality.name_en.label("locality_name_en"),
)


# --------------------------------------------------------------------------------- customer


def _customer_conditions(
    customer_id: uuid.UUID,
    *,
    statuses: tuple[str, ...],
    category_id: uuid.UUID | None,
    apartment: str | None,
    date_from: date | None,
    date_to: date | None,
) -> list[ColumnElement[bool]]:
    """The WHERE conditions of the customer list. The ownership scope is always the first one, and no
    filter can remove or widen it: every filter is ANDed after it (task 30.21)."""
    conditions: list[ColumnElement[bool]] = [Ticket.customer_id == customer_id]
    if statuses:
        conditions.append(Ticket.status.in_(statuses))
    if category_id is not None:
        conditions.append(Ticket.category_id == category_id)
    if apartment:
        # Case-insensitive "contains"; `%`, `_` and the escape character typed by the customer are literal.
        conditions.append(Ticket.apartment.icontains(apartment, autoescape=True))
    if date_from is not None:
        conditions.append(Ticket.created_date >= date_from)
    if date_to is not None:
        conditions.append(Ticket.created_date <= date_to)
    return conditions


def list_customer_tickets(
    session: Session,
    customer_id: uuid.UUID,
    *,
    page: int = 1,
    statuses: Iterable[str] = (),
    category_id: uuid.UUID | None = None,
    apartment: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> CustomerTicketPageView:
    """One page (50) of the customer's own tickets, newest first. A page past the end is an empty list.

    The filters (task 30.21) are ANDed after the ownership scope and applied before paging, so `total`
    counts the matching own tickets. `statuses` is the parsed status set (`grammars.parse_status_filter`),
    empty for no status filter; an unknown status raises `InvalidFilter`. `date_from` after `date_to`
    raises `InvalidDateRange`. `category_id` is not checked: an unknown or inactive category simply
    matches nothing (unlike the staff list, which refuses an unknown one). `apartment` is the trimmed
    search text, matched as a case-insensitive substring of the apartment stored on the ticket.
    """
    page = _check_page(page)
    status_set = tuple(dict.fromkeys(statuses))
    if any(status not in STATUS_VALUES for status in status_set):
        raise InvalidFilter
    if date_from is not None and date_to is not None and date_from > date_to:
        raise InvalidDateRange
    offset = (page - 1) * CUSTOMER_PAGE_SIZE
    conditions = _customer_conditions(
        customer_id,
        statuses=status_set,
        category_id=category_id,
        apartment=apartment,
        date_from=date_from,
        date_to=date_to,
    )

    rows = session.execute(
        select(
            Ticket.ticket_number,
            Ticket.created_date,
            Ticket.apartment,
            Ticket.status,
            Ticket.urgent,
            Category.id.label("category_id"),
            Category.name_he,
            Category.name_en,
            func.count().over().label("total"),
        )
        .join(Category, Category.id == Ticket.category_id)
        .where(*conditions)
        .order_by(Ticket.created_at.desc(), Ticket.ticket_number.desc())
        .limit(CUSTOMER_PAGE_SIZE)
        .offset(offset)
    ).all()

    if rows:
        total = int(rows[0].total)
    elif offset == 0:
        total = 0
    else:
        total = int(session.execute(select(func.count()).select_from(Ticket).where(*conditions)).scalar_one())

    return CustomerTicketPageView(
        items=tuple(
            CustomerTicketRowView(
                ticket_number=row.ticket_number,
                category=_category(row.category_id, row.name_he, row.name_en),
                created_date=row.created_date,
                apartment=row.apartment,
                status=row.status,
                urgent=row.urgent,
            )
            for row in rows
        ),
        page=page,
        page_size=CUSTOMER_PAGE_SIZE,
        total=total,
    )


def get_customer_ticket(
    session: Session, customer_id: uuid.UUID, ticket_number: object
) -> CustomerTicketDetailView:
    """An own ticket in full. Missing, not owned and malformed all raise the same `TicketNotFound`."""
    number = _ticket_number(ticket_number)
    row = session.execute(
        select(
            Ticket.ticket_number,
            Ticket.created_date,
            Ticket.status,
            Ticket.urgent,
            Ticket.city,
            Ticket.apartment,
            Ticket.phone,
            Ticket.description,
            Ticket.photo_key.is_not(None).label("has_photo"),
            Category.id.label("category_id"),
            Category.name_he,
            Category.name_en,
            *_LOCALITY_COLUMNS,
            # The one piece of history a customer sees (task 30.22): the reason of a staff cancel, of this
            # ticket only (correlated on the ticket row, which the WHERE below already scopes to the owner).
            # The latest one, though a cancelled ticket is final and has exactly one.
            select(HistoryEntry.entry_text)
            .where(HistoryEntry.ticket_id == Ticket.id, HistoryEntry.kind == "cancellation")
            .order_by(HistoryEntry.created_at.desc(), HistoryEntry.id.desc())
            .limit(1)
            .correlate(Ticket)
            .scalar_subquery()
            .label("cancellation_reason"),
        )
        .join(Category, Category.id == Ticket.category_id)
        .outerjoin(Locality, Locality.id == Ticket.locality_id)
        .where(Ticket.ticket_number == number, Ticket.customer_id == customer_id)
    ).one_or_none()
    if row is None:
        raise TicketNotFound
    return CustomerTicketDetailView(
        ticket_number=row.ticket_number,
        category=_category(row.category_id, row.name_he, row.name_en),
        created_date=row.created_date,
        apartment=row.apartment,
        status=row.status,
        urgent=row.urgent,
        city=row.city,
        phone=row.phone,
        description=row.description,
        has_photo=bool(row.has_photo),
        locality=_locality(row),
        cancellation_reason=row.cancellation_reason,
    )


# --------------------------------------------------------------------------------- staff


def _staff_conditions(
    *,
    search: int | None,
    statuses: tuple[str, ...],
    category_id: uuid.UUID | None,
    city: str | None,
    locality_id: uuid.UUID | None,
    urgent_only: bool,
    date_from: date | None,
    date_to: date | None,
) -> list[ColumnElement[bool]]:
    if search is not None:  # an exact number replaces every filter (R15.3)
        return [Ticket.ticket_number == search]
    conditions: list[ColumnElement[bool]] = []
    if statuses:
        conditions.append(Ticket.status.in_(statuses))
    if category_id is not None:
        conditions.append(Ticket.category_id == category_id)
    city_key = fold_key(city) if city is not None else ""
    if city_key:
        conditions.append(Ticket.city_key == city_key)
    if locality_id is not None:
        conditions.append(Ticket.locality_id == locality_id)
    if urgent_only:
        conditions.append(Ticket.urgent.is_(True))
    if date_from is not None:
        conditions.append(Ticket.created_date >= date_from)
    if date_to is not None:
        conditions.append(Ticket.created_date <= date_to)
    return conditions


def list_staff_tickets(
    session: Session,
    *,
    search: int | None = None,
    statuses: Iterable[str] = (),
    category_id: uuid.UUID | None = None,
    city: str | None = None,
    locality_id: uuid.UUID | None = None,
    urgent_only: bool = False,
    date_from: date | None = None,
    date_to: date | None = None,
    urgent_first: bool = False,
    page: int = 1,
) -> StaffTicketPageView:
    """One page (25) of all tickets for the search and filters. Never commits.

    `search` is the parsed ticket number (`grammars.parse_ticket_search`) or `None`. `statuses` is the
    parsed status set (`grammars.parse_status_filter`); empty means no status filter. A date range with
    `date_from` after `date_to`, an unknown status or a category that does not exist raises
    `InvalidDateRange` or `InvalidFilter`, with or without a search. `locality_id` filters on one
    settlement (R30.7), combined with `city` by AND; an id that is no settlement raises `InvalidFilter`.
    A page past the end is an empty list with the right total.
    """
    page = _check_page(page)
    status_set = tuple(dict.fromkeys(statuses))
    if any(status not in STATUS_VALUES for status in status_set):
        raise InvalidFilter
    if date_from is not None and date_to is not None and date_from > date_to:
        raise InvalidDateRange
    if category_id is not None and session.get(Category, category_id) is None:
        raise InvalidFilter
    if locality_id is not None and session.get(Locality, locality_id) is None:
        raise InvalidFilter

    conditions = _staff_conditions(
        search=search,
        statuses=status_set,
        category_id=category_id,
        city=city,
        locality_id=locality_id,
        urgent_only=urgent_only,
        date_from=date_from,
        date_to=date_to,
    )

    order = [Ticket.created_at.desc(), Ticket.ticket_number.desc()]
    if urgent_first:
        is_urgent_open = and_(Ticket.urgent.is_(True), Ticket.status.in_(_OPEN_STATUSES))
        order.insert(0, case((is_urgent_open, 0), else_=1))

    offset = (page - 1) * STAFF_PAGE_SIZE
    rows = session.execute(
        select(
            Ticket.ticket_number,
            Ticket.created_at,
            Customer.full_name,
            Ticket.city,
            Ticket.apartment,
            Ticket.status,
            Ticket.assigned_technician_name,
            Ticket.urgent,
            Category.id.label("category_id"),
            Category.name_he,
            Category.name_en,
            *_LOCALITY_COLUMNS,
            func.count().over().label("total"),
        )
        .join(Customer, Customer.id == Ticket.customer_id)
        .join(Category, Category.id == Ticket.category_id)
        .outerjoin(Locality, Locality.id == Ticket.locality_id)
        .where(*conditions)
        .order_by(*order)
        .limit(STAFF_PAGE_SIZE)
        .offset(offset)
    ).all()

    if rows:
        total = int(rows[0].total)
    elif offset == 0:
        total = 0
    else:
        total = int(session.execute(select(func.count()).select_from(Ticket).where(*conditions)).scalar_one())

    return StaffTicketPageView(
        items=tuple(
            StaffTicketRowView(
                ticket_number=row.ticket_number,
                created_at=row.created_at,
                customer_name=row.full_name,
                city=row.city,
                apartment=row.apartment,
                category=_category(row.category_id, row.name_he, row.name_en),
                status=row.status,
                assigned_technician_name=row.assigned_technician_name,
                urgent=row.urgent,
                locality=_locality(row),
            )
            for row in rows
        ),
        page=page,
        page_size=STAFF_PAGE_SIZE,
        total=total,
    )


def get_staff_ticket(session: Session, ticket_number: object) -> StaffTicketDetailView:
    """A ticket as staff open it, with the owning customer's current name and the history oldest first.

    A missing ticket and a malformed number both raise `TicketNotFound`.
    """
    number = _ticket_number(ticket_number)
    row = session.execute(
        select(
            Ticket.id.label("ticket_id"),
            Ticket.ticket_number,
            Ticket.created_at,
            Customer.full_name,
            Ticket.city,
            Ticket.apartment,
            Ticket.status,
            Ticket.assigned_technician_name,
            Ticket.urgent,
            Ticket.phone,
            Ticket.description,
            Ticket.photo_key.is_not(None).label("has_photo"),
            Ticket.updated_at,
            Ticket.opened_by_username,
            Category.id.label("category_id"),
            Category.name_he,
            Category.name_en,
            *_LOCALITY_COLUMNS,
        )
        .join(Customer, Customer.id == Ticket.customer_id)
        .join(Category, Category.id == Ticket.category_id)
        .outerjoin(Locality, Locality.id == Ticket.locality_id)
        .where(Ticket.ticket_number == number)
    ).one_or_none()
    if row is None:
        raise TicketNotFound

    history = session.execute(
        select(HistoryEntry)
        .where(HistoryEntry.ticket_id == row.ticket_id)
        .order_by(HistoryEntry.created_at, HistoryEntry.id)
        .execution_options(populate_existing=True)
    ).scalars()

    parts = session.execute(
        select(Part.id, Part.name_he, Part.name_en)
        .join(TicketPart, TicketPart.part_id == Part.id)
        .where(TicketPart.ticket_id == row.ticket_id)
        .order_by(Part.seq)
    ).all()

    return StaffTicketDetailView(
        ticket_number=row.ticket_number,
        created_at=row.created_at,
        customer_name=row.full_name,
        city=row.city,
        apartment=row.apartment,
        category=_category(row.category_id, row.name_he, row.name_en),
        status=row.status,
        assigned_technician_name=row.assigned_technician_name,
        urgent=row.urgent,
        phone=row.phone,
        description=row.description,
        has_photo=bool(row.has_photo),
        history=tuple(history),
        updated_at=row.updated_at,
        opened_by_username=row.opened_by_username,
        locality=_locality(row),
        parts_replaced=tuple(
            ReplacedPart(id=part.id, name_he=part.name_he, name_en=part.name_en) for part in parts
        ),
    )
