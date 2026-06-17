"""Agentic Tool PGO research prototype.

The package provides a tiny profile-guided optimization loop for agent tools:
record tool calls, fingerprint repeated workloads, plan an optimization, build
an artifact, then guard the optimized path with correctness checks.
"""

from .artifacts import ArtifactMetadata, ArtifactStore
from .fingerprint import WorkloadFingerprinter
from .guard import Guard, Rollback
from .planner import OptimizationPlan, Planner, ProfileBuilder, ProfileSummary
from .proxy import ToolProxy
from .text_search import (
    InvertedIndex,
    TextSearchOptimizer,
    baseline_text_search,
    build_inverted_index_artifact,
)
from .types import ToolCall

__all__ = [
    "ArtifactMetadata",
    "ArtifactStore",
    "Guard",
    "InvertedIndex",
    "OptimizationPlan",
    "Planner",
    "ProfileBuilder",
    "ProfileSummary",
    "Rollback",
    "TextSearchOptimizer",
    "ToolCall",
    "ToolProxy",
    "WorkloadFingerprinter",
    "baseline_text_search",
    "build_inverted_index_artifact",
]
