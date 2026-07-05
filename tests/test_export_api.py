"""Tests for /api/export and /api/download (T6.2 / T6.3)."""

from __future__ import annotations

import importlib
import time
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
        "W = 10.0  # 幅 [mm]\n"
        "H = 10.0  # 高さ [mm]\n"
        "result = cq.Workplane('XY').box(W, W, H)\n"
        "show_object(result)\n"
    )
    monkeypatch.setenv("CAD_COWORKER_SCRIPTS_DIR", str(scripts))
    import cad_coworker.server as srv
    importlib.reload(srv)
    with TestClient(srv.app) as c:
        yield c


class TestExportApi:
    def test_export_returns_download_url_then_serves_stl(self, client: TestClient) -> None:
        r = client.post(
            "/api/export",
            json={"script_id": "tinybox", "params": {"W": 8.0, "H": 5.0}, "format": "stl"},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["filename"].startswith("tinybox_") and body["filename"].endswith(".stl")
        assert body["size"] > 100
        assert body["download_url"].startswith("/api/download/")

        dl = client.get(body["download_url"])
        assert dl.status_code == 200
        assert dl.headers["content-type"] in ("application/sla", "application/octet-stream")
        # binary STL: 80B header + 4B uint32 triangle count
        assert len(dl.content) == body["size"]
        n_tris = int.from_bytes(dl.content[80:84], "little")
        assert n_tris == 12  # box

    def test_unknown_format_returns_400(self, client: TestClient) -> None:
        r = client.post(
            "/api/export",
            json={"script_id": "tinybox", "params": {}, "format": "step"},
        )
        assert r.status_code == 400

    def test_unknown_script_returns_404(self, client: TestClient) -> None:
        r = client.post(
            "/api/export",
            json={"script_id": "nope", "params": {}, "format": "stl"},
        )
        assert r.status_code == 404

    def test_invalid_token_returns_404(self, client: TestClient) -> None:
        assert client.get("/api/download/garbage").status_code == 404

    def test_expired_token_returns_404(self, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
        # TTL を 0 にして即座に expire させる
        import cad_coworker.server as srv
        monkeypatch.setattr(srv, "DOWNLOAD_TTL_SEC", 0.0)
        r = client.post(
            "/api/export",
            json={"script_id": "tinybox", "params": {}, "format": "stl"},
        )
        assert r.status_code == 200
        token_url = r.json()["download_url"]
        time.sleep(0.05)
        assert client.get(token_url).status_code == 404
