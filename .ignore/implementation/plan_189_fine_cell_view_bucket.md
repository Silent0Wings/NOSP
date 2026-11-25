# Plan: idea 189, idea 37 with finer direction cells and SAH as a fallback

Status: PLAN, 2026-11-25. **OWNER'S CHOICE (multiple choice, 2026-11-25): stop rule (fresh-ray gain at least 5 % on 2 of 3 meshes, half-gain angle at least 5 degrees) then gate B: counted screen, verdict on CPU trace time with lookup and an A/A control.** (The line that follows was written before that choice.) Folder `playground/189_fine_cell_view_bucket/`. Gate and stop rule NOT decided: they wait for
the owner's multiple choice. Nothing built, nothing run. The gain-against-angle figures are read-only arithmetic on 37's
`view_table.csv` and `bucket.json`.

## 1. What 37 did and why it failed

- **Design:** one bucket per mesh holds 12 trees, one per dodecahedron face normal. Each instance picks the nearest normal
  (`cpp/src/VariantSelector.cpp:11-21`). Each tree is the winner of a 72-candidate search from idea 34.
- **Result:** full run FAIL 0/6. Pooled, the pick cost 2.60 % more ray work than static SAH (the gate needed 5 % less).
- **Per scene, against SAH:** bunny +6.12 %, high_depth_complexity -1.55 % and -1.61 %, curved_torus +2.12 % and +1.90 %.

Why, in the code:

1. **Build, select and score used the same rays** (`BucketBuilder.cpp:102`, `:108`, `:114`; `DsbCollect.hpp:140`).
2. **The rays never vary:** jitter seed 0 everywhere (`ViewWorkload.cpp:61`, `pivb_bench.cpp:267`).
3. **The "gain at normal" is in-sample** (`BucketBuilder.cpp:192`): 13.67 % (bunny), 7.72 % (high_depth_complexity) and
   8.09 % (curved_torus) are training numbers.
4. **Winners lean fully on those rays:** 9 of 12 bunny winners use alpha 1.0.
5. **Selection ignores cull cost** (`DsbCollect.hpp:140`).
6. **The selection rule is not the problem:** the four selection arms are within 0.4 % of each other.

Gain at a tree's own direction, then off it:

| mesh | at normal (in-sample) | 0-10 deg off | 10-20 deg | 20-30 deg | 30-40 deg | directions where any of 12 beats SAH |
|---|---:|---:|---:|---:|---:|---:|
| bunny | +13.7 % | -5.9 % | -8.4 % | -10.4 % | -12.2 % | 3 / 256 |
| high_depth_complexity | +7.7 % | +6.0 % | +5.7 % | +5.2 % | +4.1 % | 256 / 256 |
| curved_torus | +8.1 % | +2.3 % | -0.6 % | -3.4 % | -4.6 % | 157 / 256 |

On bunny the gain drops by about 20 points within 10 degrees. That is either overfit to the exact build rays or a very
narrow real effect; 37's data cannot tell which. Stage 0 must.

## 2. Where the backlog brief and the code disagree

- **SAH is already a candidate in 37** (`run_flow.py:62`; `DsbCollect.hpp:114-115`). It never wins because selection is on
  the build rays. The fix is separate selection rays, not adding SAH.
- **"Can never do worse than SAH by choice" holds only on the selection rays.** The gate must not treat it as a guarantee.
- **Finer cells alone may not help bunny.** If stage 0 shows overfit, the cure is more and varied build rays first.
- **37's review note misreads bunny.** Its ceiling is -9.0 %: the variants are worse than SAH, not "no view dependence".
- **37's tools cannot be called for this:** twelve is a compile-time array size (`SharedBucket.hpp:28-29`) and `pivb_build`
  has no jitter flag. Stage 0 already needs a new tool.
- **Idea 181 overlaps:** its held-out ceiling check gave +3.7 % at 26 regions and +5.6 % at 62 on bunny, and stopped
  early. Different builder, same question, so the prior for 189 is weak.
- 37's verdict is provisional: the owner never confirmed its gate.

## 3. Stage 0: fresh-ray check, with its own stop rule

New tool `nosp_x189_cells` in `build-variants/x189/`, mode `--stage0`. Meshes: 37's three.

- **Fidelity:** rebuild 37's 12 winners with seed 0; candidate ids and scores must equal 37's `bucket.json` exactly.
- **Three disjoint ray sets** per direction, by jitter seed: build A, select B, score C. Equal seeds are refused.
- **Measure 1:** 37's trees as built, scored on C at their own normal (8 fresh seeds, grids 32 and 48).
- **Measure 2:** honest rebuild: build on A, pick among 72 candidates plus SAH on B, score on C.
- **Measure 3:** gain against offset angle (2, 5, 10, 20 degrees, 6 azimuths), on C. Gives the half-gain angle, which sets
  the cell count.
