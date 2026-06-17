# ATP-GO: Agentic Tool Profile-Guided Optimization

## Thesis

Long-running agentic tasks do not only have hot functions. They have hot
tool-call patterns: repeated searches, repeated file reads, repeated test
selection, repeated browser navigation, repeated package manager calls, and
repeated cross-session exploration. ATP-GO treats the agent-tool interaction
graph as the profile target and uses early tool calls to specialize later tool
calls.

The goal is to speed up reviewed post-warmup tool calls by at least +150%
improvement, represented as `speedup_ratio >= 2.5`, while preserving baseline
tool semantics.

## Core Innovations

- Tool-level PGO: optimize repeated tool workloads, not only native binaries.
- Profile-guided tool specialization: convert early call traces into concrete
  artifacts such as indexes, warmed workers, dependency graphs, fusion plans,
  browser snapshots, or binary PGO builds.
- State-guarded artifacts: bind artifacts to workload and workspace state, then
  verify optimized results against baseline results before trusting them.
- Effect-aware safety: classify tools by side effect. This prototype optimizes
  read-only search; mutation tools would require snapshots, transactions, or
  isolated worktrees.
- Cross-session reuse: store artifacts under stable workload fingerprints so
  sessions spawned by the same long task can share warm state.
- PBR closed loop: Profile, Build, and Review are explicit measured phases.

## Architecture

```text
Agent
  |
  v
ToolProxy --------------> Trace / ProfileBuilder
  |                              |
  v                              v
Baseline Tool              Planner / Hot Pattern Miner
  |                              |
  |                              v
  |                        Artifact Builder
  |                              |
  v                              v
Guard / Validator <------ ArtifactStore
  |
  v
Optimized Tool Path
  |
  v
Telemetry + Rollback
```

## Execution Flow

1. Profile: `ToolProxy` records early calls, latency, arguments, metadata, and
   result summaries.
2. Plan: `Planner` summarizes the profile and decides whether an optimization
   has enough expected reuse to amortize build cost.
3. Build: `ArtifactBuilder` creates a reusable optimization artifact. In this
   MVP, it creates a substring-preserving n-gram inverted index.
4. Run: subsequent calls use the optimized artifact when available.
5. Review: `Guard` compares optimized output against baseline output. If the
   comparison fails, `Rollback` deletes the artifact and disables the optimized
   path.
6. Measure: the PBR harness reports baseline latency, optimized latency,
   speedup, correctness, and whether the +150% target passed.

## Safety Model

ATP-GO separates tools into effect classes:

- Pure read: search, list, read, diff. Cache, reorder, prefetch, and index are
  allowed with guards.
- Deterministic local compute: parse, lint, typecheck, test discovery. Guarded
  cache and warm workers are allowed.
- External read: web/API calls. TTL cache and validation are allowed.
- Local mutation: file edits, local build outputs. Require snapshots or an
  isolated worktree.
- External mutation or irreversible action: push, deploy, email, payment.
  Profiling only by default.

This prototype implements the pure-read case. Correctness is checked with exact
normalized result comparison: path, line number, and line text must match the
baseline.

## Prototype Scope

Implemented paths:

- `agentic_pgo.ToolProxy`
- `agentic_pgo.WorkloadFingerprinter`
- `agentic_pgo.ProfileBuilder` and `agentic_pgo.Planner`
- `agentic_pgo.ArtifactStore`
- `agentic_pgo.Guard` and `agentic_pgo.Rollback`
- `agentic_pgo.TextSearchOptimizer`
- `benchmarks/text_search_pbr.py`

The text-search optimizer uses a n-gram candidate index plus final substring
filtering. This preserves the baseline substring-search semantics while
avoiding repeated disk scans for long post-warmup workloads.

## Evaluation

Primary metric:

```text
speedup_ratio = baseline_subsequent_tool_latency / optimized_subsequent_tool_latency
target_passed = correctness_passed and speedup_ratio >= 2.5
```

Secondary metrics:

- artifact build latency
- plan latency
- artifact size
- correctness pass/fail
- rollback behavior on stale artifacts
- substring semantic coverage
- invalid encoding parity with baseline

The default PBR benchmark creates a deterministic workspace, profiles repeated
search calls, builds the n-gram index, reviews correctness, and verifies the
speedup target as a hard gate.

## Path to a Conference-Scale System

The MVP is intentionally narrow. A full system would add:

- tool-call graph mining with data-dependency and downstream-utility weights
- command fusion for `search -> read -> line-slice` workflows
- persistent workers for tests, linters, and language servers
- cross-session artifact namespaces and lock-free readers
- bandit-based optimizer selection
- binary PGO/BOLT/AutoFDO only for CPU-bound native tools
- richer state guards for dependency slices instead of whole-workspace checks
- workload suites based on SWE-bench, monorepos, multi-agent tasks, and
  long-horizon research sessions
