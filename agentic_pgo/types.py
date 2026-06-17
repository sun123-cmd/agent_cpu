"""Common value objects used by the prototype."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple


@dataclass
class ToolCall:
    """A recorded invocation of an agent tool."""

    tool_name: str
    args: Tuple[Any, ...] = field(default_factory=tuple)
    kwargs: Dict[str, Any] = field(default_factory=dict)
    started_at: float = 0.0
    ended_at: float = 0.0
    optimized: bool = False
    artifact_id: Optional[str] = None
    result_summary: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def latency_s(self) -> float:
        return max(0.0, self.ended_at - self.started_at)

    def as_fingerprint_payload(self) -> Dict[str, Any]:
        """Return the stable subset of a call used for workload identity."""

        return {
            "tool_name": self.tool_name,
            "args": self.args,
            "kwargs": self.kwargs,
            "metadata": self.metadata,
        }
