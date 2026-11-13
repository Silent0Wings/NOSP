# Plan: idea 95's size tiers with every merged mesh drawn (idea 96)

**Plan Status:** built 2026-11-13, run started the same day (owner round 48: build and run). Backlog: `occlusion-size-tiers-all-meshes`. Folder: `playground/96_occlusion_size_tiers_all_meshes/`.

**Source:** owner round 48 (multiple choice).

## 1. Why

Idea 95 ended BLOCKED: idea 89's back-face hole rule (holes above 0.1 % on a view) demoted 2 of its 9 merged meshes, so two tiers had 2 of 3 meshes and nothing was drawn. The owner had said in round 45 that holes are normal for an approximation; the rule should not have been kept. Idea 95's training finished for all 9 meshes, so this idea draws all 9 with idea 95's masks and the same recipe.

## 2. Gate (declared before any code or run)

Declared by the owner on 2026-11-13 (round 48, multiple choice: "No hole rule"), before any code or run of this idea. The sentence is idea 95's with the hole demotion removed, read by the main session. [ambigious] [need revision]

for every size tier of idea 95 (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on all 3 of idea 95's merged meshes per tier with idea 95's trained masks, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of idea 89's network arm / that of its exact back-face arm, the median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed back to back. Per tier, a pooled A/A control (the median over the tier's meshes of two separate uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 drawn meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Every merged mesh with a closed share of at least 50 % is drawn; idea 89's back-face hole demotion is not applied, hole shares are reported only.

GateSpec: `every` `tier` (3 units: T100k, T250k, T500k), `model_scored=True`. Row criteria: `median_ratio_vs_backface < 1`, `ci_upper_vs_backface < 1`. Each mesh's figures, idea 89's hole shares and the kept-triangle counts are reported, never gated.

Caveat: idea 95's counted-cost summary (network / exact back-face 0.975-0.992 on 7 meshes, CPU, reported only) and idea 93's per-mesh figures were seen before this gate.

## 3. Meshes and masks (fixed before any run)

Idea 95's 9 merged meshes, datasets, poses and trained masks (3 seeds each), read from its finished full run (`playground/_output/95_occlusion_mesh_size_tiers/full/`, state.json and all 27 masks pinned by sha256); the quick run reads idea 95's quick run the same way. Nothing is re-merged, re-measured or re-trained.

## 4. Recipe (fixed before any run)

Idea 95's flow loaded by path (never edited), with its configs/size_tiers.json unchanged: idea 93's `tool` stage, idea 95's `check`, idea 92's `draw` (N = 512, 5 warm-up and 20 timed rounds, 3 seeds, order seed 20261246, RTX 3080, AC power), idea 95's `score` (per tier, idea 93's pooled_core, the 6 GB VRAM check) and `summary` with this gate. Own stages: `source` (pins and idea 95's outputs) and `inputs` (idea 95's without the demotion). Through `playgroundun_measured.bat`. Quick mode: idea 95's quick pair, one seed, 3 rounds, never a verdict.

## 5. Limits

- As idea 95: merged meshes are scenes of separate objects on a grid; one laptop GPU (RTX 3080 Laptop, 8 GB).
- The masks were trained once by idea 95; no new training seeds.

## 6. Execution log

2026-11-13: built (main session), tests pass; run started (owner round 48).
