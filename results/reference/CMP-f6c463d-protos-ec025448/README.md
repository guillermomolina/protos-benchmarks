# Cross-language reference comparison: two cores, three processes, 10,000-call warmup (2026-12-19)

- Benchmark revision: `f6c463df3e33bc5e43d4f06f068ddc3fe98e3c47` (clean).
- Protos revision: `ec0254486fd0e532151c0fff67ef6da273a9ae09` (`0.4.303-SNAPSHOT`, clean
  separate checkout).
- Peers: GraalJS 25.6.5.1, GraalPy 25.6.5.1, TruffleRuby 40.1.1; all on GraalVM CE 25.6.5.1, JDK `25.0.5.1+2-jvmci-25.6-b29`.
- Images: Protos `b69dba597ef7`, JS/Python `fe95a19990d7`, Ruby `8a7404cdaa25`.
- Host: AMD Ryzen 7 3700X (`amd-ryzen-7-3700x-8-core-1e34718d`), kernel `7.3.9-zen1-1-zen`;
  every measurement JVM runs on CPUs 0 and 1 (different physical cores, `host.jvm_cpus`).
- Command: `make measure CASE=all LANGUAGE=all STAGE=reference TEMPERATURE=both CPU=0`.
- Coverage: 29 workloads x 4 languages = 116 measurements, each one correctness
  check followed by three independent timing JVM processes; all correctness
  PASS, measurement-valid and reference-eligible.
- Raw samples for every process, metadata and correctness logs are retained
  under `measure/`; `measure.log` is the full driver output.
- Supersedes `CMP-cbd4bf4`, `CMP-e1d76b3` and `CMP-dcd404c` as the current
  comparison. The nine one-call-per-sample workloads now warm up for 10,000
  calls (previously 1,000, originally 60); with 1,000 calls most of them,
  in every runtime, had not reached their final compiled code, so earlier
  rows for those workloads are 2-12x slower and not comparable. Primitive and
  array policies are unchanged; their differences from earlier campaigns come
  from the two-core layout and process-level variation.

Each process selects its minimum steady sample (`minimum-observed-steady-v1`);
the reported value is the process with the lower-median minimum
(`lower-median-fork-minimum-v1`). Convergence is not required. These kernels
do not establish whole-language performance.

## Process-level variation

Cells marked ⚠ have a max/min ratio above 1.5 between the three process
minima. Where a runtime settles per process into distinct levels, the
reported value is one draw from that distribution and three processes do not
establish which level is typical. Do not draw comparative conclusions from
flagged cells. The two-core layout and longer warmup did not remove
process-level variation: GraalPy primitives still settle near 35-45 ns or
175-300 ns, and several Protos rows now show two levels (for example
`fibonacci` 69 µs vs about 325 µs, `array-iteration-sum` and `-callback`
about 330-370 ns vs 520-570 ns).

