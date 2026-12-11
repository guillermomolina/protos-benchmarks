# PERF080 — Integer mixing reference evidence (2026-12-11)

- Protos revision: `39ac84993e81eec7df8391a293b27286ac407c63` (`0.4.287-SNAPSHOT`).
- Benchmark revision: `f3ba3c973b1ad465e29b0a0830ac1b816236d6e1`.
- Workloads: `integer-mixing-loop`, `integer-mixing-loop-staged`, `integer-mixing-closure`.
- Host: Intel Xeon Platinum 8362, CPU 0; exact host and runtime identities retained in original metadata.
- Reference timing: 12 valid, reference-eligible observations across Protos, GraalJS, GraalPy and TruffleRuby; cold and hot, no profiling. Raw samples are retained; convergence is not required by the measurement policy.
- Bytecode: six valid diagnostic captures (Protos and GraalPy). The invalid Closure capture was replaced by a valid capture from the pinned revision.
- Cold compilation diagnostics: twelve valid captures, 118 Tier 1 and 45 Tier 2 compacted graphs, including recompilations and auxiliary roots. These captures disable OSR and are not timing evidence. Unavailable roots remain explicitly unavailable in original records.
- Initial Tier 2 diagnostic capture is preserved separately in `results/experiments/perf080-2026-12-11`.
- All original evidence bytes are preserved. No BGV or filtered graph JSON is retained. The historical migration index is unchanged.
- Structural coverage and causal analysis are not yet complete; these records do not establish convergence with GraalPy.
