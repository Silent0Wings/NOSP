# Session findings: `svm-curved-occlusion-split` (2026-10-11)

| Field | Value |
|---|---|
| Feature | `svm-curved-occlusion-split` (playground idea 27) |
| Plan | [`plan_svm_curved_occlusion_split.md`](plan_svm_curved_occlusion_split.md) |
| Backlog | `todo.md` Phase 5 → `svm-curved-occlusion-split`; mirrors in `todo_spatial_splitting.md` and `todo_models_ml.md` (`svm-surface-trainer`) |
| Session outcome | **Paused by the owner.** Plan written; four parallel execute agents (U1–U4) ran. U2, U3 and U4 finished. U1 was stopped before it wrote its own report, so its state below was audited by the parent agent. |
| Evidence root | `.ignore/benchmark_results/svm_curved_occlusion_split/` (U2, U3, U4 smoke); `playground/_output/27_svm_curved_occlusion_split/quick/` (U1 quick flow, git-ignored) |

**Nothing in this document is a gate verdict.** No gate (G1c, G2c, G-Q, G3c, G3c-pre, G-U3, G-U4) was run at full scale. All numbers are smoke or quick runs: wiring checks only (playground rule 5), several on a synthetic or analytic stand-in field.

---

## 1. What was built

| Agent | Scope | Files (new) | Verification |
|---|---|---|---|
| **U1** | U0 prerequisites (idea 19 Phase I modules) + idea 1 | `include/nosp/spatial/{VisibilityIdBuffer,NearFarSplitScore,MeshWindingCheck,OcclusionSplitOracle,TriangleClusterSet,VisibilityLabelFile,ConditionalSurfaceField}.hpp` + `.cpp`; `include/nosp/neural/SurfaceCoefficientPredictor.hpp` + `.cpp`; `src/tools/SvmSurfaceMain.cpp`; `src/tools/svm_surface/{Modes.hpp, ModeLabels.cpp, ModeAudit.cpp, ModeEval.cpp}`; `tools/training/{svm_surface_dataset,train_svm_surface,export_svm_surface_onnx}.py`; `tools/training/tests/test_svm_surface.py`; tests `test_{visibility_id_buffer,mesh_winding_check,near_far_split_score,exact_key_cut,triangle_cluster_set,vis_label_file,conditional_surface_field}.cpp` + predictor test; `playground/27_svm_curved_occlusion_split/{run_all.bat, README.md, scripts/run_flow.py, configs/gate.yaml, configs/field.yaml}` | **Parent re-ran in U1's tree `build-variants/svm-u1`:** CTest `visibility_id_buffer`, `mesh_winding_check`, `near_far_split_score`, `exact_key_cut`, `triangle_cluster_set`, `vis_label_file`, `conditional_surface_field`, `surface_coefficient_predictor` all **Passed** (8/8). `pytest tools/training/tests/test_svm_surface.py`: **8 passed**. Not done: a code review, the warning check of a clean rebuild, a Debug pass, and a self-report. |
| **U2** | idea 2: surface-pruned query | `include/nosp/spatial/SurfacePrunedQuery.hpp`, `src/spatial/SurfacePrunedQuery.cpp`, `tests/spatial/test_surface_pruned_query.cpp`, `src/benchmark/SurfaceCullRenderBench.cpp`, `src/tools/svm_surface/ModeQuery.cpp`, `playground/27_.../scripts/{stage_query,stage_bench}.py` | CTest `surface_pruned_query` 93 checks / 0 failures (both bound kinds); 0 warnings; lints 6/6. Evidence `u2_smoke/README.md`. |
| **U3** | idea 3: lossless occluders | `include/nosp/spatial/{CpuHiZ,OccluderSelection}.hpp` + `.cpp`, `tests/spatial/test_{cpu_hiz,occluder_selection}.cpp`, `src/tools/svm_surface/ModeOccluders.cpp` (modes `occluders`, `bench_twopass`), `src/benchmark/TwoPassOcclusionBench.cpp`, `playground/27_.../scripts/stage_occluders.py` | CTest `cpu_hiz` 822 / 0, `occluder_selection` 2,154 / 0; 0 warnings. Evidence `u3_occluders_smoke.md`, `u3_smoke/`. |
| **U4** | idea 4: baked envelopes | `include/nosp/spatial/DirectionalVisibilityEnvelope.hpp`, `src/spatial/DirectionalVisibilityEnvelope.cpp`, `tests/spatial/test_directional_visibility_envelope.cpp`, `src/tools/svm_surface/ModeEnvelope.cpp`, `playground/27_.../scripts/stage_envelope.py` | 783 / 783 checks, compiled **directly with `cl.exe /W4 /WX`** (no CMake tree: the disk was full); GCC `-Wall -Wextra -fsyntax-only` clean. **The CTest `directional_visibility_envelope` is registered but has never been built or run in a CMake tree** (it shows "Not Run" in `svm-u1`). Evidence `u4_envelope_smoke.md`. |

