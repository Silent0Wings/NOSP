# Plan: idea 232, exact splat cell frustum culling and a per-view stop level

Owner's picks by multiple choice, 2026-11-29 (decision 400), after Idea 230's full run.
Folder: `playground/232_splat_frustum_cells_view_stop`.
Todo and queue id: `idea-232-splat-frustum-cells-view-stop`.
This build covers files, small tests, and one quick wiring run. No full run without the owner's OK.
Winner 220, Idea 219, Idea 230, Idea 231, and `playground/_shared` are never edited. They are read by path and pinned.

## 1. Why this variant exists (from Idea 230's full run)

Idea 230 (`230_splat_cells_view_stop`) ended `FAIL 3/4` (exit 4) because on `garden` 1 of 96 judged views (view 5008)
dropped to 27.18 dB (< 30 dB) when its sparse cache mask (`zone_ring: 0`, 58 entries, 3 train views in that bin)
dropped a visible background cell (0.63 % lost region). Meanwhile:
- Per-view stop level alone (`level`) passed 4 of 4 (0.29 % to 2.70 % faster than `const_best`, all 384/384 views >= 30.10 dB).
- Exact cell frustum culling (`frustum_t03`) saved 2 % to 6 % over `base_t03` with zero holes, and Idea 230's cached cell mask added ~0 % speed beyond `frustum_t03` (within 0.4 ms/frame on all 4 scenes).
- `both_model` (cache off, forest mask + level) held 384/384 >= 30.56 dB across all 4 scenes.

Idea 232 drops the risky cached/learned in-frustum cell mask entirely and tests the clean combination directly: **exact 3D cell frustum culling + per-view stop level** (level cache + level tree model fall-back).

## 2. Declaration (fixed before any run)

**Question.** On the four real captured scenes (512 x 512 one-thread CPU reference splat renderer), when whole 3D cells are culled only by the exact box test against the view frustum and the pixel stop level is chosen per view from a zone cache with a tree model fall-back, does the combined arm (`frustum_level`) stay faster or equal (within 1.5 %) to the best constant stop level of each scene while keeping every judged view at 30 dB or more?

**Baseline.** `const_best`: the loosest ladder rung (from `[0.03, 0.04, 0.05, 0.065, 0.08, 0.10, 0.15, 0.20]`) that keeps every calibration view at 30.5 dB or more, chosen on calibration views only before any timing, and timed in the same run on the same views. Winner 220's arm (`base_t03`, stop 0.03) is timed and reported, never a criterion.

**Arms (10).**

| arm | tool spec | role |
|---|---|---|
| `full` | `none` | reference picture (stop 0.0001); time reported |
| `base_t03` | `stop:0.03` | reported: winner 220's arm, not a criterion |
| `base_twin` | `stop:0.03` | reported control: winner 220's arm again; time within 1.5 %, picture equal |
| `const_best` | `const` | BASELINE of the gate: best constant stop level of each scene |
| `const_twin` | `const` | control: `const_best` again; time within 1.5 %, picture equal |
| `frustum_t03` | `frustum:0.03` | reported: exact 3D cell frustum culling at fixed stop 0.03 |
| `level` | `level` | JUDGED (reported verdict): per-view stop level from cache/model, no cell culling |
| `frustum_level` | `both` | JUDGED (DECIDES the idea): exact 3D cell frustum culling + per-view stop level |
| `frustum_level_model` | `both_model` | reported: as `frustum_level` with cache switched off (model answers every view) |
| `oracle_frustum_level` | `oracle_both` | reported ceiling: exact cell frustum culling + loosest passing rung per view |

