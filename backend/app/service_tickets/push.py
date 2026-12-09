"""Browser push for new tickets (task 30.32, Requirement 32).

Staff who turn on browser alerts register a push subscription (`svc_push_subscriptions`). When a resident
submits a ticket, the server sends one encrypted push to every subscription, under the same `notify_mode` as
the e-mail and the Telegram message. This module holds the parts that need no request:

* **Configuration.** `PushConfig.from_settings` is `None` (push off) unless the VAPID private key, the public
  key and a valid subject (`mailto:` or `https:`) are all set, the public key has the shape a browser needs
  (65 bytes, uncompressed point) and it belongs to the private key. The private key is a `SecretStr`: it is
  read only to sign, and is never logged or returned.
* **Subscription validation.** The server will POST to a stored endpoint, so an endpoint is accepted only when
  it is an `https` URL on port 443 (or none) with no user information, no fragment, no control character,
  whose host is a DNS name that equals or ends with one of the known push services (`ALLOWED_HOST_SUFFIXES`).
  An IP literal is refused (the suffix rule already refuses it; the check is stated so it holds if the list
  ever grows). The keys must be unpadded base64url of the right size: `p256dh` 65 bytes starting with 0x04,
  `auth` 16 bytes. Every field has a length limit.
* **The message.** `build_payload` makes the small JSON the service worker shows: `title`, `body`, `url`
  (a path in the staff application), `tag` (one per ticket) and `urgent`. It has no phone number and no name:
  the notice has no field for them.
* **The sender.** `deliver_push` reads the subscriptions in its own short database session (no ORM object
  crosses into the transport), sends to each one independently (TTL one hour, urgency high for an urgent
  ticket), deletes a subscription the push service answers 404 or 410 for, and records `last_success_at` for
  the ones that were accepted. `WebPushTransport` is the real transport on `pywebpush`; tests replace it. A
  failure is logged with the ticket number and the exception class name only, never the endpoint, a key or the
  payload (an exception text can hold the endpoint), and is swallowed: it never raises, so it can never fail a
  request.

This module imports nothing from the Hours services: the import-boundary test forbids it. `notify` imports it,
not the other way round.
"""

from __future__ import annotations

import base64
import binascii
import ipaddress
import json
import logging
import re
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Protocol
from urllib.parse import urlsplit

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.service_tickets.error_codes import CODE_INVALID_PUSH_SUBSCRIPTION
from app.service_tickets.models import PushSubscription

if TYPE_CHECKING:
    from app.service_tickets.notify import NewTicketNotice

logger = logging.getLogger(__name__)

#: The push services a subscription may point to. A host is accepted when it equals one of these or ends with
#: `.` and one of these.
ALLOWED_HOST_SUFFIXES: tuple[str, ...] = (
    "fcm.googleapis.com",
    "updates.push.services.mozilla.com",
    "web.push.apple.com",
    "push.apple.com",
    "notify.windows.com",
)

#: At most this many subscriptions per staff member; registering one more drops the oldest.
MAX_PER_USER = 10
#: Field limits, also the check constraints of the table.
ENDPOINT_MAX_CHARS = 512
P256DH_MAX_CHARS = 128
AUTH_MAX_CHARS = 64
USER_AGENT_MAX_CHARS = 200
#: Decoded sizes of the two keys (a P-256 point in uncompressed form, and the 16-byte auth secret).
P256DH_BYTES = 65
AUTH_BYTES = 16
#: How long a push service keeps an undelivered message, in seconds.
TTL_SECONDS = 3600
#: Socket timeout of one push request, in seconds.
TIMEOUT_SECONDS = 10
#: The most subscriptions one ticket is sent to (a guard; the per-user limit keeps real use far below it).
MAX_TARGETS = 200
#: Text limits of the message.
TITLE_MAX_CHARS = 120
BODY_MAX_CHARS = 200
SUBJECT_MAX_CHARS = 200

_B64URL = re.compile(r"[A-Za-z0-9_-]+")
_DNS_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+")
_MAILTO = re.compile(r"mailto:[A-Za-z0-9._%+'-]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,}")


# --- errors --------------------------------------------------------------------------------------------


