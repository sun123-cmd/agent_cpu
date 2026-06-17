# ChampSim Architecture Design: Agent-PGO Delta Prefetching

## Why ChampSim

The first prototype shows that tool-level PGO can create reusable artifacts,
such as text-search indexes. For an architecture paper, the next question is
whether the machine substrate can accelerate the post-warmup phase once the
agent has exposed stable memory behavior. ChampSim is a good first simulator
because this question is cache and prefetcher centric.

## Microarchitectural Hypothesis

Long agentic tasks have repeated tool-call phases. After profiling, later tool
calls often traverse stable artifacts: search indexes, posting lists, AST
tables, dependency graphs, test maps, and cache metadata. These accesses are
not always next-line streams. They are often sparse, stable-delta streams.

Hypothesis:

```text
If early tool-call profiling exposes stable artifact traversal deltas, an
L2-side Agent-PGO prefetcher can learn or consume those deltas and prefetch
post-warmup index/artifact streams better than a generic next-line prefetcher.
```

## Implemented ChampSim Design

The repository-owned online-learning custom prefetcher source lives at:

```text
champsim_design/overlay/prefetcher/agent_pgo_delta/
```

The runner installs that overlay into `third_party/ChampSim/prefetcher/` before
building. It is configured as an L2 or L1D prefetcher:

```text
champsim_design/configs/agent_pgo_delta_l2.json
champsim_design/configs/agent_pgo_delta_l1d.json
```

Online design:

- per-IP tracker table with 512 entries
- records last cache block and observed block delta
- saturating confidence counter
- starts lookahead after one repeated stable delta
- prefetch degree 8
- page-boundary check
- MSHR occupancy throttling at 50%

The repository-owned profile-injected custom prefetcher source lives at:

```text
champsim_design/overlay/prefetcher/agent_pgo_profile_delta/
```

It consumes a generated profile table built from:

```text
champsim_design/profiles/agentic_sparse_index_profile.json
```

Profile-injected design:

- the PGO artifact records hot load IP `0x400100`, delta `4` cache lines, and degree `8`
- the runner emits `generated_profile.inc` before building ChampSim
- the prefetcher starts lookahead immediately when it sees a profiled IP
- the same page-boundary and MSHR guards are kept

This is intentionally a hardware analogue of the higher-level Agentic PGO
runtime: the early stream acts as the profile, the stable delta is the artifact,
and the confidence threshold is the guard before optimized execution.

## Baselines

The experiment builds six ChampSim binaries:

- `champsim_no_prefetch`: no L1D/L2/LLC prefetching
- `champsim_next_line_l2`: conventional L2 next-line prefetching
- `champsim_ip_stride_l2`: ChampSim's built-in IP-stride L2 prefetcher
- `champsim_agent_pgo_delta_l2`: proposed Agent-PGO delta prefetching
- `champsim_agent_pgo_delta_l1d`: same mechanism placed at L1D
- `champsim_agent_pgo_profile_delta_l2`: profile-injected Agent-PGO prefetching

## Workload

The trace generator is:

```text
champsim_design/scripts/generate_agentic_trace.py
```

It emits a standard ChampSim `input_instr` binary trace. The synthetic workload
models repeated post-warmup tool calls traversing sparse posting-list-like
memory:

- 160 repeated tool-call windows
- 256 dependent sparse-index loads per tool call
- stable stride of four cache lines
- two compute instructions per load
- one hot load IP
- branch/control instruction every 31 loads
- 124,160 trace records; 20,000 warmup instructions; 100,000 simulation instructions

This is not a generic SPEC replacement and should not be read as a claim that
all real tool calls speed up by the same amount. It is a controlled architecture
microbenchmark for the proposed mechanism: sparse, repeated, post-warmup
artifact traversal.

## How To Run

Initialize ChampSim dependencies if needed:

```bash
git -C third_party/ChampSim submodule update --init --recursive
cd third_party/ChampSim
./vcpkg/bootstrap-vcpkg.sh
./vcpkg/vcpkg install
```

Then run:

```bash
python3 champsim_design/scripts/run_champsim_pgo_experiment.py
```

The script:

