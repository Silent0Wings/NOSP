# 126 - free-view predictive cell masks with a bucket fallback

**Status:** coded, not built, not run. Gate PROPOSED 2026-11-15 ([ambigious] [need revision]); the owner confirms it before any run.
**Latest result:** none.
**Plan:** `.ignore/implementation/plan_free_view_predictive_masks.md`. **Backlog:** `free-view-predictive-masks`.

## Idea

A free-moving camera (any position and rotation) over one mesh split into cells. A small network reads the camera pose and
predicts a keep mask per cell. Three parts keep the GPU from waiting:

1. **Bucket fallback:** K = 64 view buckets, each with a precomputed range list (tree order), resident on the GPU.
2. **Motion prediction:** the pose H = 4 frames ahead, from the last three poses; the network's mask for that pose is prepared
   ahead of time, if the predicted pose is within 0.05 unit radii and 3 degrees of the real pose.
3. **The frame draws** the predicted mask when it is ready and close enough, else the nearest bucket's range list.

Gate: per size tier of idea 95, the predictive arm's pooled per-frame cost (max of render-thread CPU and GPU) against
back-face culling at the camera timed the same way.

## Files

- `scripts/run_flow.py`: the Pipeline (source, tool, tree, poses, labels, buckets, train, guard, estimate, timing, score, summary).
- `scripts/free_view_core.py`: the gate, the poses and paths, buckets, masks and ranges, tau, guard, costs, readers and checks.
- `configs/free_view.json`: settings and pins (every sha256 is empty until the main session fills it).
- `tests/test_free_view.py`: unit tests and text checks; no GPU, no tool, no torch.
- `cpp/`: the tool (written separately; `cpp/build_tool.bat` builds `build-variants/x126/bin/nosp_x126_free_view.exe`).

Reused by path, never edited: idea 96's tiers_core, idea 93's pooled_core, idea 100's node_core (build_tree only).

## Before the first build

1. The tool's `--mode tree`, `labels`, `time` and `--self-check` must match the flags in `scripts/run_flow.py` (see the
   `[ambigious]` marks there and in the core).
2. Fill the empty pins in `configs/free_view.json` (source states, the 9 + 1 groups files, this idea's code, the reused modules,
   then `tool_sha256` after the build).
3. Run `tests/test_free_view.py`; run `run_all.bat --quick` before any full run (the full estimate reads the quick run's seconds).