---

## 2. Measured findings (smoke or quick; not gate evidence)

### F1. Early curvature signal (U1 quick flow, `02_audit/g1c_summary.md`)

| Mesh | S_plane* | S_curve_view | S_ceil(B) | Δ (pp) | P median / p95 / p99 |
|---|---|---|---|---|---|
| bunny | 0.0209 | 0.0455 | 0.4503 | **1.64** | 0.00221 / 0.00244 / 0.00245 |
| dragon_res4 | 0.0319 | 0.1758 | 0.6628 | **14.23** | 0.00218 / 0.00243 / 0.00245 |

- **The planar depth oracle skips only 2–3 % of front-facing survivors** at B = 0.25 %. That is far below idea 19's own G2-2 floor (S_ff ≥ 15 %). If the full run confirms it, **idea 19 Stage A fails G1**.
- **The curved surface helps a lot on the dragon (+14 pp) and little on the bunny (+1.6 pp).** On quick data this already fails G1c, because both meshes are required.
- **The ceiling is far above both** (45–66 %). Most occluded triangles could be skipped by *some* per-unit rule, but a smooth surface of the frozen complexity captures little of that on the bunny.
- The flow ended `INCOMPLETE` (exit 3), because stage 06 is still `not_implemented` (F10).

### F2. U2: the plan's Lipschitz bound is useless as written
The root half-width is 82.0 against an actual f spread of 1.45, about 56× too loose. **No cluster is resolved above the leaves** on bunny, dragon_res4 or dragon_res3. U2 added a tighter conservative bound, `BoundKind::NodeDeviation` (a per-node feature deviation precomputed over its centroids). It returns the identical set, is 5.3× tighter, and resolves 74.5 % of clusters above the leaves on dragon_res1. It is context only: G-Q still uses the plan's bound.

### F3. U2: flat evaluation beats the pruned tree on CPU
On dragon_res1, the flat GEMV + frustum test takes **0.79 ms**, against 2.3 ms (NodeDeviation) and 3.1 ms (Lipschitz) for the pruned traversal. G-Q's timing criterion is projected to fail unless the trained field is much smoother.

### F4. U2: the plan's G3c baseline is weaker than the trivial draw
Arm (b), "full draw, cluster-sorted front-to-back, early-Z, back-face culled", costs **~5.0 ms** on dragon_res1 because it issues one draw per cluster. Arm (a), one unsorted draw, costs **~2.0 ms**. Beating (b) would prove nothing. The bench report now also records the saving against (a). Owner decision pending (A2).

### F5. U3: G-U3's fixed 5 pp margin is unreachable on the required meshes
Even the **oracle** occluder set (the ceiling for every source) clears the depth and planar heuristics by only 0.4 / 0.0 pp (bunny, W_cold / W_jump), 1.0 / 1.0 pp (dragon_res4) and 5.1 / 3.9 pp (dragon_res3). 64-triangle cluster boxes are too large relative to these meshes for the Hi-Z box test to prove much hidden. Owner decision pending (A3).

### F6. U3: GPU two-pass with per-cluster occlusion queries is submission-bound
dragon_res1 is lossless (0 mismatching pixels), but the two-pass arms take **19.9–75 ms** against **2.2 ms** for a plain full draw. One hardware query plus one conditional draw per cluster across 13.6k clusters cannot win. A real test needs GPU-driven culling: compute-shader Hi-Z and indirect multi-draw.

