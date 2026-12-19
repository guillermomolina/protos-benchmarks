# Cross-language reference comparison, three processes (2026-12-19)

- Benchmark revision: `e1d76b36472616c5a5bb93178fc959e63fcf2df0` (clean).
- Protos revision: `ec0254486fd0e532151c0fff67ef6da273a9ae09` (`0.4.303-SNAPSHOT`, clean).
- Peers: GraalJS 25.6.5.1, GraalPy 25.6.5.1, TruffleRuby 40.1.1; all on GraalVM CE 25.6.5.1, JDK `25.0.5.1+2-jvmci-25.6-b29`.
- Images: Protos `b69dba597ef7`, JS/Python `fe95a19990d7`, Ruby `8a7404cdaa25`.
- Host: AMD Ryzen 7 3700X (`amd-ryzen-7-3700x-8-core-1e34718d`), kernel `7.3.9-zen1-1-zen`, `taskset -c 0`.
- Command: `make measure CASE=all LANGUAGE=all STAGE=reference TEMPERATURE=both CPU=0`.
- Coverage: 29 workloads x 4 languages = 116 measurements, each one correctness
  check followed by three independent timing JVM processes; all correctness
  PASS, measurement-valid and reference-eligible.
- Raw samples for every process, metadata and correctness logs are retained
  under `measure/`; `measure.log` is the full driver output.
- Supersedes `CMP-dcd404c-protos-ec025448` (same identities, one process per
  measurement) as the current comparison. Not comparable with campaigns on
  other hosts, toolchains or revisions.

Each process selects its minimum steady sample (`minimum-observed-steady-v1`);
the reported value is the process with the lower-median minimum
(`lower-median-fork-minimum-v1`). Convergence is not required. These kernels
do not establish whole-language performance.

## Process-level variation

Cells marked ⚠ have a max/min ratio above 1.5 between the three process
minima. Where a runtime settles per process into distinct levels, the
reported value is one draw from that distribution and three processes do not
establish which level is typical. Do not draw comparative conclusions from
flagged cells. Most flags are GraalPy primitives (levels near 31 ns and
300-340 ns); TruffleRuby `integer-loop` shows two levels about 30x apart.

| Workload | Language | Reported | Process minima | Max/min |
|---|---|---:|---|---:|
| `array-iteration-for` | python | 269.8 | 404.2 / 259.6 / 269.8 | 1.56 |
| `array-iteration-for` | ruby | 183.8 | 396.8 / 176.6 / 183.8 | 2.25 |
| `array-iteration-sum` | protos | 504.8 | 545.0 / 504.8 / 346.7 | 1.57 |
| `integer-loop` | ruby | 316,130 | 10,390 / 319,680 / 316,130 | 30.77 |
| `integer-mixing-loop-staged` | python | 601,290 | 601,290 / 602,129 / 128,560 | 4.68 |
| `primitive-if-false` | python | 31.5 | 31.5 / 283.8 / 31.2 | 9.10 |
| `primitive-if-true` | python | 262.2 | 262.2 / 31.2 / 276.0 | 8.83 |
| `primitive-integer-add` | python | 68.5 | 332.8 / 68.5 / 31.8 | 10.48 |
| `primitive-integer-add` | ruby | 17.3 | 17.3 / 17.3 / 37.7 | 2.18 |
| `primitive-local-read` | python | 31.1 | 31.1 / 30.9 / 50.4 | 1.63 |
| `primitive-local-write` | python | 333.9 | 337.4 / 30.9 / 333.9 | 10.91 |
| `primitive-object-slot-write` | python | 32.5 | 31.8 / 78.8 / 32.5 | 2.48 |
| `primitive-switch-default` | python | 154.9 | 154.9 / 345.4 / 97.7 | 3.54 |
| `primitive-switch-first` | python | 313.2 | 313.2 / 31.5 / 327.0 | 10.39 |
| `primitive-switch-last` | python | 77.7 | 77.7 / 33.0 / 300.6 | 9.11 |
| `primitive-switch-middle` | python | 213.7 | 337.6 / 213.7 / 199.0 | 1.70 |

## Hot steady state, reported ns per call

