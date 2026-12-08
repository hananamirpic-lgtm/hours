"""The Telegram message for a new ticket: the chat-id grammar, the text, the sender and its transport
(task 30.31, R32).

No test here reaches the network: the sender runs over a fake transport, and the real transport is checked
against a fake `urllib` opener. The tests that matter most for security read the captured log: the bot token
is part of the request URL, so neither it, nor the URL, nor a chat id, nor the text may ever be logged.
"""

from __future__ import annotations

import json
import logging
import urllib.error
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.service_tickets import notify
from app.service_tickets.grammars import normalize_telegram_chat_id

TOKEN = "123456789:AAEhBP0av28X-Secret_Token_Value1234567"
CHAT_A = "-1001234567890"
CHAT_B = "555000111"
# Long on purpose: the log text is searched for each chat id, and a short one (`42`) matches the line number
# of a log call in notify.py (`notify.py:421`) whenever that file changes.
CHAT_C = "4242424242"
LOGGER = notify.__name__


def make_notice(**overrides: Any) -> notify.NewTicketNotice:
    fields: dict[str, Any] = {
        "ticket_number": 12345,
        "urgent": False,
        "city": "Haifa",
        "apartment": "12",
        "category_he": "אינסטלציה",
        "category_en": "Plumbing",
        "description": "The kitchen tap leaks.",
        "recipients": (),
        "telegram_chat_ids": (CHAT_A,),
    }
    fields.update(overrides)
    return notify.NewTicketNotice(**fields)


class FakeTelegram:
    """Records each (chat id, text). A chat id in `failing` raises an error whose text holds the URL, the
    token and the chat id, like a careless HTTP library would. `fail_first` makes the first N sends fail."""

    def __init__(self, failing: tuple[str, ...] = (), fail_first: int = 0) -> None:
        self.failing = set(failing)
        self.fail_first = fail_first
        self.attempts: list[str] = []
        self.sent: list[tuple[str, str]] = []

    def send(self, chat_id: str, text: str) -> None:
        self.attempts.append(chat_id)
        if chat_id in self.failing or len(self.attempts) <= self.fail_first:
            raise OSError(f"https://api.telegram.org/bot{TOKEN}/sendMessage chat_id={chat_id} text={text}")
        self.sent.append((chat_id, text))


def no_sleep(_seconds: float) -> None:
    return None


# --------------------------------------------------------------------------------- the chat id grammar


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("42", "42"),
        ("  42 ", "42"),
        ("-42", "-42"),
        ("123456789", "123456789"),
        ("-1001234567890", "-1001234567890"),
        ("-" + "9" * 19, "-" + "9" * 19),
        ("1" * 20, "1" * 20),
    ],
)
def test_a_valid_chat_id_is_a_signed_integer_as_text(raw: str, expected: str) -> None:
    assert normalize_telegram_chat_id(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "0",
        "-0",
        "007",
        "+5",
        "-",
        "--5",
        "1.5",
        "1e3",
        "0x1F",
        "12 3",
        "1,2",
        "@channel",
        "4\n2",
        "\u0664\u0662",
        "\uff14\uff12",
        "1" * 21,
        "-" + "1" * 20,
        42,
        True,
        None,
        ["42"],
    ],
)
def test_anything_else_is_not_a_chat_id(raw: Any) -> None:
    assert normalize_telegram_chat_id(raw) is None


# --------------------------------------------------------------------------------- when to notify


@pytest.mark.parametrize(
    ("recipients", "chats", "mode", "urgent", "expected"),
    [
        ((), (), "all", True, False),
        ((), (CHAT_C,), "all", False, True),
        ((), (CHAT_C,), "all", True, True),
        ((), (CHAT_C,), "urgent", False, False),
        ((), (CHAT_C,), "urgent", True, True),
        (("a@example.com",), (), "urgent", False, False),
        (("a@example.com",), (CHAT_C,), "urgent", True, True),
        (("a@example.com",), (CHAT_C,), "all", False, True),
    ],
)
def test_the_mode_is_shared_by_the_email_and_the_chats(
    recipients: tuple[str, ...], chats: tuple[str, ...], mode: str, urgent: bool, expected: bool
) -> None:
    assert notify.should_notify(recipients, mode, urgent, chats) is expected


