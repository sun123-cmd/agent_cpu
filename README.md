# Agentic Tool PGO Prototype

This workspace contains a self-contained research prototype for Agentic Tool
Profile-Guided Optimization (PGO). It records repeated tool calls, plans an
optimization, builds a reusable artifact, then reviews the optimized path for
correctness and speed.

The systems idea is that long-running agent workloads do not only have hot
functions; they have hot tool-call patterns. Early calls provide an online
profile of the agent-tool interaction graph, and later calls can run through
state-guarded, effect-aware artifacts such as indexes, warm daemons, command
fusion plans, dependency graphs, or optimized binaries.

The demo optimizer targets repeated workspace text search. Baseline execution
scans every text file for every query. After repeated calls are observed, the
planner builds a substring-preserving n-gram index artifact and subsequent
searches reuse that index. The optimized path still performs a final substring
filter, so it preserves baseline search semantics instead of narrowing the tool
to exact-token lookup.

## Research Contributions

- Tool-level PGO: the optimization target is a repeated agent tool workload,
  not only a native binary.
- Profile-guided tool specialization: a `ProfileBuilder` and `Planner` convert
  early tool calls into concrete artifact builds.
- State-guarded artifacts: artifact keys include the indexed workspace digest,
  and the review phase compares optimized output with baseline output.
- Effect-aware safety model: this MVP optimizes a read-only tool and uses
  `Guard` plus `Rollback` to disable stale or incorrect artifacts.
- PBR closed loop: Profile, Build, and Review are measured as explicit phases,
  with a hard `speedup_ratio >= 2.5` target for the reviewed tool calls.

## Components

- `ToolCall` and `ToolProxy`: wrap agent tools and record latency plus metadata.
- `WorkloadFingerprinter`: creates stable workload fingerprints.
- `ProfileBuilder` and `Planner`: summarize observed calls and choose an
  optimization plan.
- `ArtifactStore`: stores immutable JSON optimization artifacts.
- `Guard` and `Rollback`: verify optimized results against the baseline and
  remove failed artifacts.
- `TextSearchOptimizer`: concrete optimizer for repeated text-search workloads.

## Run the Benchmark

```bash
python3 benchmarks/text_search_pbr.py
```

The benchmark prints JSON with these required top-level fields:

- `baseline_latency`
- `optimized_latency`
- `speedup_ratio`
- `improvement_percent`
- `correctness_passed`
- `target_passed`

The target is a +150% improvement, represented as:

```text
speedup_ratio >= 2.5
```

You can tune workload size:

```bash
python3 benchmarks/text_search_pbr.py --files 300 --lines 220 --tokens 12 --review-repetitions 8
```

The CLI exits non-zero if either correctness fails or the +150% improvement
target is missed.

## Run Tests

The tests use only the Python standard library:

```bash
python3 -m unittest discover -s tests
```

`pytest` also works if it is already available:

```bash
pytest
```

## Run the ChampSim Architecture Experiment

ChampSim is tracked as a submodule at `third_party/ChampSim`. The Agent-PGO
hardware modules are kept as a lightweight overlay under
`champsim_design/overlay`, and the runner installs that overlay into the
submodule before building.

Initialize simulator dependencies:

```bash
git submodule update --init --recursive
cd third_party/ChampSim
./vcpkg/bootstrap-vcpkg.sh
./vcpkg/vcpkg install
cd ../..
```

Run the full PBR experiment:

```bash
python3 champsim_design/scripts/run_champsim_pgo_experiment.py
```

The current controlled sparse-index ChampSim workload uses 160 repeated
tool-call windows, 256 dependent sparse-index loads per window, a stride of
four cache lines, and 20k warmup plus 100k simulation instructions. On this
synthetic trace, the latest measured speedups vs `no_prefetch` are:

- `ip_stride_l2`: 2.064x, +106.4%
- `agent_pgo_delta_l2`: 2.540x, +154.0%
- `agent_pgo_profile_delta_l2`: 3.980x, +298.0%

Raw outputs and provenance hashes are written to `champsim_design/results/`.
