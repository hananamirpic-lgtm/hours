"""The `svc_` tables of the service-ticket feature.

A mapping onto the tables migrations 0011 to 0013 create, not a definition of them: the same
relationship every model in `app.models` has to its migration. Twelve tables, all prefixed `svc_`
(seven from 0011, four from 0013: `svc_localities`, `svc_parts`, `svc_ticket_parts`, `svc_branding`, and
`svc_push_subscriptions` from 0017).
Relations exist only between `svc_` tables, and every one of them is `RESTRICT` except the link from
`svc_ticket_parts` to its ticket, which is `CASCADE` (a link has no life of its own). Nothing here
references `users`, `employees`, `sites` or any other existing table (Requirement 20.2); the Hours
`users` table is read by primary key elsewhere and never joined.

Names follow `NAMING_CONVENTION` in `app.db.base`. Primary keys, foreign keys and check constraints get
their names from it (a check constraint is given only the suffix, the convention prefixes `ck_<table>_`).
Unique constraints and indexes are named in full, as `app.models.user` does, so the name in the
migration and the name here are the same string.

Two things are not declared, for the reasons `app.models.user` gives for its own omissions:

* `gen_random_uuid()` as the server default of the uuid primary keys. It is not valid on SQLite, which
  `tests/conftest.py` uses with `Base.metadata.create_all`; the Python-side `default=uuid.uuid4` covers
  the ORM and the migration carries the server default for any other writer.
* The sequence `svc_ticket_number_seq`. A sequence is not a column attribute here; migration 0011 owns
  it, and the numbering service reads it with `nextval`.

`Category.seq`, `Locality.seq`, `Part.seq` and `SigninFailure.id` are identity columns (`GENERATED ALWAYS
AS IDENTITY` on PostgreSQL). SQLite has no identity columns, so under `create_all` only
`SigninFailure.id`, an integer primary key there, numbers itself. A test that inserts a `Category`, a
`Locality` or a `Part` on SQLite supplies `seq`.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

#: The four ticket states (Requirement 14.9). The API and the database use the same machine values; the
#: front ends translate them. Repeated as literals in migration 0011, which is a frozen record.
TICKET_STATUSES = ("received", "in_progress", "closed", "cancelled")

#: The two kinds of history entry (task 30.22): a technician's note and the reason of a staff cancel.
#: Repeated as literals in migration 0014, which is a frozen record.
HISTORY_ENTRY_KINDS = ("note", "cancellation")

#: When the new-ticket e-mail goes out (task 30.27): for every ticket, or only for an urgent one.
#: Repeated as literals in migration 0015, which is a frozen record.
NOTIFY_MODES = ("all", "urgent")

#: The seven configurable field labels (the `field_key` check of `svc_field_labels`).
FIELD_LABEL_KEYS = ("city", "apartment", "phone", "category", "description", "photo", "urgent")

#: Smallest and largest ticket number (Requirement 10.1). `svc_ticket_number_seq` has the same bounds.
TICKET_NUMBER_MIN = 10000
TICKET_NUMBER_MAX = 99999


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _quoted_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


class Customer(Base):
    """A person who signs in to the portal and raises tickets. Never a row in `users`."""

    __tablename__ = "svc_customers"

    __table_args__ = (
        UniqueConstraint("phone", name="uq_svc_customers_phone"),
        CheckConstraint("length(phone) = 10", name="phone_length"),
        CheckConstraint("length(full_name) BETWEEN 1 AND 100", name="full_name_length"),
        CheckConstraint("city IS NULL OR length(city) BETWEEN 1 AND 100", name="city_length"),
        CheckConstraint("apartment IS NULL OR length(apartment) BETWEEN 1 AND 20", name="apartment_length"),
        Index("ix_svc_customers_full_name_key", "full_name_key"),
        Index("ix_svc_customers_locality_id", "locality_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)

    #: Ten digits, the sign-in name.
    phone: Mapped[str] = mapped_column(Text, nullable=False)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)

    #: `unicodedata.normalize("NFC", full_name).strip().casefold()`, computed in Python. The database
    #: is created with `--locale=C`, where `lower()` and `ILIKE` fold only ASCII, so list order and
    #: search use this column (Requirement 3.10).
    full_name_key: Mapped[str] = mapped_column(Text, nullable=False)

    city: Mapped[str | None] = mapped_column(Text, nullable=True)
    apartment: Mapped[str | None] = mapped_column(Text, nullable=True)

    #: The chosen settlement (Requirement 30.6), added by migration 0013. NULL for a customer whose city
    #: is only text. `city` keeps the Hebrew name of the settlement, so every reader of the text works.
    locality_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("svc_localities.id", ondelete="RESTRICT"), nullable=True
    )

    #: bcrypt only.
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)

    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())

    #: Bumped on deactivation, reset and password change, so outstanding customer tokens stop working.
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now(), onupdate=_utcnow
    )

    def __repr__(self) -> str:
        return f"Customer(active={self.is_active})"


class Category(Base):
    """An issue category. Deleted when unused, deactivated when a ticket uses it."""

    __tablename__ = "svc_categories"

    __table_args__ = (
        UniqueConstraint("seq", name="uq_svc_categories_seq"),
        UniqueConstraint("name_he_key", name="uq_svc_categories_name_he_key"),
        UniqueConstraint("name_en_key", name="uq_svc_categories_name_en_key"),
        CheckConstraint("length(name_he) BETWEEN 1 AND 60", name="name_he_length"),
        CheckConstraint("length(name_en) BETWEEN 1 AND 60", name="name_en_length"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)

    #: Display order, oldest first (Requirement 9.3). `GENERATED ALWAYS AS IDENTITY`: a writer cannot
    #: supply it, so no Python default is declared.
    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)

    name_he: Mapped[str] = mapped_column(Text, nullable=False)
    name_en: Mapped[str] = mapped_column(Text, nullable=False)

    #: NFC, stripped and casefolded names, the case-insensitive uniqueness per language (Requirement 19.7).
    name_he_key: Mapped[str] = mapped_column(Text, nullable=False)
    name_en_key: Mapped[str] = mapped_column(Text, nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now(), onupdate=_utcnow
    )

    def __repr__(self) -> str:
        return f"Category({self.name_en!r} active={self.is_active})"


class Locality(Base):
    """A settlement of the list the ticket form offers (Requirement 30). Shaped like `Category`.

    Deleted when no ticket or customer uses it, deactivated when one does. The table is created empty by
    migration 0013: with no active settlement the form keeps the free-text city field.
    """

    __tablename__ = "svc_localities"

    __table_args__ = (
        UniqueConstraint("seq", name="uq_svc_localities_seq"),
        UniqueConstraint("name_he_key", name="uq_svc_localities_name_he_key"),
        UniqueConstraint("name_en_key", name="uq_svc_localities_name_en_key"),
        CheckConstraint("length(name_he) BETWEEN 1 AND 100", name="name_he_length"),
        CheckConstraint("length(name_en) BETWEEN 1 AND 100", name="name_en_length"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)

    #: Display order, oldest first. `GENERATED ALWAYS AS IDENTITY`: no Python default, as for `Category`.
    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)

    name_he: Mapped[str] = mapped_column(Text, nullable=False)
    name_en: Mapped[str] = mapped_column(Text, nullable=False)

    #: NFC, stripped and casefolded names, the case-insensitive uniqueness per language (Requirement 30.1).
    name_he_key: Mapped[str] = mapped_column(Text, nullable=False)
    name_en_key: Mapped[str] = mapped_column(Text, nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now(), onupdate=_utcnow
    )

    def __repr__(self) -> str:
        return f"Locality({self.name_en!r} active={self.is_active})"


class Part(Base):
    """A replaceable part recorded when a ticket is resolved (Requirement 29). Shaped like `Category`.

    Deleted when no ticket uses it, deactivated when one does. Created empty by migration 0013.
    """

    __tablename__ = "svc_parts"

    __table_args__ = (
        UniqueConstraint("seq", name="uq_svc_parts_seq"),
        UniqueConstraint("name_he_key", name="uq_svc_parts_name_he_key"),
        UniqueConstraint("name_en_key", name="uq_svc_parts_name_en_key"),
        CheckConstraint("length(name_he) BETWEEN 1 AND 60", name="name_he_length"),
        CheckConstraint("length(name_en) BETWEEN 1 AND 60", name="name_en_length"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)

    #: Display order, oldest first. `GENERATED ALWAYS AS IDENTITY`, as for `Category`.
    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)

    name_he: Mapped[str] = mapped_column(Text, nullable=False)
    name_en: Mapped[str] = mapped_column(Text, nullable=False)

    #: NFC, stripped and casefolded names, the case-insensitive uniqueness per language (Requirement 29.6).
    name_he_key: Mapped[str] = mapped_column(Text, nullable=False)
    name_en_key: Mapped[str] = mapped_column(Text, nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now(), onupdate=_utcnow
    )

    def __repr__(self) -> str:
        return f"Part({self.name_en!r} active={self.is_active})"


class Ticket(Base):
    """A service ticket. Owned by one customer, classified by one category."""

    __tablename__ = "svc_tickets"

    __table_args__ = (
        UniqueConstraint("ticket_number", name="uq_svc_tickets_ticket_number"),
        UniqueConstraint("photo_key", name="uq_svc_tickets_photo_key"),
        CheckConstraint(
            f"ticket_number BETWEEN {TICKET_NUMBER_MIN} AND {TICKET_NUMBER_MAX}", name="ticket_number_range"
        ),
        CheckConstraint(f"status IN ({_quoted_list(TICKET_STATUSES)})", name="status_valid"),
        CheckConstraint("length(city) BETWEEN 1 AND 100", name="city_length"),
        CheckConstraint("length(apartment) BETWEEN 1 AND 20", name="apartment_length"),
        CheckConstraint("length(phone) = 10", name="phone_length"),
        CheckConstraint("length(description) <= 2000", name="description_length"),
        CheckConstraint("length(assigned_technician_name) <= 100", name="assigned_technician_name_length"),
        Index("ix_svc_tickets_customer_id_created_at", "customer_id", "created_at"),
        Index("ix_svc_tickets_created_at_ticket_number", "created_at", "ticket_number"),
        Index("ix_svc_tickets_status_urgent", "status", "urgent"),
        Index("ix_svc_tickets_category_id", "category_id"),
        Index("ix_svc_tickets_city_key", "city_key"),
        Index("ix_svc_tickets_created_date", "created_date"),
        Index("ix_svc_tickets_locality_id", "locality_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)

    #: Five digits, allocated from `svc_ticket_number_seq` (Requirement 10.1).
    ticket_number: Mapped[int] = mapped_column(Integer, nullable=False)

    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("svc_customers.id", ondelete="RESTRICT"), nullable=False
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("svc_categories.id", ondelete="RESTRICT"), nullable=False
    )

    city: Mapped[str] = mapped_column(Text, nullable=False)

    #: Normalized `city`, as `Customer.full_name_key` is for the name; the staff city filter reads it.
    city_key: Mapped[str] = mapped_column(Text, nullable=False)

    apartment: Mapped[str] = mapped_column(Text, nullable=False)
    phone: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default=text("''"))

    #: Object-store key of the one photo, when there is one.
    photo_key: Mapped[str | None] = mapped_column(Text, nullable=True)

    urgent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    status: Mapped[str] = mapped_column(
        Text, nullable=False, default="received", server_default=text("'received'")
    )

    #: Empty string is the one "unassigned" state (Requirement 16.2), not NULL.
    assigned_technician_name: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=text("''")
    )

    #: Set by the application right after number allocation, so there is no server default.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    #: The creation date in the application time zone, stored once so report and list filters are plain
    #: `date` comparisons. A ticket's creation instant never changes, so it cannot go stale.
    created_date: Mapped[date] = mapped_column(Date, nullable=False)

    #: The last-modified time. History entries have their own timestamps and do not touch it.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    #: Username of the staff member who opened the ticket on the customer's behalf (Requirement 26.4);
    #: NULL when the customer opened it. Added by migration 0012. Never serialized to a customer.
    opened_by_username: Mapped[str | None] = mapped_column(Text, nullable=True)

    #: The settlement chosen when the ticket was opened (Requirement 30.4), added by migration 0013. NULL
    #: for a ticket opened before the list existed or while it was empty; `city` holds the text then.
    locality_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("svc_localities.id", ondelete="RESTRICT"), nullable=True
    )

    def __repr__(self) -> str:
        return f"Ticket(#{self.ticket_number} status={self.status})"


class TicketPart(Base):
    """One replaced part recorded on a ticket (Requirement 29.2). The primary key is `(ticket_id, part_id)`.

    The link goes with its ticket (`CASCADE`); a part that a ticket uses cannot be deleted (`RESTRICT`),
    which is why the application deactivates it instead (Requirement 29.6).
    """

    __tablename__ = "svc_ticket_parts"

    __table_args__ = (Index("ix_svc_ticket_parts_part_id", "part_id"),)

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("svc_tickets.id", ondelete="CASCADE"), primary_key=True
    )
    part_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("svc_parts.id", ondelete="RESTRICT"), primary_key=True
    )

    def __repr__(self) -> str:
        return f"TicketPart(ticket={self.ticket_id} part={self.part_id})"


class HistoryEntry(Base):
    """A technician's note on a ticket."""

    __tablename__ = "svc_history_entries"

    __table_args__ = (
        CheckConstraint("length(entry_text) BETWEEN 1 AND 2000", name="entry_text_length"),
        CheckConstraint("length(technician_name) BETWEEN 1 AND 100", name="technician_name_length"),
        CheckConstraint(f"kind IN ({_quoted_list(HISTORY_ENTRY_KINDS)})", name="kind_valid"),
        Index("ix_svc_history_entries_ticket_id_created_at", "ticket_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("svc_tickets.id", ondelete="RESTRICT"), nullable=False
    )

    #: Named `entry_text`, not `text`, to avoid the SQL type name.
    entry_text: Mapped[str] = mapped_column(Text, nullable=False)
    technician_name: Mapped[str] = mapped_column(Text, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    #: Null means never edited (Requirement 16.5).
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    #: `note` for every entry a technician writes (resolutions included), `cancellation` for the entry that
    #: holds the reason of a staff cancel (task 30.22). Added by migration 0014. Only the cancellation
    #: entry is ever shown to a customer, as `cancellation_reason` of their own ticket detail.
    kind: Mapped[str] = mapped_column(
        Text, nullable=False, default="note", server_default=text("'note'")
    )

    def __repr__(self) -> str:
        return f"HistoryEntry(ticket={self.ticket_id})"


class ServiceSettings(Base):
    """The single settings row of the feature.

    Not named `Settings` or `Setting`: `app.core.config.Settings` and `app.models.setting.Setting`
    already exist. The table is `svc_settings`.
    """

    __tablename__ = "svc_settings"

    __table_args__ = (
        CheckConstraint("id = 1", name="id_is_one"),
        CheckConstraint(f"notify_mode IN ({_quoted_list(NOTIFY_MODES)})", name="notify_mode_valid"),
    )

    #: Always 1: the check constraint is what makes this a one-row table.
    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False, default=1)

    description_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    photo_upload_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    #: The recipients of the new-ticket e-mail (task 30.27): at most three normalised addresses joined by
    #: a comma (the address grammar has no comma), or the empty string for none. Added by migration 0015.
    #: Never part of a customer response.
    notify_emails: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=text("''")
    )
    #: `all` sends the e-mail for every new ticket, `urgent` only for an urgent one. Added by migration 0015.
    notify_mode: Mapped[str] = mapped_column(
        Text, nullable=False, default="all", server_default=text("'all'")
    )

    #: The Telegram chats of the new-ticket message (task 30.31): at most three chat ids (signed integers,
    #: a group's is negative) joined by a comma, or the empty string for none. Added by migration 0016.
    #: Never part of a customer response.
    telegram_chat_ids: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=text("''")
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now(), onupdate=_utcnow
    )

    def __repr__(self) -> str:
        return f"ServiceSettings(description_required={self.description_required})"


