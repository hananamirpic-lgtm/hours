"""Shared values of the browser push tests (task 30.32): a valid subscription body and a VAPID configuration.

No real push service is contacted by any test: the sender takes a fake transport.
"""

from __future__ import annotations

from typing import Any

from app.service_tickets import push

#: A known push service host (FCM). The path is arbitrary.
ENDPOINT = "https://fcm.googleapis.com/fcm/send/dQw4w9WgXcQ:APA91bHexample"
ENDPOINT_2 = "https://updates.push.services.mozilla.com/wpush/v2/abcdef0123456789"
ENDPOINT_3 = "https://web.push.apple.com/QGxyz0123456789"

#: 65 bytes starting with 0x04 and 16 bytes, as unpadded base64url: the sizes a browser produces.
P256DH = push.b64url_encode(bytes([4]) + bytes(range(1, 65)))
AUTH = push.b64url_encode(bytes(range(16)))


def keys() -> dict[str, str]:
    return {"p256dh": P256DH, "auth": AUTH}


def body(endpoint: str = ENDPOINT, **overrides: Any) -> dict[str, Any]:
    """A valid `POST /staff/push/subscribe` body, with any part replaced."""
    values: dict[str, Any] = {"endpoint": endpoint, "keys": keys()}
    values.update(overrides)
    return values


def config() -> push.PushConfig:
    """A VAPID configuration for tests that need push on. The keys are real, generated once per call."""
    private_key, public_key = push.generate_vapid_keys()
    return push.PushConfig(private_key=private_key, public_key=public_key, subject="mailto:ops@example.com")
