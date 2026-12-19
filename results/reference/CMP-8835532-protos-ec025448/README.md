# Cross-language reference comparison: idle host verified (2026-12-19)

- Benchmark revision: `8835532394790a9226f098411c9ac3e579089a47` (clean).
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
- Host load (`proc-stat-minus-child-rusage-v1`): every measurement `IDLE`;
  foreign CPU during timing 0.10-0.52 CPUs (median 0.20),
  limit 0.75.
- Raw samples for every process, metadata and correctness logs are retained
  under `measure/`; `measure.log` is the full driver output.
- Supersedes `CMP-f6c463d` as the current comparison. Same policy (two cores,
  three processes, 10,000-call warmup for one-call workloads); the difference
  is that this campaign records host load and every measurement ran on an idle
  host. `CMP-f6c463d` did not record host load and was most likely measured while an
  unrelated build was using several CPUs; its process-level variation (for example Protos `fibonacci` 69 µs vs
  about 325 µs) is not reproduced here and should not be relied on.

Each process selects its minimum steady sample (`minimum-observed-steady-v1`);
the reported value is the process with the lower-median minimum
(`lower-median-fork-minimum-v1`). Convergence is not required. These kernels
do not establish whole-language performance.

## Process-level variation

Cells marked ⚠ have a max/min ratio above 1.5 between the three process
minima. Do not draw comparative conclusions from flagged cells. Most flagged
cells here are primitive workloads of a few tens of ns or GraalPy
per-process levels; Protos `fibonacci` and `integer-mixing-loop` are stable.

| Workload | Language | Reported | Process minima | Max/min |
|---|---|---:|---|---:|
| `array-iteration-for` | ruby | 427.2 | 462.5 / 186.7 / 427.2 | 2.48 |
| `bubble-sort` | python | 2,600.0 | 2,540.0 / 2,600.0 / 5,050.0 | 1.99 |
| `factorial` | protos | 860.0 | 670.0 / 1,230.0 / 860.0 | 1.84 |
| `factorial` | python | 550.0 | 540.0 / 550.0 / 5,080.0 | 9.41 |
| `factorial` | ruby | 430.0 | 1,700.0 / 430.0 / 430.0 | 3.95 |
| `integer-loop` | ruby | 720.0 | 720.0 / 690.0 / 1,060.0 | 1.54 |
| `method-call` | protos | 840.0 | 1,200.0 / 780.0 / 840.0 | 1.54 |
| `primitive-if-true` | protos | 61.0 | 101.3 / 61.0 / 61.0 | 1.66 |
| `primitive-if-true` | python | 183.8 | 187.7 / 34.0 / 183.8 | 5.51 |
| `primitive-integer-add` | python | 38.2 | 37.6 / 153.2 / 38.2 | 4.07 |
| `primitive-local-write` | python | 39.0 | 182.6 / 39.0 / 33.4 | 5.46 |
| `primitive-local-write` | ruby | 31.3 | 49.2 / 17.4 / 31.3 | 2.83 |
| `primitive-method-call` | python | 34.6 | 184.9 / 34.4 / 34.6 | 5.37 |
| `primitive-object-slot-read` | js | 22.0 | 22.0 / 21.9 / 45.7 | 2.08 |
| `primitive-object-slot-write` | js | 25.1 | 25.1 / 55.9 / 22.4 | 2.50 |
| `primitive-object-slot-write` | python | 41.3 | 190.2 / 34.7 / 41.3 | 5.48 |
| `primitive-switch-first` | python | 181.7 | 97.4 / 181.7 / 191.1 | 1.96 |

## Hot steady state, reported ns per call

