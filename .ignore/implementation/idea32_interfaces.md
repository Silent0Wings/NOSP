# Idea 32 frozen interfaces (onion-knn-prototype-solver)

Plan: `.ignore/implementation/plan_onion_knn_prototype_solver.md`. Orchestrator session
f97bddd2-77ec-48f0-8ffb-f204299b2706. The three headers are FROZEN; workers implement them, never edit them.

| Contract | File |
|---|---|
| Plane-bin codec | `include/nosp/spatial/PlaneBinCodec.hpp` |
| Outcome condenser | `include/nosp/spatial/OutcomeCondenser.hpp` |
| Prototype solver + `.nospknn` v1 | `include/nosp/neural/KnnPrototypeSolver.hpp` |
| Reused (idea 29, read-only) | `include/nosp/neural/PoseKnnIndex.hpp`, `include/nosp/neural/KnnConfidenceGate.hpp` |

## Deviations from the plan (decided by the orchestrator)

1. `.nospknn` stores **dense** 153-entry cost vectors, not sparse top-16: `s_agree` must be exact for
   every voted bin, and 612 B/prototype × 4,096 = 2.5 MB is acceptable.
2. The hit rule **is** `KnnConfidenceGate` (idea 29 landed first, plan §4.4 drop-in): the solver builds
   the gate over the prototype index with OPEN thresholds (same k, epsilonFlat, retention) and decides
   `hit = KnnConfidenceGate::Accepts(decision, solverThresholds)`. `SetHitThresholds` therefore needs no rebuild.
3. Path replay lives in `nosp_knn_prototype paths` (idea-29 precedent), not in `nosp_runtime_replay
   --predictor knn-proto`: `RuntimeReplay` is a P2 shared file. Follow-up todo.
4. `CondenseResult` gains `unserved` (anchors the full set cannot serve; exempt from the invariant).

## `nosp_knn_prototype` CLI (`src/tools/KnnPrototypeMain.cpp`)

Every flag takes one value. Output numbers `%.9g`; `inf`/`-inf`/`nan` spelled exactly; booleans 0/1;
plane/bin 65535 = none; prototype 4294967295 = none.
Exit codes: 0 ok; 1 error (arguments, I/O, parse, empty train fold); 2 mesh missing / unloadable /
SHA-256 differs from the dataset provenance; 3 model refused (`KnnPrototypeSolver::Load` threw: CRC,
magic, version, or mesh-hash mismatch).

Shared conventions (same as `src/tools/KnnConfidenceMain.cpp`, copy its helpers):
split file `id,fold` with folds train|calib|test; key frame = centre and half-diagonal of
`prov.sceneBounds`; key = `MakePoseKey(record position, centre, radius)`; mesh resolved from `--mesh` or
the provenance path and checked against `prov.meshSha256`; `meshHash = neural::ComputeMeshHash(tris)`.

### condense
```
nosp_knn_prototype condense --dataset P.nospds --split S.csv --k K [--eps-flat 0.005]
    [--retention 0.97] [--order-seed 0] [--mesh OBJ] --out M.nospknn [--report R.json]
    [--prototypes-csv C.csv]
```
Anchors = train fold, ascending record id. `CondenseOutcome` (k, rhoMin = retention, epsilonFlat,
orderSeed). Prototypes = kept anchors (ascending), label = `CostVectorWinner`. Saved with OPEN hit
thresholds (agreeMin = marginMin = -inf, distMax = +inf), provenanceHash =
FNV-1a 64 of `"dataset=<payloadCrc32>;split=<FNV of split file bytes>;k=K;eps=..;ret=..;seed=.."`.
Re-checks `CheckLosslessInvariant(kept, exempt = unserved)` after condensing; false -> exit 1.
Report JSON keys: `n_train, n_kept, reduction_ratio (n_kept / n_train), n_unremovable, n_unserved,
passes, invariant_ok, k, order_seed, epsilon_flat, retention, distinct_winners_train, distinct_bins_kept,
seconds`. Prototypes CSV: `proto,record_id,bin,axis,offset_index,ux,uy,uz,log_r,unremovable`.

### signals
```
nosp_knn_prototype signals --model M.nospknn --dataset P.nospds --split S.csv --fold calib|test
    [--mesh OBJ] --out signals.csv
```
Stored cost vectors only (no live re-measure). Per fold record (ascending id): `LookupWithSignals`.
Columns: `id,fold,plane,prototype,s_agree,s_margin,s_dist,rho_stored,flat_stored,pass_stored,headroom_pct`
(rho via `EffectiveRetention`, flat/pass via `ComputeRetentionVerdict`, as idea 29).

