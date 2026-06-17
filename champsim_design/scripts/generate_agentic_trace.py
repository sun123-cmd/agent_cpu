#!/usr/bin/env python3
"""Generate a deterministic ChampSim trace for an agentic PGO memory stream.

The trace models the post-warmup portion of repeated agent tool calls. A single
hot load IP walks posting-list-like memory with a stable cache-line delta. This
is intentionally different from next-line streaming: the useful next block is
several cache lines away, matching sparse index/posting-list traversals created
by tool-level PGO artifacts.
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path

TRACE_STRUCT = struct.Struct("<QBB2B4B2Q4Q")
LINE_SIZE = 64


def instruction(
    *,
    ip: int,
    is_branch: int = 0,
    branch_taken: int = 0,
    destination_registers: tuple[int, int] = (0, 0),
    source_registers: tuple[int, int, int, int] = (0, 0, 0, 0),
    destination_memory: tuple[int, int] = (0, 0),
    source_memory: tuple[int, int, int, int] = (0, 0, 0, 0),
) -> bytes:
    return TRACE_STRUCT.pack(
        ip,
        is_branch,
        branch_taken,
        *destination_registers,
        *source_registers,
        *destination_memory,
        *source_memory,
    )


def generate_trace(
    output: Path,
    *,
    tool_calls: int,
    loads_per_call: int,
    compute_per_load: int,
    stride_lines: int,
    base_address: int,
    dependent_loads: bool,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    load_ip = 0x400100
    alu_ip = 0x400180
    branch_ip = 0x4001F0
    address = base_address

    with output.open("wb") as handle:
        for call_id in range(tool_calls):
            stream_base = base_address + call_id * loads_per_call * stride_lines * LINE_SIZE
            address = stream_base
            for load_index in range(loads_per_call):
                handle.write(
                    instruction(
                        ip=load_ip,
                        destination_registers=(1 if dependent_loads else 3, 0),
                        source_registers=(1 if dependent_loads else 2, 0, 0, 0),
                        source_memory=(address, 0, 0, 0),
                    )
                )
                for compute_index in range(compute_per_load):
                    handle.write(
                        instruction(
                            ip=alu_ip + compute_index * 4,
                            destination_registers=(4, 0),
                            source_registers=(3, 4, 0, 0),
                        )
                    )
                if load_index % 31 == 30:
                    handle.write(
                        instruction(
                            ip=branch_ip,
                            is_branch=1,
                            branch_taken=1,
                            source_registers=(25, 26, 0, 0),
                        )
                    )
                address += stride_lines * LINE_SIZE


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("champsim_design/traces/agentic_sparse_index.champsimtrace"))
    parser.add_argument("--tool-calls", type=int, default=160)
    parser.add_argument("--loads-per-call", type=int, default=256)
    parser.add_argument("--compute-per-load", type=int, default=2)
    parser.add_argument("--stride-lines", type=int, default=4)
    parser.add_argument("--base-address", type=lambda text: int(text, 0), default=0x1000_0000)
    parser.add_argument(
        "--independent-loads",
        action="store_true",
        help="Do not add a register dependency from each load to the next load.",
    )
    args = parser.parse_args()

    generate_trace(
        args.output,
        tool_calls=args.tool_calls,
        loads_per_call=args.loads_per_call,
        compute_per_load=args.compute_per_load,
        stride_lines=args.stride_lines,
        base_address=args.base_address,
        dependent_loads=not args.independent_loads,
    )
    instruction_count = args.tool_calls * args.loads_per_call * (args.compute_per_load + 1)
    instruction_count += args.tool_calls * (args.loads_per_call // 31)
    print(f"wrote {args.output} with approx {instruction_count} instructions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