# --------------------------------------------------------------------------------- the text


def test_the_telegram_text_is_the_email_body_with_the_ticket_the_place_and_the_description() -> None:
    text = notify.render_telegram(make_notice())

    expected_parts = ("12345", "Haifa", "12", "אינסטלציה", "Plumbing", "The kitchen tap leaks.")
    for expected in (*expected_parts, "New service ticket"):
        assert expected in text
    assert "URGENT" not in text


def test_an_urgent_ticket_is_marked_first() -> None:
    text = notify.render_telegram(make_notice(urgent=True))

    assert text.startswith("[דחוף / URGENT]\n")
    assert "(URGENT)" in text


def test_the_text_cuts_the_description_and_has_no_phone_or_name() -> None:
    text = notify.render_telegram(make_notice(description="x" * 900))

    assert "x" * 500 + "\u2026" in text
    assert "x" * 501 not in text
    assert len(text) < notify.TELEGRAM_TEXT_MAX_CHARS
    names = set(notify.NewTicketNotice.__slots__)  # type: ignore[attr-defined]
    assert not names & {"phone", "full_name", "name", "customer", "customer_name"}


# --------------------------------------------------------------------------------- the sender


def test_every_chat_gets_the_message_once_when_the_transport_works() -> None:
    transport = FakeTelegram()

    delivered = notify.deliver_telegram(
        make_notice(telegram_chat_ids=(CHAT_A, CHAT_B, CHAT_C)), transport=transport, sleep=no_sleep
    )

    assert delivered == 3
    assert [chat for chat, _text in transport.sent] == [CHAT_A, CHAT_B, CHAT_C]
    assert len({text for _chat, text in transport.sent}) == 1


def test_no_chat_sends_nothing() -> None:
    transport = FakeTelegram()

    assert notify.deliver_telegram(make_notice(telegram_chat_ids=()), transport=transport) == 0
    assert transport.attempts == []


def test_a_failed_send_is_retried_once_after_a_pause() -> None:
    transport = FakeTelegram(fail_first=1)
    pauses: list[float] = []

    delivered = notify.deliver_telegram(make_notice(), transport=transport, sleep=pauses.append)

    assert delivered == 1
    assert transport.attempts == [CHAT_A, CHAT_A]
    assert pauses == [notify.RETRY_DELAY_SECONDS]


def test_one_failing_chat_never_blocks_the_others() -> None:
    transport = FakeTelegram(failing=(CHAT_B,))

    delivered = notify.deliver_telegram(
        make_notice(telegram_chat_ids=(CHAT_A, CHAT_B, CHAT_C)), transport=transport, sleep=no_sleep
    )

    assert delivered == 2
    assert [chat for chat, _text in transport.sent] == [CHAT_A, CHAT_C]
    assert transport.attempts == [CHAT_A, CHAT_B, CHAT_B, CHAT_C]


def test_the_sender_never_raises_even_for_an_exception_that_is_not_an_exception_subclass_of_oserror() -> None:
    class Broken:
        def send(self, chat_id: str, text: str) -> None:
            raise RuntimeError("boom")

    assert notify.deliver_telegram(make_notice(), transport=Broken(), sleep=no_sleep) == 0


def test_a_sleep_that_raises_does_not_raise_out_of_the_sender() -> None:
    def broken_sleep(_seconds: float) -> None:
        raise RuntimeError("no sleep")

    transport = FakeTelegram(failing=(CHAT_A,))

    assert notify.deliver_telegram(make_notice(), transport=transport, sleep=broken_sleep) == 0


# --------------------------------------------------------------------------------- nothing secret is logged


def _log_text(caplog: pytest.LogCaptureFixture) -> str:
    return "\n".join(
        f"{record.getMessage()} {record.args} {record.exc_info} {record.exc_text}"
        for record in caplog.records
    )


