"""Email delivery for OTP codes (docs/BUILD_ORDER.md Milestone 4).

Wrapped behind an internal EmailClient interface, same pattern as
app/services/llm.py and app/services/storage.py. Via Brevo's HTTP API
rather than raw SMTP: Render's free web services block outbound traffic on
the SMTP ports (25/465/587), so Gmail SMTP — this project's first attempt —
can't actually run there. Brevo's API goes over plain HTTPS, and its free
tier (300/day) only needs a single verified sender email, not an owned-and-
DNS-verified domain the way Resend's free tier requires.

`DevNullEmailClient` is the no-op used in development/tests, where the OTP
code is returned straight in the API response (app/api/auth.py) instead of
actually being sent.
"""

import json
import urllib.error
import urllib.request
from typing import Protocol

from app.core.config import settings

BREVO_SEND_URL = "https://api.brevo.com/v3/smtp/email"


class EmailDeliveryError(Exception):
    pass


class EmailClient(Protocol):
    def send_otp(self, email: str, code: str) -> None: ...


class DevNullEmailClient:
    """No-op — used whenever settings.email_provider is unset (dev/test)."""

    def send_otp(self, email: str, code: str) -> None:
        pass


class BrevoEmailClient:
    def __init__(self, api_key: str, sender_email: str) -> None:
        self.api_key = api_key
        self.sender_email = sender_email

    def send_otp(self, email: str, code: str) -> None:
        payload = {
            "sender": {"name": "PolicyLens AI", "email": self.sender_email},
            "to": [{"email": email}],
            "subject": "Your PolicyLens AI sign-in code",
            "textContent": (
                f"Your PolicyLens AI sign-in code is {code}.\n\n"
                f"It expires in {settings.otp_expires_minutes} minutes. "
                "If you didn't request this, you can ignore this email."
            ),
        }
        request = urllib.request.Request(
            BREVO_SEND_URL,
            method="POST",
            headers={
                "api-key": self.api_key,
                "content-type": "application/json",
                "accept": "application/json",
            },
            data=json.dumps(payload).encode(),
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                response.read()
        except urllib.error.HTTPError as exc:
            raise EmailDeliveryError(f"Brevo send failed ({exc.code}): {exc.read().decode(errors='replace')}") from exc
        except urllib.error.URLError as exc:
            raise EmailDeliveryError(f"Brevo request failed: {exc}") from exc


def get_email_client() -> EmailClient:
    if settings.email_provider == "brevo":
        if not settings.brevo_api_key or not settings.brevo_sender_email:
            raise RuntimeError("EMAIL_PROVIDER=brevo requires BREVO_API_KEY and BREVO_SENDER_EMAIL")
        return BrevoEmailClient(settings.brevo_api_key, settings.brevo_sender_email)
    return DevNullEmailClient()
