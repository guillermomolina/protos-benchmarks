# Changelog

All notable changes to Protos Benchmarks are documented in this file.

## Unreleased

### Changed

- `benchmark.py` forwards `--allow-dirty-product` to the measurement
  driver, so an uncommitted Protos candidate can be measured. Such runs
  are never reference-eligible.
- Timed runs record foreign host CPU use during timing (`/proc/stat` minus
  the measurement's own child CPU time). Above 0.75 CPUs the host is
  `BUSY`: the measurement is not reference-eligible and is never reused.
  An unrelated build had made identical compiled code 65-70% slower.
- `benchmark.py measure` forwards `--diagnostic` and `--diagnostic-affinity
  A|C` to the measurement driver. Both remain diagnostic-only and never
  reference-eligible.
- Raised the default reference timing warmup from 1,000 to 10,000 calls for
  the nine one-call-per-sample workloads. Even with two cores, a Protos
  `integer-mixing-loop` root Tier 2 compilation queued behind a loop OSR
  compilation outlasted 1,000 calls in one of three processes (PERF082).
- Measurement JVMs now run on the selected CPU plus a CPU on a different
  physical core (`host.jvm_cpus`), instead of one CPU. With one CPU,
  background JIT compilation competed with the measured guest, and queued
  root Tier 2 compilations waited behind OSR compilations (PERF082,
  protos#1558). Results measured on one CPU are not reused.
- Raised the default reference timing warmup from 60 to 1,000 calls. It
  applies to the nine one-call-per-sample workloads (`bubble-sort`,
  `factorial`, `fibonacci`, `integer-loop`, `integer-switch`, `method-call`
  and the three `integer-mixing-*`). TruffleRuby compiled `integer-loop`
  between calls 40 and beyond 70, so some processes measured the interpreter
  as steady state. Results measured with the previous policy are not reused.
- Reference timing now runs three independent timing JVM processes per
  measurement after one correctness check, retains all of them, and reports
  the process with the lower-median minimum. Added the `forks` timing policy
  key, `--forks`/`FORKS=` (diagnostic override) and a single-process rule for
  JFR profiles and diagnostics. Motivated by GraalPy process-level
  bimodality. Results measured with one process are not reused.
- Added `harness/case_index.py` (`make case-index`, `make case-index-check`)
  to regenerate `results/current-case-index.json.gz` from tracked results.
  It reproduces the original PERF051 index byte-for-byte; the index now also
  covers PERF080 and the 2026-12-19 cross-language comparison.
- The Makefile no longer inherits `LANGUAGE` from the environment, where it
  is the gettext locale variable; only a command-line value selects the
  benchmark language (default `all`).
- Updated the Ruby peer to TruffleRuby 40.1.1 on the same digest-pinned
  GraalVM CE 25.6.5.1 base as the other runners (previously 40.0.0 on
  25.3.4.1). Existing Ruby measurements remain historical evidence.
- `benchmark.py measure` forwards repeated `--jvm-option` values to the
  measured JVM. Runs with options keep their own result identity and are
  never reference-eligible. Default behavior is unchanged.
- Replaced retained compilation graphs with compact, validated structural
  metrics. Migrated 936 graph pairs, preserving 1,195 original JSON reports
  byte-for-byte and verifying 916 graph references. Recovered metrics for
  338 additional historical graphs, 820 compilation traces and 1,192
  historical document versions. Preserved original measurement identities,
  raw timing samples and diagnostic evidence without remeasurement.
- Graph analysis now retains metrics by default and removes the original
  BGV and filtered graph JSON after verification. Explicit diagnostic
  retention remains available with `KEEP_GRAPHS=1`. Consolidated workload
  catalog validation and corrected all-runtime image selection to process
  each distinct runtime once, with Protos first. Validated all 329 harness
  tests and the retained evidence inventory.

- Aligned the dedicated Protos runner and shared GraalJS/GraalPy runner
  with GraalVM CE 25.6.5.1 and JDK 25.0.5.1 using the same digest-pinned
  base image. Updated peer dependencies and default image selectors,
  removed the obsolete fixed Protos Maven dependency, and added
  toolchain-alignment regression coverage. Protos continues to build
  from the selected checkout. Preserved the independent TruffleRuby and
  IGV analyzer toolchains and all historical benchmark evidence.
  Validated runtime preparation, correctness-only execution for Protos,
  GraalJS and GraalPy, and all 315 harness tests. No new reference
  measurements or live graph captures were performed.
- Updated GraalJS and GraalPy to GraalVM 25.5.5.0.3,
  sharing the exact compiler base image used by Protos.
  Preserved the independent TruffleRuby toolchain and historical
  benchmark evidence. Reconciled harness tests with the current
  workload catalog, runtime isolation and measurement policies.
- Added cold structural graph capture and analysis with explicit
  Tier 1/Tier 2 selection, compiled-root inventories, per-root pairing,
  graph evidence verification and derived structural reports. Missing
  compilation tiers and ambiguous roots remain explicitly unavailable.
- Added independent diagnostic `bytecode-capture` for executed Bytecode
  DSL instruction histograms, retaining raw JVM output, SHA-256 integrity,
  producer identity and diagnostic-only execution metadata. These captures
  never contribute timing samples or reference results.
- Added Bytecode DSL V2 size instrumentation using actual Truffle
  instruction lengths. Physical root identities permit exact joins between
  instruction histograms and bytecode-size observations within the same
  diagnostic JVM. Uncached and cached interpreter states and changing
  snapshots remain distinct; physical identities are never equated with
  compiler-tier identities.
- Added strict structural attribution and integrity checks for retained
  bytecode evidence. Diagnostic logs are reparsed before reporting,
  incompatible producers are rejected, and missing bytecode sizes are
  never represented as zero.
- Added explicit preparation for peer runtimes, the exact-version Truffle
  annotation processor and the Protos product build. Instrument compilation
  is offline and content-addressed; network access is restricted to
  explicit preparation, while diagnostic capture preserves the existing
  isolated execution policy.
- Extended host, product, graph, bytecode and structural-report regression
  coverage without changing the timing engine, canonical workloads or
  retained benchmark results.
- Added automatic readable `machine_id` identification from the CPU
  model and a short hash of the real Linux host hostname. Timing
  metadata, summaries and command output expose this identifier.
  The host entry point forwards the real hostname to the isolated
  driver, avoiding Podman container-hostname drift. Existing host/CPU
  identity continues to govern exact timing reuse; graph structural
  measurements remain independent of the machine label.
- Completed independent Protos/GraalJS/GraalPy version selection: Protos
  selectors are checked against the actual checkout, peer dependencies
  are selected by version, and result identity includes the selected
  implementation version. Added explicit online `peer-prepare` for peers;
  timing keeps Maven offline and Podman networking disabled.
- Added `cold|hot|both` temperature selection. A capture stores both
  cold first-guest-invocation and hot steady-state phases and allows
  compatible cross-temperature reuse without timing twice.
- Selected reference hot timing as the minimum observed steady per-call
  sample, without requiring convergence or rejecting unstable samples.
  Retained raw samples, correctness gates and explicit non-reference
  diagnostic handling; removed obsolete convergence helpers/tests.
- Strengthened exact result reuse with immutable local container image
  ID, Java and host/CPU identity, producer Git revision and source hashes
  (including the host entry point), in addition to case and policy.
- Reorganized the single active GraalVM benchmark harness from `truffle/` into root `benchmark.py`, `cases/`, `harness/` and `harness/policy/`, updating the Makefile, tests, IGV tooling and current documentation without changing the 17 workload definitions or retained peer baselines.
- Tightened existing-result reuse to require matching harness Git revision and producer source hashes; IGV analyzer image publication is now explicitly manual.
- Consolidated the active Protos/GraalJS/GraalPy benchmark entry point in root `benchmark.py` and the `Makefile`, with explicit host-side Podman image management and no implicit image builds or pulls during measurement.
- Kept the canonical Protos and executable-value peer adapters as the only measurement surfaces; moved shared timing statistics and identity helpers into `harness/measurement_support.py` and removed obsolete JVM runners, dynamic/prepared adapters, PERF-specific harnesses, Docker infrastructure, and historic compatibility entry points.
- Located the active Graal compiler trace and IGV analyzer under `harness/`, retained current graph analysis, and removed historical graph-cache promotion machinery.
- Removed 4,333 tracked historical result artifacts while preserving the two GraalJS/GraalPy baseline files in `results/peer-baselines/`; local and untracked results are unaffected.
- Replaced legacy multi-harness and PERF-specific documentation with the current single-harness workflow, keeping the repository's binding performance and reproducibility rules.
- Retained correctness-first and exact-result-reuse behavior throughout the historical cleanup and layout consolidation.

### Fixed

- Restored the `MeasurementEngine.java` path in `harness/policy/cases.json`,
  which pointed to a nonexistent `com/protoslang` directory.
- Fixed the `measure_protos.py` reference timing policy for `primitive-return-literal` in `truffle/measure/cases.json`: 10,000 calls/sample (~1 ms) produced two alternating timing populations on the GraalJS/GraalPy executable-value peers (NOT_STABLE). An intermediate 100,000-call policy removed the alternation but left ~10 ms samples and 6M warmup calls, still short of final Protos tiering (Protos and GraalJS NOT_STABLE). The workload now uses 1,000,000 calls/sample, 60 warmup + 10 steady iterations and `steady-only` admission for every language and surface. Policy stays data-only; smoke policy, other workloads, admission thresholds and the driver are unchanged. Earlier 10,000- and 100,000-call results remain as evidence for those policies only; no performance claim.

- Fixed the PERF024 cross-Truffle re-baseline factorial peer sizing: the `jvm-cross-truffle-current-v2` reference at `272a7974` was not admitted because factorial JS/Python samples were still only ~6-8 ms (JS factorial NOT_STABLE). The new `jvm-cross-truffle-current-v3` supersedes v2 and changes only factorial peer `sample_calls` (JS 20,000, Python 25,000); the `perf024-rebaseline` retention profile now selects v3 observations (9). Thresholds, iteration counts, single-CPU policy and the no-retry rule are unchanged.

- Fixed the PERF024 cross-Truffle re-baseline sample sizing: `jvm-cross-truffle-current-v1` used Protos-sized `sample_calls` for every language, so GraalJS/GraalPy samples lasted ~1 ms and its reference at `ca34b345` was not admitted (5/9 NOT_STABLE). The new `jvm-cross-truffle-current-v2` declares fixed `sample_calls` per workload and language (~50 ms per sample), smoke uses those same `sample_calls` and fails if any steady sample is shorter than 20 ms, and the `perf024-rebaseline` retention profile now selects v2 observations. Thresholds, iteration counts, single-CPU policy and the no-retry rule are unchanged.

- Fixed PERF003-A4e conclusion policy so the residual dynamic-control hypothesis is evaluated against the published A4a `invokePrepared` reference (`40`, `48153:150001:150000`) rather than merely against the original control.
- Fixed PERF003-A4c conclusion serialization so `conclusion.txt` contains real newline-delimited records instead of literal `\n` text; add a deterministic serialization fixture.
- Fixed PERF003-A4c TraceCompilation graph-shape parsing so `Node count`, `Graph Size`, and `Limit` are extracted with real whitespace/digit regex classes instead of doubly escaped literals; add a deterministic fixture for the known `50681:150026:150000` diagnostic shape.
- Recovered the pinned Graal 24 IGV `bgv2json` path used by PERF003-A: the analyzer now compiles the pinned `JSONExporter` against the complete built IGV distribution, bounds physical JSON filenames with a deterministic full-identity fingerprint, preserves graph metadata in JSON, and validates the path with a real BGV-to-JSON smoke test.

### Added

- Added the `loop-branch-stack-varied` and `loop-branch-stack-uniform` cases
  in the four languages, with their own short timing policy, to investigate
  rejected loop OSR entries. The catalog and policy changes alter the
  producer identity, so earlier results are not reused.
- Added the PERF032-F cross-Truffle compiled-graph structural parity harness: `truffle/measure_graphs.py` (`capture` / `analyze` / `summarize` / `verify`, `make -C truffle graphs-{test,smoke,capture,analyze,summarize,verify}`), generic graph logic `truffle/graph_evidence.py` and data policy `truffle/measure/graphs.json`. It reuses the `measure_protos.py` surfaces (runtime preparation is now the shared `prepare_surface_runtime()`), captures `TraceCompilation`/`TraceInlining`/`TraceNodeExpansion=truffleTier` and `Dump=Truffle:1` over natural-warmup budgets (1k–256k, first stable pair), accounts relevant language-owned compilation units generically, and measures `relevant_graph_nodes_total_after_truffle_tier` from the `After TruffleTier` `StructuredGraph` via the existing `scripts/igv_analyzer.sh` image only. Added workloads `primitive-object-slot-read` and `primitive-object-slot-write` (holder outside `run`, all three languages). `runner/compiler_trace.py` now parses labels containing spaces (GraalPy roots) and the 25.4 `opt inval.` verb. Retained the first 8-rung × 3-language matrix in `results/perf032-f/` at Protos `c0ac98971df115d64b7bc9f146e8b02e11da30e6`: peers converge on every rung; first divergent rung `primitive-return-literal` (Protos 282 vs 13–49 After-TruffleTier nodes); `primitive-object-slot-write`/Protos is `GRAPH_NOT_STABLE` (Tier-1 invalidation loop, 100-compilation limit, `BailedOut`). Structural evidence only; no timing, product change or microoptimization.

- Added the PERF033 revision-independent Protos measurement driver `truffle/measure_protos.py` (`make -C truffle measure`). It measures exactly the checkout given by `--dir` (no revision/checkout option; read-only Git only), records product identity before and after the batch and invalidates the run if the product or the harness producer sources change, compiles the selected surface adapter (`dynamic`, `prepared`, `canonical`, peer `executable-value`) independently against that checkout with a disposable `.work/embedded` cache, runs correctness before timing, records steady-bounded JFR on request, takes measurement policy from `truffle/measure/cases.json`, and atomically promotes results with authoritative `metadata.json` (including exact producer source hashes, so a dirty harness may measure) without overwriting existing runs. `--verify-producer` checks producer bytes before publication. Historical exact-revision harnesses and retained evidence are unchanged; no performance claim.

- Added TEST009-V3 (`protoslang/protos#795`) prebuilt headless BGV analyzer: the default `docker/igv-analyzer` image now builds the official `GRAAL_IGVUTIL` from oracle/graal `vm-25.4.4.1.1` (`95ce1499c8c96ab7d5a6697c5b4bf42160f3b68b`) with the unchanged mx 7.83.0 pin on a digest-pinned GraalVM 25.4.4.1.1 builder, and fails its build unless the shipped jars `list` and `filter` (valid JSON) the pinned upstream `bigv-3.0.bgv` fixture. `.github/workflows/igv-analyzer-image.yml` publishes it as `ghcr.io/protoslang/protos-benchmarks/igv-analyzer:graal-25.4.4.1.1` (plus a source-SHA tag), which is now the wrapper default. `scripts/igv_analyzer.sh` adds `pull` (one-time setup) and `inspect <file.bgv> [protos-root:<hex>]`, a list-only cheap check reporting `BGV_READABLE`, `SELECTED_ROOT_PRESENT` and `AFTER_TRUFFLE_TIER_PRESENT`; `inspect`/`list`/`filter`/`flatten`/`smoke` never build, clone, run mx or pull and fail clearly when the image is absent. The stale BENCHMARKING.md analyzer section is replaced. Historical `igv-analyzer24` tooling and retained evidence are unchanged; no performance claim.

- Made the generic JVM cross-Truffle harness Protos-version independent. `correctness`, `jvm-smoke`, `jvm-benchmark`, `jvm-jfr`, and `jvm-igv` now resolve `PROTOS_CHECKOUT` (default `/workspaces/protos`) at runtime, record its exact revision/version/Core/runtime identity, compile the Protos runner against that checkout, and use `PROTOS_RUN_MODE=auto` to select `prepared` when `PreparedTopLevel` exists and `dynamic` otherwise; forcing an unsupported mode fails closed. GraalJS/GraalPy now use a separate peer runner with no Protos dependency. JFR/IGV diagnostics use the same selected execution surface, and IGV applies a 10,000-call default compilation floor when `DIAGNOSTIC_SAMPLE_CALLS` is not specified. Historical PERF024/PERF025 exact-revision harnesses and retained evidence remain pinned and unchanged.

- Published PERF025-E3B retained reference evidence from exact E3A harness `3fb036ce86b6c452588230b5322967f55aaf0160` in `results/perf025-e3/` (6/6 admitted `jvm-carrier-e2-ab-v1` prepared observations). Per-workload steady amortized p50 E2 vs exact parent PRE_E2: `primitive-return-literal` -7.76%, `primitive-closure-call` -4.53%, `primitive-method-call` -6.05% (negative = E2 lower time). Single reference, no retry, no cross-workload aggregate; historical PERF023/PERF025-D3 evidence unchanged.

- Added the PERF025-E3 (`protoslang/protos#758`) exact prepared-call carrier-transport A/B harness: `truffle/perf025_e3.py` and `make -C truffle perf025-e3-{validate,prepare,smoke,reference}`. New measurement definition `jvm-protos-carrier-e2-ab-v1` compares PERF025-E2 `ff618f0dd8ef680f7884c9145552f77912f040a2` (`0.3.145-SNAPSHOT`) against its exact parent `c1eb2c2e1a811d70fcf09f5526217c1aaf14d141` (`0.3.144-SNAPSHOT`), both `prepared` through the unchanged `ProtosPreparedVariantRunner` on GraalVM 25.4.4.1.1, on the three PERF025 primitive workloads with the final PERF025-D3 reference policy (10,000 calls/sample, 50 warmup + 10 steady, steady-only admission). Adds the `perf025-e3` retention profile (6 observations). Historical PERF025-D3 (`jvm-protos-session-ab-v3`, `perf025` profile, `results/perf025-d3/`) is unchanged. Harness capability only; no reference evidence and no performance claim in this slice.

- Added the PERF024 (`protoslang/protos#756`) post-PERF025/PERF026 current-runtime cross-Truffle re-baseline harness: `truffle/perf024_rebaseline.py` and `make -C truffle perf024-rebaseline-{validate,prepare,smoke,reference}`. New measurement definition `jvm-cross-truffle-current-v1` measures exact CURRENT Protos `19d7426a5b8f0e3b93d36f56aee33377a4ee9985` (`0.3.143-SNAPSHOT`) through `prepareTopLevel("run")`/`PreparedTopLevel.invoke()` against GraalJS/GraalPy prepared executable `Value.execute()` on GraalVM 25.4.4.1.1, all launched as plain pinned `java -cp` processes. `primitive-return-literal` is reported as EMBEDDING_FLOOR (10,000 calls/sample) and `fibonacci`, `factorial` as GUEST_DOMINATED_CURRENT_STATE (10 runs/sample); the historical `integer-loop`/`method-call` workloads are excluded because D180 renamed `while` to `whileTrue` without alias and historical sources are not rewritten, 50 warmup + 10 steady, steady-only admission with unchanged thresholds, no retry, per-workload Protos/peer ratios and no aggregate score. Adds the `perf024-rebaseline` retention profile (9 observations); historical `jvm-cross-truffle-v2`, PERF023 and PERF025-D3 evidence are unchanged. Harness capability only; no reference evidence in this slice.

- Added the PERF016 (`protoslang/protos#727`, parent PERF010-B / `#722`) post-Step-3 controlled timing harness: `config/perf016-post-step3.json`, `runner/perf016_post_step3.py` and `make perf016-post-step3-{validate,smoke,reference}`. It builds the exact pre-PERF015 product `2e3f56fae3a500d3e4193e3345d8a82c35e4590e` (`0.3.117-SNAPSHOT`) and the exact post-PERF016 product `696b0f9797ebc8ced80009fb583027513852f55c` (`0.3.119-SNAPSHOT`) as unpatched baselines on the canonical post-adoption GraalVM 25.4.4.1.1 toolchain by reusing the DIST006-D image, runtime probe and driver unchanged, and times the four common workloads as canonical/workload-control pairs in a deterministic A,B,A,B counterbalanced design (10,000 operations, 120 warmup + 100 steady iterations, one pinned CPU, networking disabled). It retains three separate views per block and per workload — the shared-driver/workload-control effect, the canonical workload effect and the secondary paired-control residual, each CONTROL minus INTERVENTION — plus per-unit stationarity and order-effect evidence, and fails closed unless workload sources are byte-identical between the two images and correctness passes first. `STEP_3_TIMING_CLASS` and `STEP3_NEXT_ROUTING` are emitted as `NOT_CLASSIFIED` and no classification threshold is defined. This slice publishes harness capability only: the retained `results/perf016-post-step3/` reference evidence is produced by a later slice from the exact published harness SHA, and PERF014/DIST006-D evidence and infrastructure are not modified.

- Promoted the Graal 25.3.4.1 / mx 7.83.0 `GRAAL_IGVUTIL` analyzer to the unsuffixed default `igv-analyzer` path for new PERF diagnostics. Retained Graal 24.0.0 PERF003 tooling now uses explicit `igv-analyzer24` names and is not a dependency of the generic/current analyzer targets.

- Published PERF006-D3 retained current structural diagnostics from exact D3A harness `297ccb4fc94a0f0b0c9e0a65422aba2e223c4a83`: full `bin/protos test --jobs 2` JDK-25 JFR profile, current main-thread/top-frame CPU concentration, exact historical `HashMap$KeyIterator.next` share, standard/Truffle deoptimization evidence, static retired-replay audit, and bounded current-toolchain TraceCompilation. No production optimization or historical absolute wall-time attribution is included. Publication-only recovery normalized trailing whitespace in two derived text artifacts without changing the measured JSON/TraceCompilation evidence.

- Added PERF006-D3A current structural-diagnostics harness: JDK 25 JFR ExecutionSample/deoptimization analysis, exact pre-C′ replay-hotspot tracking, two-physical-core Test Tool profiling support, and current 25.3.4.1 TraceCompilation evidence on a bounded canonical workload. D3 remains separate from D2 reference timing and applies no production optimization.

- Published PERF006-D2 retained controlled optimizer/fallback timing evidence from exact D2A harness `1a752e92569b4ed42d3f9f55f67d1a7447eae308`: 10 fresh-JVM startup samples and five persistent forks with 20 warmup + 20 steady samples for each of five workloads under both runtime variants, retaining raw samples, runtime/host/image identity, median/MAD/min/max/p95 summaries and per-workload speedup ratios. Heavy diagnostics and historical pre-C′ replay evidence remain outside the reference timing path.

- Added PERF006-D2A timing-harness capability over the published D1 control: canonical-source persistent execution with fresh module Activation per sample, fresh-JVM startup control outside Docker-start timing, exact runtime identity per variant, deterministic median/MAD/min/max/p95 aggregation, and an exact-harness-SHA guard for retained D2B publication. D2A smoke timings are non-retained and make no performance claim.

- Added PERF006-D1 current-runtime benchmark contract for Protos `4a03efc15620b37b2e418b3df30b4a26486446ec` / `0.2.492-SNAPSHOT`: exact GraalVM 25.3.4.1 + JDK 25.0.4.1 profile, same-source optimizer/fallback runtime controls, five canonical guest-heavy correctness workloads, CPU/network/runtime-identity gates, and a timing-free 10-case smoke path that leaves historical PERF001/PERF003 evidence untouched.

- Published PERF001-G G2 final reproducibility evidence from exact G1 harness `2fad6741b429c3e8d69683806e3aadc64f0812cf`: exact historical PERF001-D correctness replay passed 44/44, PERF001-E cross-language correctness replay passed 18/18, and exact PERF001-F H3 replay passed all 12 configurations under the non-retained 2/2/2 smoke policy. `results/perf001-g/` records replay/runtime/host/image provenance and the final baseline report while preserving retained PERF001-D/E/F timing evidence at `f34e37da11f209aa9f9ea84465822c3362fc4da0` as the sole timing authority; no replacement timing corpus or timing-drift pass/fail threshold is introduced.
- Added the PERF001-G G1 bounded exact-pin reproducibility harness after explicit project-owner approval: preserve PERF001-D/E/F retained timing evidence as the sole baseline authority, verify retained result-subtree identity against companion evidence commit `f34e37da11f209aa9f9ea84465822c3362fc4da0`, reconstruct exact historical D/E harnesses for their full correctness matrices, and delegate F to exact H3 non-retained `2/2/2` smoke. G1 publishes harness capability only; the real replay and `results/perf001-g/` baseline report remain deferred to G2 from the exact published G1 SHA.

- Published PERF001-F H4 retained reference evidence from exact H3 harness `b8a9eeca85c241f544512a02a6fa29d935f240ef`, measuring carrier-fixed Protos `0372a58addc63f305c911811659edd9b2b508420` against canonical concurrency corpus `faa1714523d68650447047a05d184ab17a747c06` across all 12 approved CPU-width configurations with the retained 10 startup / 20 warmup / 20 steady policy; raw ordered samples, runtime/host/topology identity, summaries and SHA-256 manifest are retained under `results/perf001-f/`. The derived TSV uses `NA` for unavailable scaling cells so every row preserves the full schema without trailing whitespace.
- Added the PERF001-F H3 reference-evidence runner and repinned the measured runtime to carrier-fixed Protos `0372a58addc63f305c911811659edd9b2b508420` while preserving canonical corpus `faa1714523d68650447047a05d184ab17a747c06` and original I026 gate provenance `a08844c7ba59f4a213e4d318bcf3bee32393c2a9`. H3 adds bounded fresh-JVM startup control (120 s per child, file-backed child output, forced cleanup), 600 s Docker case guards, visible progress, retained-result aggregation/verification, exact-harness-SHA enforcement for H4, and 2/2/2 non-retained smoke validation with Actor fan-out width 8 first. H4 remains the only 10/20/20 retained reference run.
- Added the PERF001-F persistent production-hosted warmup/steady driver, repinning the measurement target to the first I026-A4B3-complete Protos revision `a08844c7ba59f4a213e4d318bcf3bee32393c2a9`; the driver retains one Process/Polyglot Context and one canonical `run` Closure across iterations, times real RootActor tasks without reparsing, and publishes only smoke validation in this slice, not reference timings.
- Added the `PERF001-F` companion harness foundation pinned to canonical Protos concurrency corpus `faa1714523d68650447047a05d184ab17a747c06`: derive the measured runtime from that revision's non-floating `toolchain.json`, build its repository-owned portable distribution with the optimizing Truffle runtime and verify `HotSpotTruffleRuntime`, audit Linux CPU affinity/topology to select distinct physical cores before SMT siblings, and correctness-gate all six workloads across their applicable CPU-width matrix using hash-retained correctness-only terminal-output wrappers. This phase publishes harness capability only; no PERF001-F timing or reference evidence is produced.
- Published PERF003-A4i decisive preparation-boundary-only evidence: control GraphTooBig=40 (50681:150026:150000); boundary GraphTooBig=40 (51502:150053:150000); decision NOT_SUFFICIENT; separate no-trace median ratio 0.5781. No canonical Protos change is made.
- Published PERF003-A4h3 retained 20-iteration evidence for the production-shaped immediate-method sync/task preparation split: control GraphTooBig=40 (50681:150026:150000); split GraphTooBig=40 (48823:150002:150000); hypothesis INCONCLUSIVE. No timing claim or canonical Protos change is made.
- Added PERF003-A4h2 Docker/Truffle smoke harness for the production-shaped sync/task preparation split; it checks exactly one diagnostic boundary, absence of task/replay machinery from the direct helper, optimizing runtime, and exact result `528` without TraceCompilation.
- Added PERF003-A4h1 production-shaped immediate-method sync/task split diagnostic transform; the direct path excludes task/replay machinery and only the known invokePrepared diagnostic boundary remains. No Docker experiment runs in this slice.
- Published PERF003-A4g immediate-method preparation-unit evidence under `results/perf003-a4g/`: control `50681:150026:150000` / `GraphTooBig=40`, boundary `NONE` / `GraphTooBig=0`, conclusion `SUPPORTED`; no timing claim and no canonical Protos change.
- Added PERF003-A4g2 Docker/Truffle smoke harness for the published immediate-method preparation transform; it validates the two diagnostic boundaries, optimizing runtime, and exact result `528` without running TraceCompilation.
- Added PERF003-A4g1 source-transform validation for extracting the exact immediate-method preparation prefix into a diagnostic helper while preserving the public-entry null checks and statement order; no real experiment is run.
- Added PERF003-A4f one-shot residual replay-activation falsification, retaining the supported `invokePrepared` boundary and isolating `ProtosEvaluatorContinuation.invocationActivation` against the published A4a residual reference, with smoke, real TraceCompilation evidence, validation and publication in one launcher.
- Published PERF003-A4e residual dynamic-control falsification evidence under `results/perf003-a4e/`, comparing the dual `invokePrepared` + `inheritDynamicControlState` diagnostic variant against the retained A4a residual reference under the fixed 20-iteration policy, without changing Protos or making a timing claim.
- Added the PERF003-A4e residual falsification harness, retaining the supported `invokePrepared` boundary and adding only `ProtosActivation.inheritDynamicControlState` to test the final graph-size unit left by A4a without changing Protos or making a timing claim.
- Published PERF003-A4d controlled immediate-activation boundary evidence under `results/perf003-a4d/`, isolating `ProtosActivation.forImmediateMethodInvocation` with the fixed 20-iteration TraceCompilation policy, without changing Protos or making a timing claim.
- Added the PERF003-A4d controlled immediate-activation boundary falsification harness to isolate `ProtosActivation.forImmediateMethodInvocation` after A4c eliminated the failing graph at the wider immediate-method boundary, without changing Protos or making a timing claim.
- Published PERF003-A4c controlled immediate-method boundary evidence under `results/perf003-a4c/`; the retained successful run shows the diagnostic boundary eliminates all 40 control `GraphTooBig` bailouts while preserving exact result `528`, with no Protos change or timing claim.
- Added the PERF003-A4c controlled immediate-method boundary falsification harness to test the canonical ProtosInvocation method-dispatch prefix after A4b falsified the generic closure-entry path; the experiment changes no Protos source and makes no timing claim.
- Published PERF003-A4b controlled invoke-entry boundary evidence under `results/perf003-a4b/`, comparing the exact control and diagnostic-only three-argument `ProtosClosureInvoker.invoke` boundary over the fixed 20-iteration TraceCompilation policy without changing Protos or making a timing claim.
- Added the PERF003-A4b controlled invoke-entry boundary falsification harness, testing whether activation/preparation before `invokePrepared` owns the final graph-size unit left by A4a without changing Protos or making a timing claim.
- Published PERF003-A4a controlled closure-invocation boundary falsification evidence under `results/perf003-a4a/`, comparing the exact control and diagnostic-only boundary variants over the fixed 20-iteration TraceCompilation policy without changing Protos or making a timing claim.
- Added the PERF003-A4a controlled closure-invocation boundary falsification harness. It compares an exact Protos control build with a diagnostic-only `TruffleBoundary` at `ProtosClosureInvoker.invokePrepared`, preserving the same workload/runtime policy and making no production optimization or timing claim.
- Published the PERF003-A compact structural attribution evidence generated from all 316 preserved BGV captures under `results/perf003-a/`; publication reuses extractor-time BGV SHA-256 values and retains no raw BGV or full IGV JSON.
- Added the PERF003-A compact evidence finalizer/verifier core, with synthetic validation and explicit guards against raw-BGV rehashing/compression or full IGV JSON materialization.
- Added a storage-bounded PERF003-A compact IGV extraction path for large BGV captures. It parses each BGV with the pinned IGV data model, records BGV SHA-256, graph identities, node/edge counts and configured suspect-term occurrences, and resumes per BGV without materializing the full JSON export.
- Added resumable PERF003-A IGV export for already-captured structural BGV evidence. The resume path processes BGVs sequentially into isolated per-source directories, uses atomic completion markers, cleans only incomplete item output, guards free disk space before each export, and never rebuilds or re-executes the Protos structural capture.
- Added `PERF003-A` structural Truffle/Graal diagnostics for the residual `array-reduce` `GraphTooBig` investigation. The diagnostic captures `Truffle:2` BGV dumps plus method/node expansion evidence from the pinned JDK 22 runtime, converts BGV with the separately isolated JDK 17 IGV analyzer, and publishes bounded attribution summaries without changing Protos semantics or treating occurrence counts as causal proof.
- Added a correctness-first `PERF003-A` external compilability diagnostic pinned to Protos `d66841adb0b820047ed079f0bc7d643873f23194` (`0.2.180-SNAPSHOT`). It rechecks `array-reduce` and `array-sort` under interpreter and optimizing Truffle execution, retains raw TraceCompilation evidence, and treats remaining compiler bailouts as publishable diagnostic findings rather than correctness failures.
- Added a dedicated IGV `bgv2json` diagnostic container pinned to Graal `vm-24.0.0` (`78238a5ee6e4ae827059c70549e286ae730b7730`) and mx `6.27.1` (`d0d6d6cd2f70bb384dfba9f3f66f3dab21392ae4`). Its JDK 17 build environment is isolated from benchmark runtime images because that IGV revision uses NetBeans 14 components that still require `javac --release 7`; analysis runs with networking disabled.
- Added the `PERF001-E` sequential-collections comparison harness pinned to exact Protos corpus revision `86b35d8bb2d7ab2ad54bc2947e1bf7fbff1fca15`. The six canonical workloads receive explicit algorithm-equivalent Python and JavaScript implementations; stable Array sort remains a manual merge sort and map-backed Set algebra remains explicit rather than using host bulk collection primitives.
- PERF001-E publishes correctness-gated startup, retained warmup and steady-state measurements across Protos/Python/JavaScript on one pinned CPU with networking disabled. Protos uses GraalVM Community JDK 22, external `truffle-runtime:24.0.0` and `-Xss128m`; compilation tracing is isolated in separate non-timing diagnostics whose compiler bailouts are retained as baseline findings rather than correctness failures. Exact harness/evidence commits, raw samples, runtime image identities and environment metadata are retained for later canonical Protos ledger reconciliation.
- Established the `protoslang/protos-benchmarks` companion repository.
- Added repository governance and reproducibility rules for future Protos
  performance work.
- Adopted the Adaptive Public License 1.0 with a Protos Benchmarks-specific
  Exhibit A.
- Added the PERF001-B Docker benchmark harness with exact Protos revision
  pinning, runtime/host inventory capture, CPU-affinity policy, and a raw-result
  schema.
- Added correctness smoke validation for the Protos CLI, canonical corpus
  presence, and a Python control runtime without publishing timing results.
- Added the PERF001-C algorithm-equivalent manifest for all 11 canonical
  `micro`, `runtime`, and `algorithms` workloads.
- Added Python and JavaScript comparison implementations and a 33-case
  correctness gate that validates every Protos/Python/JavaScript observable
  result before any later timing work is permitted.
- Added a pinned Node.js comparison runtime and a correctness-evidence schema;
  PERF001-C still publishes no performance timings.
- Pinned PERF001-C to Protos `42b8264a36254dafbd97d80f5181790e28b9de12` and recorded the Protos `-Xss64m` JVM
  stack policy required to preserve the canonical 10,000-step recursive workload
  shape without rewriting benchmark control flow.
- Added the `PERF002-B` external optimizing-Truffle validation harness pinned to Protos `3c93912a5579326374782a43527fbb51046f8f91`, with an external `truffle-runtime:24.0.0` on GraalVM Community JDK 22 and the validated `-Xss128m` recursive-workload stack policy.
- Added retained non-timing PERF002 evidence for semantic call/extraction regressions and the canonical 11x2 interpreter/Truffle workload matrix, including raw compilation diagnostics and reproducibility metadata. Canonical PERF002 closure remains owned by the Protos ledger.
- Added the `PERF001-D` measurement harness for Protos startup, retained warmup curves, steady-state samples, and separate non-timing Truffle diagnostics. It pins the exact revisions immediately before and after PERF002-A (`8f363d0146164f99e72210eb44667f4efb7b88e7` and `3c93912a5579326374782a43527fbb51046f8f91`), uses the same GraalVM/Truffle 24.0.0 environment, `-Xss128m`, one pinned CPU, and networking disabled.
- PERF001-D retains 10 fresh-JVM startup samples, 20 ordered warmup samples and 20 steady-state samples for each of the 11 canonical workloads in interpreter and Truffle modes for both revisions. Compilation tracing is kept in separate diagnostic runs; raw samples/environment/runtime identity and derived median/MAD/min/max/p95 summaries are retained as reference evidence. Canonical PERF001-D closure remains owned by the Protos ledger.
