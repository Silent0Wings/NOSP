# Headroom cost basis: cost-source trace

Backlog: `headroom-cost-basis-audit`, sub-task `cost-source-trace`. Produced 2026-10-28 (session c226c6d8) by a read-only code trace; nothing was run. Paths are relative to the repo root.

## Conclusion

1. **No reported headroom or η number involves wall-clock time.** Every one comes from the proxy cost `Ct*boxTests + Ci*triTests` (Ct = 1.0, Ci = 1.2), summed over a 64×64 unjittered ray grid, with the counters incremented in the traversal kernel. The only wall-clock values (`elapsedMs`, `elapsedSeconds`) are datagen metadata and logs.
2. **One label feeds every row.** The oracle, best-constant, random cell, SAH denominator and the model's C_pred are all lookups into the same `costVector`, so a bias in the proxy passes straight through to every row and the gate cannot detect it.
3. **The bunny verdicts are proxy-cost statements.** M2 FAIL, NOTHING TO LEARN and LEARNABLE 1.25 % must be restated under a wall-clock basis (open sub-tasks `wall-clock-correlation`, `verdict-sensitivity`) before they count as wall-time results.

## Trace

| Quantity | Report | Computed at (file:line) | Cost type | Inputs |
|---|---|---|---|---|
| sahCost (denominator of every ratio) | audit + nosp_eval | `src/spatial/BatchDataCollector.cpp:132` ← `OptimalSliceEvaluator.cpp:421` (`EvaluateViewpointWithCachedRays`) → `ScoreDefaultSah` `:517-531` (`ProfileViewpoint(defaultBvh)` `:528`, returns `primaryCost` `:530`) | proxy, counted | default SAH tree over the 4096-ray grid; Ct 1.0, Ci 1.2 |
| bestCost / optCost (oracle label) | audit + nosp_eval | `BatchDataCollector.cpp:131` ← `OptimalSliceEvaluator.cpp:155` (`FinalizeAxisResult` `:116-163`) | proxy | min over finite costVector entries |
| costVector[153] | audit + nosp_eval | `BatchDataCollector.cpp:135` ← `OptimalSliceEvaluator.cpp:117`; per candidate `:94-95` | proxy | one `ScorePlaneOnRays` per candidate; +inf for splits refused by the 5 % guard (`MeshSplitter.hpp:64`) |
| per-candidate primaryCost | feeds all above | `OptimalSliceEvaluator.cpp:27-50`; `src/camera/ViewpointMetricProfiler.cpp:308-315` | proxy (deterministic counters, not timed, not PMU) | `++hit.boxTests` `TraversalKernel.hpp:137`, `++hit.triTests` `:151`; sums `TraversalKernel.cpp:85-92` |
| Ray grid | feeds costVector, sahCost | `ViewpointMetricProfiler.cpp:196` (`GenerateRayGrid`), M clamp [16,128] `:206-207`, pixel centre `:253` | geometry | M = 64, aspect 1.0, near 0.01, far 1000 |
| Jitter | feeds costVector | `BatchDataCollector.cpp:15`, `:115` (seed 0); `GetPixelJitter` `ViewpointMetricProfiler.cpp:163` | none (seed 0 = pixel centre) | seed 0 |
| Candidate grid | audit + nosp_eval | `OptimalSliceEvaluator.cpp:184` (stepCount 50); `HeadroomAudit.cpp:13` (51 per axis); `DatasetSchema.hpp:19` (153) | index | 3 axes × 51 offsets, t = k/50 |
| oracle mean / median / P10 / P90 / beats-SAH % | audit | `src/spatial/HeadroomAudit.cpp:92-105`; `Summarize` `:26-45`, interpolated `Percentile` `:15-24` | proxy | min_k costVector[k] / sahCost |
| best constant cell | audit + nosp_eval baselines | `HeadroomAudit.cpp:119-141`; `MakeCellRow` `:61-69` | proxy | costVector[k] / sahCost over all views |
| random finite cell | audit + nosp_eval baselines | `HeadroomAudit.cpp:152-169` (splitmix64, seed 1337 `HeadroomAudit.hpp:34`) | proxy | finite costVector entries |
| oracle gain vs SAH / vs best constant | audit | `HeadroomAudit.cpp:187-190` | proxy | oracle and best-constant means |
| LEARNABLE / NOTHING TO LEARN | audit | `HeadroomAudit.cpp:192-209`; threshold 1.0 % `HeadroomAudit.hpp:33`; CLI `src/tools/HeadroomAuditMain.cpp:75-80`, `:152-157` | proxy | the two gains |
| etaPooled | nosp_eval | `src/spatial/HeadroomEvaluator.cpp:92-93`, `:129` | proxy | sah, opt, predCost via `LookupCandidateCost` `:42-48` |
| costRatio, oracleCostRatio | nosp_eval | `HeadroomEvaluator.cpp:96`, `:130`, `:131` | proxy | same |
| per-view η, meanEta | nosp_eval | `HeadroomEvaluator.cpp:112` (`ComputeEta` `:21-27`, flat guard `:33-40`), `:115`, `:137` | proxy | sah, opt, predCost |
| medianEta, p10Eta, p90Eta | nosp_eval | `HeadroomEvaluator.cpp:140-142` | proxy | index picks `etas[n/2]`, `[n/10]`, `[9n/10]`: not interpolated, unlike the audit |
| passesGate | nosp_eval | `HeadroomEvaluator.cpp:147-150`; requiredEta 0.85 `src/tools/HeadroomEvaluator.cpp:51` | proxy | etaPooled, costRatio |
| population A / B | nosp_eval | `src/tools/HeadroomEvaluator.cpp:473-485`, `HeadroomPctOf` `:165-168`, min headroom 1.0 `:52` | selection by proxy headroom | viewId join |
| model C_pred | nosp_eval | `src/tools/HeadroomEvaluator.cpp:541-542` (`LookupCandidateCost` `:231`) | proxy, looked up in the SAME costVector | prediction CSV (axis, offset) |
| η conditioning table | nosp_eval | `HeadroomEvaluator.cpp:194-242`, called `src/tools/HeadroomEvaluator.cpp:701` | proxy | sah, opt, pred, best constant |
| Ct / Ci | all | `ViewpointMetricProfiler.hpp:16-17`; `OptimalSliceEvaluator.hpp:134-135`; copied `OptimalSliceEvaluator.cpp:334-335` etc.; provenance `BatchDataCollector.cpp:546-547` | constants | 1.0 / 1.2 |
| Build-time Ct / Ci | not in any score | `BinnedSAHSplitter.hpp:53-54`, `SplitConstrainedBuilder.hpp:25-26` | constants | shape the BVH only |
| Wall-clock timers | none feed a cost | `BatchDataCollector.cpp:607`, `:820`; `src/tools/DepthPlaneDatagenMain.cpp:276-306` | wall-clock, metadata only | no time field in `DatasetSchema.hpp` |

Not traced: the `--depthplane` branch of `nosp_headroom_audit` (`HeadroomAuditMain.cpp:63-131`, `DepthPlaneLabeler.cpp:91-100`), which scores with the same composite.
