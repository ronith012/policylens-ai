import json
from unittest.mock import patch

import pytest

from app.core.config import settings
from app.services.email import BrevoEmailClient, DevNullEmailClient, EmailDeliveryError, get_email_client


def test_get_email_client_defaults_to_dev_null(monkeypatch):
    # Asserts the "unset" branch specifically, independent of this
    # environment's actual .env — a real deployment legitimately sets
    # EMAIL_PROVIDER=brevo, which should not make this test fail.
    monkeypatch.setattr(settings, "email_provider", "unset")
    assert isinstance(get_email_client(), DevNullEmailClient)


def test_get_email_client_requires_brevo_credentials(monkeypatch):
    monkeypatch.setattr(settings, "email_provider", "brevo")
    monkeypatch.setattr(settings, "brevo_api_key", None)
    monkeypatch.setattr(settings, "brevo_sender_email", None)
    with pytest.raises(RuntimeError):
        get_email_client()


def test_get_email_client_returns_brevo_client_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "email_provider", "brevo")
    monkeypatch.setattr(settings, "brevo_api_key", "test-key")
    monkeypatch.setattr(settings, "brevo_sender_email", "bot@example.com")
    client = get_email_client()
    assert isinstance(client, BrevoEmailClient)


class _FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return b'{"messageId": "abc123"}'


def test_brevo_send_otp_success():
    client = BrevoEmailClient(api_key="test-key", sender_email="bot@example.com")
    with patch("app.services.email.urllib.request.urlopen", return_value=_FakeResponse()) as mock_open:
        client.send_otp("user@example.com", "123456")

    request = mock_open.call_args[0][0]
    assert request.full_url == "https://api.brevo.com/v3/smtp/email"
    assert request.headers.get("Api-key") == "test-key"
    body = json.loads(request.data)
    assert body["to"] == [{"email": "user@example.com"}]
    assert "123456" in body["textContent"]


def test_brevo_send_otp_raises_on_http_error():
    import io
    import urllib.error

    client = BrevoEmailClient(api_key="test-key", sender_email="bot@example.com")
    err = urllib.error.HTTPError(
        url="https://api.brevo.com/v3/smtp/email",
        code=401,
        msg="Unauthorized",
        hdrs=None,
        fp=io.BytesIO(b'{"message": "unauthorized"}'),
    )
    with patch("app.services.email.urllib.request.urlopen", side_effect=err):
        with pytest.raises(EmailDeliveryError):
            client.send_otp("user@example.com", "123456")
