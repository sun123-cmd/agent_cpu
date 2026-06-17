from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from agentic_pgo import ArtifactStore, Guard, Planner, TextSearchOptimizer
from agentic_pgo.text_search import baseline_text_search


class TextSearchOptimizerTests(unittest.TestCase):
    def test_inverted_index_matches_baseline_for_token_queries(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "workspace"
            root.mkdir()
            (root / "a.txt").write_text(
                "alpha pgo_token_001\nbeta pgo_token_002\n",
                encoding="utf-8",
            )
            (root / "b.txt").write_text(
                "gamma pgo_token_001\n",
                encoding="utf-8",
            )
            store = ArtifactStore(Path(temp_dir) / "artifacts")
            optimizer = TextSearchOptimizer(
                root,
                store,
                planner=Planner(min_repetitions=2),
            )

            optimizer.observe_baseline(["pgo_token_001", "pgo_token_002"])
            plan = optimizer.plan()
            artifact = optimizer.build(plan)

            self.assertTrue(plan.should_build)
            self.assertIsNotNone(artifact)
            self.assertTrue(store.exists(artifact.artifact_id))
            baseline = baseline_text_search(root, "pgo_token_001")
            optimized = optimizer.optimized_search("pgo_token_001")
            self.assertTrue(Guard().compare_search_results(baseline, optimized))
            self.assertEqual(len(optimized), 2)

    def test_index_preserves_substring_search_semantics(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "workspace"
            root.mkdir()
            (root / "a.txt").write_text(
                "alpha pgo_token_001\nbeta not_related\n",
                encoding="utf-8",
            )
            (root / "b.txt").write_text(
                "gamma pgo_token_002\nshort pg\n",
                encoding="utf-8",
            )
            store = ArtifactStore(Path(temp_dir) / "artifacts")
            optimizer = TextSearchOptimizer(
                root,
                store,
                planner=Planner(min_repetitions=1),
            )

            optimizer.observe_baseline(["pgo"])
            optimizer.build(optimizer.plan())

            for query in ("pgo", "token_00", "pg"):
                baseline = baseline_text_search(root, query)
                optimized = optimizer.optimized_search(query)
                self.assertTrue(
                    Guard().compare_search_results(baseline, optimized),
                    msg=f"substring query {query!r} must match baseline",
                )

    def test_profile_only_records_new_baseline_calls(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "workspace"
            root.mkdir()
            (root / "a.txt").write_text("pgo_token_001\n", encoding="utf-8")
            store = ArtifactStore(Path(temp_dir) / "artifacts")
            optimizer = TextSearchOptimizer(root, store)

            optimizer.observe_baseline(["pgo_token_001"])
            optimizer.observe_baseline(["missing"])

            self.assertEqual(len(optimizer.baseline_proxy.calls), 2)
            self.assertEqual(len(optimizer.profile.calls), 2)

    def test_build_skips_bad_encoding_like_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "workspace"
            root.mkdir()
            (root / "good.txt").write_text("pgo_token_001\n", encoding="utf-8")
            (root / "bad.txt").write_bytes(b"\xff\xfe\x00")
            store = ArtifactStore(Path(temp_dir) / "artifacts")
            optimizer = TextSearchOptimizer(
                root,
                store,
                planner=Planner(min_repetitions=1),
            )

            optimizer.observe_baseline(["pgo_token_001"])
            artifact = optimizer.build(optimizer.plan())

            self.assertIsNotNone(artifact)
            self.assertTrue(optimizer.review_correctness(["pgo_token_001"]))
            self.assertEqual(optimizer.index.skipped_files, 1)

    def test_review_rolls_back_on_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "workspace"
            root.mkdir()
            path = root / "a.txt"
            path.write_text("pgo_token_001\n", encoding="utf-8")
            store = ArtifactStore(Path(temp_dir) / "artifacts")
            optimizer = TextSearchOptimizer(
                root,
                store,
                planner=Planner(min_repetitions=1),
            )

            optimizer.observe_baseline(["pgo_token_001"])
            artifact = optimizer.build(optimizer.plan())
            self.assertIsNotNone(artifact)
            path.write_text("pgo_token_001 changed\npgo_token_001 again\n", encoding="utf-8")

            self.assertFalse(optimizer.review_correctness(["pgo_token_001"]))
            self.assertFalse(store.exists(artifact.artifact_id))
            self.assertIsNone(optimizer.index)


if __name__ == "__main__":
    unittest.main()
