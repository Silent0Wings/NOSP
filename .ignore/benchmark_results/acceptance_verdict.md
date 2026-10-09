# NOSP Performance Acceptance Gate Verdict

**Backend:** TinyBVH Index  
**Overall Status:** 🟢 **PASS**

## Traversal measurement (multi-metric)

Traversal quality is never one percentage: a single-leaf tree performs
exactly ONE box test per ray (the global minimum) while testing every
triangle, so box tests alone reward removing the hierarchy. The verdict
is measured on the composite cost; the box-test figure is reported
beside it and never gates.

| Figure | Value |
|---|:---|
| Measured on (gating metric) | composite cost reduction % (Ct*boxTests + Ci*triTests) |
| boxTests | 1000 |
| triTests | 1200 |
| Composite cost = Ct*boxTests + Ci*triTests (Ct=1, Ci=1.2) | 2440 |
| Box-test reduction (informational, never gates) | +25.00 % |
| Composite-cost reduction (gating) | +25.00 % |

| Criterion | Measured On | Actual Value | Target Threshold | Status | Details |
|---|---|:---:|:---:|:---:|---|
| Neural Inference Latency (P99) | inference latency P99 (us) | 45 | 500 | ✅ PASS | Meets latency budget |
| Ray Traversal Reduction vs Static SAH (composite cost) | composite cost reduction % (Ct*boxTests + Ci*triTests) | 25 | 20 | ✅ PASS | Composite cost reduction meets threshold; measured on composite cost (Ct=1*boxTests=1000 + Ci=1.2*triTests=1200 = 2440); box-test reduction (informational, never gating) +25.00 % vs legacy threshold 20% |
| Oracle Visibility Parity | oracle parity vs BruteForceIndex (%) | 100 | 100 | ✅ PASS | 100% parity verified |
| Query Loop Dynamic Heap Allocations | steady-state heap allocations (count) | 0 | 0 | ✅ PASS | Zero allocations verified |
