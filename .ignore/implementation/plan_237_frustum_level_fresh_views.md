# Plan: idea 237, winner 232's 30 dB floor on fresh views

Folder `playground/237_frustum_level_fresh_views/`. A CHECK of winner 232 (decision 404). Quality only, no
stopwatch. It does not graduate and changes nothing in winner 232. Written 2026-11-30 from 232's code, config,
stored outputs and full-run record.

## 1. Declaration

### 1.1 Question
Winner 232's deciding arm `frustum_level` held 30 dB on 96 of 96 judged views per scene, but its worst views sit
close to the floor: bonsai 30.64 dB, truck 30.36, garden 30.45, stump 30.63 (0.36 to 0.64 dB of room). Does the floor
hold on about 192 NEW centre-looking views per scene, drawn with a new seed?

### 1.2 Parent and what is reused (read only, pinned by sha256; nothing is fitted, calibrated or re-chosen)
Parent: winner 232, frozen at `winning_ideas/232_splat_frustum_cells_view_stop/`. It has no C++ of its own: it runs
idea 230's tool `build-variants/x230/bin/nosp_x230_splat_cells.exe` (232's config pins it at
`d3b582506ac7c836115caffa3627430a48420c064027dab8ee06c53524a99115`). Stored outputs live under
`playground/_output/232_splat_frustum_cells_view_stop/full/`. Per scene S:

| What | File under `.../232_splat_frustum_cells_view_stop/full/` | Used for |
|---|---|---|
| policy (level cache, level models, all-ones masks) | `NN_policy_S/S/policy.bin` | arm `frustum_level` (`--policy`) |
| best constant | `state.json`: `stages.policy_S.outputs.policy_slot_i.const_level`, `const_rung`, `policy_sha256` | arm `const_best` |
| cells file | `NN_truth_S/S/cells.json` | sha256 of my rebuilt cells must equal it |
| judged rows | `NN_quality_S/S/quality.csv` | replay check; 232's record beside the new numbers |
| judged view list | `02_views/S/judged.csv` | rows of the replay set |
| 232's four view sets | `02_views/S/{train,calib,timed,quality_only}.csv` | avoided by 2 degrees |
| decode report | `02_views/S/decode_report.json` (`robust_radius`) | must equal my decode |

Recorded constants: bonsai 0.065 (rung 3), truck 0.05 (2), garden 0.08 (4), stump 0.10 (5). The level cache holds
162, 142, 163, 149 entries; 232's hit share on its judged views was 81 to 88 %.
Other view lists read (avoided or measured against, their sha256 recorded in the stage output):
`playground/_output/219_constant_splat_cutoff_real_scenes/full/04_views/S/{tuning,timed,quality_only}.csv`,
`playground/_output/220_opacity_stop_real_scenes/full/02_views/S/{timed,quality_only}.csv`,
`playground/_output/230_splat_cells_view_stop/full/02_views/S/{train,calib,timed,quality_only}.csv`,
`playground/_output/231_splat_single_onion_cache/full/02_views/S/{train,calib,timed,quality_only}.csv`.
Code reused: 230's tool (called), 230's `cells_core.py`, the helper modules of ideas 219 and 220 and
`playground/_shared`, as 232 imports them. No file of 232's `scripts` is imported.

