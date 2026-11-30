"""The reason of a staff cancellation (Requirements 13 and 14, task 30.22).

Any ticket staff role may cancel a ticket that is `received` or `in_progress`, and must say why. The
status change carries a `cancellation`:

    reason   1 to 1000 characters after trimming

`lifecycle.change_status` is the only caller and stays the single place that changes a status. It calls
`validate` after its own checks (ticket, expected status, transition, in that order) and before the guarded
`UPDATE`, and `store` after that `UPDATE` matched a row, so a concurrent status change
(`ticket_status_changed`) never leaves a history entry behind. Neither function commits; the router owns the
transaction, so the status and the entry are stored together or not at all. This is the shape of
`services.resolution`.

A bad reason is reported as `CancellationValidationError`, the same class of error as the history and the
resolution (`HistoryValidationError`), with the field key `reason` and the code the package already has for
the text of a history entry, `invalid_history_text`. A missing `cancellation`, a missing, blank, over-long
or non-string `reason` all give that one code, so the front end needs no new text.

`store` adds one history entry of kind `cancellation`: the trimmed reason as its text, the acting staff
user's display name as its author (what `POST /staff/tickets/{n}/history` uses when no name is given), and
the server clock as its time. The entry is an ordinary entry for staff (it is listed and may be edited like
any other). It is the only entry a customer ever sees, and only its text, as `cancellation_reason` of the
customer's own ticket detail (`services.ticket_queries.get_customer_ticket`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.service_tickets.error_codes import CODE_INVALID_HISTORY_TEXT
from app.service_tickets.models import Ticket
from app.service_tickets.services import history
from app.service_tickets.services.history import HistoryValidationError
from app.service_tickets.services.lifecycle import TECHNICIAN_NAME_MAX
from app.service_tickets.services.staff_identity import StaffPrincipal

#: Longest cancellation reason after trimming (task 30.22). Shorter than a history entry (2000) on purpose:
#: the resident reads it on a small screen.
REASON_MAX = 1000

#: The field key of the error body.
FIELD_REASON = "reason"

__all__ = [
    "FIELD_REASON",
    "REASON_MAX",
    "Cancellation",
    "CancellationValidationError",
    "store",
    "validate",
]


@dataclass(frozen=True, slots=True)
class Cancellation:
    """The cancellation as the caller supplied it. The value is unchecked on purpose (`object`), so a bad
    value reaches `validate` and gets its code."""

    reason: object = None


class CancellationValidationError(HistoryValidationError):
    """The reason is missing or invalid (HTTP 422, `fields.reason`).

    Same shape as `HistoryValidationError`, so the router maps it the same way.
    """


def validate(cancellation: Cancellation | None) -> str:
    """The trimmed reason, or `CancellationValidationError`. Writes nothing."""
    raw = None if cancellation is None else cancellation.reason
    reason = raw.strip() if isinstance(raw, str) else ""
    if not 1 <= len(reason) <= REASON_MAX:
        raise CancellationValidationError({FIELD_REASON: CODE_INVALID_HISTORY_TEXT})
    return reason


def store(
    session: Session, ticket: Ticket, reason: str, actor: StaffPrincipal, *, now: datetime | None = None
) -> None:
    """Add the history entry of kind `cancellation`, written by `actor`. Never commits."""
    history.add_entry(
        session,
        ticket.ticket_number,
        reason,
        actor.display_name[:TECHNICIAN_NAME_MAX],
        kind="cancellation",
        now=now,
    )
