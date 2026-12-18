"""Verifica el contrato de datos exportados a Observability."""

import json
from io import BytesIO
from unittest.mock import patch

import pytest

from deploy.chat_otlp import FIELDS, READ_LOCAL, payload


def test_local_response_is_json(monkeypatch, capsys):
    monkeypatch.setenv("ADMIN_API_KEY", "local-only")
    response = BytesIO(b'{"chat_web_24h":{"turns":12},"other":"private"}')
    response.status = 200
    with patch("http.client.HTTPConnection") as connection:
        connection.return_value.getresponse.return_value = response
        exec(READ_LOCAL, {})
    assert json.loads(capsys.readouterr().out) == {"turns": 12}


def test_otlp_allowlist():
    values = dict.fromkeys(FIELDS, 2)
    values["secret"] = "private"
    body = payload(values, 123)
    assert "private" not in json.dumps(body)
    metrics = body["resourceMetrics"][0]["scopeMetrics"][0]["metrics"]
    assert len(metrics) == 11
    assert metrics[0]["gauge"]["dataPoints"] == [{"timeUnixNano": "123", "asInt": "2"}]
    for invalid in (True, "2", -1, None):
        with pytest.raises(ValueError):
            payload({**values, "turns": invalid}, 123)
