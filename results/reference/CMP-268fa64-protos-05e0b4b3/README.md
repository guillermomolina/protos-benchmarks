# Protos-only reference measurement after I217 (2026-12-21)

- Benchmark revision: `268fa640ce20f86c2a454962e564a7e9a27b9e9c` (clean).
- Protos revision: `05e0b4b3d4b20953c9d76ba04784c09a71351a49` (`0.4.305-SNAPSHOT`, clean),
  `main` after "I217: Replace C-prime suspension with stack-preserving Task threads (#1566)".
- Runtime: Protos image `b69dba597ef7`, GraalVM CE 25.6.5.1, JDK `25.0.5.1+2-jvmci-25.6-b29`.
- Host: AMD Ryzen 7 3700X (`amd-ryzen-7-3700x-8-core-1e34718d`), kernel `7.3.9-zen1-1-zen`;
  every measurement JVM runs on CPUs 0 and 1 (different physical cores).
- Command: `make measure CASE=all LANGUAGE=protos STAGE=reference TEMPERATURE=both CPU=0`.
- Coverage: 29 Protos workloads, each one correctness check followed by three
  timing JVM processes; all correctness PASS and measurement-valid.
- Host load: 23 measurements `IDLE`; 6 `BUSY` and therefore not
  reference-eligible: `array-iteration-sum` (1.40 CPUs), `integer-loop` (1.00 CPUs), `integer-switch` (0.77 CPUs), `primitive-integer-add` (0.87 CPUs), `primitive-local-read` (1.71 CPUs), `primitive-switch-first` (1.08 CPUs).
  Busy rows are retained and marked; do not draw conclusions from them.
- Peers were not re-measured. Comparisons use `CMP-8835532-protos-ec025448`
  (same harness policy, Protos `ec0254486fd0`), so "best peer" is from that campaign.
- Raw samples, metadata and correctness logs are under `measure/`; `measure.log`
  is the full driver output.

Each process selects its minimum steady sample (`minimum-observed-steady-v1`);
the reported value is the process with the lower-median minimum
(`lower-median-fork-minimum-v1`). Cold is the median first call of the three
processes. Array workloads still use 50 × 1,000-call warmup, which ends before
Tier 2 (see PERF083 closure); their hot values are transitional.

## Summary

- Hot steady state: geometric mean -14.4% against Protos `ec0254486fd0`
  over the idle rows; no idle row is slower. Primitive workloads
  improve 1-26%, most of them 13-26%.
- Cold first call: geometric mean +10.2% over the idle rows. Large
  workloads are unchanged within ±3%; `array-iteration-callback`,
  `primitive-method-call` and `primitive-while-counted` are 72-114% slower in
  this single campaign (median of three cold processes, not repeated).

## Hot steady state, reported ns per call

| Workload | Protos `05e0b4b3` | Process minima | Protos `ec025448` | Change | Best peer | Protos / best peer |
|---|---:|---|---:|---:|---:|---:|
| `array-iteration-callback` | 331.1 | 331.1 / 330.3 / 491.0 | 411.0 | -19% | 273.9 | 1.21× |
| `array-iteration-for` | 362.3 | 362.3 / 351.2 / 487.0 | 560.5 | -35% | 271.7 | 1.33× |
| `array-iteration-sum` | 537.3 (busy) | 533.8 / 547.5 / 537.3 | 546.1 | -2% | 187.8 | 2.86× |
| `bubble-sort` | 2,520.0 | 2,490.0 / 2,520.0 / 2,520.0 | 2,670.0 | -6% | 2,370.0 | 1.06× |
| `factorial` | 750.0 | 750.0 / 730.0 / 1,070.0 | 860.0 | -13% | 430.0 | 1.74× |
| `fibonacci` | 199,019 | 185,599 / 204,148 / 199,019 | 205,070 | -3% | 150,220 | 1.32× |
| `integer-loop` | 720.0 (busy) | 730.0 / 720.0 / 720.0 | 820.0 | -12% | 680.0 | 1.06× |
| `integer-mixing-closure` | 200,890 | 228,190 / 200,890 / 187,870 | 204,300 | -2% | 140,159 | 1.43× |
| `integer-mixing-loop` | 37,910 | 38,330 / 37,830 / 37,910 | 38,670 | -2% | 36,310 | 1.04× |
| `integer-mixing-loop-staged` | 94,820 | 95,839 / 94,820 / 94,420 | 118,140 | -20% | 113,730 | 0.83× |
| `integer-switch` | 1,240.0 (busy) | 1,240.0 / 1,240.0 / 1,560.0 | 1,290.0 | -4% | 1,170.0 | 1.06× |
| `method-call` | 720.0 ⚠ | 1,110.0 / 720.0 / 720.0 | 840.0 | -14% | 590.0 | 1.22× |
| `primitive-closure-call` | 55.0 | 55.0 / 58.6 / 54.2 | 65.5 | -16% | 17.2 | 3.20× |
| `primitive-if-false` | 52.7 | 59.1 / 49.8 / 52.7 | 53.3 | -1% | 17.3 | 3.05× |
| `primitive-if-true` | 55.6 | 55.6 / 57.8 / 45.1 | 61.0 | -9% | 17.3 | 3.22× |
| `primitive-integer-add` | 50.1 (busy) | 49.2 / 50.1 / 57.3 | 61.3 | -18% | 17.4 | 2.87× |
| `primitive-local-read` | 56.9 (busy) | 49.2 / 58.1 / 56.9 | 59.7 | -5% | 17.7 | 3.22× |
| `primitive-local-write` | 49.1 | 49.1 / 47.7 / 58.1 | 53.4 | -8% | 21.9 | 2.24× |
| `primitive-method-call` | 50.5 | 50.5 / 54.3 / 50.4 | 68.7 | -26% | 17.4 | 2.91× |
| `primitive-object-slot-read` | 57.4 | 50.3 / 62.0 / 57.4 | 67.7 | -15% | 18.5 | 3.10× |
| `primitive-object-slot-write` | 50.1 | 50.1 / 50.1 / 49.9 | 67.3 | -26% | 25.1 | 2.00× |
| `primitive-return-literal` | 53.0 | 54.5 / 53.0 / 49.4 | 53.4 | -1% | 12.6 | 4.22× |
| `primitive-switch-default` | 57.5 | 57.5 / 56.6 / 57.5 | 66.3 | -13% | 18.9 | 3.03× |
| `primitive-switch-first` | 58.2 (busy) | 58.1 / 61.2 / 58.2 | 67.5 | -14% | 17.6 | 3.31× |
| `primitive-switch-last` | 58.9 | 58.9 / 57.4 / 62.0 | 67.8 | -13% | 19.1 | 3.08× |
| `primitive-switch-middle` | 57.1 | 59.1 / 56.3 / 57.1 | 66.6 | -14% | 19.1 | 2.99× |
| `primitive-while-counted` | 53.8 | 54.7 / 53.8 / 46.7 | 69.6 | -23% | 17.4 | 3.09× |
| `primitive-while-once` | 49.8 | 50.8 / 49.8 / 47.7 | 63.2 | -21% | 17.3 | 2.88× |
| `primitive-while-zero` | 53.0 | 52.9 / 55.0 / 53.0 | 65.7 | -19% | 13.4 | 3.95× |

