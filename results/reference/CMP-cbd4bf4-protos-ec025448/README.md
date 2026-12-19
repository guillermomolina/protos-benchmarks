# Cross-language reference comparison, three processes, 1,000-call warmup (2026-12-19)

- Benchmark revision: `cbd4bf407640831e56edee36e1ad16271f000c72` (clean).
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
- Supersedes `CMP-e1d76b3-protos-ec025448` and `CMP-dcd404c-protos-ec025448`
  as the current comparison. The nine one-call-per-sample workloads now warm
  up for 1,000 calls instead of 60; with 60, many processes in every runtime
  had not reached compiled code, so those earlier rows mostly measured
  interpreter or mixed execution and are not comparable with these.
  Primitive and array policies are unchanged.

Each process selects its minimum steady sample (`minimum-observed-steady-v1`);
the reported value is the process with the lower-median minimum
(`lower-median-fork-minimum-v1`). Convergence is not required. These kernels
do not establish whole-language performance.

## Process-level variation

Cells marked ⚠ have a max/min ratio above 1.5 between the three process
minima. Where a runtime settles per process into distinct levels, the
reported value is one draw from that distribution and three processes do not
establish which level is typical. Do not draw comparative conclusions from
flagged cells.

| Workload | Language | Reported | Process minima | Max/min |
|---|---|---:|---|---:|
| `array-iteration-for` | ruby | 178.8 | 169.4 / 178.8 / 728.9 | 4.30 |
| `factorial` | python | 7,110.0 | 11,070 / 7,110.0 / 6,810.0 | 1.63 |
| `factorial` | ruby | 6,190.0 | 3,670.0 / 6,190.0 / 25,560 | 6.96 |
| `integer-loop` | python | 9,500.0 | 11,440 / 5,960.0 / 9,500.0 | 1.92 |
| `integer-mixing-loop` | protos | 253,710 | 38,830 / 255,179 / 253,710 | 6.57 |
| `method-call` | python | 7,330.0 | 8,080.0 / 7,330.0 / 5,230.0 | 1.54 |
| `primitive-closure-call` | protos | 60.9 | 57.8 / 60.9 / 357.6 | 6.18 |
| `primitive-closure-call` | python | 259.5 | 33.3 / 336.3 / 259.5 | 10.11 |
| `primitive-if-false` | python | 75.8 | 75.8 / 57.2 / 235.8 | 4.12 |
| `primitive-integer-add` | python | 31.3 | 31.3 / 308.7 / 30.9 | 9.98 |
| `primitive-local-read` | python | 31.2 | 31.1 / 292.8 / 31.2 | 9.41 |
| `primitive-object-slot-write` | python | 31.9 | 31.8 / 31.9 / 339.0 | 10.65 |
| `primitive-switch-default` | python | 32.3 | 287.2 / 32.3 / 31.9 | 8.99 |
| `primitive-switch-first` | python | 215.2 | 178.3 / 215.2 / 331.9 | 1.86 |
| `primitive-switch-last` | ruby | 18.6 | 18.6 / 32.7 / 18.6 | 1.76 |
| `primitive-switch-middle` | python | 33.1 | 33.1 / 32.4 / 210.9 | 6.52 |

## Hot steady state, reported ns per call