| Workload | protos | js | python | ruby | protos / best peer |
|---|---:|---:|---:|---:|---:|
| `array-iteration-callback` | 411.0 | 327.6 | 628.4 | 273.9 | 1.50× |
| `array-iteration-for` | 560.5 | 271.7 | 397.7 | 427.2 ⚠ | 2.06× |
| `array-iteration-sum` | 546.1 | 250.1 | 285.6 | 187.8 | 2.91× |
| `bubble-sort` | 2,670.0 | 6,140.0 | 2,600.0 ⚠ | 2,370.0 | 1.13× |
| `factorial` | 860.0 ⚠ | 2,140.0 | 550.0 ⚠ | 430.0 ⚠ | 2.00× |
| `fibonacci` | 205,070 | 150,220 | 171,160 | 201,100 | 1.37× |
| `integer-loop` | 820.0 | 680.0 | 680.0 | 720.0 ⚠ | 1.21× |
| `integer-mixing-closure` | 204,300 | 4,420,756 | 166,040 | 140,159 | 1.46× |
| `integer-mixing-loop` | 38,670 | 4,506,843 | 36,310 | 75,260 | 1.06× |
| `integer-mixing-loop-staged` | 118,140 | 4,422,604 | 113,730 | 136,470 | 1.04× |
| `integer-switch` | 1,290.0 | 1,470.0 | 1,440.0 | 1,170.0 | 1.10× |
| `method-call` | 840.0 ⚠ | 700.0 | 750.0 | 590.0 | 1.42× |
| `primitive-closure-call` | 65.5 | 22.0 | 185.6 | 17.2 | 3.81× |
| `primitive-if-false` | 53.3 | 21.9 | 33.6 | 17.3 | 3.08× |
| `primitive-if-true` | 61.0 ⚠ | 22.3 | 183.8 ⚠ | 17.3 | 3.54× |
| `primitive-integer-add` | 61.3 | 21.9 | 38.2 ⚠ | 17.4 | 3.52× |
| `primitive-local-read` | 59.7 | 21.8 | 38.6 | 17.7 | 3.38× |
| `primitive-local-write` | 53.4 | 21.9 | 39.0 ⚠ | 31.3 ⚠ | 2.44× |
| `primitive-method-call` | 68.7 | 21.8 | 34.6 ⚠ | 17.4 | 3.96× |
| `primitive-object-slot-read` | 67.7 | 22.0 ⚠ | 39.1 | 18.5 | 3.66× |
| `primitive-object-slot-write` | 67.3 | 25.1 ⚠ | 41.3 ⚠ | 27.8 | 2.69× |
| `primitive-return-literal` | 53.4 | 17.5 | 37.0 | 12.6 | 4.25× |
| `primitive-switch-default` | 66.3 | 25.7 | 219.5 | 18.9 | 3.50× |
| `primitive-switch-first` | 67.5 | 22.0 | 181.7 ⚠ | 17.6 | 3.83× |
| `primitive-switch-last` | 67.8 | 25.7 | 212.3 | 19.1 | 3.55× |
| `primitive-switch-middle` | 66.6 | 25.9 | 214.8 | 19.1 | 3.49× |
| `primitive-while-counted` | 69.6 | 21.8 | 40.6 | 17.4 | 3.99× |
| `primitive-while-once` | 63.2 | 22.1 | 34.3 | 17.3 | 3.65× |
| `primitive-while-zero` | 65.7 | 18.0 | 32.4 | 13.4 | 4.90× |

## Cold first call, median of the three processes, ms

| Workload | protos | js | python | ruby |
|---|---:|---:|---:|---:|
| `array-iteration-callback` | 20.0 | 18.8 | 9.7 | 6.0 |
| `array-iteration-for` | 45.7 | 13.5 | 8.7 | 9.7 |
| `array-iteration-sum` | 28.1 | 11.8 | 6.5 | 6.8 |
| `bubble-sort` | 131.1 | 56.5 | 67.8 | 22.4 |
| `factorial` | 24.7 | 10.8 | 8.0 | 4.2 |
| `fibonacci` | 330.9 | 145.6 | 87.3 | 57.1 |
| `integer-loop` | 54.7 | 17.0 | 20.4 | 9.5 |
| `integer-mixing-closure` | 528.9 | 353.5 | 160.3 | 146.1 |
| `integer-mixing-loop` | 365.4 | 280.7 | 231.5 | 142.5 |
| `integer-mixing-loop-staged` | 336.8 | 289.0 | 253.3 | 167.4 |
| `integer-switch` | 104.4 | 28.5 | 28.1 | 10.3 |
| `method-call` | 177.3 | 87.6 | 44.1 | 8.7 |
| `primitive-closure-call` | 15.6 | 8.4 | 6.9 | 3.4 |
| `primitive-if-false` | 10.2 | 6.8 | 6.2 | 5.9 |
| `primitive-if-true` | 10.6 | 5.8 | 6.0 | 3.3 |
| `primitive-integer-add` | 14.8 | 5.8 | 7.1 | 3.2 |
| `primitive-local-read` | 10.4 | 7.8 | 7.3 | 6.4 |
| `primitive-local-write` | 8.2 | 5.5 | 5.5 | 5.1 |
| `primitive-method-call` | 14.8 | 8.2 | 6.3 | 6.6 |
| `primitive-object-slot-read` | 12.0 | 5.8 | 5.3 | 3.4 |
| `primitive-object-slot-write` | 11.3 | 6.0 | 5.6 | 6.0 |
| `primitive-return-literal` | 14.6 | 8.8 | 6.4 | 6.5 |
| `primitive-switch-default` | 35.7 | 9.6 | 6.4 | 8.0 |
| `primitive-switch-first` | 39.3 | 9.4 | 7.4 | 3.4 |
| `primitive-switch-last` | 43.7 | 6.2 | 6.5 | 3.4 |
| `primitive-switch-middle` | 40.8 | 7.2 | 6.3 | 5.3 |
| `primitive-while-counted` | 14.9 | 8.7 | 6.0 | 3.6 |
| `primitive-while-once` | 17.1 | 9.9 | 6.8 | 6.5 |
| `primitive-while-zero` | 12.8 | 6.5 | 7.9 | 6.7 |