1. installs the ChampSim overlay modules and local Makefile patch
2. generates `champsim_design/traces/agentic_sparse_index.champsimtrace`
3. configures and builds each ChampSim binary
4. runs each binary with a short warmup and simulation window
5. writes raw output to `champsim_design/results/*.out`
6. writes parsed metrics to `champsim_design/results/summary.json`

## Metrics

Primary metric:

```text
IPC speedup vs no_prefetch
```

Secondary metrics parsed from raw ChampSim output:

- useful prefetches
- useless prefetches
- prefetch accesses, hits, misses, and miss merges by cache level
- cycles
- trace/profile/config/binary hashes for provenance

Additional paper-grade metrics to add next:

- prefetch accuracy and coverage
- MSHR occupancy over time
- DRAM traffic and bandwidth pressure
- energy and storage overhead

## Measured PBR Result

The current PBR run is recorded in:

```text
champsim_design/results/summary.json
```

| Configuration | IPC | Cycles | Speedup vs no-prefetch | Improvement |
| --- | ---: | ---: | ---: | ---: |
| no_prefetch | 0.01758 | 5,689,448 | 1.000x | +0.0% |
| next_line_l2 | 0.01658 | 6,031,508 | 0.943x | -5.7% |
| ip_stride_l2 | 0.03628 | 2,756,352 | 2.064x | +106.4% |
| agent_pgo_delta_l1d | 0.04387 | 2,279,718 | 2.495x | +149.5% |
| agent_pgo_delta_l2 | 0.04465 | 2,239,898 | 2.540x | +154.0% |
| agent_pgo_profile_delta_l2 | 0.06997 | 1,429,291 | 3.980x | +298.0% |

The target was to accelerate the post-warmup, repeated artifact traversal by
roughly +150%. On this controlled sparse-index ChampSim trace, the online L2
Agent-PGO delta design reaches +154.0% vs no-prefetch. The profile-injected
design reaches +298.0% vs no-prefetch because it consumes the PGO artifact
directly and avoids the online learning delay. The built-in IP-stride baseline
also performs well at +106.4%, so the publishable claim must be about profile
injection, phase semantics, and robustness beyond ordinary stride detection,
not merely about recognizing a stride-4 stream.

Raw ChampSim output confirms the custom prefetcher was active:

```text
AgentPGO Delta Prefetcher: table_entries=512 max_degree=8 confidence_threshold=1
AgentPGO Profile Delta Prefetcher: profile_entries=1 first_hot_ip=0x400100 max_degree=8
```

Key prefetch counters:

- `agent_pgo_profile_delta_l2`: L2C prefetch requested/issued `189,096`, useful `30,824`, useless `0`
- `agent_pgo_delta_l2`: L2C prefetch requested/issued `156,195`, useful `26,715`, useless `0`
- `agent_pgo_delta_l1d`: L1D prefetch requested `148,623`, issued `127,029`, useful `26,674`, useless `0`
- `ip_stride_l2`: L2C prefetch requested/issued `74,010`, useful `26,698`, useless `0`
- `next_line_l2`: L2C prefetch requested/issued `32,913`, useful `0`, useless `32,920`

## PBR Closed Loop

Plan:

- identify a repeated agentic phase from early tool-call traces
- summarize the phase as a workload fingerprint: hot IPs, stable deltas,
  reuse count, dependency depth, cache-level placement, and expected benefit
- admit an optimization only when expected reuse can amortize profile and
  artifact cost

Build:

- materialize the architecture artifact either as online state or as an injected
  profile table: hot IPs, deltas, confidence/degree, page-boundary guard, and
  MSHR throttle
- bind the policy to the target cache level with ChampSim configs
- regenerate a deterministic trace and run baseline plus optimized binaries

Review:

- compare against no-prefetch, generic next-line, and IP-stride baselines
- check that the custom prefetcher initialization line appears in raw output
- verify IPC, cycles, useful/useless prefetch counters, trace metadata, profile
  hash, config hash, and binary hash in `summary.json`
- reject the result if speedup is below the +150% target or if the optimized
  path produces only stale/baseline-equivalent stats

This is a real architecture-level design point, but still an MVP. For a paper,
the synthetic trace should be followed by traced real agent tool binaries and
ablations for degree, confidence threshold, table size, MSHR threshold, trace
phase length, profile injection overhead, stronger prefetch baselines, mixed
phases, noisy IPs, and cross-session profile reuse.
