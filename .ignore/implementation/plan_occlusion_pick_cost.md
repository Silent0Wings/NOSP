# Plan: the per-view pick cost (idea 97)

**Plan Status:** DONE 2026-11-13: PASS on all 3 tiers (owner round 49). Backlog: `occlusion-pick-cost`. Folder: `playground/97_occlusion_pick_cost/`.

**Source:** owner round 49 (the goal of 2026-11-13).

## 1. Why

Idea 96 timed only the GPU draw. A renderer must also find each view's entry from the camera pose and bind its kept mesh, on the CPU, every frame. This idea adds that time and asks whether the network kept mesh still beats the full mesh.

## 2. Gate (declared before any code or run)

Declared by the owner in the goal of 2026-11-13 (round 49 item 2), before any code or run of this idea. The sentence below is the owner's gate with the main session's readings (round 49 item 5). [ambigious] [need revision]

for every size tier of idea 95 (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on idea 96's 9 merged meshes with idea 95's masks, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of (CPU time per view to find the entry from the camera pose and bind its kept mesh + the network kept mesh's GPU draw time) / the pooled sum of the full mesh's GPU draw time < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. The CPU part is timed single-thread by idea 97's tool (build-variants/x97); the GPU draw times are idea 96's. Per tier, a pooled A/A control (the same statistic for two separate uploads of the full mesh, each with its own pick time) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported only.

GateSpec: `every` `tier` (3 units: T100k, T250k, T500k), `model_scored=True`. Row criteria: `median_ratio_vs_full < 1`, `ci_upper_vs_full < 1`. The back-face arm, the net GPU ratio without the pick, each mesh's figures and idea 89's hole shares are reported, never gated.

Caveat: idea 96's GPU figures (net / full GPU 0.40-0.55 per tier) were seen before this gate.

## 3. Inputs (fixed before any run)

Idea 96's finished runs (full and quick): its state.json, every run_draw.csv and run_upload.csv, and through idea 96's pins idea 95's state and masks, all pinned by sha256 in `configs/pick_cost.json`. Nothing is re-drawn on the GPU.

## 4. Recipe (fixed before any run)

- **Tool:** `build-variants/x97/bin/nosp_x97_pick_cost.exe`, built from `cpp/` (idea 92's tool, copied, with the GPU timer query replaced by a CPU timing; idea 79's bucket sources compiled by path). For each view idea 96 drew and each arm (full, full_b, back-face, one net arm per seed), one pick is: read the camera position (volatile), `FindEntry`, resolve the arm's kept mesh for that entry, bind and unbind its vertex array. A sample is the steady_clock time of 512 picks divided by 512; 5 warm-up and 20 timed rounds per view, the per-view value is the median; the arms' order follows idea 80's rule (no arm twice in a row), order seed 20261249. Single thread, in a hidden GL window on the RTX 3080 (the discrete-GPU exports compiled in), on AC power. Every slot is uploaded once.
- **Statistic:** per mesh and seed, sum over views (per direction) of pick + idea 96's net GPU ns per draw, over the sum of idea 96's full GPU ns per draw; worst seed per mesh; median over the tier's meshes; idea 93's pooled_core joint CI over the 36 shared cap direction ids. A/A: (full_b GPU + full_b pick) / (full GPU + full pick), per tier.
- **Run:** through `playgroundun_measured.bat`, after the GPU-aware watcher. Quick: idea 96's quick pair, one seed, 3 rounds, never a verdict.

## 5. Limits

- The pick and the draw are added as if they never overlap (conservative); a real frame overlaps CPU and GPU work.
- The full mesh pays no pick or bind in the gate's denominator (conservative).
- The GPU rows come from idea 96's run, timed earlier the same day; only the pick is fresh.
- Built by the main session itself except the C++ tool's edit (a haiku worker); the flow's reuse of idea 96 is tightly coupled, so the main session wrote it.

## 6. Execution log

2026-11-13: built; the tool builds clean and its self-check passes.
