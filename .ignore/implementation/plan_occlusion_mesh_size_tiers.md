# Plan: the occlusion mesh across mesh sizes (idea 95)

**Plan Status:** DONE 2026-11-13: BLOCKED (2 of 9 merged meshes demoted for back-face holes; T250k and T500k short). Built only, not run (standing rule); the run is `run-occlusion-mesh-size-tiers`.

**Source:** owner round 46 (multiple choice). Backlog: `occlusion-mesh-size-tiers`. Folder: `playground/95_occlusion_mesh_size_tiers/`.

## 1. Why

Ideas 89 to 94 used 35 meshes of 192 to 86k triangles, half of them under 9k. Idea 93's pooled median (about 2 % faster than exact back-face culling) is pulled down by the many tiny meshes; on its 10 largest meshes the gain was 6 % to 85 %. This idea asks whether the gain holds, per size tier, on meshes of about 100k, 250k and 500k triangles.

## 2. Gate (declared before any code or run)

Declared by the owner on 2026-11-12 (round 46, multiple choice), before any code or run of this idea. Tier edges and counts read by the main session from the owner's choices. [ambigious] [need revision]

for every size tier (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on 3 merged meshes per tier, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of idea 89's network arm / that of its exact back-face arm, the median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed back to back. Per tier, a pooled A/A control (the median over the tier's meshes of two separate uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 drawn meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. A merged mesh is drawn only when idea 89's rules keep it (closed share at least 50 %, not demoted for back-face holes).

GateSpec: `every` `tier` (3 units: T100k, T250k, T500k), `model_scored=True`. Row criteria: `median_ratio_vs_backface < 1`, `ci_upper_vs_backface < 1`. Each mesh's own figures, idea 89's hole shares and the kept-triangle counts are reported, never gated.

Caveat: idea 93's per-mesh figures on its 10 largest meshes were seen before this gate.

## 3. Meshes (fixed before any run)

- **Members:** the Objaverse meshes of idea 89 that it gated and did not demote, read from idea 89's full-run state.json, with their .obj files under `external/downloads/objaverse/meshes/`.
- **Merging:** each merged mesh is a fixed list of members (repeats allowed, as separate copies), each translated onto a grid cell so that no two bounding boxes overlap (gap: 10 % of the largest member's extent), scaled to a unit size first, written as one .obj with no shared vertices between members. The member lists come from a fixed seed (20261246), drawn so that each mesh's triangle count falls inside its tier and its summed closed triangles (idea 89's topology.json) are at least 50 % of the total. The merged files, their sha256 and member lists are written by the `merge` stage and pinned.
- **Left out (owner round 46 item 4):** Crytek Sponza (closed share 0.11, so idea 89 builds no mask for it) and Rungholt (over 20 GB of GPU memory at the draw, about 17 hours of datagen).

## 4. Recipe (fixed before any run)

The stages of other ideas, called by path, never copied or edited:
1. `merge` (own): the merged .obj files.
2. Idea 85's `measure_stage` (datagen, poses, idea 75's cost matrix), rebound to the merged meshes.
3. Idea 89's `sources_stage` and idea 79's `pins` to `summary` stages, rebound to the merged meshes (own mesh-source module, as idea 89's `closed_source.py`).
4. Idea 92's `draw_stage`, rebound (its `CFG`, `MS`, `PANEL`, `IDEA79_ROOT`, `TOOL`), with own `inputs` and `check` stages that read this run's earlier outputs.
5. Own `score` and `summary`: idea 93's `pooled_core` functions, per tier.

Idea 92's recipe for the draw: N = 512, 5 warm-up and 20 timed rounds, 3 seeds (1337, 2024, 7), order seed 20261246, RTX 3080, AC power, through `playground\run_measured.bat`.

Quick mode: one small merged mesh (2 members), one seed, few rounds, never a verdict.

## 5. Limits

- Merged meshes are scenes of separate objects on a grid, not single large models.
- The datagen takes about 10 ms per triangle: about 7 hours for the 9 meshes. It is cached per mesh, so the run can be done in pieces.
- One laptop GPU (RTX 3080 Laptop, 8 GB); kept meshes stay in VRAM (about 1.5 to 3.5 GB at 600k triangles), which is why the top tier is 500k (owner round 46 item 5).
- Idea 79's precheck ends the whole run when a gated mesh fails it (idea 79's own rule).

## 6. Execution log

2026-11-13, full run 2 (the one re-run; hardware record VALID): **BLOCKED** (INCOMPLETE at `inputs`). Labels, precheck, training (about 21 min) and measure passed; idea 79's counted-cost summary (reported only) passes on all 7 kept meshes, network / exact back-face 0.975-0.992. Idea 89's rule demoted T250k_1 and T500k_3 (exact back-face arm holes 0.38-0.40 %, above 0.1 %), so T250k and T500k have 2 of 3 meshes; nothing was drawn on the GPU. Owner round 47.

2026-11-12, full run 1 (owner round 47 goal): datagen of all 9 merged meshes done (about 6 h, cached), then INCOMPLETE at `closure`: idea 79's closed triangles differ from the members' sum by -0.9 % to +4.2 % (grid rounding welds or splits a few vertices). All 9 stay gated by idea 89's rule (closed share 0.72-0.93). Fix inside idea 95: `closure` now reports the difference and stops only when a mesh is no longer gated; the mesh files and pins are unchanged. Re-run (the one allowed) started; it passed `closure` with all 9 gated.

2026-11-12: built (code written by an agent, checked and fixed by the main session), not run (standing build-only rule; the run is `run-occlusion-mesh-size-tiers`). 20 unit tests pass; `--list` and `--describe-gate` work. The 9 merged meshes were built once outside the pipeline for their pins (45 s, nothing measured): T100k 86k-120k, T250k 202k-211k, T500k 402k-440k triangles, closed share 0.72-0.94, member counts equal idea 89's. An independent read-only audit found no S0; fixed: one S1 (idea 92's tool keeps kept meshes resident with no out-of-memory check: the score stage now adds up resident triangles at 84 bytes each and ends INCOMPLETE above 6 GB) and S2s (a `closure` stage after `prepare` compares idea 79's closed triangles with the members' sum; the merger trims lines and rejects short `v` lines; README notes on `--only` and the pins). Not done: one `--only merge` inside the pipeline before the measured run (the audit's S2; it is the first stage of the run anyway).

2026-11-12: gate declared by the owner (round 46); tiers scaled to 100k, 250k and 500k for the laptop's 8 GB GPU (item 5).
