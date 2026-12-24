# Current benchmarking methodology

This document describes the single active GraalVM harness. Historical
PERF-specific runners, Docker images, results and one-off investigations are
available from Git history, not from active executable entry points.

## Workloads and observable equivalence

`cases/catalog.json` owns the case identifiers, expected results,
and Protos/GraalJS/GraalPy/TruffleRuby sources. All four implementations must preserve
the declared observable result and comparable logical operations. Differences
between Protos message sends, JavaScript prototypes, and Python's object
model must not be disguised as identical runtime mechanisms. Comparisons of
one operation or workload must not be presented as whole-language rankings.

The active surface definitions reside in `harness/policy/cases.json`:

| Implementation | Surface | Timed operation |
| --- | --- | --- |
| Protos | `canonical` | Execute the prepared Polyglot `run` value |
| GraalJS | `executable-value` | Execute the Polyglot `run` value |
| GraalPy | `executable-value` | Execute the Polyglot `run` value |
| TruffleRuby | `executable-value` | Execute evaluated Ruby `method(:run)` |

The adapters share result normalization and the measurement engine. The
retired `dynamic` and `prepared` Protos adapters are not selectable.

### Mixed integer execution workloads

`integer-mixing-loop`, `integer-mixing-loop-staged` and
`integer-mixing-closure` each construct a fresh four-element Array per
invocation and execute 256 blocks of 64 rounds (16,384 inner iterations).
Each has the catalog expected result `124195751`. They are small numeric
kernels motivated by the PERF080 SHA-256 investigation, without implementing
SHA-256, encoding, asynchronous suspension or Task scheduling.

The principal `integer-mixing-loop` preserves nested numeric expressions,
conditional results, indexed reads/writes and declarations inside the loops.
The staged companion preserves the operation and Array-access order, both
branches and all loop bounds, but names intermediate numeric values and
indexed operands where they are evaluated. Existing Protos declarations keep
their lexical ownership; new declarations stay in the corresponding loop or
conditional body. This comparison does not isolate boxing: explicit lexical
bindings can also affect compiler admission and physical root selection.
The closure companion keeps the principal's nested expressions and moves the
inner round loop into an explicit closure created inside each outer iteration
and invoked once. It captures and updates `a` and uses the captured Array,
mask and block index. Python uses `nonlocal a`; Ruby uses a capturing lambda.
Python and Ruby follow their native local-variable scope rules, which do not
provide the same loop/conditional block scopes as Protos and JavaScript.
Declarations/assignments remain at corresponding execution locations; lexical
cell representations are not asserted to be identical across languages.

All implementations retain the additions, XOR, masks and both shifts,
including the unmasked left-shift intermediate above 32 bits. Protos uses
integer operators; Python and Ruby use exact integer arithmetic. JavaScript
uses BigInt constants, counters, Array elements and arithmetic throughout:
Number bitwise operators would truncate to 32 bits, and Number arithmetic
cannot represent all intermediate integers exactly. Only exact indexes in
the range 0–3 are converted to Number for Array access, and the masked final
checksum is converted to Number at the return boundary for the existing
adapter. This is an algorithm-equivalent comparison with different numeric
representations, not a comparison of identical primitive storage.

