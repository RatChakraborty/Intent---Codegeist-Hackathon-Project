# Benchmark report

Aggregate results only. Item data stays on the `benchmarks` branch.

## Track T0

| Arm | Passes | Runs | Decisions right | 95% interval | Own tests broken | Not completed | Leaks | Cost per run | Median time |
|---|---|---|---|---|---|---|---|---|---|
| `baseline` | 2 | 20 | 14/40 (35%) | 20% to 52% | 0 | 0 | 0 | $0.09 | 16 s |
| `v1` | 2 | 20 | 35/40 (88%) | 70% to 100% | 0 | 0 | 0 | $0.11 | 29 s |
