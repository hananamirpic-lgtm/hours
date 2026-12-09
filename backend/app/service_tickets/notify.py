"""The e-mail that tells staff about a new ticket (task 30.27, Requirement 32).

Three small parts, none of which touches the database:

* **The notice.** `NewTicketNotice` is a plain frozen dataclass with everything the message needs, read
  inside the request before the ticket is committed. No ORM object, session or request crosses to the
  thread that sends. It has no field for the resident's phone number or name, so the message cannot carry
  them.
* **The text.** `render` is pure: a subject and a plain-text body, Hebrew with one English line. The subject
  holds only fixed words and the ticket number. The description is cut to 500 characters and control
  characters are removed from every value, so a value cannot add a line to the layout.
* **The sender.** `deliver` builds the message and hands it to a `MailTransport` (the seam tests replace;
  `SmtpTransport` is the real one, on the standard library's `smtplib`). One attempt plus one retry, 10 s
  socket timeout. Every failure is logged with the ticket number and the exception class only (an SMTP
  error text can contain an address) and swallowed: it never raises, so it can never fail a request.

SMTP: host, port and sender are the `smtp_*` values of `app.core.config`, like the Hours mail. When
`SERVICE_SMTP_USERNAME` is set the connection is upgraded with STARTTLS and logged in (Amazon SES, port
587); when it is empty the message is sent plain (the local MailHog). Credentials are never logged.

Header injection: a recipient and the sender must match the narrow address grammar of
`grammars.normalize_notify_email`, which has no space, quote, comma, semicolon, angle bracket or control
character; an address that does not is dropped. No user-supplied text reaches a header: the subject is built
from fixed words and an integer. `EmailMessage` with the default policy also refuses a header value that
holds a line break.

Telegram (task 30.31): the same notice, and the same `notify_mode`, also goes to up to three Telegram chats
through `deliver_telegram` and a `TelegramTransport` (the real one is `UrllibTelegramTransport`:
standard-library `urllib`, HTTPS to `api.telegram.org`, 10 s timeout, no redirect followed). One attempt
plus one retry per chat, each chat independent. The bot token is part of the request URL, so the URL, the
token, a chat id and the text are never logged; a failure logs the ticket number and the exception class
name only.

Browser push (task 30.32): the same notice, under the same mode, also goes to the staff's browser push
subscriptions. The sender is in `app.service_tickets.push`; this module only calls it from
`send_with_app_settings` when `notice.push` is set.

This module imports nothing from the Hours services (`app.services.email` included): the import-boundary test
forbids it. It reads `app.core.config` only to build the real transport.
"""

from __future__ import annotations

import json
import logging
import re
import smtplib
import ssl
import time
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Protocol

from app.core.config import Settings, get_settings
from app.service_tickets import push
from app.service_tickets.grammars import normalize_notify_email

logger = logging.getLogger(__name__)

#: The description is cut to this many characters (then an ellipsis).
DESCRIPTION_MAX_CHARS = 500
#: Socket timeout of every SMTP operation, in seconds.
SMTP_TIMEOUT_SECONDS = 10
#: One attempt plus one retry.
MAX_ATTEMPTS = 2
#: Pause before the retry, in seconds. The send runs in a background task, so it delays no response.
RETRY_DELAY_SECONDS = 1.0

#: The two modes of the setting: every new ticket, or only an urgent one.
MODE_ALL = "all"
MODE_URGENT = "urgent"


@dataclass(frozen=True, slots=True)
class NewTicketNotice:
    """Everything the new-ticket e-mail shows, as plain values. `link` is the ticket's address in the staff
    application, or `None` when the application has no public URL configured (then no link is shown)."""

    ticket_number: int
    urgent: bool
    city: str
    apartment: str
    category_he: str
    category_en: str
    description: str
    recipients: tuple[str, ...]
    link: str | None = None
    #: The Telegram chats of the same message (task 30.31); empty when none is set. Chat ids are secrets
    #: of the staff setup: they are never logged.
    telegram_chat_ids: tuple[str, ...] = ()
    #: True when at least one browser push subscription exists (task 30.32), so the push is to be sent. The
    #: subscriptions themselves are read by the sender, in its own session, never carried here.
    push: bool = False


class MailTransport(Protocol):
    """The one operation the sender needs: send one message to the given recipients, or raise."""

    def send(self, message: EmailMessage, recipients: Sequence[str]) -> None: ...


