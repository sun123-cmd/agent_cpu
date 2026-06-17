from __future__ import annotations

import unittest

from agentic_pgo.pbr import run_text_search_pbr_benchmark


class PbrBenchmarkTests(unittest.TestCase):
    def test_benchmark_emits_required_metrics(self) -> None:
        metrics = run_text_search_pbr_benchmark(
            file_count=80,
            lines_per_file=80,
            token_count=4,
            review_repetitions=4,
            min_repetitions=2,
        )

        for key in (
            "baseline_latency",
            "optimized_latency",
            "speedup_ratio",
            "improvement_percent",
            "correctness_passed",
            "target_passed",
        ):
            self.assertIn(key, metrics)
        self.assertTrue(metrics["correctness_passed"])
        self.assertTrue(metrics["target_passed"])
        self.assertGreaterEqual(metrics["speedup_ratio"], metrics["target_speedup"])
        self.assertEqual(metrics["phases"]["plan"]["strategy"], "build_inverted_index")


if __name__ == "__main__":
    unittest.main()
