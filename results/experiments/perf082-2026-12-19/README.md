# PERF082 — OSR blocks root Tier 2 promotion in `integer-mixing-loop` (2026-12-19)

Diagnostic evidence, not reference timing. Both captures use
`--jvm-option`, so they are measurement-valid but never reference-eligible,
and `TraceCompilation` may perturb timing.

- Benchmark revision: `6e01a76c5e02` (clean).
- Protos revision: `ec0254486fd0e532151c0fff67ef6da273a9ae09` (`0.4.303-SNAPSHOT`, clean).
- Runtime: Protos image `b69dba597ef7`, GraalVM CE 25.6.5.1, JDK `25.0.5.1+2-jvmci-25.6-b29`.
- Host: AMD Ryzen 7 3700X, `taskset -c 0`.
- Workload: `integer-mixing-loop`, reference timing policy (1,000 warmup and
  10 steady calls of one call each), four timing JVM processes, correctness PASS.

| Lane | JVM options | Process minima (µs per call) |
|---|---|---|
| `osr-default/` | `-Dpolyglot.engine.TraceCompilation=true` | 253.4 / 39.6 / 257.9 / 254.6 |
| `osr-disabled/` | `TraceCompilation=true`, `-Dpolyglot.engine.OSR=false` | 39.5 / 38.6 / 37.7 / 38.4 |

Compilation traces are in each process log (`raw/timing.log`,
`raw/timing-fork-N.log`):

- Slow processes: the `run` root compiles at Tier 1, then an OSR target of its
  loop (`ProtosBytecodeRootNodeGen@…<OSR@…>`) compiles at Tier 2; the root
  never reaches Tier 2 within 1,070 calls. No invalidation or deoptimization
  of the root is recorded.
- Fast processes: no OSR compilation; the root reaches Tier 2 between calls
  400 and 600.
- With OSR disabled, all four processes take the fast path.

Reproduce:

```sh
python3 benchmark.py measure --case integer-mixing-loop --language protos --stage reference \
  --temperature hot --cpu 0 --forks 4 --product ../protos --output <dir> \
  --jvm-option=-Dpolyglot.engine.TraceCompilation=true [--jvm-option=-Dpolyglot.engine.OSR=false]
```

Related reference campaign: `results/reference/CMP-cbd4bf4-protos-ec025448`
(`integer-mixing-loop` Protos process minima 38.8 / 255.2 / 253.7 µs).
