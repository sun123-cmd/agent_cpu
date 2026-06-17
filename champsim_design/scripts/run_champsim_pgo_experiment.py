#!/usr/bin/env python3
"""Build and run the ChampSim Agentic PGO architecture experiment."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
CHAMPSIM_ROOT = REPO_ROOT / "third_party" / "ChampSim"
TRACE_PATH = REPO_ROOT / "champsim_design" / "traces" / "agentic_sparse_index.champsimtrace"
RESULT_DIR = REPO_ROOT / "champsim_design" / "results"
PROFILE_PATH = REPO_ROOT / "champsim_design" / "profiles" / "agentic_sparse_index_profile.json"
PROFILE_HEADER_PATH = CHAMPSIM_ROOT / "prefetcher" / "agent_pgo_profile_delta" / "generated_profile.inc"
PREFETCHER_OVERLAY_PATH = REPO_ROOT / "champsim_design" / "overlay" / "prefetcher"
MAKEFILE_PATCH_PATH = REPO_ROOT / "champsim_design" / "patches" / "champsim_space_path_makefile.patch"
TRACE_PARAMS = {
    "tool_calls": 160,
    "loads_per_call": 256,
    "compute_per_load": 2,
    "stride_lines": 4,
    "base_address": "0x10000000",
    "dependent_loads": True,
}
CONFIGS = {
    "no_prefetch": REPO_ROOT / "champsim_design" / "configs" / "no_prefetch.json",
    "next_line_l2": REPO_ROOT / "champsim_design" / "configs" / "next_line_l2.json",
    "ip_stride_l2": REPO_ROOT / "champsim_design" / "configs" / "ip_stride_l2.json",
    "agent_pgo_delta_l2": REPO_ROOT / "champsim_design" / "configs" / "agent_pgo_delta_l2.json",
    "agent_pgo_delta_l1d": REPO_ROOT / "champsim_design" / "configs" / "agent_pgo_delta_l1d.json",
    "agent_pgo_profile_delta_l2": REPO_ROOT / "champsim_design" / "configs" / "agent_pgo_profile_delta_l2.json",
}
BINARIES = {
    "no_prefetch": CHAMPSIM_ROOT / "bin" / "champsim_no_prefetch",
    "next_line_l2": CHAMPSIM_ROOT / "bin" / "champsim_next_line_l2",
    "ip_stride_l2": CHAMPSIM_ROOT / "bin" / "champsim_ip_stride_l2",
    "agent_pgo_delta_l2": CHAMPSIM_ROOT / "bin" / "champsim_agent_pgo_delta_l2",
    "agent_pgo_delta_l1d": CHAMPSIM_ROOT / "bin" / "champsim_agent_pgo_delta_l1d",
    "agent_pgo_profile_delta_l2": CHAMPSIM_ROOT / "bin" / "champsim_agent_pgo_profile_delta_l2",
}


def run(cmd: list[str], *, cwd: Path, capture: bool = False) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(cmd), file=sys.stderr)
    return subprocess.run(
        cmd,
        cwd=cwd,
        check=True,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture else None,
    )


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_revision(path: Path) -> str | None:
    try:
        completed = run(["git", "rev-parse", "HEAD"], cwd=path, capture=True)
    except subprocess.CalledProcessError:
        return None
    return (completed.stdout or "").strip() or None


def patch_is_applied(patch_path: Path) -> bool:
    completed = subprocess.run(
        ["git", "apply", "--reverse", "--check", str(patch_path)],
        cwd=CHAMPSIM_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return completed.returncode == 0


def install_champsim_overlay() -> None:
    if not CHAMPSIM_ROOT.exists():
        raise FileNotFoundError(f"ChampSim checkout is missing: {CHAMPSIM_ROOT}")

    for module_path in PREFETCHER_OVERLAY_PATH.iterdir():
        if module_path.is_dir():
            destination = CHAMPSIM_ROOT / "prefetcher" / module_path.name
            shutil.copytree(module_path, destination, dirs_exist_ok=True)

    if MAKEFILE_PATCH_PATH.exists() and not patch_is_applied(MAKEFILE_PATCH_PATH):
        run(["git", "apply", str(MAKEFILE_PATCH_PATH)], cwd=CHAMPSIM_ROOT)


def ensure_profile_artifact() -> None:
    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    entries = profile.get("entries", [])
    initializer_rows = []
    for entry in entries:
        ip = int(str(entry["ip"]), 0)
        delta_lines = int(entry["delta_lines"])
        degree = int(entry["degree"])
        initializer_rows.append(f"{{0x{ip:x}, {delta_lines}, {degree}}}")

    content = (
        f"constexpr static std::array<profile_entry, {len(initializer_rows)}> PROFILE = "
        f"{{{{{', '.join(initializer_rows)}}}}};\n"
    )
    if not PROFILE_HEADER_PATH.exists() or PROFILE_HEADER_PATH.read_text(encoding="utf-8") != content:
        PROFILE_HEADER_PATH.write_text(content, encoding="utf-8")


def ensure_trace(*, reuse_existing: bool) -> None:
    if reuse_existing and TRACE_PATH.exists():
        return
    run(
        [
            sys.executable,
            str(REPO_ROOT / "champsim_design" / "scripts" / "generate_agentic_trace.py"),
            "--output",
            str(TRACE_PATH),
            "--tool-calls",
            str(TRACE_PARAMS["tool_calls"]),
            "--loads-per-call",
            str(TRACE_PARAMS["loads_per_call"]),
            "--compute-per-load",
            str(TRACE_PARAMS["compute_per_load"]),
            "--stride-lines",
            str(TRACE_PARAMS["stride_lines"]),
            "--base-address",
            str(TRACE_PARAMS["base_address"]),
        ],
        cwd=REPO_ROOT,
    )


def configure_and_build(config_name: str) -> None:
    config = CONFIGS[config_name]
    run(["./config.sh", str(config)], cwd=CHAMPSIM_ROOT)
    for module_name in ("agent_pgo_delta", "agent_pgo_profile_delta"):
        for stale_object in (CHAMPSIM_ROOT / ".csconfig" / "modules" / "prefetcher" / module_name).glob("*.o"):
            stale_object.unlink()
    run(["make", "-j2"], cwd=CHAMPSIM_ROOT)


def run_simulation(config_name: str, *, warmup: int, simulation: int) -> str:
    binary = BINARIES[config_name]
    completed = run(
        [
            str(binary),
            "--warmup-instructions",
            str(warmup),
            "--simulation-instructions",
            str(simulation),
            str(TRACE_PATH),
        ],
        cwd=CHAMPSIM_ROOT,
        capture=True,
    )
    return completed.stdout or ""


def parse_metric(patterns: list[str], text: str) -> float | None:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return float(match.group(1))
    return None


def parse_prefetch_stats(text: str) -> dict[str, Any]:
    stats: dict[str, Any] = {}
    for line in text.splitlines():
        access_match = re.search(
            r"cpu0->(?P<name>\S+)\s+PREFETCH\s+ACCESS:\s*(?P<access>[0-9]+)\s+HIT:\s*(?P<hit>[0-9]+)\s+MISS:\s*(?P<miss>[0-9]+)\s+MISS_MERGE:\s*(?P<miss_merge>[0-9]+)",
            line,
        )
        if access_match:
            cache = access_match.group("name")
            entry = stats.setdefault(cache, {})
            entry["access"] = {
                key: int(access_match.group(key))
                for key in ("access", "hit", "miss", "miss_merge")
            }
            continue

        request_match = re.search(
            r"cpu0->(?P<name>\S+)\s+PREFETCH REQUESTED:\s*(?P<requested>[0-9]+)\s+ISSUED:\s*(?P<issued>[0-9]+)\s+USEFUL:\s*(?P<useful>[0-9]+)\s+USELESS:\s*(?P<useless>[0-9]+)",
            line,
        )
        if request_match:
            cache = request_match.group("name")
            entry = stats.setdefault(cache, {})
            entry["requests"] = {
                key: int(request_match.group(key))
                for key in ("requested", "issued", "useful", "useless")
            }

    return stats


def parse_output(text: str) -> dict[str, Any]:
    roi_match = re.search(
        r"CPU\s+0\s+cumulative IPC:\s*([0-9.]+)\s+instructions:\s*([0-9]+)\s+cycles:\s*([0-9]+)",
        text,
        flags=re.IGNORECASE,
    )
    if roi_match:
        ipc = float(roi_match.group(1))
        instructions = int(roi_match.group(2))
        cycles = int(roi_match.group(3))
    else:
        ipc = parse_metric(
            [
                r"Simulation complete CPU\s+0\s+instructions:\s*[0-9]+\s+cycles:\s*[0-9]+\s+cumulative IPC:\s*([0-9.]+)",
                r"CPU\s+0\s+cumulative IPC:\s*([0-9.]+)",
            ],
            text,
        )
        instructions = None
        cycles = parse_metric(
            [
                r"Simulation complete CPU\s+0\s+instructions:\s*[0-9]+\s+cycles:\s*([0-9]+)",
            ],
            text,
        )
    return {
        "ipc": ipc,
        "instructions": instructions,
        "cycles": cycles,
        "prefetch": parse_prefetch_stats(text),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warmup", type=int, default=20000)
    parser.add_argument("--simulation", type=int, default=100000)
    parser.add_argument("--skip-overlay", action="store_true", help="Do not copy ChampSim overlay modules or apply local ChampSim patches.")
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--reuse-trace", action="store_true", help="Reuse an existing trace instead of regenerating the deterministic default.")
    parser.add_argument("--only", choices=sorted(CONFIGS), action="append")
    args = parser.parse_args()

    if not args.skip_overlay:
        install_champsim_overlay()
    ensure_profile_artifact()
    ensure_trace(reuse_existing=args.reuse_trace)
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    selected = args.only or list(CONFIGS)
    summary: dict[str, Any] = {
        "trace": str(TRACE_PATH),
        "trace_records": TRACE_PATH.stat().st_size // 64,
        "provenance": {
            "trace_sha256": file_sha256(TRACE_PATH),
            "profile_sha256": file_sha256(PROFILE_PATH),
            "generated_profile_header_sha256": file_sha256(PROFILE_HEADER_PATH),
            "trace_generator_sha256": file_sha256(REPO_ROOT / "champsim_design" / "scripts" / "generate_agentic_trace.py"),
            "runner_sha256": file_sha256(Path(__file__).resolve()),
            "champsim_revision": git_revision(CHAMPSIM_ROOT),
        },
        "workload": TRACE_PARAMS,
        "warmup_instructions": args.warmup,
        "simulation_instructions": args.simulation,
        "results": {},
    }

    for config_name in selected:
        if not args.skip_build:
            configure_and_build(config_name)
        raw_output = run_simulation(config_name, warmup=args.warmup, simulation=args.simulation)
        raw_path = RESULT_DIR / f"{config_name}.out"
        raw_path.write_text(raw_output, encoding="utf-8")
        summary["results"][config_name] = {
            "raw_output": str(raw_path),
            "config_sha256": file_sha256(CONFIGS[config_name]),
            "binary_sha256": file_sha256(BINARIES[config_name]),
            **parse_output(raw_output),
        }

    baseline_ipc = summary["results"].get("no_prefetch", {}).get("ipc")
    if baseline_ipc:
        for result in summary["results"].values():
            ipc = result.get("ipc")
            if ipc:
                result["speedup_vs_no_prefetch"] = ipc / baseline_ipc
                result["improvement_percent_vs_no_prefetch"] = (ipc / baseline_ipc - 1.0) * 100.0

    summary_path = RESULT_DIR / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
