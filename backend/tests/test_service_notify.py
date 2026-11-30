"""The new-ticket e-mail: the address grammar, the text, the sender and the SMTP transport (task 30.27, R32).

Nothing here opens a socket. The sender is driven through a fake `MailTransport`, and `SmtpTransport`
through a fake `smtplib.SMTP` that records the calls it receives.
"""

from __future__ import annotations

import logging
import smtplib
from collections.abc import Sequence
from dataclasses import replace
from email.message import EmailMessage
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr

from app.service_tickets import notify
from app.service_tickets.grammars import normalize_notify_email

ADDRESS = "staff@example.com"
SECRET_PASSWORD = "p4ss-w0rd-that-must-not-leak"


def make_notice(**overrides: Any) -> notify.NewTicketNotice:
    fields: dict[str, Any] = {
        "ticket_number": 12345,
        "urgent": False,
        "city": "Haifa",
        "apartment": "12",
        "category_he": "אינסטלציה",
        "category_en": "Plumbing",
        "description": "The kitchen tap leaks.",
        "recipients": (ADDRESS,),
    }
    fields.update(overrides)
    return notify.NewTicketNotice(**fields)


class FakeTransport:
    """Records each message; the first `fail_times` sends raise."""

    def __init__(self, fail_times: int = 0) -> None:
        self.fail_times = fail_times
        self.calls: list[tuple[EmailMessage, list[str]]] = []

    def send(self, message: EmailMessage, recipients: Sequence[str]) -> None:
        self.calls.append((message, list(recipients)))
        if len(self.calls) <= self.fail_times:
            raise smtplib.SMTPRecipientsRefused({ADDRESS: (554, b"refused for staff@example.com")})


def no_sleep(_seconds: float) -> None:
    return None


# --------------------------------------------------------------------------------- the address grammar


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("staff@example.com", "staff@example.com"),
        ("  Staff.Name+Tag@Mail.Example.COM \n", "staff.name+tag@mail.example.com"),
        ("a_b-c%d@sub-domain.example.co.il", "a_b-c%d@sub-domain.example.co.il"),
        ("x@hours.local", "x@hours.local"),
    ],
)
def test_a_valid_address_is_trimmed_and_lower_cased(raw: str, expected: str) -> None:
    assert normalize_notify_email(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        None,
        5,
        ["a@example.com"],
        "",
        "   ",
        "plain",
        "a@b",  # no top-level label
        "a@b.c",  # top-level label shorter than 2
        "a@@example.com",
        "@example.com",
        "a@.example.com",
        "a@example..com",
        "a..b@example.com",
        ".a@example.com",
        "a.@example.com",
        "a b@example.com",
        "a@exa mple.com",
        "a@example.com,b@example.com",
        "a@example.com;b@example.com",
        "Name <a@example.com>",
        '"a b"@example.com',
        "a@example.com\r\nBcc: evil@example.com",
        "a@example.com\nBcc: evil@example.com",
        "a\x00@example.com",
        "dänä@example.com",
        "a@exämple.com",
        "a@-example.com",
        "a@example-.com",
        "a@example.c0m",
        "a" * 65 + "@example.com",
        "a@" + "b" * 250 + ".com",
    ],
)
def test_anything_else_is_not_an_address(raw: Any) -> None:
    assert normalize_notify_email(raw) is None


# --------------------------------------------------------------------------------- when to send


@pytest.mark.parametrize(
    ("recipients", "mode", "urgent", "expected"),
    [
        ((ADDRESS,), "all", False, True),
        ((ADDRESS,), "all", True, True),
        ((ADDRESS,), "urgent", True, True),
        ((ADDRESS,), "urgent", False, False),
        ((), "all", True, False),
        ((), "urgent", True, False),
        ((ADDRESS,), "something-else", False, True),
    ],
)
def test_should_notify_needs_an_address_and_a_matching_mode(
    recipients: tuple[str, ...], mode: str, urgent: bool, expected: bool
) -> None:
    assert notify.should_notify(recipients, mode, urgent) is expected


# --------------------------------------------------------------------------------- the text


def test_the_text_has_the_ticket_the_place_and_the_description() -> None:
    subject, body = notify.render(make_notice())

    assert "12345" in subject
    assert "URGENT" not in subject
    for expected in ("12345", "Haifa", "12", "אינסטלציה", "Plumbing", "The kitchen tap leaks."):
        assert expected in body
    assert "דחוף" not in subject
    assert "http" not in body  # no link while no public URL is configured


