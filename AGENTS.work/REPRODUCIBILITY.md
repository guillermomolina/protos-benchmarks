# Reproducibility and measurement evidence

These instructions apply to any retained benchmark result and to the harness
work that produces one. They regulate evidence identity and collection, not
benchmark methodology — see `AGENTS.work/PERFORMANCE.md` for correctness and
measurement-class rules, and `BENCHMARKING.md` for the current
single-harness methodology.

## Revision and environment identity

Reference benchmark evidence MUST pin the exact Protos Git revision and exact
benchmark-harness Git revision. Floating branch names such as `main` are not
sufficient identities for retained reference results.

Evidence MUST also record materially relevant runtime and host information,
including runtime/JDK/GraalVM versions where applicable, container image
identity, CPU/architecture, kernel, resource/CPU affinity, and the declared
warmup and measurement policy.

Raw measurements MUST be retained. Human-readable tables and reports are
derived views, not replacements for raw numerical evidence.

Compiler graph dumps (BGV and filtered graph JSON) are transient diagnostic
inputs, not permanent measurement records. Before discarding them, retain
and validate the detailed structural metrics (including complete available
node-class histograms, selected phase, root and tier attribution, compilation
identity and original checksums). Do not treat unavailable metrics as zero or
promote incomplete diagnostics to valid reference results. A graph may be
retained explicitly for local diagnosis, but must not be committed. Retain
raw timing samples, correctness and reproducibility metadata, and the
non-graph inputs still required by evidence validation. Historical producer
identities must not be rewritten to claim a different measurement origin.

## Container, CPU, and diagnostic boundaries

Podman is the host-side container runtime for the current Linux harness. Image pulls and builds must be explicit, never incidental to measurement.
Compared runtimes in a reference comparison SHOULD execute on the same host.
Container creation/start latency is outside the language-startup timing
boundary unless a benchmark explicitly states that container startup itself
is the subject being measured.

CPU-focused measurements SHOULD prefer explicit CPU affinity/cpuset over CPU
quota as the primary CPU-isolation mechanism. Parallel benchmarks MUST record
the CPU set available to the workload. Networking SHOULD be disabled for
workloads that do not require it. Filesystem, network, process-creation, and
other environment-heavy benchmarks require an explicit methodology that
states which container/host effects are in scope.

Diagnostic instrumentation such as compilation tracing SHOULD be kept separate
from timing when it materially perturbs execution.
