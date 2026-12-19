# Protos Benchmarks

Single GraalVM benchmarking harness for
[Protos](https://github.com/guillermomolina/protos), GraalJS, GraalPy,
and TruffleRuby (GraalRuby).

The host entry point is `benchmark.py`; the root `Makefile` forwards to
it. The workload catalog is `cases/catalog.json` (currently 26
cases, with one source file per implementation and case). The current adapters
are Protos `canonical` and GraalJS/GraalPy/TruffleRuby `executable-value`, configured in
`harness/policy/cases.json`.

The old Docker, runner, PERF-specific and A/B harnesses are not part of this
working tree. Their history remains recoverable in Git.

## Running on the Linux host

Podman is the container runtime. The harness never implicitly pulls or builds
an image during measurement. Image preparation is an explicit operation.
Podman must be installed on the host; the measurement JVM and toolchain run
inside the pinned runner image.

Inspect the available commands and validate the catalog without a container:

```sh
make help
make validate
```

For the complete command-line options:

```sh
python3 benchmark.py --help
```

The harness supports correctness, smoke/reference timing, optional JFR
profiling, and graph capture/analysis through the explicit commands shown by
`make help`. Select one case with `--case`, an implementation with
`--language protos|js|python|ruby|all`, and the Protos checkout with `--product`.
Outputs should be stored beneath the ignored `results/local/` directory.

The harness accepts independent `--protos-version`, `--js-version`,
`--python-version`, and `--ruby-version` selectors. The Protos selector must
match the actual checkout. GraalJS and GraalPy still use explicit
`peer-prepare`; Ruby's version-pinned Maven runtime and Graal compiler are
baked into a separate, SHA-pinned Podman image during `image-build-ruby`.
Correctness must pass before timing is accepted.

Protos uses a dedicated, digest-pinned GraalVM CE `25.6.5.1`
runner image (JDK `25.0.5.1`, Oracle Linux 10). GraalJS and GraalPy use a
separate shared `25.6.5.1` runner pinned to the same GraalVM base image as
Protos. Build the Protos image explicitly with `make image-build LANGUAGE=protos`
and the shared peer image with `make image-build LANGUAGE=js` before preparing
or measuring their respective runtimes.

The Ruby image is independent so the TruffleRuby `40.1.1` Maven distribution
is baked into it; it uses the same GraalVM/Truffle `25.6.5.1` base as the
other implementations.
No manual host Ruby installation is used. Build and validate explicitly:

```sh
make image-build-ruby
make image-status-ruby
make peer-prepare LANGUAGE=ruby
make correctness CASE=primitive-closure-call LANGUAGE=ruby
make correctness CASE=all LANGUAGE=ruby
```

`LANGUAGE=all` dispatches Ruby into its own image for each execution; the
other languages use their dedicated pinned images. Ruby source ends with
`method(:run)`; the guest callable is acquired once before measurement and
the timed operation remains `run.execute()` in the shared Java engine.
The Ruby guest method, any nested lambda, and Polyglot adapter are distinct
compilation units: do not combine their graph totals without call evidence.

Use `--temperature cold|hot|both` independently of `--stage smoke|reference`.
Cold is the first guest invocation after context initialization, not JVM
startup; hot selects the minimum observed per-call time among the steady
samples, without a convergence gate. Reference timing repeats this in three
separate JVM processes and reports the lower-median process (see
`BENCHMARKING.md`). Both phases and all raw samples are
captured together. Existing valid results are reused when the exact
implementation version, source/producer, immutable container image, Java,
host/CPU, case and measurement policy identities match, unless
remeasurement is explicitly requested.

For timing results, the harness automatically derives a readable
`machine_id` from the CPU model and a short hash of the real Linux host
hostname. The label is exposed in timing metadata and summaries.
The existing host/CPU identity prevents incompatible timing reuse,
while Podman container hostnames do not create artificial differences.
Graph structural measurements are not partitioned by `machine_id`.

See [BENCHMARKING.md](BENCHMARKING.md) for the current methodology and
`AGENTS.work/` for the binding measurement and reproducibility rules.

## Ruby compilation evidence

Use `cold-capture` with `COMPILATION_ROOT=all` to collect the actual Ruby
compiled roots in Tier 1 and Tier 2. The root label will be determined only from
the unique framework-callee trace in each capture; ambiguous or missing
compilations fail closed rather than invent a root. A missing Bytecode DSL histogram
is not a zero-node Graal graph. Ruby compiler counts are generated on its
pinned 25.3 toolchain and are not presented as identical-toolchain comparisons
with the 25.6 peers.

## Retained evidence

Retained results are measurements, detailed structural metrics and their
provenance, not compiler graphs. Existing reports remain at their original
paths under `results/reference/` and `results/peer-baselines/`.
`results/current-case-index.json.gz` indexes the retained cases by
campaign, workload and language. After staging newly retained evidence,
regenerate it with `make case-index`; `make case-index-check` fails when it
is out of date. `results/history/` contains recovered historical metrics and the migration
manifest, including original producer revisions and artifact digests.

Use `graphs-analyze` or `cold-analyze` to turn temporary BGV captures into
compact `*.metrics.json.gz` records. Successful compaction removes the BGV
and filtered graph JSON by default. For an explicit local diagnostic,
use `KEEP_GRAPHS=1` with those Make targets (or `--keep-graphs` with
`benchmark.py`). Raw graphs must not be committed. To inspect a graph after
compaction, capture it again using the appropriate original toolchain and
workload; a new capture is not the original measurement.

Historical results are not current-version measurements. Original producer
commit IDs remain provenance identifiers even if a separately authorized
history cleanup changes their reachability.

## License

Protos Benchmarks is licensed under the Adaptive Public License 1.0 (APL-1.0).
See [LICENSE.TXT](LICENSE.TXT).
