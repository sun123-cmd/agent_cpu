"""Plan-Build-Review benchmark loop for the text-search optimizer."""

from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Sequence

from .artifacts import ArtifactStore
from .guard import Guard
from .planner import Planner
from .text_search import TextSearchOptimizer, baseline_text_search


def create_demo_workspace(
    root: Path,
    *,
    file_count: int = 220,
    lines_per_file: int = 180,
    token_count: int = 12,
) -> List[str]:
    """Create a deterministic text-search workload."""

    root.mkdir(parents=True, exist_ok=True)
    queries = [f"pgo_token_{index:03d}" for index in range(token_count)]
    filler = "alpha beta gamma delta epsilon zeta"
    for file_index in range(file_count):
        path = root / f"doc_{file_index:04d}.txt"
        with path.open("w", encoding="utf-8") as handle:
            for line_index in range(lines_per_file):
                token = queries[(file_index + line_index) % token_count]
                handle.write(
                    f"{filler} file_{file_index:04d} line_{line_index:04d} {token}\n"
                )
    return queries


def _measure_baseline(root: Path, queries: Sequence[str]) -> tuple[float, Dict[str, list]]:
    started_at = time.perf_counter()
    results = {query: baseline_text_search(root, query) for query in queries}
    return time.perf_counter() - started_at, results


def _measure_optimized(
    optimizer: TextSearchOptimizer,
    queries: Sequence[str],
) -> tuple[float, Dict[str, list]]:
    started_at = time.perf_counter()
    results = {query: optimizer.optimized_search(query) for query in queries}
    return time.perf_counter() - started_at, results


def run_text_search_pbr_benchmark(
    *,
    file_count: int = 220,
    lines_per_file: int = 180,
    token_count: int = 12,
    review_repetitions: int = 8,
    min_repetitions: int = 3,
    target_speedup: float = 2.5,
) -> Dict[str, object]:
    """Run the full PBR loop and return JSON-serializable metrics."""

    with tempfile.TemporaryDirectory(prefix="agentic-pgo-") as temp_dir:
        temp_path = Path(temp_dir)
        workspace = temp_path / "workspace"
        artifact_dir = temp_path / "artifacts"
        queries = create_demo_workspace(
            workspace,
            file_count=file_count,
            lines_per_file=lines_per_file,
            token_count=token_count,
        )
        workload_queries = list(queries) * review_repetitions
        store = ArtifactStore(artifact_dir)
        optimizer = TextSearchOptimizer(
            workspace,
            store,
            planner=Planner(min_repetitions=min_repetitions),
        )

        plan_started_at = time.perf_counter()
        optimizer.observe_baseline(workload_queries[:min_repetitions])
        plan = optimizer.plan()
        plan_latency = time.perf_counter() - plan_started_at

        build_started_at = time.perf_counter()
        artifact = optimizer.build(plan)
        build_latency = time.perf_counter() - build_started_at

        baseline_latency, baseline_results = _measure_baseline(
            workspace,
            workload_queries,
        )
        review_passed = optimizer.review_correctness(queries)
        optimized_latency, optimized_results = _measure_optimized(
            optimizer,
            workload_queries,
        )

        speedup_ratio = (
            baseline_latency / optimized_latency if optimized_latency > 0.0 else float("inf")
        )
        improvement_percent = (speedup_ratio - 1.0) * 100.0
        correctness_passed = review_passed and _same_search_results(
            baseline_results,
            optimized_results,
        )
        target_passed = bool(correctness_passed and speedup_ratio >= target_speedup)

        return {
            "benchmark": "text_search_pbr",
            "baseline_latency": baseline_latency,
            "optimized_latency": optimized_latency,
            "speedup_ratio": speedup_ratio,
            "improvement_percent": improvement_percent,
            "correctness_passed": bool(correctness_passed),
            "target_passed": target_passed,
            "target_speedup": target_speedup,
            "phases": {
                "plan": {
                    "latency": plan_latency,
                    "strategy": plan.strategy,
                    "should_build": plan.should_build,
                    "reason": plan.reason,
                },
                "build": {
                    "latency": build_latency,
                    "artifact_id": artifact.artifact_id if artifact else None,
                    "artifact_size_bytes": artifact.size_bytes if artifact else 0,
                },
                "review": {
                    "queries": len(workload_queries),
                    "unique_queries": len(queries),
                    "result_count_sample": {
                        query: len(baseline_results[query]) for query in queries[:3]
                    },
                },
            },
        }


def _same_search_results(
    baseline_results: Dict[str, list],
    optimized_results: Dict[str, list],
) -> bool:
    if set(baseline_results) != set(optimized_results):
        return False
    guard = Guard()
    return all(
        guard.compare_search_results(baseline_results[key], optimized_results[key])
        for key in baseline_results
    )


def dumps_metrics(metrics: Dict[str, object]) -> str:
    return json.dumps(metrics, indent=2, sort_keys=True)
