"""The new-ticket e-mail settings: the recipients and when to send.

Adds two columns to the single settings row, `svc_settings.notify_emails text NOT NULL DEFAULT ''` and
`svc_settings.notify_mode text NOT NULL DEFAULT 'all'` with the check `notify_mode IN ('all', 'urgent')`
(task 30.27, Requirement 32), and nothing else. Staff may enter up to three e-mail addresses that get a
message when a resident submits a ticket, and choose whether that is every new ticket (`all`) or only an
urgent one (`urgent`). `notify_emails` holds the normalised addresses joined by a comma, or the empty
string for none: the default means nothing is sent until staff enter an address. The default mode `all`
only matters once an address is set.

This migration runs on the live database when the release is deployed, so it is purely additive and
idempotent, like `0011` to `0014`:

* The only object it touches is `svc_settings`, and only by adding two columns and one check. It touches no
  Hours table, no enum, no sequence and no grant: the table-level grants of `0011` cover a new column.
* Each column is added with `ADD COLUMN IF NOT EXISTS`, the check inside the clause of `notify_mode`. A
  database restored from a dump taken after this migration ran, with an older `alembic_version`, therefore
  upgrades cleanly and keeps the addresses and the mode staff set.
* It reads no application setting, so it runs whatever the value of `SERVICE_TICKETS_ENABLED` is, and it
  makes no object-store or network call.

The check constraint name is written out in full and passed through the naming convention's shape
(`ck_<table>_<name>`), so it equals what `app.db.base.NAMING_CONVENTION` produces for the model and an
autogenerate run sees no drift.

The back-out target that removes the whole feature stays `0010_operations_admin_role`: a downgrade to it runs
this migration's downgrade first, then `0014`'s, `0013`'s, `0012`'s and `0011`'s.

Downgrade drops the two columns (and with them the check). The other settings stay as they are; the
addresses and the mode are lost. The drop uses `IF EXISTS` on the table and on each column, so it never fails
on a restored database that lacks either.

Revision ID: 0015_notify_settings
Revises: 0014_history_entry_kind
Create Date: 2025-01-15 00:00:00
"""

from __future__ import annotations

from alembic import op

revision = "0015_notify_settings"
down_revision = "0014_history_entry_kind"
branch_labels = None
depends_on = None

# Repeated as literals rather than imported, like migrations 0001, 0004, 0007, 0010 to 0014.
_TABLE = "svc_settings"
_CHECK = "ck_svc_settings_notify_mode_valid"


def upgrade() -> None:
    # `ADD COLUMN IF NOT EXISTS` skips the whole clause, constraint included, when the column is there.
    op.execute(f"ALTER TABLE {_TABLE} ADD COLUMN IF NOT EXISTS notify_emails text NOT NULL DEFAULT ''")
    op.execute(
        f"ALTER TABLE {_TABLE} ADD COLUMN IF NOT EXISTS notify_mode text NOT NULL DEFAULT 'all' "
        f"CONSTRAINT {_CHECK} CHECK (notify_mode IN ('all', 'urgent'))"
    )


def downgrade() -> None:
    op.execute(f"ALTER TABLE IF EXISTS {_TABLE} DROP COLUMN IF EXISTS notify_mode")
    op.execute(f"ALTER TABLE IF EXISTS {_TABLE} DROP COLUMN IF EXISTS notify_emails")
