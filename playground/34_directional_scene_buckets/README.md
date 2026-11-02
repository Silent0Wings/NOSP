# 34_directional_scene_buckets

**Status: BUILT, NOT RUN. Implementation only (2026-10-30). No full run exists; nothing below is a result.**

The flow has never been executed in this folder: no variants were collected, no model was trained, and `dsb_bench` has only been smoke-tested (one scene, tiny pose sets, the committed fixture model) outside the output tree.

## Idea

For each scene, six trees (one per camera face, +X -X +Y -Y +Z -Z) are built **once at scene start**. A small network (Model D) reads a 35-dim (scene, face) descriptor and picks, per face, the build parameters: root mode (SAH, or a forced axis-aligned root at t in [0.1, 0.9]), path-weight alpha and leaf size. At run time `DsbBucketRuntime` only swaps which tree is active (K = 3 frame hysteresis, 1/32 margin flip); there is no inference per frame.

- **Plan:** `.ignore/implementation/plan_directional_scene_buckets.md` (Stage 2 Item 11, Stage 3 Items 3-5, section 5)
- **Library / tools:** `cpp/` (namespace `nosp::dsb`, target `dsb_core`; tools `dsb_collect`, `dsb_bench`), Model D in `scripts/model/`
- **Rules:** `playground/PLAYGROUND_RULES.md`. Every number that reaches the gate is read from `dsb_collect` / `dsb_bench` (the latter runs the deployed ONNX files). Python only pools those numbers.

## Entrants (`dsb_bench`, all scored on the same P_E rays and frusta)

| Id | Entrant | Built from |
|---|---|---|
| E0 | static SAH (the normal render) | `BuildDefaultSAH`, one tree for every face |
| E1 | direct-optimized buckets (oracle / teacher) | `dsb_collect` P_L winners per (scene, face), rebuilt on the P_L face rays |
| E2 | model-built buckets | `RunSceneStart` with each exported Model D (`E2_s0..E2_s2`, one per seed) |
| E3 | fixed directional heuristic | every face `{Sah, alpha 0.75, leaf 4}` on its P_L face rays, no model |
| E4 | per-frame NOSP runtime | **not run**, never estimated |

Per (scene, entrant): `C_ray` and `C_cull` (mean over the P_E poses, served tree = T_F(p)), per-face breakdown, memory, parity counts, and four scripted camera paths through `DsbBucketRuntime` (slow orbit, fast orbit, pole crossing, teleport): flips, held frames, margin flips, and the ray cost paid by frames served by a non-ideal tree. Every tree of every entrant is checked against the oracles on sampled data (closest hit vs brute force, culled set vs `BruteForceIndex`); anything below 100 % is an error (exit 5), not a result. ONNX calls after scene start are counted and must be 0.

## Gate (declared before any run, rule 4; also in `scripts/run_flow.py`)

**Gate 0 (pre-check, no training):** the direct-optimized buckets (E1) must improve the pooled mean ray composite on the P_E workloads of S01-S07 over static SAH by at least 5 %. Otherwise the flow ends **FAIL "NOTHING TO LEARN"** (exit 4) and nothing is trained.

**Gate (the deciding stage `summary`):**

> PASS when, on the held-out scenes S08, S09 and S10, model-built directional buckets (E2, the mean over the three training seeds) reduce the mean composite ray cost versus static SAH (E0) by at least 5 % pooled over the three scenes, and on every held-out scene E2's mean composite ray cost and mean culling cost are each no more than 1 % worse than E0.

