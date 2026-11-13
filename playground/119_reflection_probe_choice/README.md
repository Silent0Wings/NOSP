# Idea 119 - learned reflection probe choice per region from the camera position

**Status:** PLANNED, implementation only; gate proposed; not built, not run.

Plan: `.ignore/implementation/plan_reflection_probe_choice.md` (status PLANNED 2026-11-13). The gate in its section 2 is PROPOSED and must be confirmed by the owner (multiple choice) before any run.

## What it asks

A reflective material fetches a reflection probe per fragment. Where two probes overlap, the usual engine rule blends two samples, so each fragment pays two fetches. Can a small network, reading only the camera position, pick one probe per region and so cut the probes sampled, measured as the GPU time of the draw against the blend baseline on idea 96's 9 merged meshes?

## How

- The probe layout (positions and influence radii) and its colour atlas are synthetic and seeded (`split_probes`, `split_probe_atlas` in `scripts/reflection_probe_core.py`).
- The baseline is the nearest-containing-probe blend rule (two samples where two volumes overlap, else one).
- Labels are measured: the tool renders each training pose with each single probe and keeps the probe whose frame is closest to the baseline frame.
- The network (5 camera inputs, as idea 100; MLP, cross-entropy, 3 seeds) picks one probe per view; the draw times the baseline, its A/A twin and each learned arm.
- The gate is idea 93's pooled statistic per size tier, with the usual A/A control.

## Files

- `scripts/run_flow.py` - the flow (source, tool, probes, labels, train, choices, draw, score, summary).
- `scripts/reflection_probe_core.py` - the gate sentence, its `GateSpec`, the synthetic content, the choices and the CSV files.
- `configs/reflection_probe_choice.json` - the settings; pins empty until the main session pins them.
- `cpp/` - the tool's source (`src/nosp_x119_reflection_probe_choice.cpp`), its CMake file and `build_tool.bat`. The GL timer is idea 97's, compiled by path.
- `tests/test_reflection_probe_choice.py` - pure tests: the gate, the config, the choices on hand cases, the synthetic content, the CSV round trips and the stage list. They run no binaries.
- `run_all.bat` - the entry point.

## Gate (PROPOSED, verbatim from the plan)

for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the reflection-probe-choice network's frame (one probe sample per fragment, the probe chosen per region from the camera position) / that of the nearest-containing-probe blend baseline (two probe samples per fragment where two influence volumes overlap, else one), the median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image quality and probe-choice agreement are reported only.

## Open items for the main session

- `TODO(main session)` in the tool and the flow: the mesh loader (raylib `LoadModel` here, idea 92's loader in the engine), the pose file layout, the arm order rule, the AC power check (idea 97's `PowerStatusWin.cpp`), the `unit_radius` and `train_rows` keys of idea 96's inputs, and the header keys `G.header_problems` expects.
- The gate is PROPOSED; the owner confirms or changes it before any run.
- Not yet added: a `doc/ideas/catalog.json` entry, a backlog entry (`.ignore/todo/`), and the generated idea card. These come when the owner says yes.