| Workload | Language | Reported | Process minima | Max/min |
|---|---|---:|---|---:|
| `array-iteration-callback` | protos | 348.4 | 540.9 / 328.3 / 348.4 | 1.65 |
| `array-iteration-callback` | ruby | 197.7 | 288.1 / 197.7 / 190.9 | 1.51 |
| `array-iteration-for` | python | 420.4 | 440.6 / 420.4 / 285.8 | 1.54 |
| `array-iteration-for` | ruby | 441.9 | 441.9 / 188.8 / 442.2 | 2.34 |
| `array-iteration-sum` | protos | 521.2 | 521.2 / 571.0 / 366.7 | 1.56 |
| `bubble-sort` | protos | 2,680.0 | 4,250.0 / 2,680.0 / 2,660.0 | 1.60 |
| `factorial` | python | 1,100.0 | 4,180.0 / 1,100.0 / 700.0 | 5.97 |
| `fibonacci` | protos | 320,481 | 320,481 / 68,950 / 332,940 | 4.83 |
| `integer-loop` | js | 710.0 | 640.0 / 710.0 / 1,050.0 | 1.64 |
| `integer-switch` | protos | 1,270.0 | 1,220.0 / 1,270.0 / 2,880.0 | 2.36 |
| `primitive-if-true` | protos | 68.1 | 67.9 / 114.7 / 68.1 | 1.69 |
| `primitive-integer-add` | python | 183.1 | 183.1 / 34.1 / 184.9 | 5.42 |
| `primitive-local-read` | python | 41.2 | 41.2 / 206.8 / 38.9 | 5.32 |
| `primitive-local-write` | js | 22.6 | 34.4 / 22.5 / 22.6 | 1.53 |
| `primitive-local-write` | python | 176.5 | 46.7 / 176.5 / 293.8 | 6.29 |
| `primitive-method-call` | python | 188.3 | 188.3 / 35.0 / 201.5 | 5.76 |
| `primitive-object-slot-read` | js | 22.1 | 21.9 / 22.1 / 61.0 | 2.78 |
| `primitive-object-slot-write` | python | 184.3 | 191.6 / 184.3 / 42.6 | 4.50 |
| `primitive-return-literal` | ruby | 13.5 | 13.5 / 12.9 / 19.7 | 1.53 |
| `primitive-switch-first` | python | 184.7 | 34.3 / 186.4 / 184.7 | 5.43 |
| `primitive-switch-middle` | python | 220.5 | 220.5 / 221.9 / 83.0 | 2.67 |
| `primitive-switch-middle` | ruby | 27.8 | 30.4 / 27.8 / 19.2 | 1.58 |

## Hot steady state, reported ns per call

| Workload | protos | js | python | ruby | protos / best peer |
|---|---:|---:|---:|---:|---:|
| `array-iteration-callback` | 348.4 ⚠ | 281.3 | 657.1 | 197.7 ⚠ | 1.76× |
| `array-iteration-for` | 392.5 | 248.8 | 420.4 ⚠ | 441.9 ⚠ | 1.58× |
| `array-iteration-sum` | 521.2 ⚠ | 225.1 | 283.4 | 194.9 | 2.67× |
| `bubble-sort` | 2,680.0 ⚠ | 7,630.0 | 2,510.0 | 2,370.0 | 1.13× |
| `factorial` | 870.0 | 1,990.0 | 1,100.0 ⚠ | 440.0 | 1.98× |
| `fibonacci` | 320,481 ⚠ | 143,240 | 162,830 | 200,350 | 2.24× |
| `integer-loop` | 810.0 | 710.0 ⚠ | 760.0 | 870.0 | 1.14× |
| `integer-mixing-closure` | 213,690 | 4,232,747 | 159,180 | 138,650 | 1.54× |
| `integer-mixing-loop` | 38,510 | 4,384,706 | 36,760 | 79,010 | 1.05× |
| `integer-mixing-loop-staged` | 99,320 | 4,657,287 | 114,470 | 135,520 | 0.87× |
| `integer-switch` | 1,270.0 ⚠ | 1,820.0 | 1,450.0 | 1,190.0 | 1.07× |
| `method-call` | 810.0 | 700.0 | 750.0 | 590.0 | 1.37× |
| `primitive-closure-call` | 69.7 | 22.0 | 183.6 | 17.3 | 4.03× |
| `primitive-if-false` | 54.3 | 21.9 | 34.1 | 17.4 | 3.12× |
| `primitive-if-true` | 68.1 ⚠ | 21.9 | 189.0 | 17.3 | 3.93× |
| `primitive-integer-add` | 67.4 | 21.8 | 183.1 ⚠ | 17.3 | 3.90× |
| `primitive-local-read` | 54.2 | 21.9 | 41.2 ⚠ | 17.6 | 3.08× |
| `primitive-local-write` | 58.4 | 22.6 ⚠ | 176.5 ⚠ | 17.7 | 3.30× |
| `primitive-method-call` | 69.6 | 22.4 | 188.3 ⚠ | 17.4 | 4.00× |
| `primitive-object-slot-read` | 67.4 | 22.1 ⚠ | 34.6 | 18.2 | 3.69× |
| `primitive-object-slot-write` | 68.1 | 22.8 | 184.3 ⚠ | 27.8 | 2.99× |
| `primitive-return-literal` | 58.1 | 17.2 | 35.9 | 13.5 ⚠ | 4.30× |
| `primitive-switch-default` | 69.8 | 25.7 | 208.3 | 19.2 | 3.64× |
| `primitive-switch-first` | 66.6 | 22.1 | 184.7 ⚠ | 17.3 | 3.85× |
| `primitive-switch-last` | 68.9 | 24.3 | 217.6 | 19.0 | 3.63× |
| `primitive-switch-middle` | 70.0 | 26.1 | 220.5 ⚠ | 27.8 ⚠ | 2.68× |
| `primitive-while-counted` | 67.1 | 22.1 | 34.7 | 17.3 | 3.88× |
| `primitive-while-once` | 60.2 | 21.8 | 34.3 | 17.5 | 3.43× |
| `primitive-while-zero` | 65.9 | 18.0 | 32.8 | 13.4 | 4.91× |