- Units: one row per held-out scene. Each row carries the pooled ray reduction (ratio of sums, `1 - sum E2 / sum E0` over S08-S10) plus that scene's ray and cull ratios; a scene passes when all three criteria hold; the gate needs every scene to pass (`GateSpec`, quantifier `every`, `min_units = 3`).
- Reported, not gated: E1 vs E0 (headroom), how much of that headroom E2 recovers, **E2 vs E3** (if E2 is within 1 % of E3 the verdict carries a REVIEW note "model adds nothing over the fixed heuristic"), train-scene numbers S01-S07, E2 per seed, scene-start time, memory (7 trees vs 1), the scripted paths.
- The gate wording differs from the plan's sentence in two places only: it names "the mean over the three training seeds", and it says "on every held-out scene" (the quantifier `GateSpec` needs to quote). Meaning is unchanged. Owner confirmation requested before the first full run.
- Integrity C6 will show REVIEW "baseline nested in the model's choices": Model D can output `{Sah, alpha 0, leaf 4}`, which is the static tree. This is declared on purpose.

## Run

```
playground\34_directional_scene_buckets\run_all.bat --quick    smoke: S01 + S03 and 2 variants each, held-out S08, 64 directions, M16, 1 seed (wiring only)
playground\34_directional_scene_buckets\run_all.bat            full: 119 train variants, S01-S10, P_L 256x3 M32, P_E 1024x3 M64, 3 seeds (LONG)
playground\34_directional_scene_buckets\run_all.bat --list
```

Needs `build\bin\dsb_collect.exe` and `build\bin\dsb_bench.exe` (`cmake --build build --config Release --target dsb_collect dsb_bench`) and the training venv with torch, onnx and onnxruntime (missing -> exit 2 / 3, never a stand-in model).

Stages: `build_check` -> `collect_train_variants` -> `collect_benchmark` (S01-S07 in `benchmark.nospdsb`, S08-S10 in `heldout.nospdsb`, which training never opens) -> `gate0` -> `train` (3 seeds; rows whose scene id ends in `@E` are ignored by the trainer) -> `export` -> `bench` -> `summary`.

Outputs: `playground/_output/34_directional_scene_buckets/<mode>/`; the full run copies the summary and the bench CSVs to `.ignore/benchmark_results/directional_scene_buckets/` (acceptance 6).

## Decisions made while building (flagged for the owner)

1. **Scripted paths** are defined inside `dsb_bench` (the existing `CameraPathScript` families are slow orbit / fly-through / jitter / flick, not the plan's four): slow orbit (1 revolution at 25 degrees), fast orbit (4 revolutions), pole crossing (great circle through +Y, -150 to +150 degrees, 20 degrees off the XY plane), teleport (every 12 frames to a near-tie direction of the next face, runner-up 0.985 of the dominant, so the K = 3 hold is exercised). Radius = the OrbitRig auto-fit r0, 120 frames, M = 32.
2. **E2 with 3 seeds:** the bench scores each seed's model; the gate uses the per-scene mean over seeds (worst and per-seed pooled numbers are reported).
3. **E4** is not wired (reported as "not run").
4. **Pooling** across scenes is the ratio of sums (same as Gate 0), so scenes with larger absolute costs weigh more.
5. Plan item "leave-one-base-out model selection" is not in `train_dsb.py`; the flow trains on all train variants with fixed epochs (200).
6. **Culling views (owner decision, 2026-11-02):** the ray workload uses the full orbit camera, but `C_cull` uses a narrower panned view of the same pose (`MakeCullFrustum`: fovy x 1/3, aim offset 0.5 scene radii at a golden-angle bearing). The orbit camera frames the whole scene at radius scales 1.0 and 1.25, so its own frustum would make `C_cull` about (nodes + triangles), a tree-size measure. The two constants were chosen by geometry, not tuned on results. Rebuilt in canonical `build/` 2026-11-02; `ctest -L dsb` 12/12 passed. `build_check` ends the flow INCOMPLETE (exit 3) when a tool is older than the idea's C++ sources.
7. **Pose seeds:** `P_L` uses seed 1001 and `P_E` seed 2002 (`DsbCollect.hpp`), not the plan's original 1 and 2. They are still disjoint.
8. **No `dsb_scene_start` tool:** the plan listed one, but `dsb_bench` already exercises `RunSceneStart` end to end, so it was dropped from the build.
9. **Held-out layout seeds** are 9000008-9000109, above the variants' floor of 9,000,000 and checked by `dsb_collect`'s test (changed 2026-11-02, before any collection).
