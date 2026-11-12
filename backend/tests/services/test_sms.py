import json
from unittest.mock import patch

import pytest

from app.core.config import settings
from app.services.sms import DevNullSMSClient, MSG91SMSClient, SMSDeliveryError, get_sms_client


def test_get_sms_client_defaults_to_dev_null():
    assert settings.sms_provider == "unset"
    assert isinstance(get_sms_client(), DevNullSMSClient)


def test_get_sms_client_requires_msg91_credentials(monkeypatch):
    monkeypatch.setattr(settings, "sms_provider", "msg91")
    monkeypatch.setattr(settings, "msg91_auth_key", None)
    monkeypatch.setattr(settings, "msg91_template_id", None)
    with pytest.raises(RuntimeError):
        get_sms_client()


def test_get_sms_client_returns_msg91_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "sms_provider", "msg91")
    monkeypatch.setattr(settings, "msg91_auth_key", "test-key")
    monkeypatch.setattr(settings, "msg91_template_id", "test-template")
    client = get_sms_client()
    assert isinstance(client, MSG91SMSClient)


class _FakeResponse:
    def __init__(self, body: dict):
        self._body = json.dumps(body).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self._body


def test_msg91_send_otp_success():
    client = MSG91SMSClient(auth_key="test-key", template_id="test-template")
    with patch("app.services.sms.urllib.request.urlopen", return_value=_FakeResponse({"type": "success"})) as mock_open:
        client.send_otp("+919999988888", "123456")

    request = mock_open.call_args[0][0]
    assert request.headers.get("Authkey") == "test-key"
    assert "mobile=%2B919999988888" not in request.full_url  # leading + is stripped for MSG91's format
    assert "otp=123456" in request.full_url
    assert "template_id=test-template" in request.full_url


def test_msg91_send_otp_raises_on_non_success_body():
    client = MSG91SMSClient(auth_key="test-key", template_id="test-template")
    with patch(
        "app.services.sms.urllib.request.urlopen", return_value=_FakeResponse({"type": "error", "message": "bad"})
    ):
        with pytest.raises(SMSDeliveryError):
            client.send_otp("+919999988888", "123456")
