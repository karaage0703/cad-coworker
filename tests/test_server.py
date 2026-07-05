"""Tests for cad_coworker.server REST endpoints (T4.2)."""

from __future__ import annotations

import importlib
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client_with_scripts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Spin up an app instance pointed at a temporary scripts directory."""
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "alpha.py").write_text(
        "WIDTH = 50.0  # 幅 [mm] @min=10 @max=100\n"
    )
    (scripts / "beta.py").write_text(
        "HEIGHT = 5  # 個数 @min=1 @max=10\n"
    )

    monkeypatch.setenv("CAD_COWORKER_SCRIPTS_DIR", str(scripts))
    # 環境変数の変更を反映するため server モジュールを再ロード
    import cad_coworker.server as srv
    importlib.reload(srv)
    yield TestClient(srv.app)


class TestListScripts:
    def test_returns_sorted_scripts(self, client_with_scripts: TestClient) -> None:
        r = client_with_scripts.get("/api/scripts")
        assert r.status_code == 200
        ids = [s["id"] for s in r.json()]
        assert ids == ["alpha", "beta"]

    def test_empty_dir_returns_empty_list(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        empty = tmp_path / "empty"
        empty.mkdir()
        monkeypatch.setenv("CAD_COWORKER_SCRIPTS_DIR", str(empty))
        import cad_coworker.server as srv
        importlib.reload(srv)
        with TestClient(srv.app) as c:
            assert c.get("/api/scripts").json() == []


class TestGetScriptParams:
    def test_returns_param_specs(self, client_with_scripts: TestClient) -> None:
        r = client_with_scripts.get("/api/scripts/alpha/params")
        assert r.status_code == 200
        body = r.json()
        assert body["info"]["id"] == "alpha"
        assert body["info"]["error"] is None
        names = [p["name"] for p in body["params"]]
        assert names == ["WIDTH"]
        w = body["params"][0]
        assert w["label"] == "幅"
        assert w["unit"] == "mm"
        assert w["min"] == 10
        assert w["max"] == 100

    def test_404_for_unknown_script(self, client_with_scripts: TestClient) -> None:
        assert client_with_scripts.get("/api/scripts/missing/params").status_code == 404

    def test_404_for_path_traversal(self, client_with_scripts: TestClient) -> None:
        # `../etc/passwd` のような ID を弾く
        r = client_with_scripts.get("/api/scripts/..%2Fetc%2Fpasswd/params")
        assert r.status_code in (404, 422)


def test_health(client_with_scripts: TestClient) -> None:
    r = client_with_scripts.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_static_root_still_works(client_with_scripts: TestClient) -> None:
    r = client_with_scripts.get("/")
    assert r.status_code == 200
    # フロント骨格に script-select / viewer / controls があること
    assert "script-select" in r.text
    assert "<title>cad-coworker</title>" in r.text
