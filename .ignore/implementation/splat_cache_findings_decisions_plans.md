# Splat line (ideas 230 and 231): findings, decisions and plans

Written 2026-11-29 on the owner's request ("cache findings, decisions and plans as md files"). Kept current by the
main session. Ideas 230 (FAIL 3/4), 232 (PASS 4/4), and 231 (PASS 4/4) all have recorded full-run verdicts (2026-11-30).

## 1. Findings

### 1.1 From the record, before any build
| Finding | Number | Source |
|---|---|---|
| Winner 220: stopping a pixel at 97 % opaque against the full sort | 25.46 % to 32.25 % faster on four real scenes, every judged view at 35 dB or more | `playground/220_opacity_stop_real_scenes/README.md` |
| Everything before the blend (view test, projection, sort) at stop 0.03 | 12.0 % (bonsai), 13.4 % (truck), 16.5 % (garden), 17.2 % (stump) of the frame | 220's recorded time breakdown, read by the planner of 230 |
| Splats outside the view | 61 % to 85 % | same |
| Learned per-view DEPTH cutoffs (ideas 33, 185, 193, 202) | never beat a constant; counted, never timed | catalog entries of those ideas |
| A learned per-view STOP LEVEL | never tried before idea 230 | catalog |
| A 3D partition of the splats | never tried before idea 230; the renderer only bins splats by screen tile | code of ideas 219 and 220 |
| Renderer | one-thread CPU reference renderer of idea 219, 512 by 512; nothing timed on a GPU renderer | 220's "not verified" list |

What follows from them:
- Cell skipping can save at most the 12 to 17 % that comes before the blend. Expected 3 to 8 %, most of it from a
  plain exact view test that needs no cache and no model.
- The stop level works on the blend, which is the large part of the frame. It is the main lever.
- On a GPU renderer the sort is a larger share, so the cells would likely count for more. Not measured.

### 1.2 From idea 230's quick wiring run (2026-11-29; ONE trimmed scene, SIX views; wiring only, not a result)
| Arm | What it is | Against winner 220's arm |
|---|---|---|
| frustum_t03 | cells skipped by the exact view test only | 0.87 % faster |
| cells | cache or model mask AND the exact view test | 1.78 % faster |
| level | per-view stop level | 6.74 % faster |
| both | cells and level | 7.12 % faster |
| both_model | models only, no cache | 7.19 % faster |
| oracle_both | the best possible per-view answer | 12.67 % faster |
| base_twin | the baseline run twice (noise) | 0.72 % |

- Time by part on that scene: blend about 80 %, projection and emit about 11 %, sort about 5 %, view test about 3 %,
  the decision (key, lookup, models) 0.01 %.
- Inference per call on the CPU, median: cell view test 2.2 microseconds, forest mask 0.4, boosted-tree mask 47.2.
- The cache stored NO entry in the quick run (24 training views are too few for its minimum-views rule), so the
  hit share was 0 %. The cache itself is untested until a full run. Idea 231's quick run must show hits above 0 %.
- The six tree models fitted and each matches its flat file (largest difference 0.00000025); the C++ scorer equals
  the Python reference on keys, level and forest bits.
- Source: `playground/_output/230_splat_cells_view_stop/quick/reports/summary.md`; review sheet read
  (`.../quick/11_quality_bonsai/review_bonsai_trimmed.png`: full picture, arm, difference almost black).

### 1.3 Build lessons (for the next build)
- Eight workers with disjoint files met five faults where two files touch: a view guard I specified badly, a folder
  the flow did not create, and three naming mismatches (job keys, array names, dict keys). So in a plan, every key,
  array name, dtype, CSV column and struct field that crosses two files must be written out in full.
- Source-text tests that demand an exact spelling break on harmless differences; test for the meaning.

## 2. Decisions (owner's, with the item number in `.ignore/owner_decisions.md`)