def test_an_urgent_ticket_is_marked_in_the_subject_and_the_body() -> None:
    subject, body = notify.render(make_notice(urgent=True))

    assert subject.startswith("[דחוף / URGENT]")
    assert "(URGENT)" in body
    assert "דחיפות: דחוף" in body


def test_the_text_has_no_field_for_a_phone_number_or_a_name() -> None:
    names = set(notify.NewTicketNotice.__slots__)  # type: ignore[attr-defined]

    assert not {"phone", "full_name", "name", "customer", "customer_id"} & names


def test_the_link_is_shown_only_when_there_is_one() -> None:
    link = notify.ticket_link("https://app.example.com/", 12345)
    _subject, body = notify.render(make_notice(link=link))

    assert link == "https://app.example.com/tickets/list/12345"
    assert link in body


def test_the_description_is_cut_to_500_characters() -> None:
    _subject, body = notify.render(make_notice(description="x" * 501 + "TAIL"))

    assert "x" * 500 + "\u2026" in body
    assert "x" * 501 not in body
    assert "TAIL" not in body


def test_a_description_of_exactly_500_characters_is_kept_whole() -> None:
    assert notify.cut_description("y" * 500) == "y" * 500


def test_control_characters_cannot_add_lines_to_the_layout() -> None:
    notice = make_notice(city="Haifa\r\nBcc: evil@example.com", apartment="1\x00 2", category_en="A\tB")
    subject, body = notify.render(notice)

    assert "\r" not in body and "\x00" not in body
    assert "\n" not in subject and "\r" not in subject
    assert "ישוב: Haifa Bcc: evil@example.com\n" in body  # one line, whatever the city held
    assert "דירה: 1 2\n" in body


# --------------------------------------------------------------------------------- the message


def test_the_message_has_one_to_header_and_the_validated_addresses() -> None:
    built = notify.build_message(
        make_notice(recipients=("A@Example.com", "b@example.com")), "no-reply@hours.local"
    )

    assert built is not None
    message, recipients = built
    assert recipients == ["a@example.com", "b@example.com"]
    assert message["To"] == "a@example.com, b@example.com"
    assert message["From"] == "no-reply@hours.local"
    assert "12345" in str(message["Subject"])
    assert message.get_content_type() == "text/plain"
    assert "The kitchen tap leaks." in message.get_content()


def test_an_address_that_could_inject_a_header_is_dropped() -> None:
    notice = make_notice(
        recipients=("ok@example.com", "evil@example.com\r\nBcc: x@example.com", "a@b.com,c@d.com")
    )

    built = notify.build_message(notice, "no-reply@hours.local")

    assert built is not None
    message, recipients = built
    assert recipients == ["ok@example.com"]
    assert message["Bcc"] is None
    assert "\n" not in str(message["To"])


@pytest.mark.parametrize(
    "sender", ["", "not an address", "a@example.com\r\nBcc: x@example.com", "Hours <a@example.com>"]
)
def test_an_invalid_sender_means_nothing_is_built(sender: str) -> None:
    assert notify.build_message(make_notice(), sender) is None


def test_no_valid_recipient_means_nothing_is_built() -> None:
    assert notify.build_message(make_notice(recipients=("bad", "")), "no-reply@hours.local") is None
    assert notify.build_message(make_notice(recipients=()), "no-reply@hours.local") is None


# --------------------------------------------------------------------------------- deliver


def test_deliver_sends_once_when_the_transport_works() -> None:
    transport = FakeTransport()

    assert notify.deliver(
        make_notice(), from_address="no-reply@hours.local", transport=transport, sleep=no_sleep
    )

    assert len(transport.calls) == 1
    assert transport.calls[0][1] == [ADDRESS]


def test_deliver_retries_once_and_then_succeeds() -> None:
    transport = FakeTransport(fail_times=1)
    pauses: list[float] = []

    sent = notify.deliver(
        make_notice(), from_address="no-reply@hours.local", transport=transport, sleep=pauses.append
    )

    assert sent is True
    assert len(transport.calls) == 2
    assert pauses == [notify.RETRY_DELAY_SECONDS]


def test_deliver_gives_up_after_one_retry_and_never_raises() -> None:
    transport = FakeTransport(fail_times=10)

    sent = notify.deliver(
        make_notice(), from_address="no-reply@hours.local", transport=transport, sleep=no_sleep
    )

    assert sent is False
    assert len(transport.calls) == 2  # one attempt plus one retry, no more