### 1.3 A finding that changes the brief: "2 degrees from every view of 230, 231 and 232" cannot be emitted
I measured it on the stored view lists (40000 random orbit directions per scene, the tool's own elevation band).
The tool tries at most 20 candidates per wanted view, so at least 5 % of random candidates must be free.

| Avoided at 2 degrees | bonsai | truck | garden | stump | Fits the tool |
|---|---|---|---|---|---|
| 219 and 220 (what 232 itself avoided) | 60 % | 65 % | 61 % | 64 % | yes |
| + 232's four sets | 11.7 % | 18.0 % | 13.5 % | 17.3 % | yes |
| + judged sets (timed, quality-only) of 230 and 231 | 7.3 % | 12.1 % | 9.4 % | 11.7 % | yes, bonsai with little room |
| + calib sets of 230 and 231 | 5.6 % | 10.0 % | 7.3 % | 9.2 % | bonsai at the limit |
| every view of 230, 231 and 232 | 0.85 % | 2.0 % | 1.5 % | 1.7 % | no: about 32 of 192 views on bonsai |

Three ideas with 528 views each already cover the orbit band. So the default (owner point P2) is the third row:
every fresh view is at least 2 degrees from 219's and 220's lists, from all four sets of 232 (everything its cache
and models saw, and everything it was judged on) and from every view 230 or 231 was judged on. The train and calib
views of 230 and 231 are not avoided: 232's cache and models never saw them (its own seeds 23201 to 23204). The
smallest angle from the fresh views to them is reported, with the count of fresh views nearer than 2 degrees.

### 1.4 Arms (quality pass only, on the fresh views)
| Arm name | Spec | Role |
|---|---|---|
| `full` | `none` | reference picture (full sort) |
| `const_best` | `stop:<level of the scene>` | 232's gated baseline, reported beside the arm |
| `frustum_level` | `both` | JUDGED: 232's deciding arm, with 232's policy file unchanged |

### 1.5 Gate (proposed; owner point P1, default A)
Default text, verbatim for the config key `gate_text` and the README:
"Idea 237 gate (a check of winner 232, decision 404, fixed before any full run). PASS when, on all four real scenes, every fresh view of arm frustum_level is at 30 dB or more against the full sort. The fresh views are 192 per scene, new seeded centre-looking views at least 2 degrees from every view winner 232 was fitted, calibrated or judged on, from every view ideas 230 and 231 were judged on and from the lists of ideas 219 and 220. Quality only: no time is measured and none is claimed. The best constant (arm const_best) is rendered on the same views and reported, not a criterion. The result does not graduate and does not change winner 232: a FAIL adds a caveat line to 232's pages. Holes (wrongly hidden parts) are reported only."

### 1.6 Validity lines (any "no" ends the run INCOMPLETE, not FAIL)
1. Tool sha256 equals 232's pin; `cells_core.py` pinned; scene files pinned.
2. Every reused output file equals its pin; `policy.bin` also equals `policy_sha256` in 232's `state.json`.
3. Rebuilt cells: `cells.json` written here has the sha256 of 232's stored one.
4. Decode: `robust_radius` equals 232's stored decode report.
5. Replay: on 8 of 232's own judged views per scene the PSNR, `hit` and `rung` of `const_best` and `frustum_level`
   equal 232's `quality.csv` (PSNR difference at most 1e-6 dB). This proves tool, policy, cells and flags are 232's.
6. Fresh views: 192 per scene, 64 per distance band, ids unique and from 70000, every one at least 2 degrees from
   every avoided list (checked again in Python, not only by the tool).
7. Every quality row ok; `full` equals the engine (parity 1); `const_best` at or above its guaranteed stop-level
   floor; `frustum_level` at or above the floor of its rung (232's `stop_guard_rule`).
8. Review pictures written and read before the result is accepted.

### 1.7 Not claimed
No speed (232's timing stands as recorded). Not a free camera: orbit views in 232's three distance bands, looking
at the centre. Not a GPU renderer. Not that the fresh views are far from 230's and 231's train views (reported).

### 1.8 What the record predicts
232's own numbers: worst views 0.36 to 0.64 dB above the floor on 96 views; the cache-off arm reached 30.07 dB on
truck; the level models were calibrated to 30.5 dB on 48 calib views with a 0.25 dB slack. With twice as many
views and about 15 % cache misses, a worst view between 29.7 and 30.3 dB on one or two scenes would not surprise
me. I cannot predict a pass. That is the reason for the check.

## 2. Design

### 2.1 Fresh views (stage `views`)
Per scene: decode report (as 232's views stage), then one avoid file, then one emit call.
- Avoid file `avoid_fresh.csv` = merge (232's `_merge_csv` way: one header) of the lists named by `views.avoid`
  in the config: 219 (3 sets), 220 (2), 232 (4), 230 (timed, quality_only), 231 (timed, quality_only).
- Emit: `SCENE --robust-radius R --emit-views fresh.csv --count 192 --seed <seed> --id-base 70000 --set fresh
  --bands 0.7,1,1.4 --elev-band 10 --elev-min 8 --guard-res 128 --guard-fog-share 0.05 --guard-fog-depth 0.15
  --guard-filled 0.7 --guard-boxes 3 --emit-log fresh_candidates.csv --emit-dump-dir dumps/fresh
  --avoid avoid_fresh.csv --min-angle 2` (bands, elevation band and clutter guard are 232's own).
- Seed rule, fixed now: seeds 23701, 23702, 23703 in this order; the first whose call fills all three bands (exit
  0) is used and recorded with the failed ones. No picture and no dB is looked at between tries. If none fills, the
  stage ends INCOMPLETE. Expected: the first seed fills (bonsai: about 91 free candidates per band for 64 needed).
- Python checks: validity line 6 with `STOP.separation_problems`; `SC.smallest_angle` to each list of
  `views.measure_only` (230 and 231: train, calib) and the count of fresh views nearer than 2 degrees to them.
- A contact sheet `views_S.png` (16 columns) of the 128 x 128 guard pictures.

### 2.2 Renders (stage `quality_S`; `SCENE` = `--scene F --res 512 --look-at .. --up .. --demo-pos ..
--rot-order wxyz --colour display --max-keys 40000000`; `ARMS` = `--arm full=none --arm const_best=stop:<L>
--arm frustum_level=both`)
| Step | Call |
|---|---|
| replay | `SCENE --cells-depth 12 --cells-out cells.json --views replay.csv --policy <232 policy.bin> ARMS --quality-out replay_quality.csv --bad-level 0.1` |
| fresh | `SCENE --cells-depth 12 --views fresh.csv --policy <232 policy.bin> ARMS --quality-out quality.csv --bad-level 0.1` |
| pictures | `SCENE --cells-depth 12 --views fresh.csv --policy <232 policy.bin> ARMS --dump-views <ids> --dump-dir dumps` |

- `replay.csv`: the header of 232's `judged.csv` and 8 of its rows, copied unchanged: the 4 views with the lowest
  `frustum_level` PSNR in 232's `quality.csv` and the first 4 rows of 232's `timed.csv`.
- Picture ids: every fresh view of `frustum_level` under 30 dB (at most 12, lowest first), its worst view, its
  median view, and the worst view of `const_best`. Per id a three-panel picture (full, arm, difference x 4 with the
  largest bad region outlined, 232's `_three_panels`) for `frustum_level` and, on the constant's worst view, for
  `const_best`. `review_S.png` stacks the panels of the views under 30 dB and the worst view.
- No truth ladder pass, no oracle file, no timing, no twin arms: the gate needs only PSNR against the full sort.
Recomputed: the cells (checked by sha256), the fresh view list, every picture. Read: everything of 1.2.

### 2.3 Numbers in the summary (per scene; the lead line is the deciding number: views at 30 dB or more of 192)
- `frustum_level`: views at 30 dB or more out of the total, worst dB, median dB, room above the floor.
- `const_best`: the same three numbers; count of views where the constant is under 30 dB while the arm holds.
- Levels used: histogram of `rung` over the fresh views, distinct rungs, share looser, equal, tighter than the constant.
- Cache hit share (`hit` == 1); worst and median dB of the hit views and of the miss views separately.
- Every view under 30 dB: id, dB, band, azimuth, elevation, hit or miss, rung, the constant's dB there, picture path.
- 232's record beside each number (96 judged views: worst, median, hit share).
- Smallest angles: to the avoided lists (at least 2) and to 230's and 231's train and calib lists (reported).
- Seed used and seeds that failed to fill.

## 3. Files of `playground/237_frustum_level_fresh_views/` and their contracts

| File | Holds | Imitate |
|---|---|---|
| `README.md` | question, the finding of 1.3, arms, gate text verbatim, validity lines, how to run, limits | 232's README |
| `run_all.bat` | integrity check, then `scripts\run_flow.py`, exit code forwarded | 232's `run_all.bat` |
| `configs/fresh_views.json` | section 3.1 | 232's `frustum_view_stop.json` |
| `scripts/fresh_core.py` | pure functions, section 3.2 | 232's `frustum_level_core.py` |
| `scripts/run_flow.py` | stages of section 3.3 | 232's `run_flow.py` (source, views, quality, summary bodies) |
| `tests/test_config.py`, `test_fresh_core.py`, `test_static.py` | section 5 | 232's tests |
No `cpp` folder: the tool is idea 230's, as in 232.

### 3.1 Config keys (`configs/fresh_views.json`)
| Key | Value |
|---|---|
| `tool` | `"build-variants/x230/bin/nosp_x230_splat_cells.exe"` |
| `tool_sha256` | `""` (the main session fills it; a test says it must equal 232's config value) |
| `parent_scripts` | `"playground/230_splat_cells_view_stop/scripts"` |
| `parent_pins` | `{"playground/230_splat_cells_view_stop/scripts/cells_core.py": ""}` |
| `parent_output` | `{"full": "playground/_output/232_splat_frustum_cells_view_stop/full", "quick": "playground/_output/232_splat_frustum_cells_view_stop/quick"}` |
| `parent_output_pins` | per scene name a map with keys `policy`, `cells_json`, `quality_csv`, `judged_csv`, `timed_csv`, `decode_report`, all `""` (full run only) |
| `parent_record` | per scene: `const_level`, `const_rung`, `worst_db` (30.64, 30.36, 30.45, 30.63), `median_db` (32.45, 32.25, 31.51, 33.32), `hit_share` (0.8125, 0.8750, 0.8438, 0.8438), `judged_views` 96 |
| `scenes`, `quick_scene`, `decode_confirmed`, `res`, `cells_depth`, `ladder`, `max_tile_keys`, `sanity` | copied from 232's config |
| `views.fresh` | `{"count": 192, "seeds": [23701, 23702, 23703], "id_base": 70000, "set": "fresh"}` |
| `views.bands`, `views.elev_band_deg`, `views.elev_min_deg`, `views.min_angle_deg`, `views.guard` | 232's values: `[0.7, 1.0, 1.4]`, 10.0, 8.0, 2.0, 232's guard map |
| `views.avoid` | list of `{"idea", "views_root", "view_sets"}`: 219 (`tuning`, `timed`, `quality_only`), 220 (`timed`, `quality_only`), 232 (`train`, `calib`, `timed`, `quality_only`), 230 (`timed`, `quality_only`), 231 (`timed`, `quality_only`); roots as in 1.2, each list at `<views_root>/<scene>/<set>.csv` |
| `views.measure_only` | same shape: 230 (`train`, `calib`), 231 (`train`, `calib`) |
| `arms` | list of `{"name", "spec", "role"}` of 1.4; `const_best` carries spec `"const"` and the flow puts `stop:<level>` |
| `full_arm`, `const_arm`, `judged_arm` | `full`, `const_best`, `frustum_level` |
| `replay` | `{"worst_views": 4, "first_timed_views": 4, "tolerance_db": 1e-6}` |
| `quality` | `{"level_db": 30.0, "bad_level": 0.1, "max_failed_pictures": 12}` |
| `gate_option` | `"A"`; `gate_min_share` 1.0; `gate_text` (1.5), `gate_quantifier_phrase` `"on all four real scenes"`, `gate_baseline`, `gate_notes` |
| `quick` | `{"scene": "bonsai_trimmed", "reference_scene": "bonsai", "res": 256, "cells_depth": 8, "fresh": 6, "replay_worst": 1, "replay_first": 1, "guard": 232's quick guard}` |
| `stages` | section 6, each `{"estimate_seconds", "timeout_seconds", "device"}` |

CSV columns that cross files (written by 230's tool, read by the flow): view lists `view_id, band, set, pos_x,
pos_y, pos_z, tgt_x, tgt_y, tgt_z, up_x, up_y, up_z, azimuth_deg, elevation_deg, distance, guard_fog_share,
guard_filled_share, guard_boxes`; quality rows `view_id, band, arm, tile_keys, splats_after_frustum,
splats_after_cutoff, blend_ops, psnr_vs_full, bad_pixel_share, largest_lost_region_share, lost_coverage_share,
parity, equal_full, cut_z, ok, hit, rung, cells_kept, splats_walked`; candidate log last column `result`.

### 3.2 `scripts/fresh_core.py` (pure, standard library and numpy only)
| Function | Returns |
|---|---|
| `avoid_files(repo, entries, scene)` | list of paths `<repo>/<views_root>/<scene>/<set>.csv` in config order |
| `replay_ids(parent_quality_rows, parent_timed_rows, arm, worst_n, first_n)` | list of view ids, no repeats: the `worst_n` lowest `psnr_vs_full` of `arm` (ties by id), then the first `first_n` timed ids not yet taken |
| `replay_problems(new_rows, old_rows, arms, tol_db)` | list of texts; compares `psnr_vs_full`, `hit`, `rung` per (`view_id`, `arm`) |
| `band_counts(view_rows)` | dict band to count |
| `floor_numbers(rows, arm, level_db)` | `{"views", "at_level", "worst_db", "median_db", "room_db", "under": [{"view_id", "psnr", "band", "hit", "rung"}]}` |
| `split_by_hit(rows, arm)` | `{"hit": {"views", "worst_db", "median_db"}, "miss": {...}, "hit_share"}` |
| `rung_numbers(rows, arm, const_rung, rungs)` | `{"histogram", "distinct", "looser", "equal", "tighter"}` |
| `const_under_arm_holds(rows, arm, const_arm, level_db)` | int |
| `picture_ids(rows, arm, const_arm, level_db, max_failed)` | `{"under": [...], "worst": id, "median": id, "const_worst": id}` |
| `gate_row(scene, numbers, min_share)` | `{"unit": scene, "share_at_level", "all_views_at_level" (0 or 1), "worst_db"}`; `all_views_at_level` is 1 when `at_level / views >= min_share` |

### 3.3 `scripts/run_flow.py` stages and stage outputs (keys of `ctx.out`)
| Stage | Does | Output key and fields |
|---|---|---|
| `source` | pins (tool, `parent_pins`, scene files, `parent_output_pins`), reads 232's `state.json` for the mode, checks `policy.bin` against `policy_sha256`, checks the constants against `parent_record`, power plan recorded only | `parent`: per scene `{"policy", "policy_sha256", "const_level", "const_rung", "cells", "cells_json", "quality_csv", "judged_csv", "timed_csv", "decode_report"}` (absolute paths) |
| `views` | 2.1 | `views`: per scene `{"fresh": {"path", "sha256", "count"}, "seed_used", "seeds_failed", "avoid_sha256", "smallest_angle_deg": {"avoided": x, "measure_only": {"230_train": x, "230_calib": x, "231_train": x, "231_calib": x}}, "nearer_than_min": {...}, "sheet"}` |
| `quality_S` (4) | 2.2 and validity lines 3, 5, 7 | `quality_slot_i`: `{"scene", "quality_csv", "rows", "replay_csv", "replay_equal", "cells_equal", "screenshots", "picture_ids", "review_sheet"}` |
| `summary` | 2.3, gate rows, `reported_arms.json`, `reports/summary.md` and `summary.json` | verdict by `GateSpec` (one criterion: `all_views_at_level == 1`, quantifier every scene, `min_units` 4) |

No timed stage: `Pipeline(..., timed_stages=[])`. In quick mode the parent paths come from 232's quick
`state.json` (scene `bonsai_trimmed`), `parent_output_pins` is not used, `views.avoid` keeps only the entries of
219, 220 (scene `bonsai`) and 232's quick sets, `views.measure_only` is skipped, and the run ends INCOMPLETE
(exit 3) by design.

## 4. Worker briefs (disjoint files; order: W1, then W2, then W3)
- **W1, config and pure code.** Files: `configs/fresh_views.json`, `scripts/fresh_core.py`,
  `tests/test_config.py`, `tests/test_fresh_core.py`. Sections 3.1, 3.2, 6. Leave `tool_sha256` and every pin `""`.
- **W2, flow.** Files: `scripts/run_flow.py`, `run_all.bat`, `tests/test_static.py`. Section 3.3 with the calls of
  2.1 and 2.2 and the numbers of 2.3. Copy the helper bodies it needs from 232's flow (`_scene_args`, `_run_tool`,
  `_merge_csv`, `_load_f32`, `_save_png`, `_grid`, `_three_panels`, `_floor_db`, `pin_problems`); do not import
  232's flow. Uses W1's names only as this plan spells them.
- **W3, README.** File: `README.md`. Sections 1 and 7 in plain words, gate text verbatim, status "built, not run".
No worker builds, runs a flow, commits, or touches a file outside its list.

## 5. Small tests and the quick wiring run
| Test | Proves |
|---|---|
| `replay_ids` on hand-made rows (ties, a worst view that is also a first timed view) | the replay set is the declared one |
| `replay_problems`: equal rows give no text; a PSNR off by 1e-3, another `rung`, a missing view each give one | validity line 5 is really checked |
| `floor_numbers` and `gate_row`: all at 30.00 passes; one view at 29.999 fails option A and passes at `min_share` 0.99 with 192 views; a NaN counts as under | the gate arithmetic and its options |
| `split_by_hit`, `rung_numbers`, `const_under_arm_holds`, `picture_ids` (cap of 12, lowest first), `band_counts` | the numbers of the report |
| config: arms and roles; gate text word for word in the README; pins `""` or 64 hex; `tool_sha256` empty or equal to 232's; scenes, bands, elevation band and guard equal 232's config; seeds 23701 to 23703 and id base 70000 in no config of 219, 220, 230, 231, 232; `parent_record` equals 232's `summary.json` when present; every limit twice its estimate; `views.avoid` holds all four sets of 232 | the declaration is the config |
| static: stage list, exit code forwarding, no timed stage, no import of 232's scripts | the folder passes the integrity check |

Quick wiring run (`run_all.bat --quick`, about 1 minute, limit 3): `bonsai_trimmed`, 256 x 256, 256 cells, 232's
quick policy file, 6 fresh views, 2 replay views. It proves: the pins and the parent paths resolve; the avoid merge
and the emit flags are accepted; the three arms render with 232's policy; the replay equals 232's quick rows; the
pictures and the summary are written. It proves nothing about the floor.

## 6. Stage estimates (limit = twice the estimate)
From 232's record: its quality stages took 599, 583, 1094, 772 s for 96 views x 10 arms plus a ladder pass. Here a
view costs the full picture twice (tool and engine parity), the constant and the arm: about 2.3 s on bonsai, 2.2 on
truck, 4.1 on garden, 2.9 on stump, times 192 views, plus 8 replay views and at most 16 dumped views. 232's views
stage took 956 s for 528 views per scene; 192 views per scene with more rejected candidates: about 400 s.

| Stage | Estimate s | Limit s | Device |
|---|---|---|---|
| `source` | 30 | 60 | CPU |
| `views` | 400 | 800 | CPU (decode, guard renders at 128 x 128, untimed) |
| `quality_bonsai` | 500 | 1000 | CPU, one thread, untimed |
| `quality_truck` | 490 | 980 | CPU, one thread, untimed |
| `quality_garden` | 880 | 1760 | CPU, one thread, untimed |
| `quality_stump` | 620 | 1240 | CPU, one thread, untimed |
| `summary` | 30 | 60 | CPU |

Total about 2950 s = 49 minutes, untimed. The owner was told 40 to 50 minutes: confirmed, at the upper end. No
Turbo requirement (nothing is timed); the power plan is recorded only. Under 2 hours, so no cooldown pause is due.

## 7. Owner points (multiple choice; no answer = the default)
- **P1, the gate.** **A (default)**: every fresh view at 30 dB or more on all four scenes means the floor holds.
  B: at least 99 % of the fresh views per scene (at most 1 of 192 under 30 dB). C: reported only.
- **P2, which views the fresh ones stay 2 degrees from** (see 1.3). A: 219, 220 and 232's four sets only (most
  room). **B (default)**: A plus every view 230 and 231 were judged on; the train and calib views of 230 and 231 are
  measured against and reported. C: every view of 230, 231 and 232 as first asked: the tool cannot emit that
  directly, so I would emit a pool of about 1700 views per scene and keep the 192 first ones that clear all lists,
  which adds about 45 minutes and a filter step. D: C with 96 views per scene (adds about 25 minutes).
- **P3, what a FAIL means.** **A (default)**: 232 stays a winner on its recorded gate; one caveat line with the
  count of views under 30 dB and the worst dB goes to its book section, site page and app text (as idea 229 does
  for winner 169). B: reported in 237's own pages only.
- **P4, the cache-off arm.** **A (default)**: not rendered (a cache miss of `frustum_level` already uses the same
  level models, and the report splits hits from misses). B: also render `frustum_level_model` (spec `both_model`),
  reported, about 7 minutes more.

## 8. Risks
- A FAIL is a real outcome (1.8). The plan treats it as a result, not as a fault of the run.
- Bonsai has the least free room for fresh views (7.3 %). If the first seed cannot fill a band the declared seed
  list is used; if all three fail the stage stops INCOMPLETE and option A of P2 is the way out.
- With the default of P2 a fresh view can lie close to a train view of 230 or 231. That does not help 232 (it never
  saw them), and the smallest angles are in the report so the reader can judge.
- 232's stored files are outputs, not committed files. If one was rewritten since the full run the pins and the
  replay check stop the run.

**In force (the owner's goal of 2026-11-30, decision 404; the owner is away, so the other points take this plan's defaults):** the GATE is 'every fresh view at 30 dB or more on all four scenes'. The avoidance rule is this plan's default (2 degrees from the lists of 219 and 220, all four sets of 232, and the judged sets of 230 and 231; the train and calib views of 230 and 231 are measured against and reported). The idea is a check, never graduates, and nothing of winner 232 is edited.