#: What the ticket route queues: a callable that takes the notice and never raises.
NoticeSender = Callable[[NewTicketNotice], None]


@dataclass(frozen=True, slots=True)
class SmtpSettings:
    """The SMTP values of the relay. `username` empty means plain SMTP without login."""

    host: str
    port: int
    from_address: str
    username: str = ""
    password: str = field(default="", repr=False)

    @classmethod
    def from_settings(cls, settings: Settings) -> SmtpSettings:
        return cls(
            host=settings.smtp_host,
            port=settings.smtp_port,
            from_address=settings.smtp_from_address,
            username=(settings.service_smtp_username or "").strip(),
            password=settings.service_smtp_password.get_secret_value(),
        )


class SmtpTransport:
    """The real transport: `smtplib` against the configured relay, one connection per message."""

    def __init__(self, settings: SmtpSettings, timeout: float = SMTP_TIMEOUT_SECONDS) -> None:
        self._settings = settings
        self._timeout = timeout

    def send(self, message: EmailMessage, recipients: Sequence[str]) -> None:
        settings = self._settings
        with smtplib.SMTP(settings.host, settings.port, timeout=self._timeout) as smtp:
            if settings.username:
                smtp.starttls(context=ssl.create_default_context())
                smtp.login(settings.username, settings.password)
            smtp.send_message(message, to_addrs=list(recipients))


# --- decisions and text --------------------------------------------------------------------------------


def should_notify(
    recipients: Sequence[str],
    mode: str,
    urgent: bool,
    telegram_chat_ids: Sequence[str] = (),
    push: bool = False,
) -> bool:
    """True when at least one address, Telegram chat or push subscription is set and the mode asks for this
    ticket: `all`, or `urgent` for an urgent ticket. Any other mode value counts as `all`, the default. The
    mode is shared by the e-mail, the Telegram message and the browser push."""
    if not recipients and not telegram_chat_ids and not push:
        return False
    return urgent if mode == MODE_URGENT else True


def ticket_link(base_url: str, ticket_number: int) -> str:
    """The address of a ticket in the staff application: `<base>/tickets/list/<n>`."""
    return f"{base_url.rstrip('/')}/tickets/list/{ticket_number}"


def _single_line(value: str) -> str:
    """The value on one line: every run of whitespace and control characters becomes one space."""
    return " ".join("".join(ch if ch.isprintable() else " " for ch in value).split())


def _multi_line(value: str) -> str:
    """The value with line breaks kept (as `\\n`) and every other control character removed."""
    unified = value.replace("\r\n", "\n").replace("\r", "\n")
    return "".join(ch for ch in unified if ch == "\n" or ch.isprintable()).strip()


def cut_description(value: str, limit: int = DESCRIPTION_MAX_CHARS) -> str:
    """The description without control characters, cut to `limit` characters, with `...` when it was cut."""
    text = _multi_line(value)
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "\u2026"


def render(notice: NewTicketNotice) -> tuple[str, str]:
    """The subject and the plain-text body: Hebrew, then one English line. Pure.

    The subject has only fixed words and the ticket number. The body has the ticket number, an urgent
    marker, the settlement or city, the apartment, the category and the description, and the link when
    there is one. Nothing about the resident but where the fault is.
    """
    number = notice.ticket_number
    city = _single_line(notice.city)
    apartment = _single_line(notice.apartment)
    category_he = _single_line(notice.category_he)
    category_en = _single_line(notice.category_en)
    urgent_he = "דחוף" if notice.urgent else "רגיל"
    prefix = "[דחוף / URGENT] " if notice.urgent else ""
    subject = f"{prefix}קריאת שירות חדשה {number} / New service ticket {number}"
    lines = [
        f"התקבלה קריאת שירות חדשה מס' {number}",
        f"דחיפות: {urgent_he}",
        f"ישוב: {city}",
        f"דירה: {apartment}",
        f"קטגוריה: {category_he}",
        "תיאור:",
        cut_description(notice.description),
    ]
    if notice.link:
        lines += ["", f"קישור לקריאה: {_single_line(notice.link)}"]
    english_urgent = " (URGENT)" if notice.urgent else ""
    lines += [
        "",
        f"New service ticket {number}{english_urgent}: {category_en}, {city}, apartment {apartment}.",
    ]
    return subject, "\n".join(lines) + "\n"


