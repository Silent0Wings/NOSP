# NOSP Performance Acceptance Gate Verdict

**Backend:** Model 1 (build/retrain_e2e/good.onnx; warmed; 4000 frames; AC, ~39 % CPU)  
**Overall Status:** 🔴 **FAIL**

## Traversal measurement (multi-metric)

Traversal quality is never one percentage: a single-leaf tree performs
exactly ONE box test per ray (the global minimum) while testing every
triangle, so box tests alone reward removing the hierarchy. The verdict
is measured on the composite cost; the box-test figure is reported
beside it and never gates.

| Figure | Value |
|---|:---|
| Measured on (gating metric) | composite cost reduction % (Ct*boxTests + Ci*triTests) |
| boxTests | 0 |
| triTests | 0 |
| Composite cost = Ct*boxTests + Ci*triTests (Ct=1, Ci=1.2) | 0 |
| Box-test reduction (informational, never gates) | +0.00 % |
| Composite-cost reduction (gating) | -2.46 % |

| Criterion | Measured On | Actual Value | Target Threshold | Status | Details |
|---|---|:---:|:---:|:---:|---|
| Neural Inference Latency (P99) | inference latency P99 (us) | 137.4 | 500 | ✅ PASS | Meets latency budget |
| Ray Traversal Reduction vs Static SAH (composite cost) | composite cost reduction % (Ct*boxTests + Ci*triTests) | -2.4597 | 20 | ❌ FAIL | Composite cost reduction below threshold; measured on composite cost (Ct=1*boxTests=0 + Ci=1.2*triTests=0 = 0); box-test reduction (informational, never gating) +0.00 % vs legacy threshold 20%; WARNING: no boxTests/triTests supplied — the composite claim cannot be audited |
| Oracle Visibility Parity | oracle parity vs BruteForceIndex (%) | 100 | 100 | ✅ PASS | 100% parity verified |
| Query Loop Dynamic Heap Allocations | steady-state heap allocations (count) | 0 | 0 | ✅ PASS | Zero allocations verified |

## Measured inputs

From `.ignore/benchmark_results/gate_run_20261017/gate_inputs.json`; every source was re-hashed by the gate before evaluation.

| metric | value | source | sha256 | how |
|---|---:|---|---|---|
| inference_latency_p99_us | 137.4 | `C:\Users\silent\Github\NOSP-\.ignore\benchmark_results\gate_run_20261017\replay_slow_orbit_timing.csv` | `8c0c2622c7547fd6...` | nearest-rank P99 over 122 inference frames of 4000 (slow_orbit); joined with replay_slow_orbit.csv |
| composite_reduction_pct | -2.4597 | `C:\Users\silent\Github\NOSP-\.ignore\benchmark_results\gate_run_20261017\replay_slow_orbit.csv` | `3aa03240089bd0b5...` | (1 - sum cost_tree / sum cost_sah) * 100 over 4000 frames |
| oracle_parity_pct | 100 | `C:\Users\silent\Github\NOSP-\.ignore\benchmark_results\gate_run_20261017\ctest_baseline_static_partitioner.log` | `b2353a1b3664040f...` | CTest baseline_static_partitioner (4 backends vs BruteForceIndex) |
| steady_state_allocations | 0 | `C:\Users\silent\Github\NOSP-\.ignore\benchmark_results\gate_run_20261017\ctest_zero_alloc_runtime_bridge.log` | `b617c9fdd0f0b5fa...` | CTest zero_alloc_runtime_bridge asserted no-alloc regions (1 = at least one) |
| traversal_reduction_pct | not measured | | | |
| box_tests | not measured | | | |
| tri_tests | not measured | | | |