### heldout
```
nosp_knn_prototype heldout --model M.nospknn --dataset P.nospds --split S.csv --thresholds T.json
    [--mesh OBJ] [--threads N] --out DIR
```
Thresholds JSON (idea-29 shape, arm name `knn_proto` required):
`{"epsilon_flat":0.005,"retention":0.97,"k":K,"arms":{"knn_proto":{"agree_min":x|null,"margin_min":x|null,"dist_max":x|null,"feasible":true}}}`
`k` must equal the model's k (else exit 1). null = disabled. `feasible:false` -> no hits.
Every test record is re-measured LIVE (`OptimalSliceEvaluator::EvaluateViewpoint`, `viewDepthSteps = 0`,
parity vs stored reported) exactly as idea 29's heldout. Three arms per record:
`knn_proto` (hit rule), `nearest_proto` (always hit, bin of the nearest prototype = 1-NN Voronoi label),
`constant` (always hit, the most frequent train-fold winner, ties lowest bin).
`DIR/heldout.csv`: `id,arm,hit,plane,prototype,s_agree,s_margin,s_dist,rho_live,flat_live,pass_live,headroom_live_pct,parity_ok`
`DIR/heldout_summary.csv`: `arm,n_test,n_nonflat,hits,hits_nonflat,passed_nonflat,precision_nonflat,hit_rate_nonflat,precision_all,hit_rate_all,parity_mismatches`
`DIR/provenance.json` (tool, subcommand, command, dataset, model, mesh_path, mesh_sha256, thresholds).

### paths
```
nosp_knn_prototype paths --model M.nospknn --dataset P.nospds --split S.csv --thresholds T.json
    [--mesh OBJ] [--paths slow_orbit,fly_through,subpixel_jitter,fast_flick] [--hz 60]
    [--duration 10] [--rays 32] [--seed 1337] [--radius-map M.nospvrm] --out DIR
```
Same replay loop as idea 29 `paths` (oracle `ScorePose` stands in for inference; held FlatBVH rebuilt
only when the held bin changes). Arms: `every_frame`; `knn_proto` (hit -> skip with the looked-up bin,
miss -> infer = oracle bin); `constant` (never infers after frame 0's bin is the train-mode bin: always
skip with the constant bin); `radius_map` (only with `--radius-map`). Bin -> plane via
`spatial::DecodePlaneBin`; oracle bin via `spatial::PlaneBinFromAxisOffset(score.bestAxis.axis, score.bestAxis.offset)`.
`DIR/frames.csv`: `path,arm,frame,decision,plane,rho,flat,pass`;
`DIR/summary.csv`: `path,arm,frames,skips,skip_rate,nonflat_frames,mean_rho_nonflat,min_rho_nonflat,pct_frames_pass`;
`DIR/provenance.json`.

### bench (Lookup latency, smoke-sized only)
```
nosp_knn_prototype bench --model M.nospknn [--queries 10000] [--seed 1] --out bench.json
```
Random queries (û uniform on the sphere, log r/R uniform in the prototype key range); per-call
`std::chrono::steady_clock` timing; JSON `{n_prototypes,k,queries,p50_us,p99_us,max_us}`.

## Playground 32 (`playground/32_onion_knn_prototype_solver/`)

Stages: `01_dataset` → `02_condense` (5 order seeds) → `03_calibrate` (`calibrate_hit.py`) →
`04_heldout_cpp` → `05_paths` → `06_gate`. Gate (plan §5 Stage 0 Item 1, owner confirms before the first
full run): every seed × split: `invariant_ok`, knn_proto `precision_nonflat >= 0.97`,
`hit_rate_nonflat >= 0.35`, and on paths knn_proto `skip_rate` ≥ radius_map `skip_rate` + 10 pp with
`pct_frames_pass` ≥ radius_map's. `GateSpec(quantifier="every", unit="seed x split", min_units=6,
baseline="radius-map gate and constant plane bin")`.

`calibrate_hit.py --signals calib.csv --k K --out T.json [--target 0.97] [--confidence 0.95]`: grid over
agree (20 quantiles of non-flat calib s_agree), margin (m/k values, ≤ 6 incl. 0), dist (20 quantiles of
non-flat calib s_dist); feasible triple = one-sided Clopper–Pearson lower bound of non-flat precision
(pass_stored among accepted non-flat) ≥ target; choose max non-flat hit rate (ties: higher precision,
then larger agree_min, larger margin_min, smaller dist_max). None feasible -> `feasible:false`.
