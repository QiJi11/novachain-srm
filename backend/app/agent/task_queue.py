"""Bounded async task execution queue with concurrency semaphore and backpressure telemetry."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

T = TypeVar("T")


class QueueBackpressureError(RuntimeError):
    """Raised when pending async audit tasks exceed max_pending capacity."""


class BoundedQuoteTaskQueue:
    """Bounds concurrent LangGraph quote executions and tracks queue depth metrics."""

    def __init__(self, max_concurrency: int = 8, max_pending: int = 64) -> None:
        self.max_concurrency = max(1, max_concurrency)
        self.max_pending = max(1, max_pending)
        self._sem: asyncio.Semaphore | None = None
        self._sem_loop_id: int | None = None
        self._lock = threading.Lock()
        self._queued = 0
        self._active = 0
        self._completed = 0
        self._failed = 0
        self._rejected = 0

    def _get_semaphore(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        loop_id = id(loop)
        if self._sem is None or self._sem_loop_id != loop_id:
            self._sem = asyncio.Semaphore(self.max_concurrency)
            self._sem_loop_id = loop_id
        return self._sem

    def try_reserve_slot(self) -> bool:
        """Reserve a pending queue slot before scheduling background execution."""
        with self._lock:
            if (self._queued + self._active) >= self.max_pending:
                self._rejected += 1
                return False
            self._queued += 1
            return True

    async def run_reserved(self, fn: Callable[..., Awaitable[T]], *args: Any, **kwargs: Any) -> T:
        """Execute a reserved coroutine under bounded semaphore concurrency."""
        sem = self._get_semaphore()
        async with sem:
            with self._lock:
                self._queued = max(0, self._queued - 1)
                self._active += 1
            try:
                result = await fn(*args, **kwargs)
                with self._lock:
                    self._completed += 1
                return result
            except Exception:
                with self._lock:
                    self._failed += 1
                raise
            finally:
                with self._lock:
                    self._active = max(0, self._active - 1)

    async def submit(self, fn: Callable[..., Awaitable[T]], *args: Any, **kwargs: Any) -> T:
        """Reserve and execute immediately, raising QueueBackpressureError when saturated."""
        if not self.try_reserve_slot():
            raise QueueBackpressureError(
                f"Task queue saturated (max_pending={self.max_pending})"
            )
        return await self.run_reserved(fn, *args, **kwargs)

    def metrics(self) -> dict[str, int]:
        with self._lock:
            return {
                "max_concurrency": self.max_concurrency,
                "max_pending": self.max_pending,
                "queued_tasks": self._queued,
                "active_tasks": self._active,
                "completed_tasks": self._completed,
                "failed_tasks": self._failed,
                "rejected_backpressure": self._rejected,
            }
