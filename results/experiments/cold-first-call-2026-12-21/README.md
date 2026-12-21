# Protos `method-call` cold first call attribution (2026-12-21)

Diagnostic evidence, not reference timing. Every capture uses `--jvm-option`,
so it is measurement-valid but never reference-eligible. Correctness PASS and
`HOST_LOAD=IDLE` for every capture.

- Benchmark revision: `014ba808a5f7ccafb8a5a8a4aa2ad7406b26dbdb` (clean).
- Protos revision: `05e0b4b3d4b20953c9d76ba04784c09a71351a49` (`0.4.305-SNAPSHOT`, clean).
- Runtime: Protos image `b69dba597ef7`, GraalVM CE 25.6.5.1, JDK `25.0.5.1+2-jvmci-25.6-b29`.
- Host: AMD Ryzen 7 3700X; measurement JVMs on CPUs 0 and 1.
- Workload: `method-call` (1,000 loop iterations, one `receiver.identity(i)` send each),
  reference timing policy, three timing processes.

"Cold" is the first `run.execute()` in a fresh JVM, after `setup` (Context
creation, module evaluation and `run` lookup).

## Captures

| Directory | Extra JVM options | Setup (ms) | Cold first call (ms) |
|---|---|---|---|
| reference `CMP-268fa64-protos-05e0b4b3` | none | 707 / 709 / 706 | 166.1 / 187.5 / 181.5 |
| `classload/` | `-Xlog:class+load=info:stdout:uptime` | 816 / 787 / 777 | 167.4 / 163.5 / 162.2 |
| `jfr-preinit/` | `-XX:StartFlightRecording:settings=none` | 712 / 710 / 787 | 103.8 / 105.0 / 114.4 |
| `jfr-sampling/` | `-XX:FlightRecorderOptions:stackdepth=512`, `-XX:StartFlightRecording:...,settings=profile,jdk.ExecutionSample#period=1ms` | see `measure.log` | 97.9 / 98.6 / 122.7 |

`jfr-sampling/recordings/` holds the three recordings, one per process.
`analyze_cold_samples.py` reproduces the sample attribution below.

## Findings

1. **JFR initialization inside the cold call, about 60-75 ms.** In `classload/`,
   the first Truffle compilation is queued during the cold call (`identity`
   passes the first-tier call threshold after about 400 of its 1,000 calls).
   Truffle's `JFRListener` then creates its first compilation event, and 107
   `jdk.jfr` classes load between 1.156 s and 1.203 s of process uptime, right
   after `OptimizedCallTarget$1` and `OptimizedTruffleRuntimeListenerDispatcher`
   lambdas. Starting JFR at JVM start (`jfr-preinit/`) lowers the cold call from
   about 181 to about 105 ms with unchanged setup. This is a Truffle runtime cost,
   not a Protos one; peers whose setup already compiles something (GraalPy,
   TruffleRuby) pay it during setup, and GraalJS pays it in its cold call too.
2. **The remaining about 100 ms is interpretation under a cold JVM.** 136
   execution samples fall inside the cold call (stack contains
   `MeasurementEngine.run` line 153):
   - top frame `Interpreted` 99 (73%), `JIT compiled` 28 (21%), `Inlined` 9 (7%):
     Protos' Java interpreter code mostly still runs in the HotSpot interpreter;
   - 88% inclusive in `ProtosBytecodeRootNodeGen$CachedBytecodeNode.continueAt`
     (executing `run`'s loop);
   - 33% in the send `receiver.identity(i)`
     (`handleCallBinaryMethod_` → `ProtosExperimentalCallBinaryMethodNode.callRawSourceSend`
     → `ProtosFunctionCallDispatchers.invokeUnobservableHome` → `invokeCachedClosure`
     → `FunctionCachedCallNode.callFunctionCached` → `OptimizedCallTarget.callDirect`,
     then callee prologue and epilogue: `ProtosFrameArguments.prepareExecutionAuthorities`,
     `hasPublishedActivation`, `dispatchedCall1`,
     `ProtosBytecodeRootNode.retainPublishedClosureFrameOnExit`, `handleEpilogForReturn_`);
   - about 10% `NumberAdd`, about 7% `i < 1000` and Boolean result checks;
   - about 10% one-time work: Truffle `NodeClass` introspection (annotation
     parsing during `Node.insert`/`adoptChildren`) and class loading.
3. **Consequence.** Little of the cold call is one-time setup that could move
   elsewhere. It is about 90 µs per loop iteration of Java interpreter work while
   HotSpot has not compiled Protos' interpreter, dominated by the per-send path.
   Reducing Java work per guest operation in the interpreter, mainly in the send
   prologue/epilogue, would lower the cold call, the following calls (13-20 ms vs
   4-8 ms in TruffleRuby) and interpreter-only throughput (PERF084).

## Limitations

- About 45 samples per process at a 1 ms period; proportions are coarse
  (±3% or so), not exact accounting. Sample counts are not wall time.
- Starting JFR at JVM start shifts timing slightly; `classload/` adds logging
  overhead.
- One Protos revision and one workload.
- Peers were not profiled; TruffleRuby and GraalPy comparisons come from
  `results/reference/CMP-8835532-protos-ec025448/` and
  `results/experiments/interpreter-2026-12-19/`.
- An AOT class cache (`-XX:AOTCacheOutput`) was attempted and failed: the harness
  class path contains non-empty directories (`target/classes`, adapter classes),
  which the JDK refuses to archive. It is not retained.
