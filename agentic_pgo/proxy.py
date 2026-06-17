"""Tool proxy that records latency and call metadata."""

from __future__ import annotations

import time
from typing import Any, Callable, Dict, List, Optional

from .types import ToolCall


def _summarize_result(result: Any) -> str:
    if isinstance(result, list):
        return f"list[{len(result)}]"
    if isinstance(result, dict):
        return f"dict[{len(result)}]"
    return type(result).__name__


class ToolProxy:
    """Wrap a callable tool and record each invocation as a ToolCall."""

    def __init__(
        self,
        tool_name: str,
        func: Callable[..., Any],
        *,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.tool_name = tool_name
        self.func = func
        self.metadata = metadata or {}
        self.calls: List[ToolCall] = []

    def __call__(
        self,
        *args: Any,
        optimized: bool = False,
        artifact_id: Optional[str] = None,
        **kwargs: Any,
    ) -> Any:
        started_at = time.perf_counter()
        result = self.func(*args, **kwargs)
        ended_at = time.perf_counter()
        self.calls.append(
            ToolCall(
                tool_name=self.tool_name,
                args=tuple(args),
                kwargs=dict(kwargs),
                started_at=started_at,
                ended_at=ended_at,
                optimized=optimized,
                artifact_id=artifact_id,
                result_summary=_summarize_result(result),
                metadata=dict(self.metadata),
            )
        )
        return result

    def clear(self) -> None:
        self.calls.clear()

    @property
    def total_latency_s(self) -> float:
        return sum(call.latency_s for call in self.calls)
