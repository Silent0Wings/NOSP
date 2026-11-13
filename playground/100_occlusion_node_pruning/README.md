# Idea 100 - a network that switches off tree nodes from the camera position

**Status:** PASS (full run 2026-11-13): pooled node-pruning network kept mesh / exact back-face culling at the camera point, GPU time, 0.9686 (CI upper 0.9720) at T100k, 0.9004 (0.9034) at T250k, 0.8195 (0.8301) at T500k; pooled A/A 0.9999-1.0001, half-width at most 0.073 %. Inference 80-370 microseconds per view (CPU, reported only); the walk tests 60-90 % of the nodes; holes 0.07-0.5 % of the visible groups (reported). The run's preflight load check failed at 8.5 % (the main session's own coding workers at the start); every sample during the run passed. Owner round 50.

Plan: `.ignore/implementation/plan_occlusion_node_pruning.md` (section 2, declared by the owner in round 50).

## What it asks

Ideas 79 to 98 switch off idea 79's flat triangle groups, decided once per view ball. This idea builds a binary tree over
those groups once per mesh (a top-down median split of the group centroids), and a small network maps the exact camera
position to a keep probability per tree node. A dropped node removes its whole subtree in one test. Per size tier, on idea
96's 9 merged meshes, the GPU draw of that kept mesh is compared with exact back-face culling at the camera position alone.

## How

- Idea 96's and idea 95's runs are read, not re-run (pinned in `configs/node_pruning.json`, empty until the main session
  records them).
- `cpp/` (worker A) builds `build-variants/x100/bin/nosp_x100_node_pruning.exe`: `--mode labels` (visible groups per pose,
  `--rays` x `--rays` primary rays) and `--mode draw` (idea 92's draw with the arms `backface=backface_point` and
  `net_seed<S>=viewmask:PATH`).
- Training poses: idea 79's training split (`train_rows` of the mesh source). Held-out views: idea 96's far cap views.
- The network: 5 inputs (unit direction, log distance ratio, bias), an MLP of widths 256, 256, 256 (config), one logit per
  node, BCE with a positive weight from the label balance, Adam, full batch, early stop on a held-out tenth of the training
  poses. Seeds 1337, 2024, 7.
- Threshold: `tau` is the largest value whose walk drops at most 0.1 % of the visible groups over the held-out tenth
  (binary search over the sorted probabilities).

## Stages

| stage | what |
|---|---|
| source | pins, idea 96's inputs, check and draw outputs, idea 95's prepare and costs outputs |
| tool | the tool at its pin, then `--self-check` |
| tree | per mesh: the binary tree over idea 79's group centroids (`node_core.build_tree`) |
| labels | per mesh: visible groups of the training poses and of the held-out far cap views (holes only) |
| train | per mesh and seed: the node network (ONNX) and `tau` |
| masks | per held-out view: timed ONNX inference (reported), the walk, the removal rows |
| draw | idea 92's draw with the backface_point and viewmask arms, `--draws 512` |
| score | per tier: the pooled A/A control (full_b / full) and the pooled worst-seed median sum(net) / sum(backface) with its joint CI |
| summary | the gate (GateSpec, one row per tier) and `gate_summary.md` |

## Files

- `scripts/run_flow.py` - the flow (source, tool, tree, labels, train, masks, draw, score, summary).
- `scripts/node_core.py` - the gate sentence, its `GateSpec`, the tree, node labels, the walk, `choose_tau`, camera features,
  removal rows. numpy only.
- `scripts/train_nodes.py` - the network: `split_holdout`, `train_node_net`, `predict_keep` (onnxruntime). Torch is imported
  inside the functions.
- `configs/node_pruning.json` - the settings and the pins.
- `tests/test_node_pruning.py` - the gate, the tree, the labels, the walk, `choose_tau` on hand cases, the split, the config
  and the stage list. They run no binaries and import no torch.
- `run_all.bat` - the entry point.

## Gate (verbatim from the plan)

for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of the node-pruning network (its kept tree nodes' groups, then exact back-face culling at the view's camera position) / that of exact back-face culling at the camera position alone, the median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed back to back. Per tier, a pooled A/A control (two separate uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported only.

Reported, never gated: nodes tested per view, the ONNX inference time per view (CPU, Python, onnxruntime), kept triangles,
hole shares on the held-out views.

## Known limits

- The denominator is exact back-face culling at the camera point, which a renderer can do on the GPU for free.
- The network sees only the camera position: a moving object or a changed mesh needs new labels and training.
- `tau` is calibrated on the same held-out tenth that stops the training early (the plan's "calibration poses").
- The tree's boxes bound the group centroids (idea 79's `groups.csv` has no boxes).

## Run

    playground\100_occlusion_node_pruning\cpp\build_tool.bat
    playground\100_occlusion_node_pruning\run_all.bat --quick
    playground\100_occlusion_node_pruning\run_all.bat