class PushError(Exception):
    """A refusal of a push endpoint: `code` is the package's error code, `fields` the failing fields."""

    def __init__(self, code: str, fields: dict[str, str] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.fields = fields


class SubscriptionGone(Exception):  # noqa: N818 - a signal, not an error
    """The push service said the subscription no longer exists (HTTP 404 or 410): delete it."""


# --- configuration -------------------------------------------------------------------------------------


def _b64url_decode(value: str) -> bytes | None:
    """The bytes of an unpadded base64url string, or `None` when it is not one."""
    if not _B64URL.fullmatch(value) or len(value) % 4 == 1:
        return None
    try:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (binascii.Error, ValueError):
        return None


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def is_valid_subject(value: str) -> bool:
    """A `mailto:` address or an `https:` URL, on one printable line, at most 200 characters."""
    if not value or len(value) > SUBJECT_MAX_CHARS or any(ord(c) <= 0x20 or ord(c) >= 0x7F for c in value):
        return False
    if value.startswith("mailto:"):
        return _MAILTO.fullmatch(value) is not None
    try:
        parts = urlsplit(value)
    except ValueError:
        return False
    return parts.scheme == "https" and bool(parts.hostname) and parts.username is None


def is_valid_public_key(value: str) -> bool:
    """The `applicationServerKey` shape: base64url of an uncompressed P-256 point (65 bytes, first 0x04)."""
    raw = _b64url_decode(value)
    return raw is not None and len(raw) == P256DH_BYTES and raw[0] == 0x04


@dataclass(frozen=True, slots=True)
class PushConfig:
    """The VAPID identity of this server. `private_key` is a secret: it is hidden from `repr`."""

    private_key: str = field(repr=False)
    public_key: str
    subject: str

    @classmethod
    def from_settings(cls, settings: Settings) -> PushConfig | None:
        """The configuration, or `None` while push is off: a key or the subject is empty or malformed, or the
        public key is not the private key's. Never raises, never logs a value."""
        try:
            private = settings.service_vapid_private_key.get_secret_value().strip()
            public = (settings.service_vapid_public_key or "").strip()
            subject = (settings.service_vapid_subject or "").strip()
            if not private or not public:
                return None
            if not is_valid_subject(subject) or not is_valid_public_key(public):
                return None
            if derive_public_key(private) != public:
                return None
            return cls(private_key=private, public_key=public, subject=subject)
        except Exception:  # noqa: BLE001 - a bad value means push is off, not a failing request
            return None


def _vapid_from_string(private_key: str) -> Any:
    from py_vapid import Vapid

    return Vapid.from_string(private_key=private_key)


def derive_public_key(private_key: str) -> str | None:
    """The base64url public key (the `applicationServerKey`) of a private key in the format the setting
    holds, or `None` when the private key cannot be read."""
    try:
        from cryptography.hazmat.primitives import serialization

        vapid = _vapid_from_string(private_key)
        raw = vapid.public_key.public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        return b64url_encode(raw)
    except Exception:  # noqa: BLE001 - the caller treats this as "keys do not match"
        return None


def generate_vapid_keys() -> tuple[str, str]:
    """A new VAPID key pair as `(private_key, public_key)`.

    Made with `cryptography` directly (the library `py_vapid` uses), so `py_vapid` reads the pair back in
    `derive_public_key`. The private key is the 32-byte secret as unpadded base64url (letters, digits, `-` and
    `_`, so a shell and `docker compose` read it unchanged), the format `SERVICE_VAPID_PRIVATE_KEY` expects.
    The public key is the unpadded base64url uncompressed point a browser needs as `applicationServerKey`.
    """
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    secret = key.private_numbers().private_value.to_bytes(32, "big")
    public = key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return b64url_encode(secret), b64url_encode(public)


# --- subscription validation ---------------------------------------------------------------------------


def check_endpoint(value: object) -> str | None:
    """The endpoint when the server may POST to it, else `None` (SSRF defence, see the module doc)."""
    if not isinstance(value, str) or not 1 <= len(value) <= ENDPOINT_MAX_CHARS:
        return None
    if any(ord(c) <= 0x20 or ord(c) >= 0x7F or c == "\\" for c in value):
        return None
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme != "https" or parts.fragment or "#" in value:
        return None
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return None
    if port not in (None, 443):
        return None
    host = parts.hostname
    if not host or not _DNS_NAME.fullmatch(host):
        return None
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return None
    if not any(host == suffix or host.endswith("." + suffix) for suffix in ALLOWED_HOST_SUFFIXES):
        return None
    return value


def _check_key(value: object, size: int, max_chars: int) -> str | None:
    if not isinstance(value, str) or not 1 <= len(value) <= max_chars:
        return None
    raw = _b64url_decode(value)
    return value if raw is not None and len(raw) == size else None


@dataclass(frozen=True, slots=True)
class CleanSubscription:
    endpoint: str
    p256dh: str = field(repr=False)
    auth: str = field(repr=False)


def validate_subscription(endpoint: object, keys: object) -> CleanSubscription:
    """The validated subscription, or `PushError` `invalid_push_subscription` with `fields` naming the
    failing parts (`endpoint`, `keys`). Nothing of the value is in the error."""
    problems: dict[str, str] = {}
    clean_endpoint = check_endpoint(endpoint)
    if clean_endpoint is None:
        problems["endpoint"] = CODE_INVALID_PUSH_SUBSCRIPTION
    p256dh = auth = None
    if isinstance(keys, dict) and set(keys) == {"p256dh", "auth"}:
        p256dh = _check_key(keys["p256dh"], P256DH_BYTES, P256DH_MAX_CHARS)
        auth = _check_key(keys["auth"], AUTH_BYTES, AUTH_MAX_CHARS)
        if p256dh is not None and (_b64url_decode(p256dh) or b"\x00")[0] != 0x04:
            p256dh = None
    if p256dh is None or auth is None:
        problems["keys"] = CODE_INVALID_PUSH_SUBSCRIPTION
    if problems or clean_endpoint is None or p256dh is None or auth is None:
        raise PushError(CODE_INVALID_PUSH_SUBSCRIPTION, problems)
    return CleanSubscription(endpoint=clean_endpoint, p256dh=p256dh, auth=auth)


def clean_user_agent(value: str | None) -> str:
    """The browser's `User-Agent` on one line, control characters removed, cut to 200 characters."""
    if not value:
        return ""
    printable = "".join(c if c.isprintable() else " " for c in value)
    return " ".join(printable.split())[:USER_AGENT_MAX_CHARS]


# --- the message ---------------------------------------------------------------------------------------


def _one_line(value: str, limit: int) -> str:
    text = " ".join("".join(c if c.isprintable() else " " for c in value).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "\u2026"


def build_payload(notice: NewTicketNotice) -> str:
    """The JSON the service worker shows: `{title, body, url, tag, urgent}`.

    The title has the ticket number and an urgent marker; the body has the category, the settlement or city
    and the apartment. `url` is a path in the staff application (`/tickets/list/<n>`), `tag` is one per ticket
    so a second push for it replaces the first. No phone number and no name: the notice has no field for them.
    """
    number = notice.ticket_number
    prefix = "[דחוף / URGENT] " if notice.urgent else ""
    title = f"{prefix}קריאת שירות חדשה {number} / New service ticket {number}"
    parts = [_one_line(p, 80) for p in (notice.category_he, notice.city, notice.apartment) if p]
    payload = {
        "title": _one_line(title, TITLE_MAX_CHARS),
        "body": _one_line(" · ".join(parts), BODY_MAX_CHARS),
        "url": f"/tickets/list/{number}",
        "tag": f"ticket-{number}",
        "urgent": bool(notice.urgent),
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


# --- transport -----------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PushTarget:
    """A subscription as the sender needs it: plain values, no ORM object. Secrets are hidden from `repr`."""

    id: uuid.UUID
    endpoint: str = field(repr=False)
    p256dh: str = field(repr=False)
    auth: str = field(repr=False)


class PushTransport(Protocol):
    """The one operation the sender needs: send `payload` to one subscription, raise `SubscriptionGone` when
    the push service says it is gone, and raise anything else on another failure."""

    def send(self, target: PushTarget, payload: str, *, urgent: bool) -> None: ...


class WebPushTransport:
    """The real transport, on `pywebpush`: one encrypted POST per subscription, VAPID-signed, TTL one hour,
    10 s timeout, redirects never followed (a redirect answer is a failure)."""

    def __init__(self, config: PushConfig, timeout: float = TIMEOUT_SECONDS) -> None:
        self._config = config
        self._timeout = timeout

    def __repr__(self) -> str:
        return "WebPushTransport()"

    def send(self, target: PushTarget, payload: str, *, urgent: bool) -> None:
        import requests
        from pywebpush import WebPushException, webpush

        class _NoRedirectSession(requests.Session):
            def request(self, method, url, **kwargs):  # type: ignore[no-untyped-def]  # noqa: ANN001, ANN201
                kwargs["allow_redirects"] = False
                return super().request(method, url, **kwargs)

        session = _NoRedirectSession()
        try:
            webpush(
                subscription_info={
                    "endpoint": target.endpoint,
                    "keys": {"p256dh": target.p256dh, "auth": target.auth},
                },
                data=payload,
                vapid_private_key=_vapid_from_string(self._config.private_key),
                vapid_claims={"sub": self._config.subject},
                ttl=TTL_SECONDS,
                timeout=self._timeout,
                headers={"Urgency": "high" if urgent else "normal"},
                requests_session=session,
            )
        except WebPushException as error:
            status = getattr(getattr(error, "response", None), "status_code", None)
            if status in (404, 410):
                raise SubscriptionGone from None
            raise
        finally:
            session.close()


# --- sending -------------------------------------------------------------------------------------------


def has_subscriptions(session: Session) -> bool:
    """True when at least one subscription exists (one `SELECT ... LIMIT 1`)."""
    return session.execute(select(PushSubscription.id).limit(1)).first() is not None


def _load_targets(session_factory: Callable[[], Session]) -> list[PushTarget]:
    with session_factory() as session:
        rows = session.execute(
            select(
                PushSubscription.id, PushSubscription.endpoint, PushSubscription.p256dh, PushSubscription.auth
            )
            .order_by(PushSubscription.created_at)
            .limit(MAX_TARGETS)
        ).all()
    return [PushTarget(id=r.id, endpoint=r.endpoint, p256dh=r.p256dh, auth=r.auth) for r in rows]


def _record_outcome(
    session_factory: Callable[[], Session], accepted: Sequence[uuid.UUID], gone: Sequence[uuid.UUID]
) -> None:
    with session_factory() as session:
        if gone:
            session.execute(delete(PushSubscription).where(PushSubscription.id.in_(list(gone))))
        if accepted:
            session.execute(
                update(PushSubscription)
                .where(PushSubscription.id.in_(list(accepted)))
                .values(last_success_at=datetime.now(UTC))
            )
        session.commit()


def deliver_push(
    notice: NewTicketNotice,
    *,
    config: PushConfig | None,
    session_factory: Callable[[], Session],
    transport: PushTransport,
) -> int:
    """Send the notice to every subscription and return how many accepted it. Never raises.

    Each subscription is independent: one that fails does not stop the next. A 404 or 410 deletes the
    subscription. Failures are logged with the ticket number and the exception class name only.
    """
    if config is None:
        logger.warning("new-ticket push skipped, push is not configured ticket=%s", notice.ticket_number)
        return 0
    try:
        targets = _load_targets(session_factory)
        payload = build_payload(notice)
    except Exception as error:  # noqa: BLE001 - nothing here may fail a request
        logger.warning(
            "new-ticket push not prepared ticket=%s error=%s", notice.ticket_number, type(error).__name__
        )
        return 0
    accepted: list[uuid.UUID] = []
    gone: list[uuid.UUID] = []
    for target in targets:
        try:
            transport.send(target, payload, urgent=notice.urgent)
        except SubscriptionGone:
            gone.append(target.id)
        except Exception as error:  # noqa: BLE001 - one failing subscription never blocks the others
            logger.warning(
                "new-ticket push failed ticket=%s error=%s", notice.ticket_number, type(error).__name__
            )
        else:
            accepted.append(target.id)
    if accepted or gone:
        try:
            _record_outcome(session_factory, accepted, gone)
        except Exception as error:  # noqa: BLE001
            logger.warning(
                "new-ticket push outcome not stored ticket=%s error=%s",
                notice.ticket_number,
                type(error).__name__,
            )
    if gone:
        logger.info(
            "new-ticket push removed %d expired subscription(s) ticket=%s", len(gone), notice.ticket_number
        )
    return len(accepted)


def send_push_with_app_settings(notice: NewTicketNotice) -> None:
    """The sender the application uses, on the background thread: the VAPID settings are read now, the
    subscriptions are read in a session of its own. Never raises."""
    try:
        from app.db.session import get_session_factory

        config = PushConfig.from_settings(get_settings())
        if config is None:
            logger.warning("new-ticket push skipped, push is not configured ticket=%s", notice.ticket_number)
            return
        deliver_push(
            notice, config=config, session_factory=get_session_factory(), transport=WebPushTransport(config)
        )
    except Exception as error:  # noqa: BLE001 - nothing may fail a request, and nothing may be echoed
        logger.warning(
            "new-ticket push not sent ticket=%s error=%s", notice.ticket_number, type(error).__name__
        )