### F7. U4: the envelope margin is loose
With the analytic stand-in field, the mean margin is ε ≈ 0.47, and the envelope keeps **1.63×** the clusters the field itself would keep. The held-out violation rate is 0.0155 % (bar 0.1 %), and the internal-node prune share is 54.5 % (bar 30 %), so the bound is safe. On the real field, though, G-U4's "within 0.5 pp of the field" fidelity bar may fail. The levers are a higher SH order, more distance bands, or a smoother field.

### F8. U4: the textbook sphere-corrected normal-cone test is not strictly conservative
`axis·(c − eye) ≥ cutoff·|c − eye| + r` can reject a cluster that has a front-facing triangle. U4 uses `+ r·(1 + cutoff)`, and the test proves the corrected form (0 unsafe triangles). A grep on 2026-10-11 found no other code in `src/`, `include/` or `tests/` that uses a normal cone, so nothing else is affected.

### F9. U4: `IcosphereNormals` covers only a hemisphere
`SplitFamily.hpp`'s `IcosphereNormals(level)` returns forward-hemisphere normals. U4 added a full-sphere `IcosphereDirections` inside its module, and U2 generates its own 162 bin directions locally in `ModeQuery.cpp`, so the repo now has **three icosphere generators**.

---

## 3. Bugs and defects found

| ID | Defect | Where |
|---|---|---|
| B1 | `run_flow.py` still declares stages 06–09 as `not_implemented`. The stage modules exist (`stage_query.py`, `stage_bench.py`, `stage_occluders.py`, `stage_envelope.py`) but are not wired in, so every flow run ends `INCOMPLETE` (exit 3). | `playground/27_svm_curved_occlusion_split/scripts/run_flow.py:285-288` |
| B2 | `playground/_output/27_.../quick/` holds **duplicate stage directories with a double numeric prefix** (`01_01_labels`, `02_02_audit` … `06_06_query`, 07:54) next to `01_labels` … (07:55). An earlier run passed already-numbered stage names to a pipeline that numbers them again. It is not known whether the final `run_flow.py` is clean, or whether `check_integrity.bat` flags stale directories. | flow stage naming / `_shared/pipeline.py` |
| B3 | CTest `directional_visibility_envelope` is registered but has never been built or run inside a CMake tree. It shows "Not Run" in `build-variants/svm-u1`. | `CMakeLists.txt` U4 block |
| B4 | U4's query stats type differs in shape from U2's `PrunedQueryStats`, so the two cannot be compared field by field. | `DirectionalVisibilityEnvelope.hpp` vs `SurfacePrunedQuery.hpp` |
| B5 | U4's `envelope` mode scores fidelity with **S_all**, not S_ff (it needs the winding-repaired mesh), which breaks the plan's "S means S_ff" rule (§4.1). | `src/tools/svm_surface/ModeEnvelope.cpp` |
| B6 | `nosp_svm_surface envelope` depends on U2's CMake block attaching `PowerStatusWin.cpp` to the tool. This is a hidden cross-block dependency. | `CMakeLists.txt` U2/U4 blocks |
| B7 | The CRC32 in `DirectionalVisibilityEnvelope.cpp` is local (zlib-compatible, checked against 0xCBF43926), not the shared one, which was avoided to keep nlohmann / `PoseSerializer` out of the module. That is duplicated code. | U4 module |

---

## 4. Process and environment issues

| ID | Issue |
|---|---|
| E1 | **Drive C: is nearly full**: 86 MB free during the session, 69 MB at the end. U4 could not configure CMake, because the raylib download failed with "No space left on device". `build-variants/gcc` (900 MB) and `build-variants/dgpu` (256 MB) predate this session and were **not** deleted: that needs the owner's OK. The `build-variants/svm-u1/u2/u3` trees from this session also take space. |
| E2 | **Work-in-progress agent files were committed under the owner's identity by a process outside the agents**: commits `eb022ab` (07:32), `b64eb29` (07:39), `412d77d` (07:46) and `1526bfe` (07:48), author Silent0Wings. The agents ran no git commands that change anything. Half-finished snapshots are on `master`. |
| E3 | **U1 was stopped before its self-report.** Its code has not been reviewed. The parent re-ran its tests (all pass), but a clean rebuild with the warning check and a Debug pass for any `assert` / NDEBUG code have not been done. |
| E4 | Four agents shared one working tree, one `CMakeLists.txt` and `todo.md`. It worked (delimited CMake blocks, re-read before edit), but agents edited `todo.md` concurrently with another session as well. |

