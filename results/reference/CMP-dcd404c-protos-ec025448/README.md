# Cross-language reference comparison (2026-12-19)

- Benchmark revision: `dcd404c967607ab7c14c5d7a044445209130e093` (clean).
- Protos revision: `ec0254486fd0e532151c0fff67ef6da273a9ae09` (`0.4.303-SNAPSHOT`, clean).
- Peers: GraalJS 25.6.5.1, GraalPy 25.6.5.1, TruffleRuby 40.1.1; all on GraalVM CE 25.6.5.1, JDK `25.0.5.1+2-jvmci-25.6-b29`.
- Images: Protos `b69dba597ef7`, JS/Python `fe95a19990d7`, Ruby `8a7404cdaa25`.
- Host: AMD Ryzen 7 3700X (`amd-ryzen-7-3700x-8-core-1e34718d`), kernel `7.3.9-zen1-1-zen`, `taskset -c 0`.
- Command: `make measure CASE=all LANGUAGE=all STAGE=reference TEMPERATURE=both CPU=0`.
- Coverage: 29 workloads x 4 languages = 116 measurements; all correctness PASS, measurement-valid and reference-eligible.
- Raw samples, metadata and correctness logs are retained under `measure/`; `measure.log` is the full driver output.
- Not comparable with earlier campaigns: different host, toolchain and revisions.

The tables below are derived views. Selection is `minimum-observed-steady-v1`;
convergence is not required by the measurement policy, so the minimum is not a
statistically established steady state. These kernels do not establish
whole-language performance.

## Known limitation: GraalPy process-level bimodality

A post-campaign diagnostic (2026-12-19, same host, not retained as evidence)
found that GraalPy primitive workloads settle per JVM process into one of two
stable levels, about 31 ns or about 335 ns per call, for the same source: six
separate `primitive-if-true` processes gave three of each. The level holds
through warmup and steady state, so the per-process minimum does not reveal it.
This campaign measures one process per workload, so the GraalPy primitive rows
are single draws from that distribution: differences between them (for
example `primitive-if-false` 324.8 ns vs `primitive-if-true` 31.2 ns) are not
workload effects and must not be compared. Whether other runtimes show
process-level variation has not yet been checked. The retained data are
unchanged.

## Hot steady state, minimum ns per call

| Workload | protos | js | python | ruby | protos / best peer |
|---|---:|---:|---:|---:|---:|
| `array-iteration-callback` | 485.9 | 366.4 | 603.1 | 274.0 | 1.77× |
| `array-iteration-for` | 495.2 | 182.9 | 401.2 | 427.9 | 2.71× |
| `array-iteration-sum` | 520.7 | 258.2 | 253.7 | 164.5 | 3.16× |
| `bubble-sort` | 37,120 | 32,100 | 23,880 | 15,300 | 2.43× |
| `factorial` | 325,400 | 89,100 | 170,189 | 41,700 | 7.80× |
| `fibonacci` | 249,619 | 193,770 | 176,319 | 220,070 | 1.42× |
| `integer-loop` | 21,550 | 22,390 | 18,780 | 12,310 | 1.75× |
| `integer-mixing-closure` | 3,904,185 | 7,432,335 | 289,323 | 478,804 | 13.49× |
| `integer-mixing-loop` | 281,989 | 4,315,230 | 154,189 | 386,199 | 1.83× |
| `integer-mixing-loop-staged` | 405,379 | 4,142,259 | 617,809 | 540,839 | 0.75× |
| `integer-switch` | 26,210 | 23,450 | 21,950 | 11,370 | 2.31× |
| `method-call` | 24,920 | 24,039 | 26,700 | 19,290 | 1.29× |
| `primitive-closure-call` | 63.0 | 21.5 | 332.3 | 17.3 | 3.65× |
| `primitive-if-false` | 56.6 | 22.0 | 324.8 | 17.2 | 3.29× |
| `primitive-if-true` | 70.8 | 28.6 | 31.2 | 17.4 | 4.08× |
| `primitive-integer-add` | 62.2 | 21.8 | 31.3 | 17.6 | 3.53× |
| `primitive-local-read` | 64.9 | 27.4 | 31.1 | 17.3 | 3.75× |
| `primitive-local-write` | 54.2 | 21.8 | 31.3 | 17.0 | 3.18× |
| `primitive-method-call` | 60.4 | 21.9 | 345.1 | 17.2 | 3.50× |
| `primitive-object-slot-read` | 61.4 | 23.2 | 31.8 | 19.0 | 3.24× |
| `primitive-object-slot-write` | 61.4 | 22.3 | 88.0 | 27.7 | 2.76× |
| `primitive-return-literal` | 49.7 | 17.7 | 28.4 | 12.4 | 4.00× |
| `primitive-switch-default` | 63.0 | 23.3 | 328.0 | 18.7 | 3.36× |
| `primitive-switch-first` | 60.5 | 21.8 | 332.7 | 17.3 | 3.50× |
| `primitive-switch-last` | 62.2 | 25.7 | 354.8 | 19.9 | 3.13× |
| `primitive-switch-middle` | 62.7 | 25.4 | 239.2 | 18.8 | 3.34× |
| `primitive-while-counted` | 61.8 | 21.6 | 31.2 | 17.0 | 3.65× |
| `primitive-while-once` | 61.5 | 21.7 | 31.2 | 17.0 | 3.61× |
| `primitive-while-zero` | 57.1 | 17.0 | 28.0 | 12.5 | 4.56× |

