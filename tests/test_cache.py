"""Tests for cad_coworker.cache (T4.1)."""

from __future__ import annotations

import pytest

from cad_coworker.cache import MeshCache, make_key
from cad_coworker.models import MeshData


def _mesh(tag: int = 0) -> MeshData:
    return MeshData(
        vertices=[float(tag)] * 3,
        indices=[0],
        normals=[0, 0, 1],
        bbox={"min": [0, 0, 0], "max": [0, 0, 0]},
    )


class TestMakeKey:
    def test_stable_for_same_inputs(self) -> None:
        a = make_key("box", {"W": 100.0, "H": 50.0}, "draft")
        b = make_key("box", {"H": 50.0, "W": 100.0}, "draft")  # 順序違い
        assert a == b

    def test_different_quality_yields_different_key(self) -> None:
        a = make_key("box", {"W": 1}, "draft")
        b = make_key("box", {"W": 1}, "high")
        assert a != b

    def test_different_params_yields_different_key(self) -> None:
        a = make_key("box", {"W": 1}, "draft")
        b = make_key("box", {"W": 2}, "draft")
        assert a != b


class TestMeshCacheBasics:
    def test_put_then_get(self) -> None:
        c = MeshCache(capacity=4)
        c.put("k1", _mesh(1))
        got = c.get("k1")
        assert got is not None
        assert got.vertices == [1.0, 1.0, 1.0]

    def test_get_missing_returns_none(self) -> None:
        assert MeshCache().get("nope") is None

    def test_overwrite_existing_key(self) -> None:
        c = MeshCache(capacity=4)
        c.put("k", _mesh(1))
        c.put("k", _mesh(2))
        assert len(c) == 1
        got = c.get("k")
        assert got is not None and got.vertices == [2.0, 2.0, 2.0]


class TestMeshCacheLRU:
    def test_evicts_oldest_when_full(self) -> None:
        c = MeshCache(capacity=3)
        for i in range(3):
            c.put(f"k{i}", _mesh(i))
        c.put("k3", _mesh(3))  # k0 が押し出される
        assert "k0" not in c
        for i in range(1, 4):
            assert f"k{i}" in c

    def test_get_promotes_to_most_recent(self) -> None:
        c = MeshCache(capacity=3)
        for i in range(3):
            c.put(f"k{i}", _mesh(i))
        # k0 にアクセスして「最新」に昇格
        c.get("k0")
        c.put("k3", _mesh(3))  # 本来 k0 が捨てられるところ、k1 が捨てられる
        assert "k0" in c
        assert "k1" not in c

    def test_capacity_must_be_positive(self) -> None:
        with pytest.raises(ValueError):
            MeshCache(capacity=0)


class TestMeshCacheInvalidate:
    def test_invalidate_removes_only_matching_script(self) -> None:
        c = MeshCache(capacity=10)
        c.put(make_key("box", {"W": 1}, "draft"), _mesh(1))
        c.put(make_key("box", {"W": 2}, "draft"), _mesh(2))
        c.put(make_key("plate", {"W": 1}, "draft"), _mesh(3))

        removed = c.invalidate("box")
        assert removed == 2
        assert len(c) == 1
        # plate は残る
        assert c.get(make_key("plate", {"W": 1}, "draft")) is not None

    def test_invalidate_no_match_returns_zero(self) -> None:
        c = MeshCache()
        c.put(make_key("box", {"W": 1}, "draft"), _mesh(1))
        assert c.invalidate("plate") == 0
        assert len(c) == 1

    def test_clear(self) -> None:
        c = MeshCache()
        c.put("a", _mesh(1))
        c.put("b", _mesh(2))
        c.clear()
        assert len(c) == 0