---

## 5. Plan deviations to fold back into the plan

| Deviation | Reason | Owner |
|---|---|---|
| G3c bench runs as `nosp_svm_surface bench`, not a separate executable | the core source glob forbids a second `main()` | U2 |
| U3 GPU timing is its own file and mode (`TwoPassOcclusionBench.cpp`, `bench_twopass`), and pass 2 uses hardware occlusion queries + conditional rendering, not a shader-built Hi-Z | parallel file ownership; simplest correct GPU path | U3 |
| `CpuHiZ::Build` takes the view frame once, so `MayBeVisible` needs only the box; clusters are passed as a generic list | testability | U3 |
| `BoundKind::NodeDeviation` added next to the plan's Lipschitz bound | F2 | U2 |
| `--smoke-synthetic-field` flag (accepted only with `--smoke`; the reports label the field synthetic); τ given as `frozen` / `qNN` / a number | run the modes before a trained field exists | U2 |
| Full-sphere `IcosphereDirections` added; `.nospenv` provenance is a flat key=value block with v3-style keys, not the `DatasetProvenance` JSON sidecar | F9; dependency hygiene | U4 |
| Corrected normal-cone formula | F8 | U4 |

---

## 6. Open decisions and ambiguities (owner)

| ID | Question | Recommendation |
|---|---|---|
| A1 | **Does the quick G1c signal (F1) stop U1/U2 before the full run?** The bunny shows +1.6 pp and the dragon +14 pp. | Run the Stage 0 Item 2 complexity smoke (σ_x × D, seed 9101) first. Bunny-level curvature may be limited by the σ_x floor rather than by the idea. Then decide whether "both meshes required" stands. |
| A2 | **G3c baseline:** keep arm (b), or use the faster of (a) and (b)? | Use the faster lossless arm, measured per workload. |
| A3 | **G-U3 margin:** keep the fixed +5 pp, use smaller clusters (16–32 triangles), use bigger meshes (dragon_res3 / res2), or set the margin relative to the oracle's margin? | Make the margin relative to the oracle (for example ≥ 50 % of the oracle's margin over the best heuristic), plus a cluster-size sweep. |
| A4 | **G-Q bound:** keep the plan's Lipschitz bound, or gate on `NodeDeviation`? Both are conservative and return identical sets. | Gate on the tighter conservative bound, and report Lipschitz as context. |
| A5 | **U3 GPU path:** accept that the per-cluster hardware query arm is a reference only, and add a GPU-driven arm (compute Hi-Z + indirect draws)? | Yes. Without it, G-U3's timing half cannot pass for structural reasons (F6). |
| A6 | **Envelope fidelity metric:** should the U4 report switch to S_ff (needs the winding-repaired mesh), as the plan defines? | Yes (B5). |
| A7 | **`.nospenv` provenance format:** a flat key=value block or the standard provenance v3 JSON sidecar? | Align with the project standard unless the dependency cost is a real problem. |
| A8 | **Idea 19 consequence:** F1 shows the planar oracle at 2–3 % S_ff, below idea 19's 15 % floor. Should idea 19's Phase I G1 be run now with the U1-built modules to confirm? | Yes. It is cheap, and the modules exist. |
| A9 | **Disk and builds:** delete `build-variants/gcc` / `dgpu` or the session trees `svm-u1/u2/u3`? | Owner choice (E1). |
| A10 | **Auto-commit process (E2):** intended? | Owner choice. |

---

## 7. Projected run lengths (measured in smoke, need owner approval)

| Run | Projected |
|---|---|
| `nosp_svm_surface query`, 3 meshes including dragon_res1 | ~4 min |
| `nosp_svm_surface bench` (G3c), full | ~9 min |
| `nosp_svm_surface occluders` | ~1 min bunny; 3–5 min dragon_res3 |
| `nosp_svm_surface bench_twopass`, dragon_res1 | ~60 min |
| U1 full labels, per-view fits, conditional training | not measured (U1 stopped before reporting) |
