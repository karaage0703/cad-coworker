"""Tests for cad_coworker.worker timeout handling (T3.4).

ポイント:
- 実際の CadQuery スクリプトが無限ループだとスレッドを停められず、pytest 全体が
  ハングしてしまう（OCC は中断不可、design.md 6.3 で「諦めて次のジョブを受ける」
  と明記されている）。
- そこで `cad_coworker.worker.build` を `time.sleep` に差し替えてタイムアウト機構を
  検証する。スレッドは数秒で勝手に終わるので pytest 終了が詰まらない。
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

import pytest

from cad_coworker.worker import (
    BuildError,
    BuildJob,
    BuildTimeout,
    BuildWorker,
)


@pytest.fixture
def slow_build(monkeypatch: pytest.MonkeyPatch) -> None:
    """`build()` を 2 秒寝るだけの関数に差し替える。"""
    def _slow(*_args: object, **_kwargs: object) -> object:
        time.sleep(2.0)
        raise AssertionError("should have timed out before returning")
    monkeypatch.setattr("cad_coworker.worker.build", _slow)


class TestWorkerTimeout:
    async def test_slow_build_triggers_error_within_timeout(
        self, slow_build: None, tmp_path: Path
    ) -> None:
        w = BuildWorker(build_timeout_sec=0.3)
        await w.start()
        try:
            job = BuildJob(
                request_id="t1",
                script_path=tmp_path / "fake.py",  # 実体は使われない
                params={},
                quality="draft",
            )
            await w.submit(job)
            seen: list[dict] = []
            for _ in range(2):
                msg = await asyncio.wait_for(job.notify.get(), timeout=3.0)
                seen.append(msg)
            assert seen[0]["type"] == "accepted"
            assert seen[1]["type"] == "error"
            assert "BuildTimeout" in seen[1]["message"]
        finally:
            await w.stop()


def test_build_timeout_class_is_subclass_of_build_error() -> None:
    # except BuildError で一括キャッチできることを保証
    assert issubclass(BuildTimeout, BuildError)