**Gate (owner's pick, decision 400, same bar as decision 397).**
PASS when, on all four real scenes, the deciding arm's (`frustum_level`) median per-view frame time ratio against the best constant stop level of that scene (arm `const_best`) and the upper end of its 95 % range are at or below 1.015 (faster or equal, within the 1.5 % stopwatch tolerance), and every judged view is at 30 dB or more against the full sort, with the cache lookup and the model's inference time counted inside the frame time. The best constant of a scene is the loosest level of the ladder that keeps every calibration view at 30.5 dB or more, chosen on calibration views only before any timing. Winner 220's arm (stop 0.03) is timed and reported, not a criterion. A quality loss down to the floor and a larger memory use do not fail the arm: both are measured and stated. The benefit the idea claims over a constant, adapting to the view and the scene, is counted and stated. Arm `level` is evaluated with the same function and reported with its own pass or fail; arm `frustum_level` decides the idea. Holes (wrongly hidden parts) are reported only, never a criterion, but the 30 dB bar is a criterion.

`GateSpec`: quantifier `every`, unit `scene`, minimum 4 units, criteria `median_ratio_vs_const_ok == 1`, `ci_upper_vs_const_ok == 1`, `all_views_at_level == 1`, rows of arm `frustum_level`.

**Validity lines.**
1. Scene files match winner 220's pins; `nosp_x230_splat_cells.exe` matches its pinned sha256; parent scripts (`cells_core.py`, `tree_flat.py`) match their pinned sha256s; decode hashes match ideas 219 and 220.
2. Views: fresh seeds (`23201` to `23207`) and ID bases (`9000, 11000, 50000, 60000`), `max_boxes = 3`, minimum 2.0 degrees separation from ideas 219 and 220 and between sets.
3. Reorder check >= 60 dB; engine parity on `full` == 1.
4. `base_twin == base_t03` and `const_twin == const_best` on picture and within 1.5 % on time; `const_best` >= 30 dB on every judged view (else INCOMPLETE).
5. All-1s mask policy verified: every cache entry mask and the single RF leaf mask have all `C` cell bits set (`both_extra = 0`, `mask_model = 0`), so `frustum_level` never skips any cell inside the view frustum. `frustum_level` PSNR equals `level` PSNR on every calib and judged view, and `oracle_frustum_level` at rung 0 equals `frustum_t03`.
6. Mathematical stop-level PSNR floor (`-20 log10(level)`) verified on every non-reference arm (valid for all arms since no in-frustum splat is dropped).
7. Turbo power plan before and after each timed stage.
8. C++ level scorer agrees with flat reference within 0.0001; both `level_rf` and `level_gbt` fitted in the pinned tabular venv (`scikit-learn 1.6.1`, `lightgbm 4.6.0`).

## 3. Implementation & Tool Reuse

- Reuses `build-variants/x230/bin/nosp_x230_splat_cells.exe` read-only (pinned sha256 `d3b582506ac7c836115caffa3627430a48420c064027dab8ee06c53524a99115`, which already includes the `20 * o.count` view-candidate fix).
- `x230::DecidePolicy` computes `out.keep[w] = mask[w] & inFr[w]`. By writing all-1s cell masks (`0..C-1`) into every cache entry and into a trivial 1-tree, 1-leaf RF mask (plus 1-leaf dummy GBT and `both_extra = 0`), `both` executes exact frustum culling (`inFr`) + cached/predicted per-view stop level with zero risk of masking out needed in-frustum cells.
- `fit_level_trees.py` fits only `level_rf` and `level_gbt` (no mask RF/GBT, no `--truth-cellfeat 1` overhead), making policy fitting fast (~1 s per scene) and keeping the policy file lean (~0.8 MB).
- `pick_level_cache` selects `zone_ring` in `[0, 1]` and `cache_extra_rungs` in `[0, 1, 2, 3]` on hitting calib views (requiring clean calibration first, then higher hit rate, then looser mean rung, favoring `zone_ring: 1` on ties).

## 4. Stages & Estimates

- `source` (60 s / 120 s), `views` (960 s / 1920 s), `truth_<scene>` x4 (480, 480, 891, 617 s), `policy_<scene>` x4 (450, 450, 900, 650 s), `quality_<scene>` x4 (660, 733, 1320, 880 s), `time_<scene>` x4 (670, 670, 1340, 940 s), `summary` (60 s / 120 s).
- Sum of full-run stage estimates: ~10,581 s (~2.94 hours). Each timeout is twice the estimate.

## 5. Limits

- One CPU thread, reference renderer; orbit views only (three distance bands looking at the scene centre).
- No flicker test between frames; cache covers orbit zones only; one colour per splat.
- No GPU or multi-thread renderer; nothing trains on a GPU; level trees are fitted on the CPU.