| Workload | protos | js | python | ruby | protos / best peer |
|---|---:|---:|---:|---:|---:|
| `array-iteration-callback` | 499.0 | 324.8 | 620.3 | 270.2 | 1.85× |
| `array-iteration-for` | 506.7 | 221.8 | 269.8 ⚠ | 183.8 ⚠ | 2.76× |
| `array-iteration-sum` | 504.8 ⚠ | 258.2 | 244.8 | 173.3 | 2.91× |
| `bubble-sort` | 37,540 | 32,190 | 22,320 | 15,380 | 2.44× |
| `factorial` | 381,290 | 106,440 | 156,900 | 39,620 | 9.62× |
| `fibonacci` | 249,549 | 185,580 | 205,460 | 221,240 | 1.34× |
| `integer-loop` | 21,840 | 22,030 | 18,880 | 316,130 ⚠ | 1.16× |
| `integer-mixing-closure` | 3,835,206 | 7,341,853 | 211,870 | 481,489 | 18.10× |
| `integer-mixing-loop` | 273,049 | 4,234,146 | 153,830 | 386,829 | 1.78× |
| `integer-mixing-loop-staged` | 412,540 | 4,095,436 | 601,290 ⚠ | 541,470 | 0.76× |
| `integer-switch` | 23,620 | 23,380 | 22,320 | 11,340 | 2.08× |
| `method-call` | 24,980 | 24,360 | 26,730 | 19,820 | 1.26× |
| `primitive-closure-call` | 61.7 | 22.0 | 307.5 | 17.1 | 3.62× |
| `primitive-if-false` | 53.3 | 21.7 | 31.5 ⚠ | 17.2 | 3.09× |
| `primitive-if-true` | 61.0 | 21.7 | 262.2 ⚠ | 17.2 | 3.55× |
| `primitive-integer-add` | 60.5 | 21.7 | 68.5 ⚠ | 17.3 ⚠ | 3.49× |
| `primitive-local-read` | 54.7 | 21.6 | 31.1 ⚠ | 17.2 | 3.19× |
| `primitive-local-write` | 54.7 | 21.6 | 333.9 ⚠ | 17.1 | 3.20× |
| `primitive-method-call` | 60.8 | 21.8 | 314.0 | 17.2 | 3.52× |
| `primitive-object-slot-read` | 61.9 | 21.6 | 31.5 | 18.2 | 3.40× |
| `primitive-object-slot-write` | 61.3 | 22.4 | 32.5 ⚠ | 27.5 | 2.73× |
| `primitive-return-literal` | 49.5 | 16.7 | 27.9 | 12.3 | 4.01× |
| `primitive-switch-default` | 62.6 | 25.6 | 154.9 ⚠ | 18.8 | 3.32× |
| `primitive-switch-first` | 60.9 | 21.6 | 313.2 ⚠ | 17.0 | 3.57× |
| `primitive-switch-last` | 62.1 | 25.6 | 77.7 ⚠ | 18.5 | 3.35× |
| `primitive-switch-middle` | 62.5 | 25.7 | 213.7 ⚠ | 18.7 | 3.33× |
| `primitive-while-counted` | 64.8 | 21.5 | 31.6 | 17.2 | 3.77× |
| `primitive-while-once` | 60.7 | 21.8 | 31.7 | 17.3 | 3.51× |
| `primitive-while-zero` | 57.4 | 16.8 | 28.4 | 12.4 | 4.62× |

## Cold first call, median of the three processes, ms

| Workload | protos | js | python | ruby |
|---|---:|---:|---:|---:|
| `array-iteration-callback` | 78.1 | 43.8 | 17.5 | 13.4 |
| `array-iteration-for` | 85.4 | 24.1 | 18.7 | 15.5 |
| `array-iteration-sum` | 76.4 | 24.6 | 16.0 | 14.8 |
| `bubble-sort` | 248.6 | 104.9 | 107.0 | 48.3 |
| `factorial` | 45.0 | 16.2 | 16.2 | 10.9 |
| `fibonacci` | 697.1 | 268.3 | 131.3 | 109.8 |
| `integer-loop` | 107.5 | 29.5 | 33.1 | 16.2 |
| `integer-mixing-closure` | 926.2 | 626.0 | 363.4 | 232.3 |
| `integer-mixing-loop` | 674.5 | 510.0 | 449.3 | 205.5 |
| `integer-mixing-loop-staged` | 684.5 | 498.7 | 422.7 | 243.9 |
| `integer-switch` | 192.4 | 44.8 | 60.0 | 25.5 |
| `method-call` | 362.6 | 176.6 | 73.7 | 24.4 |
| `primitive-closure-call` | 24.6 | 12.1 | 12.5 | 11.3 |
| `primitive-if-false` | 19.5 | 14.1 | 11.8 | 9.6 |
| `primitive-if-true` | 20.2 | 11.4 | 11.4 | 9.6 |
| `primitive-integer-add` | 25.4 | 13.5 | 13.2 | 8.9 |
| `primitive-local-read` | 20.2 | 12.8 | 11.9 | 8.2 |
| `primitive-local-write` | 20.1 | 14.4 | 11.6 | 8.1 |
| `primitive-method-call` | 34.4 | 14.7 | 16.7 | 6.3 |
| `primitive-object-slot-read` | 21.8 | 13.5 | 12.9 | 9.9 |
| `primitive-object-slot-write` | 23.6 | 13.8 | 13.9 | 8.3 |
| `primitive-return-literal` | 18.3 | 13.2 | 11.3 | 10.0 |
| `primitive-switch-default` | 84.3 | 13.5 | 11.3 | 9.7 |
| `primitive-switch-first` | 82.1 | 15.7 | 12.7 | 9.8 |
| `primitive-switch-last` | 83.9 | 15.0 | 12.0 | 11.7 |
| `primitive-switch-middle` | 86.5 | 14.4 | 12.7 | 9.8 |
| `primitive-while-counted` | 36.8 | 15.0 | 12.0 | 10.2 |
| `primitive-while-once` | 27.5 | 15.6 | 10.6 | 9.5 |
| `primitive-while-zero` | 20.4 | 15.2 | 11.7 | 9.1 |