These cases inherit the existing policies without overrides: catalog
`jvm_sample_calls` defaults to 1; smoke timing uses 2 warmup and 3 steady
samples of one call; reference timing uses 10,000 warmup and 10
steady samples of one call. It was raised from 60 to 1,000 because
TruffleRuby compiled `integer-loop` between calls 40 and beyond 70, and
then to 10,000 because a Protos `integer-mixing-loop` root Tier 2
compilation queued behind a loop OSR compilation (about 700 ms) still
outlasted 1,000 calls at Tier 1 speed (PERF082, protos#1558). Reference JFR inherits 20 warmup and 10 steady samples of 1,000
calls; smoke JFR inherits one warmup and one steady sample of one call.
The million-call primitive policies do not apply.

Source constructs do not prove that boxing, closure allocations, lexical
cells, physical roots or continuation composition survive lowering or partial
evaluation, or that OSR activates. Later correctness-gated timing, JFR and
graph analysis through the existing harness must establish those facts.
No result from these kernels alone establishes whole-language performance.

With the existing local runtime images and prepared dependencies available,
the initial checks are catalog/policy validation and correctness across all
four languages:

```sh
make validate
make correctness CASE=integer-mixing-loop LANGUAGE=all
make correctness CASE=integer-mixing-loop-staged LANGUAGE=all
make correctness CASE=integer-mixing-closure LANGUAGE=all
```

Require all twelve correctness checks to report PASS before any smoke,
reference timing or profiling. These editing-only additions have not been
executed or measured.

### Loop OSR entry workloads

`loop-branch-stack-varied` and `loop-branch-stack-uniform` each run one loop
of 40,000,000 iterations per invocation, long enough to be a candidate for
on-stack replacement (OSR) during the first call. Each iteration calls a
seven-argument function and then takes one of six branches. In `varied` the
branches evaluate additions of increasing nesting depth, which can leave
different dead values above the operand stack pointer of a bytecode
interpreter. `uniform` is the control: all six branches use the deepest
expression. Expected results are `998` and `995`. The two cases do different
amounts of arithmetic, so their timings are not directly comparable.

They were added to investigate whether OSR entries are rejected because of
such dead values. Protos and GraalPy use Truffle Bytecode DSL interpreters;
the pinned GraalJS and TruffleRuby are AST interpreters without
`BytecodeOSRNode`, so an absence of bytecode OSR rejections there is not
applicable, not a zero.

Reference timing overrides the default with 5 warmup and 5 steady samples of
one call, because each call is long. Prefer the cold phase for the OSR
question: the hot minimum can hide a rejected first entry. Timing alone
proves neither OSR activation nor rejection; that requires a separate
diagnostic capture with compilation and transfer tracing.

## Source, runtime and host identity

Reference evidence identifies the exact source state and Git revision of
the selected Protos checkout and benchmark producer. Independent Protos,
GraalJS, GraalPy and TruffleRuby version selectors feed the exact result identity; the
Protos version must match its real checkout. The key also includes the
immutable local Podman image ID (not only the image tag), Java identity,
host/CPU identity, workload, measurement policy, benchmark Git revision
and producer source hashes, including `benchmark.py`. A dirty product
checkout is not eligible for reference timing unless explicitly allowed
for diagnostics.

For timing captures, `benchmark.py` forwards the actual Linux host
hostname into the isolated measurement driver. This avoids treating
changing Podman container hostnames as different machines.

The harness automatically derives a readable `machine_id` from the
CPU model and a short SHA-256 hash of the host hostname. It exposes
this label in timing metadata, timing summaries and command output.
No manual machine configuration is required.

`machine_id` is a descriptive label, not an additional result-key
dimension. The existing host/CPU identity governs exact timing reuse:
measurements from different identified hosts are not interchangeable.
Graph structural keys and metrics are not partitioned by this label.

## Correctness before timing

Before measuring a workload, run the same adapter and implementation in
correctness mode and compare the observable result with the catalog. A failed
correctness check invalidates the case and produces no accepted timing.
Raw output, failure reasons and measurement metadata are retained for review.

## Timing, warmup and instrumentation

`harness/policy/cases.json` defines the smoke/reference timing policy,
fixed warmup and steady sample counts, and JFR options. Smoke checks the
path cheaply; it is not accepted as reference performance evidence.
Warmup and steady samples remain distinguishable. For hot reference
timing, the selected value is the minimum observed elapsed time divided
by calls per sample among the steady samples. This selection neither waits
for convergence nor rejects a run for lack of timing stability; all raw
samples remain available for interpretation. Wrong results or invalid
evidence still fail the correctness and validity checks. Optional JFR
and compilation diagnostics can perturb timing and are separate from
uninstrumented reference measurements.

Reference timing runs three independent timing JVM processes per
measurement (`forks` in the timing policy; smoke uses one), after a single
correctness check in the same container. Some runtimes settle per process
into different stable levels: GraalPy primitives were observed at about
31 ns or about 335 ns per call for the same source, and other runtimes vary
by roughly 7-27% between processes. Each process applies the per-process
minimum above; the reported value is the process whose minimum is the lower
median of all process minima. `summary.json` retains every process under
`forks` (per-process minima, spread ratio, cold values and full samples),
and each process keeps its raw log (`raw/timing.log`,
`raw/timing-fork-N.log`). A workload may raise `forks` in its policy;
`--forks`/`FORKS=` is a command-line override and therefore never
reference-eligible. JFR profiles and diagnostics always use one timing
process. Cold is reported from the selected process; `forks.cold_median_ns`
gives the median across processes.

Measurement JVMs run on two CPUs of different physical cores: the selected
CPU (`--cpu`/`CPU=`) and the lowest other allowed CPU that is not its SMT
sibling (`taskset -c <cpu>,<second-core-cpu>`, recorded as
`host.jvm_cpus`). Pinning the whole JVM to one CPU made background JIT
compilation compete with the measured guest: in PERF082 (protos#1558) a
queued root Tier 2 compilation waited behind a loop OSR compilation for
hundreds of calls, so most Protos `integer-mixing-loop` processes stayed at
Tier 1 (about 255 µs vs 39 µs per call). The measured thread is not pinned
inside the JVM, because Truffle creates compiler threads on demand and they
would inherit its single-CPU mask. Diagnostic affinity profiles A and C keep
their own layouts. Measurement fails when no second physical core is
available.

Timed runs also record how much host CPU other processes used during
timing (`host_load` in metadata): host-wide non-idle CPU time from
`/proc/stat` minus the CPU time of the measurement's own JVMs, divided by
the timing wall time. Above 0.75 CPUs on average the host was busy
(`HOST_LOAD=BUSY`). The measurement stays valid, but is not
reference-eligible and is never reused, so rerunning on an idle host
measures again. If the reading is unavailable it is not reference-eligible
either. Identical compiled code ran 65-70% slower on a CPU whose physical
core was shared with an unrelated Maven build, with no compilation events
and thread CPU time equal to wall time. Run reference campaigns on an idle
host: no builds, tests or agents.

Cold and hot are distinct phases, not the `smoke` and `reference` stages:
`--temperature cold|hot|both` selects the requested reported phase. Cold
is the first guest invocation after Polyglot context setup; it is not
process/JVM startup. Hot uses the separate steady samples after the fixed
warmup. A single timing capture contains both phases, so a compatible
validated run can be reused for either phase without repeating timing.

## Container and result boundaries

`benchmark.py` is the single Linux-host entry point. Measurement uses
Podman with networking disabled and Maven in offline mode; it never pulls
or builds an image automatically. `peer-prepare` is an explicit separate
operation that may use the network to resolve a chosen GraalJS or GraalPy
version before measurement. The Ruby image uses the same GraalVM
25.6.5.1 base and resolves TruffleRuby 40.1.1 (including standard library
resources) at explicit Podman image-build time. Its dependencies are baked
under `/opt/protos-ruby-runtime/m2`, and the immutable image identity and
actual artifact SHA-256 hashes are retained. Measurements remain offline. Use `make help` for commands and `make validate`
to check the catalog/policies without launching a JVM. Image preparation
and any image pull remain explicit operations.

The active measurement driver keeps run records under the selected output
directory. Results with an exact compatible existing identity are reused
unless remeasurement was requested; incomplete or invalid evidence cannot
stand in for a valid measurement. `results/local/` is ignored by Git. The
retained peer baseline manifest and archive under `results/peer-baselines/`
remain available as historical comparators, not automatically accepted new
results for a different version or host.

## Protos GraalVM runtime

Protos is measured in its own digest-pinned GraalVM CE 25.6.5.1
container (`harness/Containerfile.protos`), using JDK 25.0.5.1 on Oracle Linux 10.
GraalJS and GraalPy use a separate shared GraalVM 25.6.5.1 image pinned to the
same base as Protos; the separate Ruby image is built on that same base.
Existing results captured with older toolchains remain historical evidence;
the updated runner does not relabel or replace them.

The runtime selector is language-specific for correctness, timing,
bytecode captures and graph captures. Product preparation uses the
Protos image. Toolchain and immutable image identities are recorded
with measurements; compilation graphs from different GraalVM versions
must not be represented as same-toolchain comparisons.

## Ruby container and semantics

`harness/Containerfile.ruby` creates a separate Community GraalVM 25.6.5.1
Podman image and resolves the published `dev.truffleruby:truffleruby:40.1.1`
POM into the image itself. `harness/policy/ruby-peer.pom.xml` pins the Ruby
and Polyglot libraries, while `harness/policy/runtimes.json` pins the toolchain
identities. This is the official TruffleRuby Maven embedding distribution
inside the container; it is not the native TruffleRuby container, and no
Ruby runtime is installed on the Linux host. The GraalJS/GraalPy image is independently pinned.
Ruby's runtime is never loaded on that image.

The Ruby source is evaluated and returns `method(:run)` once at setup. Timed
calls execute the prepared `Value` without parser, method lookup, context
bootstrap or runtime installation. Ruby closures and Protos return-home
semantics are not asserted to have identical guest representations.

Compilation graphs from Ruby and the other runtimes must be recorded with
their actual compiler identities. The `cold-capture` `all` root census permits actual
Ruby root discovery. A `graphs-capture` root comparison must not assume JS or
Python root labels, and an absent Ruby Bytecode DSL histogram is not a zero
node/operation measurement.

## Graph evidence

`harness/policy/graphs.json` defines compilation graph policy. The optional
graph pipeline uses `harness/measure_graphs.py`,
`harness/graph_evidence.py`, and the host-side Podman IGV analyzer. Graph
instrumentation does not produce timing results and must be evaluated
separately. Captures, analyses and derived summaries retain their producer
identities so that different revisions cannot be silently compared as one.

BGV and filtered graph JSON are transient diagnostic inputs. The analyzer
checks the original BGV identity and produces a compact metrics record
containing the selected phase's full node-class histogram, node families,
invocation targets, phase node counts and original artifact checksums.
Successful compaction deletes the graph inputs by default; failures leave
inputs available for diagnosis. `KEEP_GRAPHS=1` (`--keep-graphs` at the
Python entry point) explicitly retains them locally. Already compacted
captures require a new capture if their original graphs are needed.

The existing unit, cold and structural reports retain per-root and per-tier
metrics, compilation and bytecode attribution, correctness and producer
identity. Reports created from compact records also carry their metrics
checksum. Historical migration preserves original reports unchanged and
records the replacement identities in `results/history/graph-migration.json.gz`.
Verification of compact evidence checks retained metrics and recorded
identities; it cannot re-inspect a discarded graph. Timing samples and
other non-graph verification inputs remain separate and are retained.
Historical records must not be reclassified as fresh measurements merely
because storage or producer code changed.

## Binding rules

For required correctness gates and defensible performance interpretation,
see `AGENTS.work/PERFORMANCE.md`. For reproducible evidence and exact identity
requirements, see `AGENTS.work/REPRODUCIBILITY.md`.
