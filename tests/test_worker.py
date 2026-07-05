"""Tests for cad_coworker.worker (T3.1: skeleton + mock executor)."""

from __future__ import annotations

import asyncio

import pytest

from cad_coworker.worker import BuildJob, BuildWorker


async def _drain_until(job: BuildJob, want_type: str, timeout: float = 1.0) -> dict:
    """Wait for `notify` queue to deliver a message of `want_type`."""
    async def _impl() -> dict:
        while True:
            msg = await job.notify.get()
            if msg["type"] == want_type:
                return msg
    return await asyncio.wait_for(_impl(), timeout=timeout)


@pytest.fixture
async def worker() -> BuildWorker:
    w = BuildWorker()
    await w.start()
    yield w
    await w.stop()


class TestBuildWorker:
    async def test_single_submit_returns_mock_result(self, worker: BuildWorker) -> None:
        job = BuildJob(
            request_id="r1",
            script_path=None,
            params={"WIDTH": 100.0, "HEIGHT": 30.0},
            quality="draft",
        )
        await worker.submit(job)

        accepted = await _drain_until(job, "accepted")
        assert accepted["request_id"] == "r1"

        result = await _drain_until(job, "result")
        assert result["request_id"] == "r1"
        assert result["data"]["echo"] is True
        assert result["data"]["params"] == {"WIDTH": 100.0, "HEIGHT": 30.0}
        assert result["data"]["quality"] == "draft"

    async def test_stale_job_is_cancelled_when_overwritten(self, worker: BuildWorker) -> None:
        # 最初のジョブをキューに入れる（実行を待たせるため、まず別の遅いジョブで占有させたいが
        # mock executor は速いので、_run_loop が回らないうちに 2 件入れる）。
        # _run_loop は await self._queue.get() で 1 件取り出して実行中のため、
        # ・job_a を put → run_loop が即取り出して mock 実行
        # ・直後に job_b と job_c を連続 submit → job_b は queue maxsize=1 で待ち、
        #   job_c が来たとき job_b は破棄される
        slow_job = BuildJob(
            request_id="slow",
            script_path=None,
            params={},
        )
        await worker.submit(slow_job)
        # slow が実行中になるよう少し待つ
        await asyncio.sleep(0)

        job_b = BuildJob(request_id="b", script_path=None, params={"v": 1})
        job_c = BuildJob(request_id="c", script_path=None, params={"v": 2})

        await worker.submit(job_b)
        await worker.submit(job_c)

        # b は cancelled の通知を受ける
        cancelled = await _drain_until(job_b, "cancelled")
        assert cancelled["request_id"] == "b"

        # c は result が来る
        result_c = await _drain_until(job_c, "result")
        assert result_c["data"]["params"] == {"v": 2}

    async def test_accepted_is_delivered_before_result(self, worker: BuildWorker) -> None:
        job = BuildJob(request_id="x", script_path=None, params={})
        await worker.submit(job)
        order: list[str] = []
        for _ in range(2):
            msg = await asyncio.wait_for(job.notify.get(), timeout=1.0)
            order.append(msg["type"])
        assert order == ["accepted", "result"]
