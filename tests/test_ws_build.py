"""Tests for cad_coworker.server WebSocket /ws/build (T4.3)."""

from __future__ import annotations

import importlib
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "tinybox.py").write_text(
        "import cadquery as cq\n"
        "W = 10.0  # 幅 [mm] @min=1 @max=50\n"
        "H = 10.0  # 高さ [mm] @min=1 @max=50\n"
        "result = cq.Workplane('XY').box(W, W, H)\n"
        "show_object(result)\n"
    )
    monkeypatch.setenv("CAD_COWORKER_SCRIPTS_DIR", str(scripts))
    import cad_coworker.server as srv
    importlib.reload(srv)
    # TestClient with は lifespan を実行する → worker.start/stop が走る
    with TestClient(srv.app) as c:
        yield c


def _drain_until(ws, want_type: str, max_msgs: int = 5) -> dict:
    for _ in range(max_msgs):
        msg = ws.receive_json()
        if msg["type"] == want_type:
            return msg
    raise AssertionError(f"did not see {want_type} within {max_msgs} messages")


class TestWsBuild:
    def test_accepted_then_result(self, client: TestClient) -> None:
        with client.websocket_connect("/ws/build") as ws:
            ws.send_json(
                {
                    "type": "build",
                    "request_id": "r1",
                    "script_id": "tinybox",
                    "params": {"W": 8.0, "H": 5.0},
                    "quality": "draft",
                }
            )
            accepted = ws.receive_json()
            assert accepted == {"type": "accepted", "request_id": "r1"}

            result = _drain_until(ws, "result")
            assert result["request_id"] == "r1"
            assert result["cache_hit"] is False
            assert result["elapsed_ms"] >= 0
            mesh = result["mesh"]
            assert mesh["version"] == 3
            assert isinstance(mesh["parts"], list) and len(mesh["parts"]) == 1
            assert len(mesh["parts"][0]["shape"]["vertices"]) > 0

    def test_second_request_with_same_params_is_cache_hit(
        self, client: TestClient
    ) -> None:
        with client.websocket_connect("/ws/build") as ws:
            params = {"W": 7.0, "H": 4.0}
            for rid, expect_hit in [("r1", False), ("r2", True)]:
                ws.send_json(
                    {
                        "type": "build",
                        "request_id": rid,
                        "script_id": "tinybox",
                        "params": params,
                        "quality": "draft",
                    }
                )
                ws.receive_json()  # accepted
                result = _drain_until(ws, "result")
                assert result["request_id"] == rid
                assert result["cache_hit"] is expect_hit

    def test_unknown_script_returns_error(self, client: TestClient) -> None:
        with client.websocket_connect("/ws/build") as ws:
            ws.send_json(
                {
                    "type": "build",
                    "request_id": "rx",
                    "script_id": "nope",
                    "params": {},
                    "quality": "draft",
                }
            )
            err = ws.receive_json()
            assert err["type"] == "error"
            assert "not found" in err["message"]
            assert err["request_id"] == "rx"

    def test_invalid_payload_returns_error(self, client: TestClient) -> None:
        with client.websocket_connect("/ws/build") as ws:
            ws.send_json({"type": "build"})  # request_id, script_id, params 全欠損
            err = ws.receive_json()
            assert err["type"] == "error"
