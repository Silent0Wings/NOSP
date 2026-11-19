# U3 (lossless SVM-ranked two-pass occlusion culling): smoke evidence, 2026-10-11

Plan: `.ignore/implementation/plan_svm_curved_occlusion_split.md` §4.7, Stage 1 Items 7–8, Stage 2 Items 9–10, Stage 3 Items 11–12.
Raw reports: `u3_smoke/*.json` (copied from the run directories). Power: AC (`Win32_Battery.BatteryStatus = 2`, recorded in every report).

**Status: smoke only. G-U3 is NOT reached.** No trained conditional field (`.nospfield`) and no cluster labels (`labels_cluster.nospvis`) existed when these runs were made, so the curved, hybrid and kNN arms were `not_reached`. No synthetic field was used for any number below.

## 1. Correctness (CTest, build-variants/svm-u3, MSVC Release, warnings as errors)

| Suite | Result | What it proves |
|---|---|---|
| `cpu_hiz` | 822 checks, 0 failures | `MayBeVisible` / `MayBeVisibleExact` never reject a box that owns a visible pixel. Checked against a test-local exact raster on bunny, dragon_res4 and stacked plates, 64 orbit poses each, both row conventions, two occluder subsets per pose (nearest 30 %, random 30 %), at cluster AND triangle granularity, plus bunny at R = 128. **0 false rejects.** Hand-built wall / half-wall / NaN / refusal cases pass, and `Build` / queries make zero allocations. |
| `occluder_selection` | 2154 checks, 0 failures | All 8 sources × 64 poses × {bunny, dragon_res4, stacked plates}: **P = 0 on every frame** (pixel-identical ID buffers through U1's `VisibilityIdBuffer`); identical counts on a repeated run; zero allocation in `Select` and `RunTwoPass`; oracle E = 1.000 with exact Hi-Z on the hand-built scene. |

## 2. Count headroom (`nosp_svm_surface occluders --smoke`, held-out cap y > 0.7)

Median E = visible clusters / drawn clusters (1 = only visible clusters drawn). Smoke: 8 W_cold poses, 24-frame W_ring / W_jump (jump every 6 frames), 8 val views. Params tuned on training-region val views without labels (fresh orbit poses, seed 9201).

| Mesh (clusters), R | Workload | none | temporal | depth | planar | **oracle** | oracle − max(depth, planar) |
|---|---|---|---|---|---|---|---|
| bunny (78), 64 | W_cold | 0.635 | 0.645 | 0.645 | 0.645 | 0.645 | 0.0 pp |
| bunny (78), 256 | W_cold | 0.673 | 0.673 | 0.673 | 0.682 | 0.686 | 0.4 pp |
| bunny (78), 256 | W_jump | 0.724 | 0.724 | 0.724 | 0.724 | 0.724 | 0.0 pp |
| dragon_res4 (174), 64 | W_cold | 0.635 | 0.648 | 0.648 | 0.641 | 0.658 | 1.0 pp |
| dragon_res4 (174), 64 | W_jump | 0.644 | 0.649 | 0.653 | 0.651 | 0.663 | 1.0 pp |
| dragon_res3 (747), 256 | W_cold | 0.562 | 0.585 | 0.585 | 0.587 | 0.638 | **5.1 pp** |
| dragon_res3 (747), 256 | W_jump | 0.585 | 0.633 | 0.603 | 0.601 | 0.642 | **3.9 pp** |

**Finding (smoke-sized, indicative):** the G-U3 count criterion asks for curved ≥ max(depth, planar) + 5 pp on W_cold **and** W_jump. The **oracle** occluder set (the true visible set, an upper bound for every source) stays below that margin on bunny and dragon_res4 (≤ 1 pp), and on dragon_res3 it clears it only on W_cold. At 64-triangle clusters on these meshes the curved field cannot pass G-U3 even if it were perfect. That is a headroom result, worth putting to the owner **before** the full run and before the gate is frozen (Stage 0 Item 2 is where the margin and the mesh set can still be changed). Possible changes: smaller clusters, larger meshes (dragon_res2 / res1), or a margin relative to the oracle headroom.

Why the headroom is small: with 64-triangle clusters, a cluster box is large relative to these meshes, so the conservative box test rarely proves a cluster hidden (`cpu_hiz` rejects 0.6 % of tested clusters (39 / 6,912) but 43 % of tested triangles (189,561 / 440,400) on the bunny at R = 64). Pass 2 then draws almost everything, whoever chose pass 1.

## 3. GPU two-pass bench (`nosp_svm_surface bench_twopass --smoke`, AC)

Method deviation (plan Stage 2 Item 10): pass 2 uses hardware occlusion queries plus conditional rendering against the full-resolution pass-1 depth buffer, not a downsample-shader Hi-Z. Every image-check frame is read back and diffed against the full draw using per-triangle ID colours.

| Mesh | full | single (G3c baseline) | temporal 2-pass | depth 2-pass | image mismatches |
|---|---|---|---|---|---|
| bunny (78 clusters) | 0.23 ms | 0.21 ms | 0.23 ms | 0.35 ms | 0 px (56 checks per arm) |
| dragon_res1 (13,616 clusters) | 2.24 ms | 5.05 ms | 19.9 ms | 75.1 ms | 0 px (56 checks per arm) |

Smoke timing (2 trials × 28 frames) is **not** a G-U3 number. It does show that the per-cluster query + conditional-draw implementation is submission-bound on dragon_res1 (13.6k draw calls in pass 2): every two-pass arm is 4–30× slower than the plain full draw. A GPU-driven pass 2 (compute culling against a Hi-Z pyramid + indirect draw) would be needed before the GPU part of G-U3 can be expected to pass.

## 4. Projected full-run lengths (measured smoke × scale; owner approval needed)

| Run | Smoke | Projected full |
|---|---|---|
| `occluders` bunny, R = 256, 256 cold + 360 + 360 frames, 64 val | 2.5 s | ≈ 1 min |
| `occluders` dragon_res4, R = 256 | ≈ 3 s at R = 64 | ≈ 2–3 min |
| `occluders` dragon_res3, R = 256 | 7.0 s | ≈ 3–5 min |
| `bench_twopass` dragon_res1, 30 trials × 784 frames × 6 arms | 12.5 s | ≈ 60 min (W_jump dominated by the depth / curved two-pass arms) |
