"""Mesh cache (LRU, in-memory).

design.md 7 章準拠:
- 容量: 64 件
- キー: ``"{script_id}:{params_hash}:{quality}"``
- 値: ``MeshData``
- 起動毎に空（永続化しない）
- スクリプトの mtime 変化で `invalidate(script_id)` する
"""

from __future__ import annotations

import hashlib
import json
from collections import OrderedDict

from .models import MeshData

DEFAULT_CAPACITY = 64


def make_key(script_id: str, params: dict[str, float | int | bool | str], quality: str) -> str:
    """Stable cache key from script id + parameters + quality."""
    serialized = json.dumps(params, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    params_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:16]
    return f"{script_id}:{params_hash}:{quality}"


class MeshCache:
    """Bounded LRU cache of `MeshData`."""

    def __init__(self, capacity: int = DEFAULT_CAPACITY) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self._capacity = capacity
        self._store: OrderedDict[str, MeshData] = OrderedDict()

    @property
    def capacity(self) -> int:
        return self._capacity

    def __len__(self) -> int:
        return len(self._store)

    def __contains__(self, key: object) -> bool:
        return key in self._store

    def get(self, key: str) -> MeshData | None:
        if key not in self._store:
            return None
        # 参照されたら最新側に移動
        self._store.move_to_end(key)
        return self._store[key]

    def put(self, key: str, value: MeshData) -> None:
        if key in self._store:
            self._store.move_to_end(key)
            self._store[key] = value
            return
        self._store[key] = value
        while len(self._store) > self._capacity:
            self._store.popitem(last=False)  # 最古を捨てる

    def invalidate(self, script_id: str) -> int:
        """Remove all entries belonging to `script_id`. Returns count removed."""
        prefix = f"{script_id}:"
        victims = [k for k in self._store if k.startswith(prefix)]
        for k in victims:
            del self._store[k]
        return len(victims)

    def clear(self) -> None:
        self._store.clear()
