# Plan: the occlusion mesh on one real model (idea 98)

**Plan Status:** DONE 2026-11-13: PASS (owner round 49). Backlog: `occlusion-real-model`. Folder: `playground/98_occlusion_real_model/`.

**Source:** owner round 49 (the goal of 2026-11-13).

## 1. Why

Idea 96's meshes are scenes of separate objects set on a grid. This idea asks idea 96's question on one real single model of 200k to 300k triangles.

## 2. Gate (declared before any code or run)

Declared by the owner in the goal of 2026-11-13 (round 49 item 3), before any code or run of this idea. The sentence below is the owner's gate with the main session's readings (round 49 items 4 and 6). [ambigious] [need revision]

for the one real model (a single Objaverse 1.0 object, CC0 or CC-BY, 200k to 300k triangles, closed share at least 50 % by idea 79's topology, the first such in the order of seed 20261249, named with its sha256 in the plan), with idea 95's recipe (idea 85's datagen, idea 79's labels, training and masks, 3 seeds) and idea 96's draw, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking the worst of 3 seeds: GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of idea 89's network arm / that of its exact back-face arm, summed over the views, < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109) < 1, with two draws of one mesh never timed back to back. Its A/A control (two separate uploads of the full mesh, the same statistic) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED; if no model fits, BLOCKED. Holes are reported only, never a demotion.

GateSpec: `every` `model` (1 unit), `model_scored=True`. Row criteria: `ratio_vs_backface < 1`, `ci_upper_vs_backface < 1`. Net / full, each seed's figures, idea 89's hole share and the kept-triangle counts are reported, never gated.

Caveat: idea 96's figures (31-34 % faster at 250k-500k triangles on merged scenes) were seen before this gate.

## 3. The model (fixed before any run)

Chosen 2026-11-13 by `scripts/select_model.py` before any run (record: `configs/model_selection.json`): the first candidate of seed 20261249's order, Objaverse 1.0 uid `1ff792eefa5a4658ade10af2a0ec07a5`, "Scan 2022-06-06T14:05:59.237Z" by Dicci (https://sketchfab.com/3d-models/1ff792eefa5a4658ade10af2a0ec07a5), licence CC-BY (by), 290476 triangles, closed share 1.0000 by idea 79's topology (290476 closed triangles). File `external/downloads/objaverse_98/meshes/single_1ff792eefa5a4658ade10af2a0ec07a5.obj`, sha256 `057ff25d505a6b7c8c61fa2134c9054ed1cb107252124548394d84e2b59f247f` (GLB sha256 `42b1ac79ee93647f22735649fc379443e7b18c780d7d9d832afa50a17f732c9e`). 22 candidates were listed from 2 metadata shards; 1 was fetched. Credit: `external/downloads/objaverse_98/ATTRIBUTION.md`.

## 4. Recipe (fixed before any run)

Idea 95's flow loaded by path (never edited), with its configs/size_tiers.json unchanged, on the one model: idea 79's pins and tool, idea 93's draw tool check, idea 85's datagen (cached per file), idea 89's sources, idea 79's prepare, labels, precheck, train (3 seeds), measure, score and summary (reported), idea 95's closure, check stages, idea 92's draw (N = 512, 5 warm-up and 20 timed rounds, order seed 20261249). Own stages: `model` (the pins and the file), `inputs` (without idea 89's demotion or idea 95's 3-per-tier rule), `score` (idea 92's per-mesh statistic and A/A) and `summary`. Through `playground
un_measured.bat`. Quick mode: the same model (its datagen is cached for the full run), one seed, idea 79's quick steps, 3 rounds, never a verdict.

Rules inherited and kept, dropped: owner_decisions.md round 49 item 4.

## 5. Limits

- One model, one laptop GPU (RTX 3080 Laptop, 8 GB).
- The model is picked by tag and triangle count; a tag is not proof that it is one object.

## 6. Execution log

2026-11-13: built by the main session (the flow reuses idea 95's stages closely, so no worker wrote it).