## Cold first call, median of the three processes, ms

| Workload | protos | js | python | ruby |
|---|---:|---:|---:|---:|
| `array-iteration-callback` | 43.2 | 18.6 | 10.0 | 4.2 |
| `array-iteration-for` | 41.0 | 10.2 | 10.9 | 5.5 |
| `array-iteration-sum` | 20.0 | 11.3 | 9.2 | 8.5 |
| `bubble-sort` | 132.1 | 53.1 | 65.9 | 20.0 |
| `factorial` | 25.4 | 11.9 | 8.7 | 7.6 |
| `fibonacci` | 427.2 | 167.0 | 65.5 | 63.0 |
| `integer-loop` | 59.8 | 14.5 | 24.8 | 10.4 |
| `integer-mixing-closure` | 454.7 | 359.8 | 187.9 | 154.7 |
| `integer-mixing-loop` | 368.3 | 291.3 | 245.6 | 173.6 |
| `integer-mixing-loop-staged` | 455.0 | 355.1 | 215.5 | 169.6 |
| `integer-switch` | 100.1 | 21.5 | 39.0 | 9.8 |
| `method-call` | 171.7 | 107.3 | 38.8 | 9.6 |
| `primitive-closure-call` | 9.7 | 5.7 | 6.2 | 7.6 |
| `primitive-if-false` | 11.0 | 7.9 | 5.6 | 5.0 |
| `primitive-if-true` | 8.6 | 6.1 | 8.8 | 3.6 |
| `primitive-integer-add` | 15.0 | 8.0 | 5.5 | 6.9 |
| `primitive-local-read` | 12.3 | 6.5 | 6.2 | 6.5 |
| `primitive-local-write` | 14.4 | 8.0 | 6.8 | 3.6 |
| `primitive-method-call` | 20.5 | 8.7 | 8.3 | 4.3 |
| `primitive-object-slot-read` | 12.7 | 6.5 | 5.5 | 3.4 |
| `primitive-object-slot-write` | 12.8 | 7.0 | 6.9 | 8.3 |
| `primitive-return-literal` | 11.5 | 9.4 | 8.0 | 6.9 |
| `primitive-switch-default` | 25.4 | 7.1 | 6.9 | 6.9 |
| `primitive-switch-first` | 44.0 | 6.1 | 6.4 | 6.6 |
| `primitive-switch-last` | 43.0 | 7.2 | 6.4 | 5.0 |
| `primitive-switch-middle` | 60.6 | 12.8 | 8.3 | 3.9 |
| `primitive-while-counted` | 19.4 | 6.6 | 6.7 | 3.2 |
| `primitive-while-once` | 15.1 | 6.4 | 6.1 | 6.2 |
| `primitive-while-zero` | 7.9 | 7.4 | 6.4 | 4.8 |
