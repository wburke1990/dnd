"""Tests for the Owlbear agent CLI, with the HTTP layer mocked."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from email.message import Message
from typing import Any

import pytest

from vtt.owlbear import agent_cli


class FakeResponse:
    def __init__(self, status: int, body: dict[str, Any]) -> None:
        self.status = status
        self._raw = json.dumps(body).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *exc: object) -> None:
        return None


def test_build_request_posts_the_command() -> None:
    req = agent_cli.build_request("setHp", {"id": "Satyr 1", "hp": 20, "op": "ignored"})
    assert req.full_url == "http://127.0.0.1:5173/agent/cmd"
    assert req.get_method() == "POST"
    assert isinstance(req.data, bytes)
    assert json.loads(req.data) == {"id": "Satyr 1", "hp": 20, "op": "setHp"}


def test_build_request_state_is_a_get() -> None:
    req = agent_cli.build_request("state", {})
    assert req.full_url == "http://127.0.0.1:5173/agent/state"
    assert req.get_method() == "GET"


def test_build_request_refuses_unknown_op() -> None:
    with pytest.raises(ValueError):
        agent_cli.build_request("fireball", {})


def test_main_prints_reply_and_succeeds(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sent: list[urllib.request.Request] = []

    def fake_urlopen(req: urllib.request.Request, timeout: float) -> FakeResponse:
        sent.append(req)
        return FakeResponse(200, {"ok": True, "op": "next", "result": {"turn": "Satyr 1"}})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert agent_cli.main(["next"]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["turn"] == "Satyr 1"
    data = sent[0].data
    assert isinstance(data, bytes)
    assert json.loads(data) == {"op": "next"}


def test_main_reports_no_extension(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    body = json.dumps({"ok": False, "error": "no extension connected"}).encode()

    def fake_urlopen(req: urllib.request.Request, timeout: float) -> FakeResponse:
        raise urllib.error.HTTPError(
            req.full_url, 503, "Service Unavailable", Message(), io.BytesIO(body)
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert agent_cli.main(["move", '{"id": "Satyr 1", "dx": 150}']) == 1
    assert "no extension connected" in capsys.readouterr().out


def test_main_reports_server_down(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fake_urlopen(req: urllib.request.Request, timeout: float) -> FakeResponse:
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert agent_cli.main(["state"]) == 1
    assert "npm run dev" in capsys.readouterr().out


def test_main_rejects_bad_json(capsys: pytest.CaptureFixture[str]) -> None:
    assert agent_cli.main(["setHp", "[1, 2]"]) == 2
    assert agent_cli.main(["setHp", "{not json"]) == 2
    assert agent_cli.main([]) == 2
