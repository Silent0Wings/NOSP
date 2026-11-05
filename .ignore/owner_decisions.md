# Owner decisions

Answers from the MCQ rounds. The tracker carries each one on its entry.

## Next forced rebuild queue

Decided changes that edit nosp_core or relink recorded binaries. Do them together, in the next batch that must rebuild anyway, then re-run what goes stale.

- `option-a-later`: hardware provenance (round 1).
- `model-metadata` and `model-loading-and-validation`: refuse a mismatched contract version, warn on a missing one (rounds 4 and 5).
- `mock-backend-fallback`: correct the CMake "mock fallback enabled" message (round 5).
- `speedup-with-ci`: show the CIs in the Markdown summary table (round 6).
- Gate box and triangle test counts: ReplayRow counts, a new CSV, `collect_gate_inputs.py` (round 6).

Also still open from these rounds, as heavy runs or code work: the `model1-cost-gate` re-run (`rerun-top-configs`, gate fixed: regret_vs_best_constant < 0 on all 3 seeds) and `oriented-bsp-builder` Stage 2, plus the `ablation_arms` measurements (`ray-grid`, `orientation`, `stabilizer`), each report stating its limit.

Owner task: install RenderDoc for `renderdoc-capture-validation`, about 30 minutes by hand (round 6).

## Round 1 (2026-11-05)