def build_message(notice: NewTicketNotice, from_address: str) -> tuple[EmailMessage, list[str]] | None:
    """The message and its valid recipients, or `None` when the sender or every recipient is not a valid
    address. An invalid recipient is dropped; an invalid sender means nothing is sent."""
    sender = normalize_notify_email(from_address)
    recipients = [a for a in (normalize_notify_email(r) for r in notice.recipients) if a is not None]
    if sender is None or not recipients:
        return None
    subject, body = render(notice)
    message = EmailMessage()
    message["From"] = sender
    message["To"] = ", ".join(recipients)
    message["Subject"] = subject
    message.set_content(body)
    return message, recipients


# --- sending -------------------------------------------------------------------------------------------


def deliver(
    notice: NewTicketNotice,
    *,
    from_address: str,
    transport: MailTransport,
    sleep: Callable[[float], None] = time.sleep,
    attempts: int = MAX_ATTEMPTS,
) -> bool:
    """Send the notice: one attempt and one retry. True when a send worked; never raises.

    A failure is logged with the ticket number and the exception class only, never an address, the
    description or a credential, and the ticket is untouched (it was committed before this ran).
    """
    try:
        built = build_message(notice, from_address)
    except Exception as error:  # noqa: BLE001 - nothing here may fail a request
        logger.warning(
            "new-ticket e-mail not built ticket=%s error=%s", notice.ticket_number, type(error).__name__
        )
        return False
    if built is None:
        logger.warning(
            "new-ticket e-mail skipped, no valid sender or recipient ticket=%s", notice.ticket_number
        )
        return False
    message, recipients = built
    for attempt in range(1, attempts + 1):
        try:
            transport.send(message, recipients)
        except Exception as error:  # noqa: BLE001 - every failure is retried once, then swallowed
            logger.warning(
                "new-ticket e-mail attempt %d/%d failed ticket=%s error=%s",
                attempt,
                attempts,
                notice.ticket_number,
                type(error).__name__,
            )
            if attempt < attempts:
                try:
                    sleep(RETRY_DELAY_SECONDS)
                except Exception:  # noqa: BLE001
                    return False
            continue
        return True
    logger.warning("new-ticket e-mail not sent ticket=%s", notice.ticket_number)
    return False


# --- Telegram (task 30.31) -----------------------------------------------------------------------------

#: The only host the bot token is ever sent to, over HTTPS.
TELEGRAM_API_HOST = "api.telegram.org"
#: Socket timeout of one Telegram request, in seconds.
TELEGRAM_TIMEOUT_SECONDS = 10
#: Telegram's limit for one text message is 4096 characters; the message here is far shorter (the
#: description is cut to 500), this is the guard.
TELEGRAM_TEXT_MAX_CHARS = 4000

# A bot token is `<digits>:<letters, digits, _ or ->`. Anything else (a space, a slash, a line break, `?`)
# is refused before it can become part of the request path.
_TELEGRAM_TOKEN = re.compile(r"[0-9]{1,20}:[A-Za-z0-9_-]{10,100}")


class TelegramTransport(Protocol):
    """The one operation the Telegram sender needs: send `text` to one chat, or raise. The token is held by
    the transport, never passed through the code that logs."""

    def send(self, chat_id: str, text: str) -> None: ...


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: the token must only ever go to `api.telegram.org`. A redirect answer is
    raised as an `HTTPError`."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]  # noqa: ANN001, ANN201, E501
        return None


def is_valid_telegram_token(token: str) -> bool:
    """True when the token has the shape of a bot token, so it is safe to put in the request path."""
    return _TELEGRAM_TOKEN.fullmatch(token) is not None