- **Proposed stop rule (owner picks the number):** continue only if measure 2 is at least 5 % on at least 2 of 3 meshes
  and the half-gain angle is at least 5 degrees. Otherwise stop, record, no redesign.
- **Time:** tool compile about 5 min; run about 2 min. Timeout 15 min.

## 4. What the redesign changes

- **Cells:** icosphere vertices, 42 and 162 (`include/nosp/math/Icosphere.hpp`, called). The count is chosen on B, never on C.
- **Build rays:** several jitter seeds and a small angular spread inside the cell.
- **Fallback:** SAH is a candidate per cell, chosen on B. Cells that pick SAH share one tree.
- **Cull cost:** a candidate is rejected if its cull cost on B is more than 1 % above SAH.
- **Runtime:** nearest cell by dot products with hysteresis. No network, so no inference; lookup time is counted.

## 5. Stages

| # | Stage | Estimate | Timeout |
|---|---|---:|---:|
| 0 | fresh-ray check | 7 min | 15 min |
| 1 | build cells per mesh, n = 12, 42, 162 | 10 min on 37's meshes; about 1 h per 100k-triangle mesh | 30 min per mesh; larger meshes need the owner's yes |
| 2 | select on B, score on C over 256 held-out directions | 5 min | 15 min |
| 3 | instanced scene bench (37's layouts, new seeds), counted and timed | 15 min | 45 min |
| 4 | gate and report | 1 min | 5 min |

## 6. Arms and baseline

- **B0, baseline:** one static SAH tree, as in 37.
- **B1, control:** the best single direction-blind tree, chosen on B.
- **A12:** 37's design re-measured honestly, no fallback. Reference.
- **A42, A162:** fine cells with fallback. The gated arm is the count chosen on B.
- **A-nofallback:** ablation. **Oracle:** best tree per view on C, a ceiling only.

## 7. Proposed gate (the owner chooses)

- **A, counted only.** On held-out directions and fresh rays, per mesh: the gated arm is at least 5 % below B0 pooled and
  at least 1 % below B1, with no mesh more than 1 % worse than B0 on ray or cull cost. Cheapest. Counted tests are not time.
- **B, counted screen plus time (recommended).** Option A is the early stop. The verdict is CPU trace time on the
  instanced scenes: median ratio to B0 below 1 with its upper end below 1, selection time included, memory at most a
  stated multiple of one tree. Needs a quiet machine, Turbo and an A/A control.
- **C, measurement only.** No verdict; record the gain-against-angle curve and close 37's open question.

## 8. Memory and build cost of finer cells

- Measured in 37: 12 trees are 7.2 times one SAH tree on bunny, 12.9 times on high_depth_complexity, 13.8 on curved_torus.
- Scaled for bunny: 42 cells about 3.8 MB (25 times), 162 about 14.7 MB (98 times). Fallback sharing lowers this; the
  report states cells stored, cells sharing SAH, and bytes.
- Build on bunny: about 1 s per cell; 162 cells about 3 min.
- Lookup: 37 measured 0.016 ms per frame for 256 instances and 12 cells; 162 cells scales to about 0.2 ms.

## 9. Risks and what would make a pass unearned

- Any ray shared between build, select and score, or seed 0 reused anywhere.
- Cell count, grid or alpha tuned on C or on the scored meshes. 37's three meshes are known-result meshes; scoring should
  add at least one unseen mesh (for example `dragon_res4`).
- A pooled pass carried by the 192-triangle mesh. Per-mesh rows required.
- A pass with most cells on fallback. The fallback share is reported.
- A gain that B1 also gets. Counted gain read as a time gain. Parity that checks no hits.
- Scene rays differ from the look-at-centre build rays; 37's bench shows this gap.

## 10. Files for the new folder

- `README.md`, `run_all.bat`
- `configs/cells.json`, `configs/scenes.json`, `configs/gate.yaml` (proposed, unconfirmed)
- `scripts/run_flow.py`, `scripts/stage0_math.py`
- `cpp/CMakeLists.txt`, `cpp/build_tool.bat` (pattern of 75 and 181, into `build-variants/x189`)
- `cpp/src/nosp_x189_cells.cpp`, `x189_cells.hpp`, `x189_rays.hpp`, `x189_two_level.hpp`
- `tests/test_stage0_math.py`, `tests/test_tool.py`

## 11. Tests

- Ray sets A, B and C are disjoint; equal seeds are refused.
- Fidelity: the seed-0 rebuild equals 37's `bucket.json`.
- Fallback invariant: on B, each cell's chosen cost is at most SAH's, exactly.
- Nearest-cell lookup against brute force; hysteresis does not flip inside the band.
- Brute-force parity for every stored tree, with hits counted.
- Determinism: two runs give byte-equal tables.
- Stop-rule and gate math on hand-made tables.
- Memory: shared SAH cells are counted once.
