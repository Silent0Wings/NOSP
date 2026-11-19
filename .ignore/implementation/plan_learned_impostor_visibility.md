NEEDS A SCENE FIRST: no room on the single-object meshes at T100k and T250k (fixed costs exceed the saving); T500k shows an unmeasured 4 to 12 % room against the whole mesh. The smallest experiment is the read-only join in section 9, then a many-object scene, before any build.

# Plan: learned impostor visibility (status: pre-check done, not built)

Pre-check: `.ignore/audit/precheck_impostor_2026-11-19.md`. Status: proposal for the owner. Nothing built, run or declared. Options answered there: variant of 149 in its own folder; billboard per part group; table with network on a miss; baseline = better of V3 and whole draw; do not build now.

## 1. What it is

An impostor is a few textured quads drawn in place of the far or small parts of an object. A table over camera cells (learned offline, as in winner 149's V3) says which parts become impostors for the current cell. The network runs only on a table miss, on the GPU. The quads replace the full geometry of those parts, so the picture is lossy.

## 2. What would be built

- New folder: `playground/<next id>_learned_impostor_visibility/` (id assigned by the main session). Reads 149's part records, cache, network and pyramid code by pinned sha256; copies nothing from winners.
- Parts: `configs/` (pins via `.ignore/context/tools/pin_config.py`), `scripts/run_flow.py` on the shared pipeline, `run_all.bat`, `cpp/` with its own `build_tool.bat` (OpenGL, compute shader for the table lookup, impostor quads as a textured draw), `tests/`, README card saying where each network runs.
- Build to `build-variants/x<id>/` only, never the shared `build/`.

## 3. Data that does not exist yet

- A multi-object scene. The 9 merged meshes are single objects; 149 splits them into parts, which is not the same as distant objects. Impostors only save when far objects are separate draws.
- Proposed generator: place copies of the 9 merged meshes as separate objects on a ring and grid (the spacing set so that the far half of each view is small), similar to idea 111's `split_scene`. Object counts: 16, 64 and 256 objects per scene, one scene per tier.
- Impostor textures: one render-to-texture per part group and view cell, built offline on the GPU in large batches, answers checked equal to a CPU reference on a sample.
- Groups: 149's per-part spheres and cones replace idea 79's closed partitions.
- A held-out split of camera paths (not the tuning views). Tuning views and held views never mix.

## 4. Where every network runs

- Training: on the GPU, through `playground/_shared/gpu_train.py` (CUDA or a loud error). No CPU training, ever.
- Build time (impostor textures, table entries): GPU, large batches.
- Run time: the table is a lookup in a GPU buffer; a miss runs the network as a compute pass on the GPU. No ONNX Runtime and no CPU read-back in the timed path.

## 5. Gate (PROPOSED, not declared; the owner confirms)

The standard gate, as the owner set it for new ideas: whole frame time (every cost inside it: lookup, decision, impostor refresh, quads) below the strongest baseline AND below the plain whole-mesh draw, on every mesh size (T100k, T250k, T500k), worst of 3 seeds, the 95 % CI upper end below 1, baseline on the same device path. Holes (parts that should show and do not) are reported only, never pass or fail. Picture error (pixel difference of the quads) is reported next to the holes; the owner decides whether any level of it is acceptable. Table declared NOT model-scored, as idea 147 does.

## 6. Baselines

- Plain whole-mesh draw (one call).
- Winner 149 V3 (table with network on miss), frozen, read and copy only.
- The live GPU culls are reported beside them.

## 7. Camera-speed test (required; lesson of idea 163)

Synthetic camera paths at three turn speeds (0.125, 0.5 and 2 degrees per frame, seeded random jumps every N frames), as idea 163 did. The impostor path loses fast when the camera moves, because refreshes rise. The gate's verdict must hold at the slowest speed and the report must give the break-even speed per tier.

## 8. Time estimate (rough, no timing taken)

- Read-only join (section 9): under half a day.
- Multi-object scene generator and tests: 2 to 3 days.
- Impostor texture pass, table and tool: 3 to 5 days.
- Quick run, then full run (3 seeds, 9 meshes, 3 tiers, camera-speed set): hours; the estimate stage must say if a full run is over 3 hours.

## 9. Smallest experiment that could show room (first, read only)

Join the stored held-view labels of idea 149 (T500k meshes) with each part's projected size (`size_calc.py`) and V3's drawn parts per view. This gives the real drawn-and-small share in place of the independence guess. If the share is below the guessed one so that the T500k room falls under 2 %, stop and rest the idea.

## 10. Pre-check of the four failure sources

1. Model fits the data? A table over cells, with the network on a miss. Fits the held-out views of 149 (V3 at 37 / 37 / 52 % faster than the whole mesh). Open: the impostor's picture error.
2. Data dense and good enough? Not yet: no multi-object scene and no per-view drawn-part join.
3. Inference format fast? Yes for a table (lookup). A network miss costs about 27 us (idea 163), which is paid only on a miss.
4. CPU inference for GPU work? None in the design. Hand-off stays on the GPU.

## 11. Main risk

The room is small or none at T100k and T250k, and T500k depends on the independence guess and on a distance range the owner may not care about. The lossy picture may fail the owner's rule even where the speed wins. Camera speed may cancel the room at the speeds people use.

## 12. Decision needed from the owner

Build the multi-object scene, or rest the idea. Accept a lossy picture at all, and at what error level. Confirm idea 79's closure and 149's parts as the replacement groups.