def test_a_failure_is_logged_with_the_ticket_number_only(caplog: pytest.LogCaptureFixture) -> None:
    notice = make_notice(description="Private description of the fault", city="Secret City")

    with caplog.at_level(logging.DEBUG):
        notify.deliver(
            notice,
            from_address="no-reply@hours.local",
            transport=FakeTransport(fail_times=10),
            sleep=no_sleep,
        )

    text = caplog.text
    assert "ticket=12345" in text
    assert "SMTPRecipientsRefused" in text  # the class, not the message
    for secret in (ADDRESS, "staff", "Private description", "Secret City", "refused for"):
        assert secret not in text


def test_a_transport_that_raises_something_odd_is_still_swallowed() -> None:
    class Broken:
        def send(self, message: EmailMessage, recipients: Sequence[str]) -> None:
            raise RuntimeError("boom with staff@example.com")

    assert (
        notify.deliver(make_notice(), from_address="no-reply@hours.local", transport=Broken(), sleep=no_sleep)
        is False
    )


def test_deliver_does_nothing_for_an_invalid_sender() -> None:
    transport = FakeTransport()

    assert notify.deliver(make_notice(), from_address="nope", transport=transport, sleep=no_sleep) is False
    assert transport.calls == []


def test_the_application_sender_swallows_a_settings_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> Any:
        raise RuntimeError("no settings")

    monkeypatch.setattr(notify, "get_settings", broken)

    assert notify.send_with_app_settings(make_notice()) is None


# --------------------------------------------------------------------------------- the SMTP transport


class FakeSmtp:
    """Stands in for `smtplib.SMTP`: records the constructor arguments and every call, in order."""

    instances: list[FakeSmtp] = []

    def __init__(self, host: str, port: int, timeout: float | None = None) -> None:
        self.args = (host, port, timeout)
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        FakeSmtp.instances.append(self)

    def __enter__(self) -> FakeSmtp:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.calls.append(("quit", ()))

    def starttls(self, context: Any = None) -> None:
        self.calls.append(("starttls", (context is not None,)))

    def login(self, username: str, password: str) -> None:
        self.calls.append(("login", (username, password)))

    def send_message(self, message: EmailMessage, to_addrs: list[str] | None = None) -> None:
        self.calls.append(("send_message", (str(message["To"]), tuple(to_addrs or ()))))


@pytest.fixture
def fake_smtp(monkeypatch: pytest.MonkeyPatch) -> type[FakeSmtp]:
    FakeSmtp.instances = []
    monkeypatch.setattr(notify.smtplib, "SMTP", FakeSmtp)
    return FakeSmtp


def _message() -> EmailMessage:
    built = notify.build_message(make_notice(), "no-reply@hours.local")
    assert built is not None
    return built[0]


def test_with_a_username_the_connection_uses_starttls_then_login_then_send(fake_smtp: type[FakeSmtp]) -> None:
    settings = notify.SmtpSettings(
        "email-smtp.example.com", 587, "no-reply@hours.local", "AKIAUSER", SECRET_PASSWORD
    )

    notify.SmtpTransport(settings).send(_message(), [ADDRESS])

    (smtp,) = fake_smtp.instances
    assert smtp.args == ("email-smtp.example.com", 587, 10)  # the 10 second socket timeout
    assert [name for name, _ in smtp.calls] == ["starttls", "login", "send_message", "quit"]
    assert dict(smtp.calls)["starttls"] == (True,)  # with a TLS context
    assert dict(smtp.calls)["login"] == ("AKIAUSER", SECRET_PASSWORD)
    assert dict(smtp.calls)["send_message"][1] == (ADDRESS,)


def test_without_a_username_the_message_is_sent_plain(fake_smtp: type[FakeSmtp]) -> None:
    settings = notify.SmtpSettings("mailhog", 1025, "no-reply@hours.local")

    notify.SmtpTransport(settings).send(_message(), [ADDRESS])

    (smtp,) = fake_smtp.instances
    assert smtp.args == ("mailhog", 1025, 10)
    assert [name for name, _ in smtp.calls] == ["send_message", "quit"]


def test_the_settings_come_from_the_application_settings_and_hide_the_password() -> None:
    app_settings = SimpleNamespace(
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_from_address="no-reply@hours.local",
        service_smtp_username="  AKIAUSER ",
        service_smtp_password=SecretStr(SECRET_PASSWORD),
    )

    settings = notify.SmtpSettings.from_settings(app_settings)  # type: ignore[arg-type]

    assert (settings.host, settings.port, settings.username, settings.password) == (
        "smtp.example.com",
        587,
        "AKIAUSER",
        SECRET_PASSWORD,
    )
    assert SECRET_PASSWORD not in repr(settings) and SECRET_PASSWORD not in str(settings)
    assert replace(settings, username="").username == ""
