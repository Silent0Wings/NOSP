# Session resume: 2026-10-15 (paused on the owner's request)

Read this first when the conversation restarts. Detailed per-item evidence lives in the todo entries and in `session_2026-10-14_progress.md`; this file is the index.

## Ground rules still in force
- **No mutating git** (no add/commit/checkout/stash/reset...). Read-only git is fine. Everything below is **uncommitted** on top of `729d36d`.
- Build: `cmake --build build`. Test: `ctest --test-dir build -C Release -LE perf -j8 --output-on-failure` (always use `--output-on-failure`). **Last full run: 151/151.**
- **Timing only on AC power**: check `(Get-CimInstance Win32_Battery).BatteryStatus` (2 = AC). It was **1 (battery)** at pause, so all timing work is blocked.
- Ask before runs longer than about 1 min. Use `build-variants/<name>/` for extra trees and delete them afterwards. Play `scripts\play_sound.bat 1` at batch end.
- The Bash tool halves backslashes in heredocs and inline Python. Write C++ string escapes (`\n`) with the Edit/Write tools or script files only.
- Owner approved (2026-10-15) these four long work streams: **Camera Stage 2 + prov v3**, **split families**, **fake-data idea rebuilds**, **viewer tools**. Announce run lengths for anything over about a minute.

## In progress at pause: `orbit-generator-reconciliation` Stage 2 (`todo_camera_rig.md`)
Done [x]
- [x] `include/nosp/camera/CameraQuaternion.hpp` (header-only): `QuatFromBasis`, `BasisQuatFromLookAt`, `DirectionYawPitchQuat`, `MakePoseRecordWith(cam, id, PoseQuatConvention)`.
- [x] All 4 legacy `MakePoseRecord` copies plus `TrajectorySample::FromCamera/FromOrbitPose` now call it. Bytes unchanged: goldens from the pre-refactor code (probe at scratchpad `golden_probe.cpp`) and every dataset CRC pin; 151/151.
- [x] `tests/camera/test_camera_quaternion.cpp` (CTest `camera_quaternion`) covers goldens, the measured relation and roll aliasing.
- [x] **Finding:** the relation is `q_b = [Ry(-90) Rx(180)] q_l [Rx(180)]^-1`. It is none of the plan's three forms. Roll-free poses: same information.

Remaining [ ] (next steps, in order)
- [ ] `one-quaternion-lint` (new entry): lint CTest with a seeded case.
- [ ] R5 pointer comment beside `CameraPoseRecord` in `include/nosp/Core.hpp`.
- [ ] **Owner question first:** `basis-default-for-new-datasets`.
- [ ] Then `provenance-v3-key-set` (new entry): v3 writer/reader/Python mirror with `pose_quat_convention` + `orbit_path_kind` (+ sweep keys); `dataset_preprocessor` refuses mixed conventions. This unblocks `nosp_datagen --path`.
- [ ] `ComputeSamplingStats` unique-direction overload + datagen telemetry + exit-3 rule (shared with `spacing-telemetry-per-run`).

## Done this session (all [x], details in the entries)
`example-top-edge-garbled-label` (E12 overlay overflow); `runtime-latency-zero-alloc-bridge` sub-tasks: claim verification, stamp-wrap test, alloc ratchet (`zero_alloc_runtime_bridge`), ONNX binding cache (5 -> 0 allocations), fixed prediction arrays (+ stale-logits fix), back-buffer refit (2 -> 0), set-exact parity, unordered queries, refit cooldown + telemetry, per-thread `QueryScratch` (grid/BVH/octree, T9), degenerate half of `robust-frustum-coherency` (NaN/inf boxes, `PlacementBoxes.hpp`, T10); `e06-ray-fan-single-column`; `dispatch-debris-cleanup` (E06 `build-d` bug fixed; trees deleted on owner's answer); `benchmark-option-default-mismatch` (stale `-EnableBenchmarks` + lint); `neural-index-center-proxy-classification` (box classifier; owner chose the centre-side straddle policy after A failed the gate); `orbit-generator-reconciliation` Stage 3 (`OrbitTrajectory` great circle / helix + tests, demo key T, validity flag); `bunny-latency-rows` code (not measured).

## Open, blocked, by reason
- **AC power (timing):** `unordered-query-latency-measurement`, `bunny-latency-rows` measurement + N_break-even, the speed half of `robust-frustum-coherency`, `sub-frame-refit-criterion`, and diagnosing `neural-index-shot-parity-timeout-under-load` (sporadic stalls in 3 windowed demos, also solo).
- **Needs async infrastructure:** `double-buffer-tearing-test`.
- **Waiting for an occurrence with output:** `candidate-sweep-model-unexplained-fail`.
- **Provenance v3 design:** `nosp_datagen --path` (`stage3-trajectory-mode`), `orbit-target-fov-roll-sweeps`.
- **Owner decisions:** jitter label policy / `k-seed-label-averaging-adoption`, selftest saturation timeout, ONNX node-namespace metadata (`onnx-export-hash-depends-on-invocation` `decide`), neural-index ordering, `decide-idea17-mean-eta-gate`, **`basis-default-for-new-datasets` (new)**.

## Approved but not started
- Split families: `camera-frame-split-family`, `free-oriented-split-family`, `pca-split-family` (+ `per-view-structure-selection`, `collection-campaign-runner`), in `todo_spatial_splitting.md`.
- Fake-data idea rebuilds: `fake-data-idea-02..06`, `playground-fake-data-purge` (`todo_models_ml.md`); these need long collection/training runs (announce lengths).
- Viewer tools: `collection-flow-viewer`, `split-gallery-viewer`, `example-review-viewer`, `runtime-inference-replay-runner` (`todo_raylib_integration.md`).

## New entries added at pause (in `todo_camera_rig.md`, mirrored in `todo.md`)
`quaternion-relation-plan-text-wrong`, `basis-default-for-new-datasets` (question), `provenance-v3-key-set`, `one-quaternion-lint`, `orbit-demo-hud-elev-in-path-modes`.