class Branding(Base):
    """The single branding row: the optional company name and the key of the optional logo (Requirement 28).

    Migration 0013 inserts the empty row; the application only ever updates it.
    """

    __tablename__ = "svc_branding"

    __table_args__ = (
        UniqueConstraint("logo_key", name="uq_svc_branding_logo_key"),
        CheckConstraint("id = 1", name="id_is_one"),
        CheckConstraint(
            "company_name IS NULL OR length(company_name) BETWEEN 1 AND 100", name="company_name_length"
        ),
    )

    #: Always 1: the check constraint is what makes this a one-row table.
    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False, default=1)

    #: Plain text, 1 to 100 characters after trimming; NULL when no name is set.
    company_name: Mapped[str | None] = mapped_column(Text, nullable=True)

    #: Object-store key of the processed logo (`service-tickets/branding/<uuid>.png`); NULL when none.
    logo_key: Mapped[str | None] = mapped_column(Text, nullable=True)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now(), onupdate=_utcnow
    )

    def __repr__(self) -> str:
        return f"Branding(has_name={self.company_name is not None} has_logo={self.logo_key is not None})"


class FieldLabel(Base):
    """The Hebrew and English label of one form field, keyed by the field."""

    __tablename__ = "svc_field_labels"

    __table_args__ = (
        CheckConstraint(f"field_key IN ({_quoted_list(FIELD_LABEL_KEYS)})", name="field_key_valid"),
        CheckConstraint("length(label_he) BETWEEN 1 AND 60", name="label_he_length"),
        CheckConstraint("length(label_en) BETWEEN 1 AND 60", name="label_en_length"),
    )

    field_key: Mapped[str] = mapped_column(Text, primary_key=True)
    label_he: Mapped[str] = mapped_column(Text, nullable=False)
    label_en: Mapped[str] = mapped_column(Text, nullable=False)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now(), onupdate=_utcnow
    )

    def __repr__(self) -> str:
        return f"FieldLabel({self.field_key!r})"


