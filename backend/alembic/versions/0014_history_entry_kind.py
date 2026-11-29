"""The kind of a history entry: a note, or the reason of a staff cancellation.

Adds one column, `svc_history_entries.kind text NOT NULL DEFAULT 'note'` with the check
`kind IN ('note', 'cancellation')` (task 30.22), and nothing else. Staff may now cancel a ticket and must say
why; the reason is stored as a history entry of kind `cancellation`, which is how the resident's own ticket
detail finds the one entry it may show. Every entry stored so far is a note: the default fills the column
for the existing rows.

This migration runs on the live database when the release is deployed, so it is purely additive and
idempotent, like `0011` to `0013`:

* The only object it touches is `svc_history_entries`, and only by adding a column and its check. It touches
  no Hours table, no enum, no sequence and no grant: the table-level grants of `0011` cover a new column.
* The column is added with `ADD COLUMN IF NOT EXISTS`, the check inside that same clause. A database
  restored from a dump taken after this migration ran, with an older `alembic_version`, therefore upgrades
  cleanly and keeps its cancellation entries.
* It reads no application setting, so it runs whatever the value of `SERVICE_TICKETS_ENABLED` is, and it
  makes no object-store call.

The check constraint name is written out in full and passed through the naming convention's shape
(`ck_<table>_<name>`), so it equals what `app.db.base.NAMING_CONVENTION` produces for the model and an
autogenerate run sees no drift.

The back-out target that removes the whole feature stays `0010_operations_admin_role`: a downgrade to it runs
this migration's downgrade first, then `0013`'s, `0012`'s and `0011`'s.

Downgrade drops the column (and with it the check). The entries stay as they are, with their text and
author, but a cancellation entry is then an ordinary note: the marker is gone. The drop uses `IF EXISTS` on
the table and on the column, so it never fails on a restored database that lacks either.

Revision ID: 0014_history_entry_kind
Revises: 0013_service_lists_branding
Create Date: 2025-01-14 00:00:00
"""

from __future__ import annotations

from alembic import op

revision = "0014_history_entry_kind"
down_revision = "0013_service_lists_branding"
branch_labels = None
depends_on = None

# Repeated as literals rather than imported, like migrations 0001, 0004, 0007, 0010, 0011, 0012 and 0013.
_TABLE = "svc_history_entries"
_COLUMN = "kind"
_CHECK = "ck_svc_history_entries_kind_valid"


def upgrade() -> None:
    # `ADD COLUMN IF NOT EXISTS` skips the whole clause, constraint included, when the column is there.
    op.execute(
        f"ALTER TABLE {_TABLE} ADD COLUMN IF NOT EXISTS {_COLUMN} text NOT NULL DEFAULT 'note' "
        f"CONSTRAINT {_CHECK} CHECK ({_COLUMN} IN ('note', 'cancellation'))"
    )


def downgrade() -> None:
    op.execute(f"ALTER TABLE IF EXISTS {_TABLE} DROP COLUMN IF EXISTS {_COLUMN}")