| Item | Decision |
|---|---|
| 392 | Idea 230 declared: 3D cells over the splats, per-view cached answer with a small model as fall-back, cells to skip and stop level. Three judged arms (cells, level, both). Build and small tests only. |
| 393 | 230: build it and show the split (arm cells = mask AND exact view test; a reported arm with the plain view test alone). In-between stop levels allowed. Both extra reported arms stay (model alone, best possible answer). |
| 394 | Idea 231 declared, the owner's own proposal: opacity model, culling model over the cells with NO exact view test, onion cache in front of both. Trees first, plus one small network arm. |
| 395 | Looser gate for 230 and 231, before any full run: "if it is fast but lose quality -> win; if it is more memory but fast -> win". Floor: worst judged view at 30 dB or more (was 35). Quality lost and memory used are measured and stated. |
| (chat, 2026-11-29) | 231 uses ONE multi-dimensional onion cache: one key, one lookup, the entry holds the cell mask and the stop threshold. Owner: "yes". |
| (chat, 2026-11-29) | Two separate models (stop threshold per view; cell mask), one shared cache. The small network arm is one network with two outputs. |

The gate BEFORE decision 397 (superseded; the gate in force is in section 7):
> PASS when, on all four real scenes, the arm's median per-view frame time ratio against winner 220's arm (stop 0.03)
> and the upper end of its 95 % range are below 1, and every judged view is at 30 dB or more against the full sort,
> with the cache lookup and the model's inference time counted inside the frame time. A quality loss down to that
> floor and a larger memory use do not fail the arm: both are measured and stated.

Stop levels (eight): 0.03, 0.04, 0.05, 0.065, 0.08, 0.10, 0.15, 0.20. Winner 220 and its record are unchanged.

## 3. The single onion cache of idea 231 (design agreed with the owner)

| Part | What it is |
|---|---|
| Spatial partition | The splats in 4096 3D cells (balanced split by splat count), each cell one continuous block in memory. |
| Key (the dimensions) | Camera direction round the scene (two angles), camera distance, where the camera looks. Binned into zones. |
| Entry | The on/off mask over the 4096 cells (512 bytes) and the stop threshold of the zone. One lookup gives both. |
| Layer 0 | The camera's own zone: the stored answer. |
| Layer 1 | The ring of neighbouring zones, merged: more cells kept, a tighter threshold. |
| Layer 2 | A coarse whole-scene answer that is always safe. |
| Lookup | The innermost layer that has an entry. |
| Culling model | Predicts the cell mask on a miss. No exact view test behind it (the difference from 230). |
| Opacity model | Predicts the stop threshold on the same miss. |
| Write-back | A model answer is stored as a new entry, so the zone is a hit next time. |
| Timing | Two readings: cold cache (models used) and warm cache (hits only). |

Open points of the design:
- The threshold may change faster with the view than the mask. With one zone size the entry keeps the safest
  threshold of the zone; if that costs much, the threshold gets finer bins inside the same entry.
- With no exact view test the outer layers are the safety margin. How wide they must be to hold 30 dB on every view
  decides whether time is still saved.

## 4. Plans

| Plan | File | State |
|---|---|---|
| Idea 230 build | `.ignore/implementation/plan_230_splat_cells_view_stop.md` | built; written for the first gate (35 dB, seven levels); the config, flow, tests and README carry the gate in force |
| Idea 231 build | `.ignore/implementation/plan_231_splat_single_onion_cache.md` | being written |

Next steps, in order (the same ids are in `.ignore/todo/queue.md` and `todo.md`):
1. `idea-230-quick-rerun`: small tests and the quick wiring run again after the gate change.
2. `idea-231-build`: review the plan, workers, build, small tests, quick wiring run with cache hits above 0 %.
3. `idea-230-full-run`, then `idea-231-full-run`: timed, about 3 hours each, Turbo. Both wait for the owner's OK.
4. `idea-230-231-catalog`, then `idea-230-231-follow-ups` after each verdict (book, diagram, site page, app entry if
   it wins).

## 5. Not verified
- Any speed or quality number of 230 or 231 on the four real scenes (no full run).
- The cache: hit rate, memory, how wide the margins must be.
- A GPU renderer, a multi-thread CPU renderer, views from inside a scene, flicker between frames.

