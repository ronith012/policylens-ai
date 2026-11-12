"""Email delivery for OTP codes (docs/BUILD_ORDER.md Milestone 4).

Wrapped behind an internal EmailClient interface, same pattern as
app/services/llm.py and app/services/storage.py. Email OTP via Gmail SMTP
replaces the phone-based flow docs/TRD.md §2 originally specified: SMS to
Indian numbers needs India DLT registration first, a multi-day regulatory
approval outside this project's own control, and email needs none of that.

`DevNullEmailClient` is the no-op used in development/tests, where the OTP
code is returned straight in the API response (app/api/auth.py) instead of
actually being sent.
"""

import smtplib
from email.message import EmailMessage
from typing import Protocol

from app.core.config import settings

GMAIL_SMTP_HOST = "smtp.gmail.com"
GMAIL_SMTP_PORT = 587


class EmailDeliveryError(Exception):
    pass


class EmailClient(Protocol):
    def send_otp(self, email: str, code: str) -> None: ...


class DevNullEmailClient:
    """No-op — used whenever settings.email_provider is unset (dev/test)."""

    def send_otp(self, email: str, code: str) -> None:
        pass


class GmailSMTPClient:
    def __init__(self, address: str, app_password: str) -> None:
        self.address = address
        self.app_password = app_password

    def send_otp(self, email: str, code: str) -> None:
        message = EmailMessage()
        message["Subject"] = "Your PolicyLens AI sign-in code"
        message["From"] = self.address
        message["To"] = email
        message.set_content(
            f"Your PolicyLens AI sign-in code is {code}.\n\n"
            f"It expires in {settings.otp_expires_minutes} minutes. "
            "If you didn't request this, you can ignore this email."
        )
        try:
            with smtplib.SMTP(GMAIL_SMTP_HOST, GMAIL_SMTP_PORT, timeout=10) as server:
                server.starttls()
                server.login(self.address, self.app_password)
                server.send_message(message)
        except smtplib.SMTPException as exc:
            raise EmailDeliveryError(f"Gmail SMTP send failed: {exc}") from exc


def get_email_client() -> EmailClient:
    if settings.email_provider == "gmail":
        if not settings.gmail_address or not settings.gmail_app_password:
            raise RuntimeError("EMAIL_PROVIDER=gmail requires GMAIL_ADDRESS and GMAIL_APP_PASSWORD")
        return GmailSMTPClient(settings.gmail_address, settings.gmail_app_password)
    return DevNullEmailClient()
