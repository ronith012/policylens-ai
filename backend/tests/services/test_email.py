from unittest.mock import MagicMock, patch

import pytest

from app.core.config import settings
from app.services.email import DevNullEmailClient, EmailDeliveryError, GmailSMTPClient, get_email_client


def test_get_email_client_defaults_to_dev_null(monkeypatch):
    # Asserts the "unset" branch specifically, independent of this
    # environment's actual .env — a real deployment legitimately sets
    # EMAIL_PROVIDER=gmail, which should not make this test fail.
    monkeypatch.setattr(settings, "email_provider", "unset")
    assert isinstance(get_email_client(), DevNullEmailClient)


def test_get_email_client_requires_gmail_credentials(monkeypatch):
    monkeypatch.setattr(settings, "email_provider", "gmail")
    monkeypatch.setattr(settings, "gmail_address", None)
    monkeypatch.setattr(settings, "gmail_app_password", None)
    with pytest.raises(RuntimeError):
        get_email_client()


def test_get_email_client_returns_gmail_client_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "email_provider", "gmail")
    monkeypatch.setattr(settings, "gmail_address", "bot@example.com")
    monkeypatch.setattr(settings, "gmail_app_password", "test-app-password")
    client = get_email_client()
    assert isinstance(client, GmailSMTPClient)


def test_gmail_smtp_client_sends_message_with_code():
    client = GmailSMTPClient(address="bot@example.com", app_password="test-app-password")
    mock_server = MagicMock()
    mock_server.__enter__.return_value = mock_server
    with patch("app.services.email.smtplib.SMTP", return_value=mock_server):
        client.send_otp("user@example.com", "654321")

    mock_server.starttls.assert_called_once()
    mock_server.login.assert_called_once_with("bot@example.com", "test-app-password")
    sent_message = mock_server.send_message.call_args[0][0]
    assert sent_message["To"] == "user@example.com"
    assert "654321" in sent_message.get_content()


def test_gmail_smtp_client_raises_on_smtp_error():
    import smtplib

    client = GmailSMTPClient(address="bot@example.com", app_password="test-app-password")
    with patch("app.services.email.smtplib.SMTP", side_effect=smtplib.SMTPException("boom")):
        with pytest.raises(EmailDeliveryError):
            client.send_otp("user@example.com", "654321")
