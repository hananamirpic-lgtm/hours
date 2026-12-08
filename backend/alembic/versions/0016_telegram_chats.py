"""The Telegram chats of the new-ticket message.

Adds one column to the single settings row, `svc_settings.telegram_chat_ids text NOT NULL DEFAULT ''`
(task 30.31, Requirement 32), and nothing else. Staff may enter up to three Telegram chat ids (a group and/or
individual chats) that get a message when a resident submits a ticket, under the same `notify_mode` as the
e-mail. The column holds the chat ids joined by a comma, or the empty string for none: the default means
nothing is sent until staff enter a chat id (and the bot token is set in the environment). A chat id is a
signed integer, so the comma never occurs inside one.

This migration runs on the live database when the release is deployed, so it is purely additive and
idempotent, like `0011` to `0015`:

* The only object it touches is `svc_settings`, and only by adding one column. It touches no Hours table, no
  enum, no sequence and no grant: the table-level grants of `0011` cover a new column.
* The column is added with `ADD COLUMN IF NOT EXISTS`. A database restored from a dump taken after this
  migration ran, with an older `alembic_version`, therefore upgrades cleanly and keeps the chat ids staff set.
* It reads no application setting, so it runs whatever the value of `SERVICE_TICKETS_ENABLED` is, and it
  makes no object-store or network call.

The back-out target that removes the whole feature stays `0010_operations_admin_role`: a downgrade to it runs
this migration's downgrade first, then `0015`'s and the older ones.

Downgrade drops the column. The other settings stay as they are; the chat ids are lost. The drop uses
`IF EXISTS` on the table and on the column, so it never fails on a restored database that lacks either.

Revision ID: 0016_telegram_chats
Revises: 0015_notify_settings
Create Date: 2025-01-16 00:00:00
"""

from __future__ import annotations

from alembic import op

revision = "0016_telegram_chats"
down_revision = "0015_notify_settings"
branch_labels = None
depends_on = None

# Repeated as a literal rather than imported, like the other migrations.
_TABLE = "svc_settings"


def upgrade() -> None:
    op.execute(f"ALTER TABLE {_TABLE} ADD COLUMN IF NOT EXISTS telegram_chat_ids text NOT NULL DEFAULT ''")


def downgrade() -> None:
    op.execute(f"ALTER TABLE IF EXISTS {_TABLE} DROP COLUMN IF EXISTS telegram_chat_ids")
