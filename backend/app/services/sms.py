"""SMS delivery for OTP codes (docs/BUILD_ORDER.md Milestone 4).

Wrapped behind an internal SMSClient interface, same pattern as
app/services/llm.py and app/services/storage.py — callers never talk to a
provider's API directly. `DevNullSMSClient` is the no-op used in
development/tests, where the OTP code is returned straight in the API
response (app/api/auth.py) instead of actually being sent.

We generate and verify the OTP ourselves (app/api/auth.py, app/core/security.py)
rather than using MSG91's own OTP generation/verification endpoints — this
SMS client's only job is to relay the code we already generated, so our
existing hash-and-expire logic doesn't have to trust or duplicate a
third-party OTP store.
"""

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Protocol

from app.core.config import settings

MSG91_OTP_URL = "https://control.msg91.com/api/v5/otp"


class SMSDeliveryError(Exception):
    pass


class SMSClient(Protocol):
    def send_otp(self, phone_number: str, code: str) -> None: ...


class DevNullSMSClient:
    """No-op — used whenever settings.sms_provider is unset (dev/test)."""

    def send_otp(self, phone_number: str, code: str) -> None:
        pass


class MSG91SMSClient:
    def __init__(self, auth_key: str, template_id: str) -> None:
        self.auth_key = auth_key
        self.template_id = template_id

    def send_otp(self, phone_number: str, code: str) -> None:
        query = urllib.parse.urlencode(
            {
                "template_id": self.template_id,
                "mobile": phone_number.lstrip("+"),
                "otp": code,
                "otp_expiry": settings.otp_expires_minutes,
            }
        )
        request = urllib.request.Request(
            f"{MSG91_OTP_URL}?{query}",
            method="POST",
            headers={"authkey": self.auth_key, "content-type": "application/json"},
            data=b"{}",
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                body = json.loads(response.read())
        except urllib.error.URLError as exc:
            raise SMSDeliveryError(f"MSG91 request failed: {exc}") from exc

        if body.get("type") != "success":
            raise SMSDeliveryError(f"MSG91 did not confirm delivery: {body}")


def get_sms_client() -> SMSClient:
    if settings.sms_provider == "msg91":
        if not settings.msg91_auth_key or not settings.msg91_template_id:
            raise RuntimeError("SMS_PROVIDER=msg91 requires MSG91_AUTH_KEY and MSG91_TEMPLATE_ID")
        return MSG91SMSClient(settings.msg91_auth_key, settings.msg91_template_id)
    return DevNullSMSClient()
