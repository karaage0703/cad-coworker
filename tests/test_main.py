"""Tests for the cad-coworker command line entry point."""

from __future__ import annotations

import io
import urllib.error
from typing import Any

import pytest

from cad_coworker import __main__ as cli


class _Response(io.BytesIO):
    status = 200

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("127.0.0.1", "http://127.0.0.1:8765"),
        ("0.0.0.0", "http://127.0.0.1:8765"),
        ("192.168.1.20", "http://192.168.1.20:8765"),
        ("::", "http://[::1]:8765"),
        ("::1", "http://[::1]:8765"),
    ],
)
def test_browser_url(host: str, expected: str) -> None:
    assert cli._browser_url(host, 8765) == expected


def test_wait_and_open_browser_after_health_is_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses: list[Any] = [
        urllib.error.URLError("not ready"),
        _Response(b'{"status":"ok"}'),
    ]
    opened: list[str] = []

    def fake_urlopen(url: str, timeout: float) -> _Response:
        assert url == "http://192.168.1.20:9000/api/health"
        assert timeout == 1.0
        result = responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(cli.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(cli.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: opened.append(url))

    cli._wait_and_open_browser("http://192.168.1.20:9000")

    assert opened == ["http://192.168.1.20:9000/"]


def test_wait_and_open_browser_rejects_unrelated_service(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    times = iter([0.0, 0.0, 31.0])
    opened: list[str] = []

    monkeypatch.setattr(
        cli.urllib.request,
        "urlopen",
        lambda _url, timeout: _Response(b'{"status":"different-app"}'),
    )
    monkeypatch.setattr(cli.time, "monotonic", lambda: next(times))
    monkeypatch.setattr(cli.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: opened.append(url))

    cli._wait_and_open_browser("http://127.0.0.1:8765")

    assert opened == []
    assert "server did not become ready" in caplog.text