- **p4-limit-from-clean-baselines**: Foreign load limit for timing runs? **8 %. Quiet runs measured 1.5-3.7 %, OneDrive syncing 11-13.5 %** (close)
- **option-a-later**: When to add hardware to verdict provenance? **Bundle with the next change that forces a full re-run** (keep)
- **concurrent-agent-collisions**: Isolation for parallel agents? **One worktree per code-editing agent, and only one thing running during timing work; rule in .agents/** (close)
- **isolation-rule**: Isolation for parallel agents? **One worktree per code-editing agent, and only one thing running during timing work; rule in .agents/** (close)
- **integrity-relink-not-flagged-observation**: Close the cached-dataset gap? **Close: the dataset ledger exists and flagged a real stale dataset for ideas 18-24 on 2026-11-02** (close)
- **bunny-headroom-exhausted**: Research direction for bunny root splits? **Stop bunny root-split work; keep the bunny as a test mesh and aim at real headroom such as the per-view selector** (close)
- **Next (owner)**: Accept 3 bands? **Accept 3 bands; idea 23's valid PASS (8/8 seeds) settles it, no gate re-declared** (close)
- **agent-shell-backslash-halving**: How to handle corrupted backslashes? **Rule in .agents/: write scripts with the file tool, not heredocs or sed, when text has backslashes** (close)
- **rebuild-02-07-on-measurements**: Close the rebuild entry? **Close: flows use measured data and all six have valid full verdicts** (close)
- **measured-prediction-evaluator**: Accept the evaluator's three limits? **Accept: 16-pair optimum, config from provenance, oracle not clamped to SAH** (close)
- **playground-issue-idea-08**: Build idea 07's budget model? **No, closed with idea 07** (close)
- **Hand-off from idea 07**: Build idea 07's budget model? **No, closed with idea 07: best gain under 1 %, no useful label** (close)

## Round 2 (2026-11-05)

- **eval_model3**: Fix idea 08's unreachable summary? **Close: idea stays at G1, Model 3 was never trained** (close)
- **idea17-grid-lookup-scoring**: Extend nosp_pred_eval for cross-mesh folds? **Keep the grid lookup and close: idea 50 measured cross-mesh by rebuild and trace, idea 17's FAIL stands** (close)
- **pose-record-size**: Pose record layout? **Freeze 36-byte packed little-endian: position, rotation, fov, viewpoint id** (close)
- **Code has a 36-byte**: Pose record layout? **Freeze 36 bytes; correct todo_camera_rig.md and the serializer plan** (close)
- **Decide on explicit**: Endianness? **Little-endian** (close)
- **split-offset-range**: Offset domain? **Freeze the code's values: [0, 1], step 0.02, runtime clamp [0.05, 0.95]** (close)
- **Arch**: Offset domain? **Freeze the code's values: [0, 1], step 0.02, runtime clamp [0.05, 0.95]** (close)
- **feature-vector-contract**: Network input? **Freeze both: Model 1 raw pose with in-graph Fourier (L = 6); Model 2 C++ encoder, 28 features** (close)
- **Three variants**: Network input? **Freeze both as they are; each model owns its encoding** (close)
- **Decide whether**: Encoding location? **Freeze both as they are; each model owns its encoding** (close)
- **quaternion-convention**: Rotation convention? **Freeze camera-to-world with q_w >= 0; existing datasets stay labelled by their recorded convention** (close)
- **QuaternionFrom**: Rotation convention? **Freeze camera-to-world with q_w >= 0** (close)
- **Pick the sphere**: Polar axis? **Freeze Y-up; correct the architecture doc** (close)
- **cost-function-contract**: Ground truth cost? **Freeze Ct*box + Ci*tri (Ct = 1, Ci = 1.2); other terms stay auxiliary** (close)
- **Arch**: Ground truth cost? **Freeze Ct*box + Ci*tri; other terms stay auxiliary** (close)
- **partition-target-clarification**: Two partition levels? **Document as two levels: mesh level for labels and ray cost; instance level measured on culling only** (close)
- **NOSPNeuralIndex**: Two partition levels? **Document as two levels; a ray gain is not assumed to carry over to instances** (close)
- **artifact-names**: ONNX names? **Freeze: nosp_model1_general.onnx, nosp_model2_lut.onnx, tensors camera_pose and axis_offset; correct the arch doc** (close)
- **spec-contract-reconciliation**: All contracts decided? **All frozen in round 2; document corrections are queued in owner_decisions.md** (close)
- **playground-issue-idea-08**: closed automatically, all children resolved.
- **playground-issue-idea-17**: closed automatically, all children resolved.

## Round 3 (2026-11-05)

- **SpatialSplit**: Should SpatialSplit gain a normal? **Keep axis-only; SplitPlane::Oriented stays the one oriented type** (close)
- **core-type-freeze**: Core.hpp contracts applied? **Closed: constants landed in batch 37 and SpatialSplit stays axis-only** (close)
- **verify-root-sanctioned-files**: Root folders and committed CTest files? **Keep doc, audits, notebooks as canonical; move .dsh and PDF to .ignore/archive/; untrack Testing/** (close)
- **core-library-target**: Remove the global include_directories? **Keep it and close: nosp_core exists; rewiring every test target has no known defect behind it** (close)
- **cmake-target-architecture**: Core library wiring done? **Closed with core-library-target** (close)
- **gtest-fetch**: Adopt GoogleTest? **No; keep the current CTest and pytest runners** (close)
- **golden-fixture-loader**: Build a golden fixture loader? **Not built; no test needs one** (close)
- **unit-test-framework**: Test framework done? **Closed with the current runners; no GoogleTest** (close)
- **aabb-ops**: AABB scope and the two surface-area rules? **Accept scope, no unused Volume or expand-by-point; keep both surface-area rules** (close)
- **plane-ops**: Where does the offset mapping live? **Stays in SplitPlane** (close)
- **core-geometry-math**: Geometry scope and Q1 confirmed? **Confirmed; both surface-area rules stay, no numbers change** (close)
- **config-structs**: Add a typed config header and BenchmarkConfig? **Accept as built: DatasetGenConfig, PATH.config.json and scenario_manifest.json** (close)
- **run-config-and-determinism**: Run configuration done? **Closed as built, no Config.hpp** (close)
- **scripts-specialization-scaffolding**: closed automatically, all children resolved.
- **root-directory-hygiene-cleanup**: closed automatically, all children resolved.

## Round 4 (2026-11-05)

- **per-view-hier-export**: No hier provenance sidecar? **Accept: maxDepth stays in PATH.hier.ckpt, no sidecar** (close)
- **determinism-contract**: Open part? **Closed: python-cross-check was done in batch 38** (close)
- **jitter-label-stability**: Label policy? **Keep jitterSeed = 0 as a deliberate choice; labels are noise-sensitive and the failed threshold stays visible; averaging only through a declared playground experiment** (close)
- **decide-jitter-label-policy**: Label policy? **Keep jitterSeed = 0 as a deliberate choice; labels are noise-sensitive and the failed threshold stays visible; averaging only through a declared playground experiment** (close)
- **obvh-mode-hardening**: One allocation per triggered rebuild? **Accept and close; query speed under inflation stays unmeasured** (close)
- **oriented-bsp-builder**: Stage 1 decisions? **Confirmed: offset d drives the split, Bsp returns valid=false, invalid normals use the dominant axis; Stage 2 stays open as code work** (keep)
- **package-layout**: How far to thin, and merge the trainers? **Stop thinning; keep both Model 1 trainers, labelled** (close)
- **script-wiring**: Accept the replacement? **Accept setup -TrainingVenv plus nosp_pipeline; the old script stays as a guard** (close)
- **model1-cost-gate**: Judge Model 1 by cost? **Yes for future gates only: E[C]/C_best and C/C_SAH, tie-aware accuracy secondary; past verdicts not re-scored** (keep: threshold and re-run still open)
- **model2-learned-lut**: Move idea 15 to a real path? **No; its verdict stands with a recorded caveat in its README** (close)
- **bake-normalization**: Baked or C++ side? **Settled by the round 2 freeze: each model keeps its current encoding** (close)
- **model-metadata**: What should loading do? **Refuse a mismatched version, warn on a missing one; nosp_core edit waits for the next forced rebuild** (keep)

## Round 5 (2026-11-05)

- **artifact-placement**: Which Model 1 asset to ship? **None yet, no auto-copy; placing an asset is a manual release step once a model passes the cost gate** (close)
- **five-baseline-benchmark**: After idea 16's FAIL? **Accept FAIL (1.016 vs AA-SAH, limit 1.00); the benchmark now runs on the real bunny; no median baseline** (close)
- **hparam-tuning**: After idea 16's FAIL? **Closed with no tuning; tuning until it passes would chase the gate** (close)
- **depth-latency-budget**: D = 4 latency budget missed? **Report only; the miss stays on record and the budget no longer blocks anything** (close)
- **model-loading-and-validation**: Contract version check? **Same as model-metadata: refuse a mismatch, warn on missing; waits for the next forced rebuild** (keep)
- **mock-backend-fallback**: Automatic mock? **Keep opt-in; correct the CMake message at the next forced rebuild** (close)
- **runtime-aabb-rebuilder**: Tight or geometric child bounds? **Keep geometric halves** (close)
- **Precompute per-axis prefix**: Tight or geometric child bounds? **No tables; geometric halves stay** (close)
- **model-switch-handler**: What feeds the oracle slot? **Nothing yet; add it with its first real caller** (close)
- **quantized-pose-memo**: Cache key? **Keep position cell + yaw/pitch** (close)
- **hit-rate-telemetry**: Where to show the hit rate? **API only; wire it when the cache is turned on for real** (close)
- **dynamic-partition-controller**: closed automatically, all children resolved.
- **prediction-cache**: closed automatically, all children resolved.

## Round 6 (2026-11-05)

- **group-repartition**: Inner index per group? **Flat object loop as built; the entry's BVH wording no longer applies** (close)
- **manual-animation-toggle**: Replay and snap pose source? **Keep the generated orbit and fixed directions** (close)
- **camera-modes**: Replay and snap pose source? **Keep the generated 240-pose orbit and 6 fixed directions** (close)
- **pose-delta-hysteresis**: Two camera-change rules? **Keep both: IsCameraDirty 0.05 R / 2.5 deg gates the lookup, ShouldRefit 0.25 R / 15 deg gates the refit; thresholds stay hand-picked** (close)
- **lambert-projection**: Radar projection? **Keep the Lambert azimuthal disc; the entry's formula is superseded** (close)
- **backend-registry**: Missing harness backends? **Accept: OrientedIndex, TinyBVH and NOSP M1/M2 stay out until an experiment needs them** (close)
- **renderdoc-capture-validation**: RenderDoc not installed? **Stays open as an owner task: install RenderDoc, about 30 minutes by hand** (keep)
- **in-app-api-hook**: RenderDoc not installed? **Stays open until exercised under RenderDoc** (keep)
- **capture-checklist**: RenderDoc not installed? **Stays open until real captures exist** (keep)
- **capture-archive**: RenderDoc not installed? **Stays open until real captures exist** (keep)
- **ray-grid-sensitivity**: Accept the arm's limits? **Accept, label the limit (axis family, replay poses); the measurement stays a heavy run** (keep)
- **orientation-ablation**: Accept the arm's limits? **Accept; label the arm as the oracle ceiling, not a trained model; the measurement stays a heavy run** (keep)
- **stabilizer-ablation**: Accept the arm's limits? **Accept, label the limit (ideal predictor, optimistic CIs); the measurement stays a heavy run** (keep)
- **nosp-neural-index**: closed automatically, all children resolved.
- **interactive-app-shell**: closed automatically, all children resolved.
- **comparison-harness**: closed automatically, all children resolved.

## Round 6 (2026-11-05)

- **speedup-with-ci**: Which report shows the CIs? **The Markdown summary table; nosp_core edit, waits for the next forced rebuild** (keep)
- **Supply box / tri test counts**: Gate test counts? **Do it in the next core change; the warning stays until then** (keep)
- **hparam-tuning**: Reopen idea 17 for nested LOMO tuning? **No; the FAIL stands** (close)

## Round 7 (2026-11-05)

- **svm-u1-review-and-clean-build**: U1 review findings? **Record them and fix none; idea 27 will not run again and its verdict stays valid** (close)
- **crc32-and-provenance-duplication**: Migrate .nospenv provenance? **Leave as is; it belongs to the closed envelope stage** (close)
- **svm-g1c-complexity-smoke-then-full**: Both meshes required? **Settled by the confirmed idea 27 FAIL; the gate stands as written** (close)
- **disk-space-blocks-builds**: Disk space? **Close, delete nothing: C: has 40 GB free now** (close)
- **wip-auto-commits-under-owner-identity**: What made these commits? **The owner's IDE or the owner** (close)
