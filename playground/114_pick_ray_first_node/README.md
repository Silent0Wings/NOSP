# Idea 114 - mouse picking that tests the likely-hit tree node first

**Status:** PLANNED, implementation only; gate proposed; not built, not run.

Plan: `.ignore/implementation/plan_pick_ray_first_node.md` (the gate in its section 2 is PROPOSED and needs the owner's confirmation before any run).

## What it asks

A mouse pick casts one ray through the pixel under the cursor and finds the closest triangle. The standard engine walk of a bounding-volume tree visits the nearer child first, but a large subtree can be entered before the node that holds the hit. Does a per-view hint from a network trained on idea 100's tree (the leaves most likely to hold the hit, tested first) cut the CPU time per ray, while the hit stays exact? Per size tier, on idea 96's 9 merged meshes.

## How

- Idea 96's flow is loaded by path (meshes, cap views, direction ids, idea 93's pooled statistics). Idea 100's `node_core.py` is loaded by path for `build_tree` and `camera_features`. Nothing of theirs is edited.
- The tree is idea 100's tree over idea 79's groups (leaves are groups). The tool recomputes node boxes from the leaves' triangles.
- The hint is idea 100's trained network (ONNX), run offline per cap view: the K = 8 leaves with the highest keep probability. The network is not retrained here.
- `cpp/` builds `build-variants/x114/bin/nosp_x114_pick_ray_first_node.exe`: a standalone CPU timer. Each view's 512 pixel rays are cast once per round through the standard walk (arm `bvh`, twice for the A/A control) and through the hint-first walk (arm `hint:PATH`, one per seed). Both arms return the exact closest hit; hit checksums are reported as a correctness check.
- The gate divides the pooled sum of the learned pick by the pooled sum of the standard walk, with idea 93's joint whole-direction CI and a pooled A/A control.

## Files

- `scripts/run_flow.py` - the flow (source, tool, tree, hints, pick, score, summary).
- `scripts/pick_ray_first_node_core.py` - the gate sentence, its `GateSpec`, the hint rows, the pixels, the file layouts and the tool's argv.
- `configs/pick_ray_first_node.json` - the settings and the pins (all empty until the main session fills them).
- `cpp/` - the tool's sources (`src/nosp_x114_pick_ray_first_node.cpp`, `src/x114_bvh.*`, `src/x114_gl_info.*`), `CMakeLists.txt` and `build_tool.bat`.
- `tests/test_pick_ray_first_node.py` - the gate, the hint rows, the pixels, the file round trips, the gate sums, the config and the stage list. They run no binaries and train nothing.
- `run_all.bat` - the entry point (`--quick` is a wiring check, never a verdict).

## Open items (TODO(main session))

- Idea 79's group file (`07_prepare/<mesh>/groups.csv`): name and columns to confirm in `nosp_x79_buckets.cpp`; `read_groups` in `run_flow.py` raises INCOMPLETE until then.
- The pose CSV columns for the cap views' camera positions (`read_view_cameras`).
- Idea 100's unit radius (`unit_radius` in the config) and its trained ONNX model and sha256.
- The `Triangle` type's namespace and aggregate form in `x79_contract.hpp`.
- The generated idea card and `doc/ideas/catalog.json` entry, once the folder is accepted.