## Cold first call, ms

| Workload | protos | js | python | ruby |
|---|---:|---:|---:|---:|
| `array-iteration-callback` | 58.7 | 39.0 | 19.4 | 16.3 |
| `array-iteration-for` | 85.3 | 26.6 | 21.5 | 17.1 |
| `array-iteration-sum` | 46.6 | 23.3 | 14.9 | 20.6 |
| `bubble-sort` | 247.3 | 102.7 | 89.2 | 43.1 |
| `factorial` | 44.9 | 18.4 | 15.0 | 15.2 |
| `fibonacci` | 721.6 | 295.3 | 131.4 | 97.7 |
| `integer-loop` | 106.4 | 30.8 | 49.8 | 13.7 |
| `integer-mixing-closure` | 1,056.8 | 661.2 | 343.0 | 335.6 |
| `integer-mixing-loop` | 680.3 | 481.9 | 412.4 | 212.8 |
| `integer-mixing-loop-staged` | 703.3 | 523.1 | 409.5 | 259.0 |
| `integer-switch` | 176.0 | 43.3 | 54.4 | 22.4 |
| `method-call` | 325.5 | 198.4 | 75.1 | 18.9 |
| `primitive-closure-call` | 29.9 | 15.8 | 14.1 | 8.8 |
| `primitive-if-false` | 19.7 | 15.0 | 11.5 | 9.8 |
| `primitive-if-true` | 18.6 | 14.4 | 12.5 | 9.9 |
| `primitive-integer-add` | 23.7 | 13.4 | 11.8 | 11.2 |
| `primitive-local-read` | 24.9 | 13.7 | 11.1 | 6.8 |
| `primitive-local-write` | 17.8 | 13.8 | 14.1 | 10.9 |
| `primitive-method-call` | 30.4 | 12.8 | 14.1 | 6.3 |
| `primitive-object-slot-read` | 22.4 | 11.9 | 10.7 | 9.9 |
| `primitive-object-slot-write` | 23.3 | 14.1 | 11.2 | 10.3 |
| `primitive-return-literal` | 20.5 | 13.7 | 13.0 | 9.9 |
| `primitive-switch-default` | 88.4 | 15.7 | 17.1 | 10.0 |
| `primitive-switch-first` | 83.5 | 16.6 | 11.7 | 9.9 |
| `primitive-switch-last` | 80.8 | 18.6 | 12.3 | 9.7 |
| `primitive-switch-middle` | 85.8 | 14.7 | 16.0 | 11.1 |
| `primitive-while-counted` | 26.3 | 16.3 | 13.1 | 9.6 |
| `primitive-while-once` | 26.4 | 14.9 | 12.1 | 8.5 |
| `primitive-while-zero` | 25.8 | 11.2 | 12.8 | 10.7 |