## 6. Idea 231 built (2026-11-29, evening): quick wiring run (ONE trimmed scene, SIX views; wiring only, not a result)

Tool compiles, 82 small tests pass, the quick run goes through all 19 stages. Decision 396 is in force (second
baseline: the constant stop 0.05; warm cache gated; cells that add very little may be hidden; models first on a miss).

| Arm | Against winner 220's arm | Against the constant 0.05 | Worst view |
|---|---|---|---|
| const_t05 (second baseline) | 1.8 % faster | - | 44.4 dB |
| both (idea 230's arm, re-timed) | 8.2 % faster | 6.2 % faster | 34.2 dB |
| onion (judged, warm) | 8.0 % faster | 6.3 % faster | 34.2 dB |
| onion_cold | 10.3 % faster | 8.6 % faster | 34.2 dB |
| onion_net (network as fall-back) | 9.1 % faster | 7.4 % faster | 34.3 dB |

- Twins (the same arm run twice): 0.3 % and 0.2 % apart, so differences of 1 to 2 % between arms mean nothing here.
  The cold reading being "faster" than the warm one is such a difference.
- The cache was exercised this time: on the three timed views, two hit layer 0 and one hit layer 1 (hit share 100 %);
  in the quality pass one view read back an entry that a model answer had written. A write-back followed by a second
  visit inside the timed views was not seen (no timed view was a miss).
- Memory on the trimmed scene: 1.2 MB in all (cache table 0.54, idea 230's policy 0.42, tree models 0.11, cache file
  0.09, network 0.05, cells 0.02).
- Inference on the CPU, median per call: cache lookup under 0.01 microseconds, forest zone answer 8.9, boosted-tree
  zone answer 855, network zone answer 74, one network forward 3.8.
- contrib_eps chosen 0.02: at most 1 cell with a small contribution hidden per view (largest hidden contribution 0.0074).
- Review sheet read: the arms draw the bonsai like the full picture; the difference image marks small spots in the
  blossoms on one view (the stated quality loss; worst view 34.2 dB against 49.1 dB for winner 220's arm).
- Build: compiled at the first try; eight wiring faults fixed after it (a score file the tool did not write, the cache
  file header read with the wrong length, two missing arguments, a tie in a cross-check, file sizes passed as paths,
  two checks that did not know the quality-only arms, a quick check on write-back that was too narrow).
- Source: `playground/_output/231_splat_single_onion_cache/quick/reports/summary.md`.

## 7. Decisions 396 to 399 and the gate in force (2026-11-29, late evening)

| Item | Decision (owner's, in `.ignore/owner_decisions.md`) |
|---|---|
| 396 | Idea 231, picks on its plan: warm cache reading is the gated one, cold reported; cells that add very little may be hidden too (threshold chosen on calibration views only); on a miss the two models answer first and write back, the always-safe layer is the last resort. Its "constant 0.05 as second baseline" is replaced by decision 397. |
| 397 | Gate of 230 and 231 changed before any full run. Owner: "it doesn't need to beat 220, because 220 can't adapt to different scene while the new idea is capable of learning and adapting to views and configuration". Pick: FASTER OR EQUAL TO THE BEST CONSTANT. Winner 220's arm is timed and reported, not a criterion. |
| 398 | Withdrawn (see 399): a free-roaming camera test for 231. |
| 399 | Owner's correction: "by free view i meant center view but new random ones". The judged and timed views of 230 and 231 already are new seeded views that look at the scene centre, at least 2 degrees from every view the cache and models saw. Nothing is added. |
| (chat) | Winner 220 is one fixed number (stop at 97 % opaque): no model, no cache, no partition. Confirmed to the owner. |
| (chat) | The owner said "sure" to the timed full run of idea 230; it starts once the gate of 397 is in the flow and the quick run has gone through again. |

The goal of the line, in the owner's words: "optimisation of spatial partition in spatial splat + caching for free
view + inferred culling + inferred opacity threshold" (free view = new centre-looking views, decision 399).

The gate in force (full text: `.ignore/implementation/splat_gate_397.md`):
> PASS when, on all four real scenes, the judged arm's median per-view frame time ratio against the best constant stop
> level of that scene (arm const_best) and the upper end of its 95 % range are at or below 1.015 (faster or equal,
> within the 1.5 % stopwatch tolerance), and every judged view is at 30 dB or more against the full sort, with the
> cache lookup and the model's inference time counted inside the frame time.

- The best constant of a scene: the loosest stop level that keeps every calibration view at 30.5 dB or more, chosen on
  calibration views only, before any timing.
- Judged arm: `both` in idea 230; `onion` with a warm cache in idea 231.
- Reported, not criteria: winner 220's arm, the full sort, the cold cache reading, the network arm, the plain cell
  view test, quality given up (worst and median dB beside the baselines), memory in MB.
- The benefit claimed, counted and stated: which stop levels the arm used per view and scene, how often looser or
  tighter than the best constant, views where the constant falls under 30 dB while the arm holds it, and whether the
  four scenes need different constants.
- If the best constant itself falls under 30 dB on a judged view, the run ends INCOMPLETE for the owner to decide.

State of the work:
| Idea | Built | Gate of 397 in the flow | Quick run with it | Full run |
|---|---|---|---|---|
| 230 | yes | yes (2026-11-29) | yes (2026-11-29) | FAIL 3/4 (exit 4, 2026-11-30) |
| 231 | yes | yes (2026-11-29) | yes (2026-11-29; fixes `13f815396`, `5ae723a56`) | **PASS 4/4 (exit 0, 2026-11-30)** |
| 232 | yes (2026-11-30) | yes (2026-11-29) | yes (2026-11-30) | **PASS 4/4 (exit 0, 2026-11-30)** |

## 8. Idea 230 full run (2026-11-30): FAIL 3 of 4 (exit 4)

Source: `playground/_output/230_splat_cells_view_stop/full/reports/summary.md` and `verdict.json` (commit `e5213e60b`, Turbo, 512 x 512 one-thread CPU reference renderer). All 8 validity lines `yes`; all 4 review sheets visually confirmed.

| Scene | `const_best` | `both` ratio vs `const_best` (95 % range) | Saving vs `const_best` | `both` >= 30 dB (worst) | `level` verdict (saving, worst dB) | `both_model` >= 30 dB (worst) |
|---|---|---|---|---|---|---|
| bonsai | 0.08 (rung 4) | 0.9603 (0.9547 to 0.9753) | 3.97 % | 96/96 (30.10 dB) | PASS (2.14 %, 30.10 dB) | 96/96 (30.72 dB) |
| truck | 0.05 (rung 2) | 0.9790 (0.9649 to 0.9916) | 2.10 % | 96/96 (32.47 dB) | PASS (2.70 %, 30.52 dB) | 96/96 (32.47 dB) |
| garden | 0.065 (rung 3) | 0.9570 (0.9501 to 0.9601) | 4.30 % | **95/96 (27.18 dB)** | PASS (2.62 %, 30.74 dB) | 96/96 (32.62 dB) |
| stump | 0.10 (rung 5) | 0.9300 (0.9210 to 0.9398) | 7.00 % | 96/96 (30.56 dB) | PASS (0.29 %, 30.56 dB) | 96/96 (30.56 dB) |

- `cells` reported **FAIL 0/4** (-9.69 %, -2.20 %, -4.76 %, -8.10 % vs `const_best` at fixed stop 0.03; 95/96 on `garden`, worst 28.10 dB on view 5008; matches `frustum_t03` vs `base_t03`).
- `garden` view 5008 had a 0.63 % lost region from a cache-mask hole (`cells` 28.10 dB, `both` 27.18 dB), whereas `both_model` (cache off) and `level` (no mask) kept >= 30 dB on all 96/96 views of all 4 scenes.
- Memory (policy + cells + cache): bonsai 2.47 MB (171 entries), truck 2.42 MB (132), garden 2.24 MB (58), stump 1.45 MB (65).
- Three pre-run fixes discovered on 230 that 231 also needs before any full run: (1) raise the view-candidate cap `3 * o.count` -> `20 * o.count` in `nosp_x231_splat_onion.cpp:1990`; (2) raise `policy_*` and `quality_*` stage timeouts in `splat_onion.json`; (3) exclude masked arms from `_floor_db` in `231/scripts/run_flow.py:236`.

## 9. Idea 232 full run (2026-11-30): PASS 4 of 4 (exit 0)

Source: `playground/_output/232_splat_frustum_cells_view_stop/full/reports/summary.md` and `verdict.json` (commit `13f815396`, Turbo, 512 x 512 one-thread CPU reference renderer, `NOSP_THERMAL_GUARD=1`). All validity checks passed; all 4 review sheets (`review_bonsai.png`, `review_truck.png`, `review_garden.png`, `review_stump.png`) visually confirmed clean with zero holes and exact `frustum_level == level` PSNR parity.

| Scene | `const_best` | `frustum_level` ratio vs `const_best` (95 % CI) | Saving vs `const_best` | Saving vs winner 220 | `frustum_level` >= 30 dB (worst, median) | `level` verdict (saving) | `frustum_level_model` (saving, worst dB) |
|---|---|---|---|---|---|---|---|
| bonsai | 0.065 (rung 3) | 0.9370 (0.9321 to 0.9480) | 6.30 % | 13.77 % | 96/96 (30.64, 32.45 dB) | PASS (4.91 %) | 6.63 %, 30.24 dB |
| truck | 0.05 (rung 2) | 0.9362 (0.9224 to 0.9434) | 6.38 % | 11.38 % | 96/96 (30.36, 32.25 dB) | PASS (3.33 %) | 6.51 %, 30.07 dB |
| garden | 0.08 (rung 4) | 0.9586 (0.9523 to 0.9611) | 4.14 % | 14.91 % | 96/96 (30.45, 31.51 dB) | PASS (-0.05 %) | 4.59 %, 30.60 dB |
| stump | 0.10 (rung 5) | 0.9315 (0.8984 to 0.9383) | 6.85 % | 19.10 % | 96/96 (30.63, 33.32 dB) | PASS (0.77 %) | 6.82 %, 30.47 dB |

- Cache hits: bonsai 81.25 % (162 entries = 1.30 KB), truck 87.50 % (142 entries = 1.14 KB), garden 84.38 % (163 entries = 1.30 KB), stump 84.38 % (149 entries = 1.19 KB).
- Memory (policy + cells + cache): bonsai 0.71 MB, truck 1.56 MB, garden 1.51 MB, stump 1.66 MB.
- Adaptivity: 3 distinct rungs on bonsai/truck (looser than `const_best` on 93/96 and 72/96 views), 2 distinct rungs on garden/stump (looser on 3/96 and 34/96 views); all 4 scenes needed different constants (`0.065`, `0.05`, `0.08`, `0.10`).
- Offline truth + policy time: 49.8 min. Graduated to `winning_ideas/232_splat_frustum_cells_view_stop/` (frozen; `230_splat_cells_view_stop` hashed in `DEPENDENCIES.sha256`; owner approved with reported-arm note for `frustum_level_model`).

## 10. Idea 231 full run (2026-11-30): PASS 4 of 4 (exit 0)

Source: `playground/_output/231_splat_single_onion_cache/full/reports/summary.md` and `verdict.json` (commit `5ae723a56`, Turbo, 512 x 512 one-thread CPU reference renderer, `NOSP_THERMAL_GUARD=1`). All validity checks passed; all 4 review sheets (`review_bonsai.png`, `review_truck.png`, `review_garden.png`, `review_stump.png`) visually confirmed clean with `0.00 %` lost parts.

| Scene | `const_best` | `onion` ratio vs `const_best` (95 % CI) | Saving vs `const_best` | Saving vs winner 220 | `onion` >= 30 dB (worst, median) | Timed routes (hits) | `both` saving vs `const_best` | Memory (MB) |
|---|---|---|---|---|---|---|---|---|
| bonsai | 0.065 (rung 3) | 0.9669 (0.9656 to 0.9709) | 3.31 % | 10.96 % | 96/96 (32.36, 34.53 dB) | l0: 48, l1: 48 (100 %) | 6.51 % | 6.284 MB |
| truck | 0.05 (rung 2) | 0.9803 (0.9763 to 0.9908) | 1.97 % | 6.84 % | 96/96 (32.94, 34.78 dB) | written: 96 (100 %) | 3.15 % | 4.211 MB |
| garden | 0.08 (rung 4) | 1.0027 (0.9980 to 1.0045) | -0.27 % | 10.91 % | 96/96 (32.29, 33.33 dB) | l0: 51, l1: 45 (100 %) | 1.97 % | 5.011 MB |
| stump | 0.10 (rung 5) | 0.9765 (0.9507 to 0.9788) | 2.35 % | 15.58 % | 96/96 (34.49, 35.86 dB) | l1: 96 (100 %) | 3.84 % | 5.084 MB |

- Offline truth + policy time: 212.4 min. `contrib_eps = 0` on all 4 scenes; `calibration_clean = False` on all 4 scenes (`calib_eps_*` worst `29.96 to 30.43 dB < 30.5 dB`, `truck` dropped `l0`+`l1`, `stump` dropped `l0`).
- Section 11 graduation (owner approved, 2026-11-30): **both Idea 232 and Idea 231 graduated to `winning_ideas/` (now frozen; `playground/230_splat_cells_view_stop/` is a hashed dependency of both winners)** with reported-arm notes:
  - **Idea 232 (`winning_ideas/232_splat_frustum_cells_view_stop/`):** `frustum_level_model` (`real_method: true`, cache off) edges `frustum_level` by `0.13 %` to `0.45 %` on 3/4 scenes (`0.9337`, `0.9349`, `0.9541`, `0.9318`) with slightly lower worst-view PSNR on 3/4 scenes (`30.07` to `30.60 dB`).
  - **Idea 231 (`winning_ideas/231_splat_single_onion_cache/`):** `both` (Idea 230's cache + exact frustum box test, `real_method: true`) beats `onion` on 4/4 scenes (`0.9349`, `0.9685`, `0.9803`, `0.9616`), `onion_cold`/`onion_net` edge `onion` on 3/4 scenes (`0.2 %` to `0.4 %`), `garden` (`1.0027`, `-0.27 %`) passed within the 1.5 % tolerance, `contrib_eps = 0`, and `calibration_clean = False` on all 4 scenes.

## 11. Data-only comparison of the splat line (2026-11-30, decision 405): when it wins, when it loses

Owner's direction: not about gates; collect the data, read it, compare, and say from the data alone when the splat ideas win and when they lose. The aim of the line is to give up a little quality for speed.

Source: the per-view timing and quality files of the full runs of ideas 220, 230, 231, 232 and 236 (32 timed views and 96 judged views per scene and run, four scenes, one CPU thread, 512 x 512). Script and full output: `.ignore/implementation/splat_compare/splat_compare.py` and `splat_compare_2026-11-30.txt`. Speed below is the median over the timed views of the per-view time ratio against the best constant stop level of the scene (bonsai 0.065, truck 0.05, garden 0.08, stump 0.10).

**Where the time is.** The blend is 80 to 92 % of every frame. Everything before it (view test, emit, sort) is 55 to 145 ms of 410 to 880 ms. So the stop level decides most of the speed, and skipping cells can only touch the smaller part.

**What each step buys (same scenes, timed):**
- full blend to stop 0.03 (winner 220): 26 to 32 % faster, 39 to 46 dB.
- stop 0.03 to the best constant of the scene: 5 to 15 % more, 32 to 36 dB median.
- skipping cells outside the view (at any level): 8 to 38 ms per frame saved before the blend, the view test falls by 51 to 75 %; that is 1.6 to 5.9 % of the frame.
- a stop level per view on top of the best constant: +4.75 % (bonsai), +3.41 % (truck), -0.02 % (garden), +0.54 % (stump).

**When it wins.**
- Winner 232 (cells outside the view skipped + level per view) won on 128 of 128 timed views: +6.41 %, +6.67 %, +4.09 %, +6.97 %; its worst single view is still +0.88 %. Against winner 220's arm: +11.6 to +19.1 %.
- It wins more when the view gets a looser level than the constant (one level looser: +7 to +14 %; same level: +2.5 to +6 %), on near views (stump: near band +12.75 %, far band +5.64 %), and when few splats are in view (truck, garden, stump: rank link 0.77 to 0.87 between splats walked and time).
- On garden and stump nearly all of the win is the cells (blend change -0.06 and -1.2 ms; before the blend -35 and -38 ms). On bonsai most of it is the level (blend -22 ms, before the blend -8 ms). Truck is half and half.
- Idea 236: the two tree models answering fresh in every frame (no cache) won 118 of 128 views: +5.53 %, +1.88 %, +1.92 %, +4.94 %, worst views 30.84 to 32.94 dB. Their inference is 0.10 to 0.26 ms per frame (0.02 to 0.06 % of the frame).

**When it loses.**
- A level per view alone is a coin toss on a uniform scene: garden 15 of 32 views won, stump 20 of 32. In the garden 73 % of the views share the same loosest safe level, so there is nothing per view to find.
- Cells alone at stop 0.03 never beat the best constant (0 of 32 on every scene, -2.1 to -9.7 %); they only beat winner 220's arm (+1.6 to +5.9 %).
- Winner 231's cache loses exactly on the views where its stored level is tighter than the best constant: truck level 0.04 against 0.05 (5 of 12 won), garden level 0.065 against 0.08 (8 of 27 won). There the blend is 12 to 28 ms slower and the cells give back only 9 to 19 ms. Garden: -0.32 %, 13 of 32 views won.
- The cache itself buys no speed: in idea 236 the same answers read from the cache and computed fresh differ by 0.1 % or less (trees), and the cached arm of winner 231 is slower than the fresh tree answer on three scenes (bonsai 3.43 against 5.53 %, garden 0.01 against 1.92 %, stump 2.37 against 4.94 %; truck equal) because the cache keeps a safer level (worst views 32.4 to 34.6 dB where 30 is asked).
- The small network as the fall-back loses on three scenes: -1.14 % (bonsai), -2.85 % (truck), -5.48 % (garden), +4.02 % (stump). Its inference is 1.0 to 2.0 ms per frame (0.2 to 0.5 %), so the cost is not the inference: it picks levels that are too safe (median 37.8 to 38.4 dB where 30 is asked).
- Quality loss beyond the floor happened once: idea 230's cached cell mask left a hole on one garden view (27.18 dB). The exact view test of 232 and the wider entries of 231 do not show it.

**The trade the owner asks about (quality for speed).** From the 432 truth views per scene of idea 232: at a 30 dB floor the loosest safe level is 0.08 to 0.10 (bonsai), 0.065 to 0.08 (truck), 0.08 (garden), 0.15 (stump). At a 28 dB floor nearly every view moves one level looser (garden: 99 % of views to 0.10; truck: 95 % to 0.08 or 0.10; stump: 41 % to 0.20). One level is about 3 to 4 % of the frame in the timed arms. So a 28 dB floor is worth roughly 3 to 4 % more speed and a 25 dB floor roughly 6 to 9 %: ESTIMATED from the timed levels, not timed.

**Not verified.** One CPU thread and the reference renderer only; centre-looking orbit views only; four scenes; no GPU renderer; the 28 and 25 dB figures are estimates; idea 236 timed 32 views per scene.

## 12. Full runs of the two checks (2026-11-30)

**Idea 237 (winner 232 on fresh views, quality only): PASS 4 of 4 (exit 0).** 768 of 768 fresh views at 30 dB or more. Worst / median: bonsai 30.35 / 32.77 dB, truck 30.22 / 32.28 dB, garden 30.55 / 31.66 dB, stump 30.41 / 33.52 dB; room above the floor 0.22 to 0.55 dB. Cache hit share 73 %, 90 %, 83 %, 82 %; views the cache missed (model answers) worst 30.35 to 30.86 dB. The level is looser than the best constant on 98 % (bonsai), 65 % (truck), 5 % (garden) and 41 % (stump) of the fresh views. Replay of winner 232's judged rows and of its cells file: equal. Picture read (truck, worst view): the arm shows a faint swirl in the bright sky, the truck and the street are intact. The first full run ended INCOMPLETE: the flow compared the band column (an index 0, 1, 2) with the distance factors (0.7, 1.4, 2.0); the views were right (64 per band); the check was fixed in idea 237's own flow and the run repeated on the same views. Not verified: speed on the fresh views; views not looking at the centre.

**Idea 236 (winner 231's models inside the frame): valid on 4 of 4 (exit 0), speed reported only.** Numbers in section 11. Validity: pins, replay of winner 231's rows (1e-6 dB), twins within 1.5 % (0.9981 to 1.0039), routes (every miss frame "model", every read frame "written"), miss and read pictures equal on every view. Winner 231's warm cache replayed at 0.9662, 0.9803, 1.0016, 0.9786 against its record 0.9669, 0.9803, 1.0027, 0.9765. Picture read (garden): arms and full sort look alike, difference panel near black.

Neither idea graduates; winners 231 and 232 are unchanged.


## Idea 238: winner 232's rule at a 28 dB floor (full run 2026-11-30, PASS 4 of 4)

Decision 407 (run), 408 (outside the topic: the trees pick one stop level per view, nothing on the spatial partition), 411 (graduated on the owner's word).

| Scene | Best constant at 28 dB | frustum_level against it | against the best constant of 30 dB | Worst view | Stop level alone (arm level) | No cache (model only) |
|---|---|---|---|---|---|---|
| bonsai | 0.08 | 4.99 % faster | 7.70 % faster | 28.44 dB | 3.15 % | 5.22 % |
| truck | 0.065 | 3.80 % | 6.67 % | 29.17 dB | 0.18 % | 5.88 % |
| garden | 0.10 | 4.94 % | 7.30 % | 28.41 dB | 0.17 % | 4.95 % |
| stump | 0.15 | 7.08 % | 12.43 % | 28.19 dB | 0.01 % | 7.18 % |

Findings, from the data only:
- Lowering the floor from 30 to 28 dB moves the best constant one or two steps looser on every scene. Against the 30 dB constants the whole rule is 6.7 to 12.4 % faster, with the worst view 2.0 to 4.1 dB lower.
- At 28 dB the per-view stop level has almost nothing left to add on three scenes: the model picks the best constant on 60, 96 and 89 of 96 judged views (truck, garden, stump). Only bonsai moves (94 of 96 views looser, 3.15 %). The gain over the constant on the other three is the exact cell frustum culling (frustum share of a frame from 4.8 to 9.5 % down to 1.5 to 2.6 %).
- The cache buys no speed here either: the model with no cache is as fast or faster on all four scenes (truck 5.88 % against 3.80 %, with a worst view of 28.59 dB against 29.17 dB).
- Time by part for frustum_level: blend 85.0 to 88.3 % of a frame, sort 4.2 to 6.0 %, projection and emit 4.2 to 7.0 %, frustum 1.5 to 2.6 %, the decision 0.01 %. Frames 424, 418, 744, 526 ms.
- Offline cost: truth and policy stages 57.1 minutes. No 25 dB arm was run.
- Pictures: four review sheets read; same scenes, no holes; the difference panels show fine texture detail only.

Ideas 233, 234 and 235 (ceiling runs for a share per cell, a stop level per screen region, a cap per screen region) were built and cancelled before their full runs (decision 408). No data.
