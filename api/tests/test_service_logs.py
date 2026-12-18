import json
from unittest.mock import Mock

import pytest

from deploy import service_logs as logs


@pytest.mark.parametrize("status", [200, 204, 403])
def test_otlp_log_status(tmp_path, monkeypatch, status):
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    (tmp_path / "otlp").write_text(json.dumps({
        "endpoint": "https://mock.grafana.net/otlp", "auth": "dummy"
    }))
    http = Mock()
    reply = http.return_value.getresponse.return_value
    reply.status = status
    reply.read.return_value = b""
    monkeypatch.setattr(logs.http.client, "HTTPSConnection", http)
    if status == 403:
        with pytest.raises(RuntimeError):
            logs.publish([])
    else:
        logs.publish([])


def test_categorizes_without_free_text():
    rows = [
        '{"level":"ERROR","msg":"timeout private-user 993214567"}',
        '{"level":"INFO","status":503,"msg":"my-secret"}',
        "ERROR: timeout private-user 123456789",
        "INFO: ok",
        "WARNING: permission denied",
        'INFO: "GET /secret HTTP/1.1" 502 Bad Gateway',
    ]
    payload = logs.resource("app", "worker", logs.group(rows), 123)
    text = json.dumps(payload)
    assert "secret" not in text and "private" not in text and "993214567" not in text
    assert "http_503" in text and "http_502" in text
    assert "permission denied" in text
    assert len(payload["scopeLogs"][0]["logRecords"]) == 5


def test_delimits_project_and_aggregates(monkeypatch):
    def output(cmd, **kwargs):
        if cmd[1] == "ps":
            assert "label=com.docker.compose.project=app" in cmd
            return "abc api\ndef worker\n"
        return b"FATAL: failed 1\nFATAL: failed 2"

    monkeypatch.setattr(logs.subprocess, "check_output", output)
    result = logs.collect("app", 100, 200)
    assert len(result) == 2
    for item in result:
        records = item["scopeLogs"][0]["logRecords"]
        assert len(records) == 1
        assert records[0]["attributes"][1]["value"]["intValue"] == "2"


def test_no_advance_on_error(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPOSE_PROJECT", "app")
    monkeypatch.setenv("STATE_DIRECTORY", str(tmp_path))
    cursor = tmp_path / "cursor"
    cursor.write_text("100")
    monkeypatch.setattr(logs, "collect", lambda *a: [{}])

    def fail(_):
        raise RuntimeError()

    monkeypatch.setattr(logs, "publish", fail)
    with pytest.raises(RuntimeError):
        logs.main()
    assert cursor.read_text() == "100"
