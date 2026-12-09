"""The browser push subscriptions of staff.

Adds one table, `svc_push_subscriptions` (task 30.32, Requirement 32), and nothing else. A staff member who
turns on browser alerts in a browser registers one push subscription there: the address of the push service
(`endpoint`) and the two keys the message is encrypted with (`p256dh`, `auth`). When a resident submits a
ticket, the server sends one encrypted push to every subscription (under the same `notify_mode` as the e-mail
and the Telegram message).

Columns: `id` (uuid, generated), `username` and `role` of the staff member who owns the subscription (text,
read from the staff principal by the application, never from a request body; the table references no Hours
table, so there is no foreign key to `users`), `endpoint` (text, unique), `p256dh`, `auth`, `user_agent`
(short text, may be empty), `created_at` and `last_success_at` (nullable: set when a push is accepted).
Check constraints bound the length of every text column. Two indexes: the unique one on `endpoint` and one on
`(username, created_at)` for the per-user limit and the "oldest first" drop.

This migration runs on the live database when the release is deployed, so it is purely additive and
idempotent, like `0011` to `0016`:

* It creates the table only when it does not exist (and its index with `IF NOT EXISTS`), so a database
  restored from a dump taken after this migration ran, with an older `alembic_version`, upgrades cleanly and
  keeps the subscriptions.
* It touches no Hours table, no enum, no sequence and no other `svc_` table. The application role gets the
  same table-level grants `0011` gives the other `svc_` tables (`SELECT, INSERT, UPDATE, DELETE`); the grant
  is idempotent. The role `hours_app` is created by `0001`.
* It reads no application setting, so it runs whatever the value of `SERVICE_TICKETS_ENABLED` is, and it
  makes no network call.

Constraint and index names are written out in full and passed through `op.f()`, so they equal what
`app.db.base.NAMING_CONVENTION` produces for the model in `app.service_tickets.models`.

The back-out target that removes the whole feature stays `0010_operations_admin_role`: a downgrade to it runs
this migration's downgrade first, then `0016`'s and the older ones.

Downgrade drops the table with `IF EXISTS`, so it never fails on a restored database that lacks it. The
subscriptions are lost; staff turn browser alerts on again after a later upgrade.

Revision ID: 0017_push_subscriptions
Revises: 0016_telegram_chats
Create Date: 2025-01-17 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0017_push_subscriptions"
down_revision = "0016_telegram_chats"
branch_labels = None
depends_on = None

# Repeated as literals rather than imported, like the other migrations.
APPLICATION_ROLE = "hours_app"
_TABLE = "svc_push_subscriptions"

UUID = postgresql.UUID(as_uuid=True)
TIMESTAMPTZ = sa.TIMESTAMP(timezone=True)


def upgrade() -> None:
    connection = op.get_bind()
    if not sa.inspect(connection).has_table(_TABLE):
        op.create_table(
            _TABLE,
            sa.Column("id", UUID, nullable=False, server_default=sa.text("gen_random_uuid()")),
            sa.Column("username", sa.Text(), nullable=False),
            sa.Column("role", sa.Text(), nullable=False),
            sa.Column("endpoint", sa.Text(), nullable=False),
            sa.Column("p256dh", sa.Text(), nullable=False),
            sa.Column("auth", sa.Text(), nullable=False),
            sa.Column("user_agent", sa.Text(), nullable=False, server_default=sa.text("''")),
            sa.Column("created_at", TIMESTAMPTZ, nullable=False, server_default=sa.text("now()")),
            sa.Column("last_success_at", TIMESTAMPTZ, nullable=True),
            sa.PrimaryKeyConstraint("id", name=op.f(f"{_TABLE}_pkey")),
            sa.UniqueConstraint("endpoint", name=op.f(f"uq_{_TABLE}_endpoint")),
            sa.CheckConstraint(
                "length(username) BETWEEN 1 AND 150", name=op.f(f"ck_{_TABLE}_username_length")
            ),
            sa.CheckConstraint("length(role) BETWEEN 1 AND 50", name=op.f(f"ck_{_TABLE}_role_length")),
            sa.CheckConstraint(
                "length(endpoint) BETWEEN 1 AND 512", name=op.f(f"ck_{_TABLE}_endpoint_length")
            ),
            sa.CheckConstraint("length(p256dh) BETWEEN 1 AND 128", name=op.f(f"ck_{_TABLE}_p256dh_length")),
            sa.CheckConstraint("length(auth) BETWEEN 1 AND 64", name=op.f(f"ck_{_TABLE}_auth_length")),
            sa.CheckConstraint("length(user_agent) <= 200", name=op.f(f"ck_{_TABLE}_user_agent_length")),
        )
    op.execute(
        f"CREATE INDEX IF NOT EXISTS ix_{_TABLE}_username_created_at ON {_TABLE} (username, created_at)"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {_TABLE} TO {APPLICATION_ROLE}")


def downgrade() -> None:
    op.execute(f"DROP TABLE IF EXISTS {_TABLE}")