class SigninFailure(Base):
    """One failed sign-in attempt. Append-only, with no unique key on `phone`.

    Unregistered phone numbers get rows too, which is what makes a registered and an unregistered
    number indistinguishable to the caller (Requirement 5.7).
    """

    __tablename__ = "svc_signin_failures"

    __table_args__ = (
        Index("ix_svc_signin_failures_phone_failed_at", "phone", "failed_at"),
        Index("ix_svc_signin_failures_failed_at", "failed_at"),
    )

    #: `bigint GENERATED ALWAYS AS IDENTITY` on PostgreSQL. The SQLite variant is an integer primary
    #: key, the only kind SQLite numbers by itself, so `create_all` in the unit tests still works.
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), Identity(always=True), primary_key=True
    )

    phone: Mapped[str] = mapped_column(Text, nullable=False)
    failed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    def __repr__(self) -> str:
        return f"SigninFailure(at={self.failed_at})"


class PushSubscription(Base):
    """One browser push subscription of a staff member (task 30.32, Requirement 32), added by migration 0017.

    `username` and `role` come from the staff principal of the request that registered it, never from the
    request body. `endpoint` is unique: an endpoint is one browser profile, so it belongs to one user at a
    time (a second user who registers it takes it over). The three subscription fields are secrets of the
    staff setup: they are never logged and never returned by any endpoint.
    """

    __tablename__ = "svc_push_subscriptions"

    __table_args__ = (
        UniqueConstraint("endpoint", name="uq_svc_push_subscriptions_endpoint"),
        CheckConstraint("length(username) BETWEEN 1 AND 150", name="username_length"),
        CheckConstraint("length(role) BETWEEN 1 AND 50", name="role_length"),
        CheckConstraint("length(endpoint) BETWEEN 1 AND 512", name="endpoint_length"),
        CheckConstraint("length(p256dh) BETWEEN 1 AND 128", name="p256dh_length"),
        CheckConstraint("length(auth) BETWEEN 1 AND 64", name="auth_length"),
        CheckConstraint("length(user_agent) <= 200", name="user_agent_length"),
        Index("ix_svc_push_subscriptions_username_created_at", "username", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)

    username: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    endpoint: Mapped[str] = mapped_column(Text, nullable=False)
    p256dh: Mapped[str] = mapped_column(Text, nullable=False)
    auth: Mapped[str] = mapped_column(Text, nullable=False)
    user_agent: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default=text("''"))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )

    #: When a push service last accepted a message for this subscription; NULL until the first one.
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def __repr__(self) -> str:
        return f"PushSubscription(user={self.username})"
