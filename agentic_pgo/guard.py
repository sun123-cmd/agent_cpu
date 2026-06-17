"""Correctness guard and rollback utilities."""

from __future__ import annotations

from typing import Iterable, List, Mapping, Sequence

from .artifacts import ArtifactStore


def _normalize_results(results: Iterable[Mapping[str, object]]) -> List[tuple]:
    normalized = []
    for item in results:
        normalized.append(
            (
                str(item.get("path", "")),
                int(item.get("line", 0)),
                str(item.get("text", "")),
            )
        )
    return sorted(normalized)


class Guard:
    """Validate that optimized tool results match the baseline."""

    def compare_search_results(
        self,
        baseline_results: Sequence[Mapping[str, object]],
        optimized_results: Sequence[Mapping[str, object]],
    ) -> bool:
        return _normalize_results(baseline_results) == _normalize_results(
            optimized_results
        )


class Rollback:
    """Disable a failed optimization artifact."""

    def __init__(self, store: ArtifactStore) -> None:
        self.store = store
        self.disabled_artifacts: List[str] = []

    def rollback_artifact(self, artifact_id: str, *, reason: str = "") -> None:
        self.store.delete(artifact_id)
        self.disabled_artifacts.append(artifact_id)
