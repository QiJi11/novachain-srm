"""Structured TraceSpan persistence and real-time SSE pub/sub broker."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections import defaultdict
from typing import Any

from app.schemas import TraceSpan


class RunObservabilityBroker:
    """Persists TraceSpans to storage and broadcasts SSE events to connected clients."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._subscribers: dict[str, list[asyncio.Queue[str]]] = defaultdict(list)

    def subscribe(self, run_id: str) -> asyncio.Queue[str]:
        q: asyncio.Queue[str] = asyncio.Queue(maxsize=200)
        self._subscribers[run_id].append(q)
        return q

    def unsubscribe(self, run_id: str, q: asyncio.Queue[str]) -> None:
        subs = self._subscribers.get(run_id)
        if subs and q in subs:
            subs.remove(q)

    def emit_event(self, run_id: str, event_type: str, payload: dict[str, Any]) -> None:
        frame = f"event: {event_type}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        for q in list(self._subscribers.get(run_id, [])):
            try:
                q.put_nowait(frame)
            except asyncio.QueueFull:
                pass

    def record_span(
        self,
        run_id: str,
        node_name: str,
        status: str,
        latency_ms: float,
        input_tokens: int = 0,
        output_tokens: int = 0,
        detail: dict[str, Any] | None = None,
    ) -> TraceSpan:
        # Blended rough cost estimation (CNY) for observability telemetry
        cost_cny = round((input_tokens * 0.001 + output_tokens * 0.004) / 1000.0, 5)
        span = TraceSpan(
            span_id=f"sp-{uuid.uuid4().hex[:10]}",
            run_id=run_id,
            node_name=node_name,
            status=status,  # type: ignore[arg-type]
            latency_ms=round(latency_ms, 2),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_cny=cost_cny,
            detail=detail or {},
        )
        self.store.add_trace_span(span)
        self.emit_event(run_id, "span", span.model_dump())
        return span