| Workload | protos | js | python | ruby | protos / best peer |
|---|---:|---:|---:|---:|---:|
| `array-iteration-callback` | 498.7 | 334.1 | 585.6 | 257.6 | 1.94× |
| `array-iteration-for` | 507.1 | 238.7 | 270.1 | 178.8 ⚠ | 2.84× |
| `array-iteration-sum` | 529.8 | 243.9 | 249.8 | 178.6 | 2.97× |
| `bubble-sort` | 21,560 | 16,890 | 10,000 | 9,660.0 | 2.23× |
| `factorial` | 5,460.0 | 10,230 | 7,110.0 ⚠ | 6,190.0 ⚠ | 0.88× |
| `fibonacci` | 192,000 | 74,660 | 157,090 | 185,360 | 2.57× |
| `integer-loop` | 10,170 | 10,570 | 9,500.0 ⚠ | 3,910.0 | 2.60× |
| `integer-mixing-closure` | 219,979 | 4,148,454 | 152,480 | 135,460 | 1.62× |
| `integer-mixing-loop` | 253,710 ⚠ | 4,156,713 | 37,700 | 76,660 | 6.73× |
| `integer-mixing-loop-staged` | 95,040 | 4,106,544 | 112,220 | 137,270 | 0.85× |
| `integer-switch` | 10,150 | 9,220.0 | 9,670.0 | 4,150.0 | 2.45× |
| `method-call` | 4,770.0 | 8,060.0 | 7,330.0 ⚠ | 3,560.0 | 1.34× |
| `primitive-closure-call` | 60.9 ⚠ | 21.5 | 259.5 ⚠ | 17.2 | 3.54× |
| `primitive-if-false` | 54.1 | 21.6 | 75.8 ⚠ | 17.4 | 3.12× |
| `primitive-if-true` | 61.0 | 21.9 | 316.4 | 17.2 | 3.55× |
| `primitive-integer-add` | 60.7 | 21.8 | 31.3 ⚠ | 17.4 | 3.50× |
| `primitive-local-read` | 53.5 | 21.7 | 31.2 ⚠ | 17.2 | 3.11× |
| `primitive-local-write` | 54.1 | 21.7 | 31.7 | 17.0 | 3.18× |
| `primitive-method-call` | 60.5 | 21.7 | 299.9 | 17.3 | 3.50× |
| `primitive-object-slot-read` | 61.1 | 21.5 | 31.6 | 18.2 | 3.36× |
| `primitive-object-slot-write` | 61.8 | 22.7 | 31.9 ⚠ | 27.4 | 2.72× |
| `primitive-return-literal` | 49.7 | 16.7 | 27.9 | 12.4 | 4.00× |
| `primitive-switch-default` | 62.0 | 25.5 | 32.3 ⚠ | 18.6 | 3.33× |
| `primitive-switch-first` | 61.8 | 21.7 | 215.2 ⚠ | 17.2 | 3.59× |
| `primitive-switch-last` | 62.4 | 25.1 | 359.3 | 18.6 ⚠ | 3.35× |
| `primitive-switch-middle` | 62.0 | 25.1 | 33.1 ⚠ | 18.5 | 3.35× |
| `primitive-while-counted` | 63.3 | 21.6 | 31.1 | 16.9 | 3.75× |
| `primitive-while-once` | 59.0 | 21.6 | 31.4 | 17.1 | 3.46× |
| `primitive-while-zero` | 56.5 | 16.6 | 27.6 | 12.4 | 4.55× |

## Cold first call, median of the three processes, ms

| Workload | protos | js | python | ruby |
|---|---:|---:|---:|---:|
| `array-iteration-callback` | 76.1 | 41.2 | 16.0 | 10.3 |
| `array-iteration-for` | 89.4 | 24.5 | 17.4 | 16.5 |
| `array-iteration-sum` | 42.7 | 23.4 | 15.8 | 10.5 |
| `bubble-sort` | 218.6 | 100.3 | 98.3 | 37.6 |
| `factorial` | 42.0 | 15.4 | 17.2 | 13.6 |
| `fibonacci` | 710.0 | 278.5 | 130.3 | 87.6 |
| `integer-loop` | 111.0 | 30.8 | 35.0 | 15.3 |
| `integer-mixing-closure` | 909.9 | 613.3 | 313.1 | 226.6 |
| `integer-mixing-loop` | 659.9 | 488.5 | 406.4 | 221.0 |
| `integer-mixing-loop-staged` | 695.2 | 493.0 | 435.4 | 231.4 |
| `integer-switch` | 184.6 | 43.8 | 56.9 | 23.4 |
| `method-call` | 319.4 | 185.0 | 74.4 | 21.6 |
| `primitive-closure-call` | 23.2 | 12.1 | 12.9 | 9.8 |
| `primitive-if-false` | 18.4 | 14.2 | 10.8 | 10.0 |
| `primitive-if-true` | 22.5 | 14.1 | 11.0 | 9.6 |
| `primitive-integer-add` | 24.3 | 11.8 | 12.0 | 10.1 |
| `primitive-local-read` | 20.5 | 12.1 | 13.2 | 10.2 |
| `primitive-local-write` | 20.3 | 12.4 | 13.6 | 9.6 |
| `primitive-method-call` | 32.8 | 12.5 | 13.4 | 10.0 |
| `primitive-object-slot-read` | 20.1 | 12.1 | 12.0 | 10.1 |
| `primitive-object-slot-write` | 22.9 | 12.6 | 12.8 | 9.7 |
| `primitive-return-literal` | 18.5 | 14.5 | 11.5 | 9.4 |
| `primitive-switch-default` | 83.8 | 11.7 | 12.1 | 9.6 |
| `primitive-switch-first` | 84.8 | 16.6 | 12.2 | 9.7 |
| `primitive-switch-last` | 81.8 | 14.8 | 12.4 | 9.7 |
| `primitive-switch-middle` | 84.5 | 14.2 | 11.3 | 9.7 |
| `primitive-while-counted` | 26.9 | 14.9 | 13.4 | 9.8 |
| `primitive-while-once` | 28.3 | 15.9 | 12.0 | 9.6 |
| `primitive-while-zero` | 17.3 | 11.3 | 11.3 | 9.6 |
