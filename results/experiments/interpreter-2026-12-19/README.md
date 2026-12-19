# Guest interpreter only: Truffle compilation disabled (2026-12-19)

Diagnostic evidence, not reference timing. Every timing JVM ran with
`--jvm-option=-Dpolyglot.engine.Compilation=false`, so all measurements are
measurement-valid but never reference-eligible. Correctness runs without the
option and PASSes for every measurement. Guest code runs only in the Truffle
interpreter; the interpreter itself is HotSpot-compiled Java, so steady state
here is the steady interpreter, not compiled guest code.

- Benchmark revision: `d64ae3489cf518b0c01893ef7a973873d45d7f0a` (clean).
- Protos revision: `ec0254486fd0e532151c0fff67ef6da273a9ae09` (`0.4.303-SNAPSHOT`, clean
  separate checkout).
- Peers: GraalJS 25.6.5.1, GraalPy 25.6.5.1, TruffleRuby 40.1.1; all on GraalVM CE 25.6.5.1.
- Images: Protos `b69dba597ef7`, JS/Python `fe95a19990d7`, Ruby `8a7404cdaa25`.
- Host: AMD Ryzen 7 3700X; measurement JVMs on CPUs 0 and 1; host load recorded
  (`proc-stat-minus-child-rusage-v1`, limit 0.75 foreign CPUs).
- Policy: reference timing policy of each workload, three timing processes,
  lower-median process minimum reported.

Command, per workload and language:

```sh
python3 benchmark.py measure --case <workload> --language <language> --stage reference \
  --temperature both --cpu 0 --product <protos checkout> \
  --jvm-option=-Dpolyglot.engine.Compilation=false --output <dir>
```

## Steady interpreter, reported µs per call

Compiled values are from `results/reference/CMP-8835532-protos-ec025448/`.

| Workload | Protos | GraalJS | GraalPy | TruffleRuby | Protos / best | Protos compiled |
|---|---:|---:|---:|---:|---:|---:|
| `factorial` | 9.3 | 7.8 | 9.7 | 10.3 | 1.19× | 0.86 |
| `integer-loop` | 58.0 | 18.7 | 26.1 | 45.8 | 3.10× | 0.82 |
| `integer-switch` | 225.0 | 80.8 | 75.0 | 135.2 | 3.00× | 1.29 |
| `method-call` | 298.0 | 59.6 | 270.9 | 204.1 | 5.00× | 0.84 |
| `bubble-sort` | 701.9 | 245.1 | 164.6 | 372.6 | 4.26× | 2.67 |

Every reported cell has a max/min ratio of at most 1.5 between its three
process minima, and every reported cell was measured with `HOST_LOAD=IDLE`.
The first `method-call` measurements of Protos and GraalJS
(`20261219T171916295440Z`, `20261219T171955495479Z`) recorded
`HOST_LOAD=BUSY` (1.01 and 0.80 foreign CPUs); they are retained but not
reported, and both were repeated on an idle host.

`interpreter.log` and `bubble-sort-interpreter.log` are the full driver
outputs. `interpreter/<case>/<run-id>/` holds raw samples per process,
metadata and correctness logs.