class UrllibTelegramTransport:
    """The real transport: an HTTPS POST of JSON to `https://api.telegram.org/bot<token>/sendMessage`
    with the standard library. The URL holds the token, so it is built here and never stored in a log
    record, an exception message that is logged, or a response."""

    def __init__(self, token: str, timeout: float = TELEGRAM_TIMEOUT_SECONDS) -> None:
        self._token = token
        self._timeout = timeout

    def __repr__(self) -> str:
        return "UrllibTelegramTransport()"

    def send(self, chat_id: str, text: str) -> None:
        url = f"https://{TELEGRAM_API_HOST}/bot{self._token}/sendMessage"
        payload = json.dumps(
            {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}, ensure_ascii=False
        ).encode("utf-8")
        request = urllib.request.Request(  # noqa: S310 - the scheme and host are fixed above
            url,
            data=payload,
            method="POST",
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
        opener = urllib.request.build_opener(_NoRedirect)
        with opener.open(request, timeout=self._timeout) as response:
            response.read(1024)  # a non-2xx answer has already raised `HTTPError`


def render_telegram(notice: NewTicketNotice) -> str:
    """The plain text of the Telegram message: the body of the e-mail (Hebrew, then one English line),
    with the urgent marker first. No phone number or name: the notice has no field for them."""
    _subject, body = render(notice)
    text = f"[דחוף / URGENT]\n{body}" if notice.urgent else body
    return text[:TELEGRAM_TEXT_MAX_CHARS]


def deliver_telegram(
    notice: NewTicketNotice,
    *,
    transport: TelegramTransport,
    sleep: Callable[[float], None] = time.sleep,
    attempts: int = MAX_ATTEMPTS,
) -> int:
    """Send the message to every chat of the notice and return how many chats got it. Never raises.

    Each chat is independent: one attempt and one retry, and a chat that keeps failing does not stop the
    next one. A failure is logged with the ticket number and the exception class only: the request URL
    holds the bot token, and an exception text (urllib's included) can hold the URL, a chat id or the
    answer of the server, so neither the text of an exception, nor the URL, nor a chat id, nor the message
    is ever logged.
    """
    try:
        text = render_telegram(notice)
    except Exception as error:  # noqa: BLE001 - nothing here may fail a request
        logger.warning(
            "new-ticket telegram not built ticket=%s error=%s", notice.ticket_number, type(error).__name__
        )
        return 0
    delivered = 0
    for chat_id in notice.telegram_chat_ids:
        for attempt in range(1, attempts + 1):
            try:
                transport.send(chat_id, text)
            except Exception as error:  # noqa: BLE001 - retried once, then swallowed
                logger.warning(
                    "new-ticket telegram attempt %d/%d failed ticket=%s error=%s",
                    attempt,
                    attempts,
                    notice.ticket_number,
                    type(error).__name__,
                )
                if attempt < attempts:
                    try:
                        sleep(RETRY_DELAY_SECONDS)
                    except Exception:  # noqa: BLE001
                        break
                continue
            delivered += 1
            break
        else:
            logger.warning("new-ticket telegram not sent ticket=%s", notice.ticket_number)
    return delivered


def _send_email_with_app_settings(notice: NewTicketNotice) -> None:
    try:
        smtp = SmtpSettings.from_settings(get_settings())
        deliver(notice, from_address=smtp.from_address, transport=SmtpTransport(smtp))
    except Exception as error:  # noqa: BLE001 - the settings could not be read; nothing may fail a request
        logger.warning(
            "new-ticket e-mail not sent ticket=%s error=%s", notice.ticket_number, type(error).__name__
        )


def _send_telegram_with_app_settings(notice: NewTicketNotice) -> None:
    try:
        token = get_settings().service_telegram_bot_token.get_secret_value().strip()
        if not token:
            logger.warning("new-ticket telegram skipped, no bot token set ticket=%s", notice.ticket_number)
            return
        if not is_valid_telegram_token(token):
            logger.warning("new-ticket telegram skipped, bot token malformed ticket=%s", notice.ticket_number)
            return
        deliver_telegram(notice, transport=UrllibTelegramTransport(token))
    except Exception as error:  # noqa: BLE001 - nothing may fail a request, and nothing may be echoed
        logger.warning(
            "new-ticket telegram not sent ticket=%s error=%s", notice.ticket_number, type(error).__name__
        )


def send_with_app_settings(notice: NewTicketNotice) -> None:
    """The sender the application uses, on the background thread: the e-mail when an address is set, then
    the Telegram message when a chat is set, then the browser push when a subscription exists. The three are
    independent, and the settings (SMTP values, bot token, VAPID keys) are read now from `app.core.config`.
    Never raises."""
    if notice.recipients:
        _send_email_with_app_settings(notice)
    if notice.telegram_chat_ids:
        _send_telegram_with_app_settings(notice)
    if notice.push:
        push.send_push_with_app_settings(notice)
