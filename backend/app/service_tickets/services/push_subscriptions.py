"""The database side of the browser push subscriptions (task 30.32, Requirement 32).

Two operations, both on `svc_push_subscriptions` only, neither of which commits (the route does):

* `subscribe`: stores a validated subscription for the staff member the route resolved from the token. The
  owner (`username`, `role`) is a parameter the route fills from the principal; it is never read from the
  request body. An endpoint that already exists is updated, and an endpoint that another user registered is
  re-assigned to the caller (a browser profile is one endpoint, and the person using it now is the one to
  alert). After the write, a user keeps at most `MAX_PER_USER` subscriptions: the oldest are deleted.
* `unsubscribe`: deletes the caller's own subscription for an endpoint. Another user's subscription is never
  touched, and the answer does not tell whether one existed.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.service_tickets import push
from app.service_tickets.models import PushSubscription


def _find(session: Session, endpoint: str) -> PushSubscription | None:
    return session.execute(
        select(PushSubscription).where(PushSubscription.endpoint == endpoint)
    ).scalar_one_or_none()


def _assign(
    row: PushSubscription,
    *,
    username: str,
    role: str,
    clean: push.CleanSubscription,
    user_agent: str,
    now: datetime,
) -> None:
    if row.username != username:
        row.created_at = now  # new to this user, so it is the newest of theirs
        row.last_success_at = None
    row.username = username
    row.role = role
    row.p256dh = clean.p256dh
    row.auth = clean.auth
    row.user_agent = user_agent


def subscribe(
    session: Session,
    *,
    username: str,
    role: str,
    clean: push.CleanSubscription,
    user_agent: str,
    now: datetime | None = None,
) -> None:
    """Store or update the subscription for `username`, then drop that user's oldest beyond the limit."""
    moment = now or datetime.now(UTC)
    existing = _find(session, clean.endpoint)
    if existing is None:
        row = PushSubscription(
            username=username,
            role=role,
            endpoint=clean.endpoint,
            p256dh=clean.p256dh,
            auth=clean.auth,
            user_agent=user_agent,
            created_at=moment,
        )
        try:
            with session.begin_nested():
                session.add(row)
        except IntegrityError:
            # Another request registered the same endpoint between the read and the insert.
            existing = _find(session, clean.endpoint)
            if existing is None:
                raise
    if existing is not None:
        _assign(existing, username=username, role=role, clean=clean, user_agent=user_agent, now=moment)
    session.flush()
    _trim(session, username)


def _trim(session: Session, username: str) -> None:
    """Delete the user's subscriptions beyond the newest `MAX_PER_USER`."""
    ids = list(
        session.execute(
            select(PushSubscription.id)
            .where(PushSubscription.username == username)
            .order_by(PushSubscription.created_at.desc(), PushSubscription.id)
        ).scalars()
    )
    surplus = ids[push.MAX_PER_USER :]
    if surplus:
        session.execute(delete(PushSubscription).where(PushSubscription.id.in_(surplus)))


def unsubscribe(session: Session, *, username: str, endpoint: str) -> None:
    """Delete the caller's subscription for `endpoint`, if there is one. Others' are never touched."""
    session.execute(
        delete(PushSubscription).where(
            PushSubscription.endpoint == endpoint, PushSubscription.username == username
        )
    )
