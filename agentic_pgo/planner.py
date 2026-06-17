"""Profile builder and optimization planner."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List

from .fingerprint import WorkloadFingerprinter
from .types import ToolCall


@dataclass
class ProfileSummary:
    workload_fingerprint: str
    tool_name: str
    calls: int
    total_latency_s: float
    average_latency_s: float
    optimized_calls: int = 0
    metadata: Dict[str, object] = field(default_factory=dict)


@dataclass
class OptimizationPlan:
    workload_fingerprint: str
    strategy: str
    artifact_kind: str
    should_build: bool
    reason: str
    expected_reuse: int


class ProfileBuilder:
    """Accumulate tool calls into summaries consumed by the planner."""

    def __init__(self) -> None:
        self.calls: List[ToolCall] = []

    def add_call(self, call: ToolCall) -> None:
        self.calls.append(call)

    def extend(self, calls: Iterable[ToolCall]) -> None:
        self.calls.extend(calls)

    def summarize(self) -> ProfileSummary:
        if not self.calls:
            return ProfileSummary(
                workload_fingerprint=WorkloadFingerprinter.fingerprint_calls([]),
                tool_name="",
                calls=0,
                total_latency_s=0.0,
                average_latency_s=0.0,
            )
        total_latency = sum(call.latency_s for call in self.calls)
        tool_name = self.calls[0].tool_name
        metadata: Dict[str, object] = {}
        for call in self.calls:
            for key, value in call.metadata.items():
                metadata.setdefault(key, value)
        return ProfileSummary(
            workload_fingerprint=WorkloadFingerprinter.fingerprint_calls(self.calls),
            tool_name=tool_name,
            calls=len(self.calls),
            total_latency_s=total_latency,
            average_latency_s=total_latency / len(self.calls),
            optimized_calls=sum(1 for call in self.calls if call.optimized),
            metadata=metadata,
        )


class Planner:
    """Choose an optimization based on simple profile heuristics."""

    def __init__(self, *, min_repetitions: int = 3) -> None:
        self.min_repetitions = min_repetitions

    def plan(self, profile: ProfileSummary) -> OptimizationPlan:
        if (
            profile.tool_name == "workspace_text_search"
            and profile.calls >= self.min_repetitions
        ):
            return OptimizationPlan(
                workload_fingerprint=profile.workload_fingerprint,
                strategy="build_inverted_index",
                artifact_kind="inverted_index",
                should_build=True,
                reason=(
                    "Repeated workspace text search observed; build a reusable "
                    "substring-preserving n-gram inverted index artifact."
                ),
                expected_reuse=profile.calls,
            )
        return OptimizationPlan(
            workload_fingerprint=profile.workload_fingerprint,
            strategy="baseline_only",
            artifact_kind="",
            should_build=False,
            reason="No repeated optimizable workload crossed the threshold.",
            expected_reuse=0,
        )
