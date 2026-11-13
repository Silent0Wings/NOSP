# Idea 102 - a level of detail per tree node from the camera position

**Status:** PLANNED, implementation only; gate proposed, not confirmed; not built, not run.

**Abstract:** Level of detail usually follows distance only. This idea reads the camera position with a small network and
picks a level (full, about 50 %, about 20 % of the triangles) per node of idea 100's tree over idea 79's groups. Each view
keeps its image: a view below 40 dB PSNR against the full-detail render counts at the full mesh's time. Per size tier
(about 100k, 250k and 500k triangles), the network's mesh is compared with the same tree under a distance-only rule fitted
on the training views, timed on the RTX 3080 with idea 93's joint whole-direction CI and a pooled A/A control.

**Gate:** PROPOSED 2026-11-13 by the main session. The owner has not confirmed it (multiple choice pending). No run may
decide on it until it is confirmed.

- **Folder:** [`playground/102_occlusion_node_lod/`](./)
- **Flow:** [`scripts/run_flow.py`](./scripts/run_flow.py)
- **Plan:** [`plan_occlusion_node_lod.md`](../../.ignore/implementation/plan_occlusion_node_lod.md)
- **Backlog:** `occlusion-node-lod`

## What it asks

Does a per-node level chosen by a network from the camera position draw faster than the distance-only level rule, with
every view still at 40 dB PSNR against the full mesh? Per size tier, on idea 96's 9 merged meshes.

## How

- Idea 96's runs are read, not re-run: the views, the camera poses and the idea 95 groups (pinned in `configs/node_lod.json`).
- `scripts/lod_core.py` holds the gate, the cover walk over the tree, the distance-only rule, the PSNR floor and the level
  network (torch and onnxruntime are imported inside its functions only).
- `scripts/run_flow.py` runs the stages below. Idea 100's `node_core.py` and `train_nodes.py` are loaded by path, never copied.
- `cpp/` will hold idea 102's tool, `build-variants/x102/bin/nosp_x102_node_lod.exe` (written separately; not yet built).

## Stages

| stage | what it does |
|---|---|
| `source` | pins checked; idea 96's inputs and check and idea 95's prepare and costs read as recorded |
| `tool` | the tool at its pin, then `--self-check` |
| `tree` | idea 100's `build_tree` over the group centroids of each mesh |
| `labels` | the tool's `--mode labels` on the training poses: the coarsest level per node that keeps 40 dB |
| `distance` | the distance-only thresholds fitted on the training labels; its group levels for the far cap views |
| `train` | the level network per seed (cross-entropy per node and level, held-out tenth for early stopping) |
| `levels` | the network's logits per far cap view (timed, reported), the cover walk, the group levels |
| `draw` | the tool's `--mode draw` on the RTX 3080: arms `distance` and `learned_seed<S>`, PSNR per view |
| `score` | per tier: the 40 dB floor, the pooled A/A control, the pooled worst-seed median and its joint CI |
| `summary` | the gate (GateSpec, one row per tier) and `gate_summary.md` |

## Files

- `scripts/run_flow.py` - the flow.
- `scripts/lod_core.py` - the gate sentence, its `GateSpec`, the cover walk, the distance rule, the PSNR floor, the network.
- `configs/node_lod.json` - the settings (seeds 1337, 2024, 7; quick seed 1337) and the pins (empty).
- `tests/test_node_lod.py` - the gate, the spec, the cover walk, the distance rule, the PSNR floor and the stage list. They
  run no binary and do not import torch.
- `run_all.bat` - the entry point.

## Gate (proposed, verbatim from the plan)

for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU draw time (N = 512 draws per timer query) of the mesh with the network's level per node / that with the distance-only level rule fitted on the training views, < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, where a view whose image is below 40 dB PSNR against the full-detail render counts at the full mesh's time for that arm. Per tier, a pooled A/A control (two uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. PSNR per view is reported.

## Run

    playground\102_occlusion_node_lod\cpp\build_tool.bat
    playground\102_occlusion_node_lod\run_all.bat --quick

Nothing has been built or run. The pins in `configs/node_lod.json` are empty, so the flow ends INCOMPLETE until the main
session fills them, and the gate must be confirmed by the owner before any full run.
