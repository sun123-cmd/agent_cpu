#!/usr/bin/env python3
"""Run the Agentic Tool PGO text-search PBR benchmark."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agentic_pgo.pbr import dumps_metrics, run_text_search_pbr_benchmark


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=220)
    parser.add_argument("--lines", type=int, default=180)
    parser.add_argument("--tokens", type=int, default=12)
    parser.add_argument("--review-repetitions", type=int, default=8)
    args = parser.parse_args()

    metrics = run_text_search_pbr_benchmark(
        file_count=args.files,
        lines_per_file=args.lines,
        token_count=args.tokens,
        review_repetitions=args.review_repetitions,
    )
    print(dumps_metrics(metrics))
    return 0 if metrics["target_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