def _assert_no_secret(caplog: pytest.LogCaptureFixture) -> None:
    logged = _log_text(caplog) + caplog.text
    for secret in (
        TOKEN,
        TOKEN.split(":")[0],
        TOKEN.split(":")[1],
        "api.telegram.org",
        "sendMessage",
        "https://",
        CHAT_A,
        CHAT_B,
        CHAT_C,
        "The kitchen tap leaks.",
        "Haifa",
    ):
        assert secret not in logged, secret


def test_a_failure_whose_message_holds_the_url_logs_only_the_ticket_and_the_class(
    caplog: pytest.LogCaptureFixture,
) -> None:
    transport = FakeTelegram(failing=(CHAT_A, CHAT_B))

    with caplog.at_level(logging.DEBUG):
        delivered = notify.deliver_telegram(
            make_notice(telegram_chat_ids=(CHAT_A, CHAT_B)), transport=transport, sleep=no_sleep
        )

    assert delivered == 0
    records = [record for record in caplog.records if record.name == LOGGER]
    assert records, "the failure must be logged"
    assert all("ticket=12345" in record.getMessage() for record in records)
    assert any("error=OSError" in record.getMessage() for record in records)
    assert all(record.exc_info is None for record in records)
    _assert_no_secret(caplog)


def test_the_application_sender_logs_no_secret_when_the_real_transport_fails(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The whole path with the real transport class: urllib raises an error that carries the URL."""

    class FailingOpener:
        def open(self, request: Any, timeout: float | None = None) -> Any:
            raise urllib.error.URLError(f"cannot reach {request.full_url} for chat {CHAT_A}")

    monkeypatch.setattr(notify.urllib.request, "build_opener", lambda *_handlers: FailingOpener())
    monkeypatch.setattr(
        notify,
        "get_settings",
        lambda: SimpleNamespace(service_telegram_bot_token=SecretStr(TOKEN)),
    )
    monkeypatch.setattr(notify, "RETRY_DELAY_SECONDS", 0.0)

    with caplog.at_level(logging.DEBUG):
        assert notify.send_with_app_settings(make_notice(telegram_chat_ids=(CHAT_A, CHAT_B))) is None

    assert any("error=URLError" in record.getMessage() for record in caplog.records)
    _assert_no_secret(caplog)


def test_no_token_or_a_malformed_token_logs_the_ticket_only_and_sends_nothing(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[Any] = []
    monkeypatch.setattr(notify.urllib.request, "build_opener", lambda *_h: opened.append(1))

    for token in ("", "   ", "not a token", "123:abc/../../x", TOKEN + "\r\nX: y", "12345:short"):
        secret = SecretStr(token)
        monkeypatch.setattr(
            notify, "get_settings", lambda secret=secret: SimpleNamespace(service_telegram_bot_token=secret)
        )
        with caplog.at_level(logging.DEBUG):
            assert notify.send_with_app_settings(make_notice()) is None

    assert opened == []
    assert "ticket=12345" in caplog.text
    assert "not a token" not in caplog.text and "short" not in caplog.text
    _assert_no_secret(caplog)


def test_a_settings_failure_is_swallowed_and_logs_the_class_only(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken() -> Any:
        raise RuntimeError(f"settings with {TOKEN}")

    monkeypatch.setattr(notify, "get_settings", broken)

    with caplog.at_level(logging.DEBUG):
        assert notify.send_with_app_settings(make_notice()) is None

    assert "error=RuntimeError" in caplog.text
    assert TOKEN not in caplog.text


# --------------------------------------------------------------------------------- the application sender


def test_the_application_sender_does_both_when_both_are_set_and_each_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(notify, "_send_email_with_app_settings", lambda _n: calls.append("email"))
    monkeypatch.setattr(notify, "_send_telegram_with_app_settings", lambda _n: calls.append("telegram"))

    notify.send_with_app_settings(make_notice(recipients=("a@example.com",)))  # one chat by default
    assert calls == ["email", "telegram"]

    calls.clear()
    notify.send_with_app_settings(make_notice(recipients=("a@example.com",), telegram_chat_ids=()))
    assert calls == ["email"]

    calls.clear()
    notify.send_with_app_settings(make_notice(recipients=()))
    assert calls == ["telegram"]

    calls.clear()
    notify.send_with_app_settings(make_notice(recipients=(), telegram_chat_ids=()))
    assert calls == []


def test_a_failing_email_does_not_stop_the_telegram_message(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = FakeTelegram()
    monkeypatch.setattr(
        notify,
        "get_settings",
        lambda: SimpleNamespace(
            service_telegram_bot_token=SecretStr(TOKEN),
            smtp_host="127.0.0.1",
            smtp_port=1,
            smtp_from_address="no-reply@hours.local",
            service_smtp_username="",
            service_smtp_password=SecretStr(""),
        ),
    )
    monkeypatch.setattr(notify, "UrllibTelegramTransport", lambda _token: transport)
    monkeypatch.setattr(notify, "RETRY_DELAY_SECONDS", 0.0)

    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise ConnectionRefusedError("smtp is down")

    monkeypatch.setattr(notify.smtplib, "SMTP", refuse)

    notify.send_with_app_settings(replace(make_notice(), recipients=("a@example.com",)))  # SMTP refuses

    assert [chat for chat, _text in transport.sent] == [CHAT_A]


# --------------------------------------------------------------------------------- the real transport


class FakeResponse:
    def __init__(self) -> None:
        self.reads: list[int] = []

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def read(self, size: int) -> bytes:
        self.reads.append(size)
        return b'{"ok":true}'


class RecordingOpener:
    def __init__(self) -> None:
        self.requests: list[Any] = []
        self.timeouts: list[float | None] = []

    def open(self, request: Any, timeout: float | None = None) -> FakeResponse:
        self.requests.append(request)
        self.timeouts.append(timeout)
        return FakeResponse()


def test_the_real_transport_posts_json_over_https_to_the_bot_api_with_a_10_second_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opener = RecordingOpener()
    handlers: list[Any] = []

    def build(*given: Any) -> RecordingOpener:
        handlers.extend(given)
        return opener

    monkeypatch.setattr(notify.urllib.request, "build_opener", build)

    notify.UrllibTelegramTransport(TOKEN).send(CHAT_A, "שלום\nhello")

    (request,) = opener.requests
    assert request.full_url == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    assert request.get_method() == "POST"
    assert request.get_header("Content-type") == "application/json; charset=utf-8"
    assert json.loads(request.data.decode("utf-8")) == {
        "chat_id": CHAT_A,
        "text": "שלום\nhello",
        "disable_web_page_preview": True,
    }
    assert opener.timeouts == [10]
    assert handlers == [notify._NoRedirect]


def test_the_real_transport_does_not_follow_a_redirect() -> None:
    handler = notify._NoRedirect()

    assert handler.redirect_request(None, None, 302, "Found", {}, "https://evil.example.com/") is None  # type: ignore[arg-type]


def test_the_real_transport_does_not_show_the_token_in_its_repr() -> None:
    assert TOKEN not in repr(notify.UrllibTelegramTransport(TOKEN))
    assert TOKEN not in repr(SecretStr(TOKEN))


@pytest.mark.parametrize(
    ("token", "valid"),
    [
        (TOKEN, True),
        ("1:abcdefghij", True),
        ("", False),
        ("abc:abcdefghij", False),
        ("123:short", False),
        ("123:abc def ghij", False),
        ("123:abcdefghij/sendMessage?x=", False),
        ("123:abcdefghij\n", False),
    ],
)
def test_only_a_token_of_the_bot_shape_may_become_part_of_the_url(token: str, valid: bool) -> None:
    assert notify.is_valid_telegram_token(token) is valid


def test_the_token_setting_is_empty_by_default_and_a_secret() -> None:
    assert Settings.model_fields["service_telegram_bot_token"].default.get_secret_value() == ""
