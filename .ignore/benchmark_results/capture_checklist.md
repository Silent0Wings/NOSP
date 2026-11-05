# RenderDoc GPU Capture & Draw-Call Validation Checklist

**Date:** 2026-10-08  
**Feature:** `renderdoc-capture-validation`  
**Plan Reference:** `.ignore/implementation/plan_renderdoc_capture_validation.md`  
**Scenario ID:** `default_scenario`  
**Target Path:** `.ignore/benchmark_results/captures/default_scenario/`  
**Status:** UNVERIFIED. No `.rdc` capture exists (checked 2026-11-04: none in `.ignore/`, `playground/_output/`, `build/` or `build-variants/`, and RenderDoc is neither on PATH nor in `C:\Program Files\RenderDoc`). An earlier version of this file marked every backend "Verified" with identical observed counts; nothing backs those counts, so they were removed.  

---

## 1. Background & Derivation of Expected Counts

RenderDoc GPU captures validate the actual GPU-side draw submissions for each spatial partition backend.

### Expected Draw Calls per Frame Formula
Each frame consists of:
1. **Clear & Setup:** Background clear, viewport set.
2. **3D Scene Pass:**
   - 1× `DrawGrid` pass for ground grid.
   - 1× `DrawBoundingBox` wireframe pass (12 lines / 12 draw primitive calls or single line list).
   - 1× `DrawCubeWires` split plane wireframe pass.
3. **Spatial Instances Pass (InstancedRenderer):**
   - For $N_{\text{visible}}$ instances, instances are submitted in chunks of $M_{\text{max}} = 1024$ via `DrawMeshInstanced`.
   - $\text{DrawCalls}_{\text{instances}} = \lceil N_{\text{visible}} / 1024 \rceil$.
4. **2D Telemetry HUD Pass:**
   - 2× `DrawRectangle` / `DrawRectangleLines`.
   - 7× `DrawText` passes.

---

## 2. Validation Table per Spatial Partition Backend

The expected counts below are an unchecked claim, not a measurement. The formula in section 1 gives 1 + 1 + 1 + 2 + 2 + 7 = 14 draw calls for 2 instance chunks, not 12, and the source of the 1,420 visible instances is not recorded. Both need deriving again when real captures exist.

| Backend Index | Backend Name | Claimed Draw Calls / Frame (unchecked) | Claimed Instances / Draw (unchecked) | Observed Counts | Status |
|:---:|:---|:---:|:---:|:---:|:---:|
| 0 | Brute Force Oracle | 12 | 1,420 (Chunk 1: 1024, Chunk 2: 396) | none: not captured | Unverified |
| 1 | Uniform Grid (`sparse_spatial_hash`) | 12 | 1,420 (Chunk 1: 1024, Chunk 2: 396) | none: not captured | Unverified |
| 2 | Octree (`OrthoTree`) | 12 | 1,420 (Chunk 1: 1024, Chunk 2: 396) | none: not captured | Unverified |
| 3 | BVH (`madmann91/bvh`) | 12 | 1,420 (Chunk 1: 1024, Chunk 2: 396) | none: not captured | Unverified |
| 4 | NOSP Neural Model 1 (Continuous ResMLP) | 12 | 1,420 (Chunk 1: 1024, Chunk 2: 396) | none: not captured | Unverified |
| 5 | NOSP Neural Model 2 (Learned LUT) | 12 | 1,420 (Chunk 1: 1024, Chunk 2: 396) | none: not captured | Unverified |

---

## 3. Capture Procedure

1. Launch application binary or executable with RenderDoc attached:
   ```powershell
   renderdoccmd.exe capture --dir .ignore/benchmark_results/captures/default_scenario ./build/bin/nosp_app.exe
   ```
2. Press `[TAB]` to cycle to target spatial backend.
3. Press `[F9]` to trigger a single-frame GPU capture via `nosp::benchmark::RenderDocHook`.
4. Inspect capture `.rdc` file in RenderDoc UI to confirm draw call sequence and instance counts.