## Cold first call, median of the three processes, ms

| Workload | Protos `05e0b4b3` | Protos `ec025448` | Change | Best peer | Protos / best peer |
|---|---:|---:|---:|---:|---:|
| `array-iteration-callback` | 42.7 | 20.0 | +114% | 6.0 | 7.1× |
| `array-iteration-for` | 41.8 | 45.7 | -9% | 8.7 | 4.8× |
| `array-iteration-sum` | 37.0 (busy) | 28.1 | +32% | 6.5 | 5.7× |
| `bubble-sort` | 126.8 | 131.1 | -3% | 22.4 | 5.7× |
| `factorial` | 28.2 | 24.7 | +14% | 4.2 | 6.8× |
| `fibonacci` | 330.9 | 330.9 | -0% | 57.1 | 5.8× |
| `integer-loop` | 60.0 (busy) | 54.7 | +10% | 9.5 | 6.3× |
| `integer-mixing-closure` | 468.8 | 528.9 | -11% | 146.1 | 3.2× |
| `integer-mixing-loop` | 333.2 | 365.4 | -9% | 142.5 | 2.3× |
| `integer-mixing-loop-staged` | 341.7 | 336.8 | +1% | 167.4 | 2.0× |
| `integer-switch` | 102.3 (busy) | 104.4 | -2% | 10.3 | 10.0× |
| `method-call` | 181.5 | 177.3 | +2% | 8.7 | 20.8× |
| `primitive-closure-call` | 13.1 | 15.6 | -16% | 3.4 | 3.9× |
| `primitive-if-false` | 11.8 | 10.2 | +15% | 5.9 | 2.0× |
| `primitive-if-true` | 10.1 | 10.6 | -5% | 3.3 | 3.1× |
| `primitive-integer-add` | 10.2 (busy) | 14.8 | -31% | 3.2 | 3.2× |
| `primitive-local-read` | 8.4 (busy) | 10.4 | -20% | 6.4 | 1.3× |
| `primitive-local-write` | 9.3 | 8.2 | +13% | 5.1 | 1.8× |
| `primitive-method-call` | 27.6 | 14.8 | +87% | 6.3 | 4.4× |
| `primitive-object-slot-read` | 14.4 | 12.0 | +19% | 3.4 | 4.2× |
| `primitive-object-slot-write` | 13.6 | 11.3 | +20% | 5.6 | 2.4× |
| `primitive-return-literal` | 11.4 | 14.6 | -22% | 6.4 | 1.8× |
| `primitive-switch-default` | 44.5 | 35.7 | +25% | 6.4 | 7.0× |
| `primitive-switch-first` | 44.6 (busy) | 39.3 | +13% | 3.4 | 13.2× |
| `primitive-switch-last` | 52.2 | 43.7 | +19% | 3.4 | 15.3× |
| `primitive-switch-middle` | 45.1 | 40.8 | +11% | 5.3 | 8.5× |
| `primitive-while-counted` | 25.7 | 14.9 | +72% | 3.6 | 7.2× |
| `primitive-while-once` | 13.8 | 17.1 | -19% | 6.5 | 2.1× |
| `primitive-while-zero` | 13.1 | 12.8 | +2% | 6.5 | 2.0× |

⚠ marks a max/min ratio above 1.5 between the three process minima.
