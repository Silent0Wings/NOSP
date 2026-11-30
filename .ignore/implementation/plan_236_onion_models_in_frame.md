# Plan: idea 236, winner 231's models timed inside a frame, and a write-back read on a second visit

Folder `playground/236_onion_models_in_frame/`. A CHECK of winner 231 (decision 404, item 1). It does not graduate and
changes nothing in winner 231. Written 2026-11-30 from 231's code, config, stored outputs and full-run record.

## 1. Declaration

### 1.1 Question
231's full run timed 32 views per scene, 4 repeats, the first dropped: 96 counted frames per arm and scene. In arm
`onion` all 96 were answered by a stored entry (bonsai l0 48, l1 48; garden l0 51, l1 45; stump l1 96; truck
`written` 96, the entry written by the untimed warm-up decision before the view's frames). So:
- (a) no tree model and no network ever answered inside a timed frame of `onion` or `onion_net`;
- (b) no timed frame wrote an entry that a later timed frame read ("write-backs seen 0" on all four scenes).

One thing the record already holds, and I say it plainly: on truck the calibration dropped layers 0 and 1, so truck's
`onion_cold` (entries cleared before every frame) WAS a miss in every timed frame: route `model`, `model_ns` 58 to
119 microseconds, decide share 0.02 %, ratio 0.9848 against `const_best`. The trees in a frame are measured on one
scene of four. The network in a frame and point (b) are measured nowhere.

### 1.2 Parent and what is reused (read only, pinned by sha256; nothing is trained, fitted or re-chosen)
Parent: winner 231, frozen at `winning_ideas/231_splat_single_onion_cache/`. Its runnable copy
`playground/231_splat_single_onion_cache/` holds the same files (the pins must equal the winner's `MANIFEST.sha256`).
Stored outputs live under `playground/_output/231_splat_single_onion_cache/full/` (the winner's `_output` copy holds
only the timing files and reports). Per scene S, with stage numbers 02, 03..06, 07..10, 11..14:

| What | File under `.../231_splat_single_onion_cache/full/` | Used for |
|---|---|---|
| timed views (32) | `02_views/S/timed.csv` | the views of every arm here |
| onion file | `NN_policy_S/S/onion.bin` | arm `onion` (warm reference); source of the miss file |
| tree models | `NN_policy_S/S/model.bin` | miss arms with the trees |
| network | `NN_policy_S/S/net/net.bin` | miss arms with the network |
| quality rows | `NN_quality_S/S/quality.csv` | replay check (my pictures equal 231's) |
| zone key per view | `NN_quality_S/S/truth_judged/truth.csv` (column `zkey`) | the per-zone route table |
| cells file | `NN_truth_S/S/cells.json` | sha256 of my rebuilt cells must equal it |
| best constant | `state.json`: `stages.policy_S.outputs.policy_slot_i.const_best` (`level`, `rung`, `spec`) | `const_best` arms |
| paths and recorded sha256 | `state.json` (`onion_sha256`, `model_sha256`, `net_sha256`, `views.S.timed.sha256`) | cross-check of the pins |

Recorded constants: bonsai 0.065 (rung 3), truck 0.05 (2), garden 0.08 (4), stump 0.10 (5).
Code reused: the six library sources and headers `x231_*.cpp/.hpp` of 231 (compiled from the parent's folder, not
copied, so `OnionDecide` is byte for byte the winner's); `scripts/onion_core.py` of 231 (imported: `read_onion`,
`write_onion`, `ROUTES`); `cells_core.py` of 230 (imported by `onion_core`); the helper modules of ideas 219 and 220
and `playground/_shared`, as 231 imports them.

### 1.3 Can 231's tool do it as it is? No, a small copy of the main file is needed
- `--force-route model` is refused together with `--timing-out`.
- `onion_cold` gives a miss in every frame only where the onion file has no entry for the zone (truck). On bonsai,
  garden and stump layer 0 or 1 answers. A stripped onion file fixes that for the trees, with the tool as it is.
- The network: `onion_net` is always warmed by an untimed decision before the frames of a view, so its timed frames
  read a written entry. No flag turns that off. Not possible with the tool as it is.
- (b): every onion arm owns its table and the first decision of a zone is the untimed warm-up. Not possible.

Decision: idea 236 has its own tool `nosp_x236_onion_frame.exe`. Its main file is a copy of
`nosp_x231_splat_onion.cpp` with four new arm specs, one new flag and two new CSV columns (section 3.2). It links
231's unchanged library sources by path. Nothing in 231's folders is edited.

### 1.4 Arms (all ten rendered in the quality pass and timed, on 231's 32 timed views per scene)
| Arm name | Spec | Role |
|---|---|---|
| `full` | `none` | reference picture (full sort); the tool needs it first; time reported |
| `base_t03` | `stop:0.03` | reported: winner 220's arm |
| `base_twin` | `stop:0.03` | control: within 1.5 % of `base_t03`, picture equal |
| `const_best` | `stop:<level of the scene>` | baseline of the gate: 231's recorded best constant |
| `const_twin` | same | control: within 1.5 % of `const_best`, picture equal |
| `onion` | `onion` | reference: 231's judged arm as it ran (warm, 231's own onion file) |
| `miss_trees` | `miss_trees` | (a) and first visit: the zone has no entry, the two tree models answer inside the frame and the answer is stored inside the frame |
| `read_trees` | `read_trees` | (b) second visit: the next frame of the pair reads the entry `miss_trees` just stored |
| `miss_net` | `miss_net` | as `miss_trees` with the network |
| `read_net` | `read_net` | as `read_trees` for the network's entry |

`miss_X` and `read_X` draw the same picture (the same stored answer), so their time difference is the model's
inference plus the store and nothing else. That is the clean number for (a). `miss_X` against `onion` mixes in a
different answer (other mask, other rung), so it is reported but never used as the cost of inference.

### 1.5 Gate (proposed; owner point P1, default C)
Default text, verbatim for the config key `gate_text` and the README:
"Idea 236 gate (a check of winner 231, decision 404, fixed before any full run). PASS when, on all four real scenes, arm miss_trees (the two tree models answer and store inside every timed frame) has a median per-view frame time ratio against the best constant stop level of that scene (arm const_best, the level recorded by winner 231) and an upper end of its 95 % range at or below 1.015, and every timed view of miss_trees is at 30 dB or more against the full sort. The cost of the miss itself (miss_trees against read_trees, the same picture) and the network arms are reported with their own pass or fail at the same 1.015 limit. The result does not graduate and does not change winner 231: a FAIL adds a caveat line to 231's pages. Holes (wrongly hidden parts) are reported only."

### 1.6 Validity lines (any "no" ends the run INCOMPLETE, not FAIL)
1. Tool pinned; the twelve parent sources, `onion_core.py`, `cells_core.py` pinned and equal to 231's MANIFEST.
2. Every reused output file equals its pin and, where 231's `state.json` recorded one, that sha256.
3. Rebuilt cells: `cells.json` written here has the sha256 of 231's stored one.
4. Replay: on the 32 timed views the PSNR of `base_t03`, `const_best` and `onion` equals 231's `quality.csv`
   (difference at most 1e-6 dB), and `onion`'s `route` and `rung` are equal.
5. Twins: picture equal, time within 1.5 %.
6. Routes: every `miss_X` frame has route 4 (model), `model_ns` above 0, `store_full` 0; every `read_X` frame has
   route 3 (written), `model_ns` 0, and the same `rung`, `cells_kept` and `tile_keys` as the `miss_X` frame of the
   same view and repeat; `miss_X` ran before `read_X` (`order_pos`); `used_after` of both is the miss file's entry
   count plus 1.
7. `miss_X` and `read_X` pictures equal on every view (quality pass, PSNR equal).
8. Miss file: 672 bytes, 0 entries, every header field equal to `onion.bin`; on truck it is byte equal to `onion.bin`.
9. `model_ok` 1 and `net_ok` 1 in the onion file (231's record says so for all four scenes).
10. Turbo before and after every timed stage; every frame ok; tile keys of timed frames equal the quality pass.

### 1.7 Not claimed
Not a new method, not a new winner. Not a free camera. Not a GPU renderer. Not the boosted-tree mask family (231
chose `rf_union` on all four scenes; the 35 to 50 ms family never runs). Not a miss rate of real use: here every
`miss_X` frame is forced to miss by removing the stored layers; 231's own hit share on new views was 100 %.

### 1.8 Expected numbers, from 231's record
| Part | Record | Share of a 430 to 800 ms frame |
|---|---|---|
| forest zone answer (mask, 18 probes) | 17 to 19 microseconds | under 0.01 % |
| whole tree miss inside a frame (truck, `onion_cold`) | 58 to 119 microseconds | 0.01 to 0.03 % |
| network zone answer (18 forwards) | 1.0 to 2.0 ms | 0.23 % bonsai, 0.44 % truck, 0.24 % garden, 0.32 % stump |
| boosted-tree mask zone answer | 35 to 50 ms | 5 to 11 %, but the family is not in use |
| store, lookup | under 0.01 microseconds | nothing |
| twin noise in 231's run | 0.03 to 0.17 % | |

Prediction: `miss_trees` against `read_trees` cannot be told from noise (ratio 1.000 to 1.002). `miss_net` against
`read_net`: 0.2 to 0.5 % slower, visible, far under 1.5 %. Against `const_best` the answer decides, not the
inference: truck is known (0.9848). Garden is the risk: its warm `onion` was 1.0027 (range to 1.0045) and its model
answers were never timed. Network on the GPU: 231 measured 381 to 555 microseconds per forward at batch 1 with
transfer, against 54 to 106 on the CPU, so the CPU is the right place (the answer is used on the CPU); quoted, not
measured again.

## 2. Design

### 2.1 Miss file (stage `miss_files`, Python, seconds)
Per scene: `o = OC.read_onion(onion.bin)`; `m = FRAME.strip_entries(o)`; `OC.write_onion(work/onion_miss.bin, m)`.
`strip_entries` returns a copy with `key` = empty uint32, `tag` = empty int32, `rung` = empty int32, `mask` = array
of shape (0, 64) uint64; every other key unchanged (`cells`, `ladder`, `capacity`, `model_ok`, `net_ok`, `l1_ok`,
`l2_all`, `probes`, `az_step_deg`, `el_step_deg`, `dist_log_step`, `look_step_deg`, `net_tau`, `net_level_margin`,
`dom`, `extra`, `l2_mask`). The domain stays, so a view inside 231's domain misses and the model answers.

### 2.2 How each arm is produced (tool behaviour, section 3.2)
- A pair (`miss_X`, `read_X`) shares ONE table, loaded from `--onion-miss`.
- Untimed, before the arms of every (view, repeat) in the timed pass and before the arms of every view in the
  quality and dump passes: `ResetWritten()` on every pair table. The pair arms are never warmed.
- After the seeded shuffle of the arm order, if `read_X` sits before `miss_X` the two positions are swapped.
- `miss_X` frame: `OnionDecide` finds no entry, runs `ZoneTrees` or `ZoneNet`, stores the entry, all inside the
  frame's decide part (clock reads 0 and 1), as 231's code does on a miss. `read_X` frame: finds the entry (tag 3).
- Counted frames: repeats 1 to 3 of 4 (repeat 0 is the warm-up), so 96 miss frames and 96 read frames per pair and
  scene, each pair a real "model then written" inside timed frames.

### 2.3 Tool calls (per scene; `SCENE` = 231's scene flags: `--scene F --res 512 --look-at .. --up .. --demo-pos ..
--rot-order wxyz --colour display --max-keys 40000000`; `FILES` = `--onion <231 onion.bin> --onion-miss
<onion_miss.bin> --model <231 model.bin> --net <231 net.bin>`; `ARMS` = the ten `--arm name=spec` in the order of 1.4)
| Stage | Call |
|---|---|
| `quality_S` | `SCENE --cells-depth 12 --cells-out cells.json --views timed.csv FILES ARMS --quality-out quality.csv --bad-level 0.1` |
| `quality_S` (pictures) | `SCENE --cells-depth 12 --views timed.csv FILES` + arms `full`, `onion`, `miss_trees`, `miss_net` + `--dump-views <ids> --dump-dir dumps` |
| `time_S` | `SCENE --cells-depth 12 --views timed.csv FILES ARMS --timing-out timing_S.csv --repeats 4 --order-seed <23605 + slot> --overhead-out overhead_S.txt` |

Recomputed: the cells (deterministic, checked by sha256), every picture, every time. Read: everything of 1.2.
New seeds: order 23605, bootstrap 23606 (in no other config). No new views.

### 2.4 Numbers in the summary
Per scene and arm: ms per frame, ratio against `const_best` and against `base_t03` (median of per-view ratios,
95 % range by `STOP.split_bootstrap_ci`), worst and median dB, time by part with shares (decide, frustum, emit,
sort, blend), median `model_ns`. Per pair: ratio `miss_X / read_X` with range, the difference in ms, the median
`model_ns` beside it. Per zone (table "model then written"): zone key, timed views in it, counted pairs, miss frames
on route model, read frames on route written, rung. Beside it 231's record (its `onion` ratio) and my `onion` ratio.
The lead line of the report is the deciding number: `miss_trees` against `const_best`, per scene.

## 3. Files of `playground/236_onion_models_in_frame/` and their contracts

| File | Holds | Imitate |
|---|---|---|
| `README.md` | question, arms table, gate text verbatim, validity lines, how to run, limits | 232's README |
| `run_all.bat` | integrity check, then `scripts\run_flow.py`, exit code forwarded | 232's `run_all.bat` |
| `configs/onion_in_frame.json` | section 3.1 | 231's `splat_onion.json` |
| `cpp/CMakeLists.txt` | target `nosp_x236_onion_frame`; sources: `src/nosp_x236_onion_frame.cpp` and the six `x231_*.cpp` at `${NOSP_ROOT}/playground/231_splat_single_onion_cache/cpp/src`; that folder is the include directory | 231's `cpp/CMakeLists.txt` |
| `cpp/build_tool.bat` | builds into `build-variants\x236` | 231's `cpp/build_tool.bat` |
| `cpp/src/nosp_x236_onion_frame.cpp` | section 3.2 | copy of 231's main file |
| `scripts/frame_core.py` | pure functions, section 3.3 | 232's `frustum_level_core.py` |
| `scripts/run_flow.py` | stages of section 3.4 | 232's `run_flow.py` (short) and 231's time and summary stages |
| `tests/test_config.py`, `test_frame_core.py`, `test_tool_source.py`, `test_static.py` | section 5 | 231's and 232's tests |

### 3.1 Config keys (`configs/onion_in_frame.json`)
| Key | Value |
|---|---|
| `tool` | `"build-variants/x236/bin/nosp_x236_onion_frame.exe"` |
| `tool_sha256` | `""` (the main session fills it) |
| `parent_scripts` | `"playground/231_splat_single_onion_cache/scripts"` |
| `parent_pins` | map path to sha256, all `""`: `playground/231_splat_single_onion_cache/scripts/onion_core.py`, `playground/230_splat_cells_view_stop/scripts/cells_core.py`, and the twelve files `playground/231_splat_single_onion_cache/cpp/src/x231_{cells,ksplat,net,onion,policy,raster}.{cpp,hpp}` |
| `parent_manifest` | `"winning_ideas/231_splat_single_onion_cache/MANIFEST.sha256"` |
| `parent_output` | `{"full": "playground/_output/231_splat_single_onion_cache/full", "quick": "playground/_output/231_splat_single_onion_cache/quick"}` |
| `parent_output_pins` | per scene name a map with keys `timed_views`, `onion`, `model`, `net`, `quality_csv`, `truth_csv`, `cells_json`, all `""` (full run only) |
| `parent_record` | per scene: `const_level`, `const_rung`, `onion_ratio_vs_const` (0.9669, 0.9803, 1.0027, 0.9765), `onion_cold_ratio_vs_const` (0.9646, 0.9848, 1.0004, 0.9721) |
| `scenes`, `quick_scene`, `decode_confirmed`, `res`, `cells_depth`, `ladder`, `max_tile_keys` | copied from 231's config |
| `arms` | list of `{"name", "spec", "role"}` in the order of 1.4; the two constant arms carry spec `"const_best"` and the flow puts `stop:<level>` |
| `pairs` | `[{"name": "trees", "miss": "miss_trees", "read": "read_trees"}, {"name": "net", "miss": "miss_net", "read": "read_net"}]` |
| `full_arm`, `baseline_arm`, `twin_arm`, `const_arm`, `const_twin_arm`, `warm_arm`, `deciding_arm` | `full`, `base_t03`, `base_twin`, `const_best`, `const_twin`, `onion`, `miss_trees` |
| `screenshot_arms` | `["onion", "miss_trees", "miss_net"]` |
| `gate_option` | `"C"`; `gate_text` (1.5), `gate_quantifier_phrase` `"on all four real scenes"`, `gate_max_ratio` 1.015, `gate_baseline`, `gate_notes` |
| `quality` | `{"level_db": 30.0, "bad_level": 0.1, "replay_tolerance_db": 1e-6}` |
| `twin_tolerance` | 0.015 |
| `timing` | `{"repeats": 4, "warm_repeats": 1, "order_seed": 23605, "bootstrap_resamples": 2000, "bootstrap_seed": 23606, "bootstrap_alpha": 0.05}` |
| `quick` | `{"scene": "bonsai_trimmed", "res": 256, "cells_depth": 8, "repeats": 2}` |
| `stages` | section 6, each `{"estimate_seconds", "timeout_seconds", "device"}` |

### 3.2 Tool `nosp_x236_onion_frame.cpp` (copy of 231's main; every other behaviour unchanged)
| Item | Contract |
|---|---|
| `kTool` | `"nosp_x236_onion_frame"` |
| new specs | `miss_trees` (kind `ArmKind::Onion`, `pairId` 0, `pairRole` 1), `read_trees` (`Onion`, 0, 2), `miss_net` (`ArmKind::OnionNet`, 1, 1), `read_net` (`OnionNet`, 1, 2) |
| `ArmSpec` new fields | `int pairId = -1;` `int pairRole = 0;` (0 none, 1 miss, 2 read) |
| new flag | `--onion-miss FILE` (option field `onionMissPath`) |
| table slots | one `OnionRuntime` per pair, loaded with `table.Load(onionMissPath, cells, false, err)`; both arms of the pair get the same `onionSlot`; other onion arms as before from `--onion` |
| `WarmOnionArms` | skips arms with `pairRole != 0` |
| new `ResetPairs(arms, rt)` | `ResetWritten()` on the slot of every arm with `pairRole == 1`; called where 2.2 says |
| new `FixPairOrder(order, arms)` | after `ShuffleArmOrder`: per pair, swap the two entries of `order` when the read arm comes first |
| argument rules (exit 2) | a pair arm needs `--onion-miss`, `--onion`, `--model`; a net pair arm needs `--net`; `read_X` needs `miss_X` earlier in the `--arm` list; at most one arm per spec; a pair arm with `--force-route` or `--keep-dump` is refused |
| timing CSV | 231's twenty columns, then `used_after,store_full` |
| quality CSV | 231's twenty-one columns, then `used_after,store_full` |
| `used_after` | `table.Used()` of the arm's slot read after the frame, outside the clock reads; -1 for an arm without a table |
| `store_full` | 1 when the slot's `storeFull` counter rose during the frame, else 0 |
| timed loop | no allocation added; the two new values go into two new `TimingRow` fields `usedAfter` (int) and `storeFull` (int) |

### 3.3 `scripts/frame_core.py` (pure; imports `onion_core as OC` by the parent path, as 232's core imports 230's)
| Function | Returns |
|---|---|
| `strip_entries(onion)` | the dict of 2.1 |
| `strip_problems(onion, miss)` | list of texts; empty when `miss` has 0 entries and every other key equals `onion` |
| `pair_problems(timing_rows, pairs, entries_in_miss_file)` | list of texts; empty when validity line 6 holds for every (view, repeat, pair). Row keys read: `view_id`, `repeat`, `arm`, `order_pos`, `route`, `model_ns`, `rung`, `cells_kept`, `tile_keys`, `used_after`, `store_full` |
| `pair_cost(timing_rows, miss_arm, read_arm, warm_repeats)` | `{"ratios": [per view], "diff_ms": [per view], "model_ms_median": x}`; per view the median `total_ns` of each arm over the counted repeats |
| `zone_table(timing_rows, zkey_of, pair, warm_repeats)` | list of `{"zkey", "views", "pairs", "miss_model", "read_written", "rung_min", "rung_max", "model_then_written"}`; `zkey_of` maps view id to zone key |
| `replay_problems(new_rows, old_rows, arms, tol_db)` | list of texts; compares `psnr_vs_full` per (`view_id`, `arm`), and `route`, `rung` for arm `onion` |
| `gate_row(scene, option, ratio_median, ratio_hi, psnrs, limit, level_db)` | dict with `median_ratio_vs_const_ok`, `ci_upper_vs_const_ok`, `all_views_at_level` (0 or 1) and the numbers |
| `cost_row(pair, ratios, hi, limit)` | dict with `ratio_median`, `ratio_hi`, `ok` |

### 3.4 `scripts/run_flow.py` stages and stage outputs (keys of `ctx.out`)
| Stage | Does | Output key and fields |
|---|---|---|
| `source` | pins (tool, `parent_pins`, pins equal to the MANIFEST lines, scene files), reads the parent's `state.json` for the mode, checks every reused file (1.2, validity 2), power plan recorded | `parent`: per scene `{"timed_views", "timed_count", "onion", "model", "net", "quality_csv", "truth_csv", "cells_json", "const_level", "const_rung", "cells"}` (absolute paths) |
| `miss_files` | 2.1 and validity lines 8 and 9 | `miss`: per scene `{"path", "sha256", "entries_removed", "equal_to_onion"}` |
| `quality_S` (4) | first two calls of 2.3; validity 3, 4, 5 (picture), 7; screenshots of worst and median view per `screenshot_arms`; review sheet `review_S.png` | `quality_slot_i`: `{"scene", "quality_csv", "rows", "screenshots", "review_sheet", "replay_equal", "cells_equal"}` |
| `time_S` (4) | third call of 2.3; frame count 32 x 4 x 10 = 1280; `SC.timing_problems`; `pair_problems`; Turbo before and after | `time_slot_i`: `{"scene", "timing_csv", "overhead_file", "frames", "order_seed", "power_before", "power_after"}` |
| `summary` | 2.4, gate rows, `reported_arms.json`, `reports/summary.md` and `summary.json` | verdict by `GateSpec` (criteria as 231: `median_ratio_vs_const_ok`, `ci_upper_vs_const_ok`, `all_views_at_level`, each `== 1`) |

In quick mode the parent paths come from the parent's quick `state.json` (stage names `policy_bonsai`,
`quality_bonsai`, `truth_bonsai`, scene `bonsai_trimmed`), `parent_output_pins` is not used, the files are checked
against the sha256 the parent recorded, and the run ends INCOMPLETE (exit 3) by design.

## 4. Worker briefs (disjoint files; order: W1 and W2 together, then W3, then W4)
- **W1, tool.** Files: `cpp/CMakeLists.txt`, `cpp/build_tool.bat`, `cpp/src/nosp_x236_onion_frame.cpp`,
  `tests/test_tool_source.py`. Copy 231's main file and apply section 3.2 exactly. Do not copy or edit any `x231_*`
  file. Do not build. The test reads the source text and checks meanings (section 5).
- **W2, config and pure code.** Files: `configs/onion_in_frame.json`, `scripts/frame_core.py`,
  `tests/test_config.py`, `tests/test_frame_core.py`. Sections 3.1, 3.3, 6. Leave `tool_sha256` and every pin `""`.
- **W3, flow.** Files: `scripts/run_flow.py`, `run_all.bat`, `tests/test_static.py`. Section 3.4, calls of 2.3,
  numbers of 2.4. Reads W1's CSV columns and W2's keys by the names in this plan only.
- **W4, README.** File: `README.md`. Sections 1 and 7 in plain words, gate text verbatim, status "built, not run".
No worker builds, runs a flow, commits, or touches a file outside its list.

## 5. Small tests and the quick wiring run
| Test | Proves |
|---|---|
| `strip_entries` on a hand-made onion dict; written file is 672 bytes; `OC.read_onion` reads it back; a dict without entries strips to equal bytes | the miss file is the onion file minus its entries, nothing else |
| `pair_problems` on hand-made rows: a good set gives no text; read before miss, read on route 0, a rung that differs, `store_full` 1, `used_after` wrong each give one | validity line 6 is really checked |
| `pair_cost`, `zone_table` (two views in one zone), `replay_problems`, `gate_row` and `cost_row` at 1.015 and just above | the numbers and limits of the report |
| config: arms, roles and pairs agree; gate text word for word in the README; pins are `""` or 64 hex; scenes equal 231's config; every limit is twice its estimate; seeds 23605 and 23606 in no other config; `parent_record` equals 231's `summary.json` when that file is present | the declaration is the config |
| tool source: the four specs parse to the kinds of 3.2; `--onion-miss` exists; `--force-route` with `--timing-out` is still refused; both CSV headers end with `used_after,store_full`; CMake names the six parent sources by the parent's path and no local copy | the copy changed only what 3.2 lists |
| static: stage list, exit code forwarding, no import of a file outside the pinned ones | the folder passes the integrity check |

Quick wiring run (`run_all.bat --quick`, about 1 minute, limit 3): 231's quick outputs for `bonsai_trimmed`
(256 x 256, 256 cells, 3 timed views, 2 repeats). It proves: the tool takes the new flag and specs; a timed frame
on route model followed by a timed frame on route written exists (231's quick run never showed one);
`used_after` rises by 1; the CSV columns reach the flow; the replay equals 231's quick rows; the summary is written.
It proves nothing about speed. If the quick onion file has `model_ok` 0 or `net_ok` 0 the quick run says so and
stops INCOMPLETE; the full files have both at 1.

## 6. Stage estimates (limit = twice the estimate)
231's timed stages took 559, 542, 1003, 705 s for 9 arms; ten arms here: x 10/9. Quality: 32 views x 10 arms plus
the engine's parity render, from 231's ms per frame, plus the picture dumps.

| Stage | Estimate s | Limit s | Device |
|---|---|---|---|
| `source` | 30 | 60 | CPU |
| `miss_files` | 10 | 20 | CPU |
| `quality_bonsai` / `truck` / `garden` / `stump` | 200 / 200 / 350 / 250 | 400 / 400 / 700 / 500 | CPU, one thread, untimed |
| `time_bonsai` / `truck` / `garden` / `stump` | 630 / 610 / 1120 / 790 | 1260 / 1220 / 2240 / 1580 | CPU, one thread, Turbo |
| `summary` | 30 | 60 | CPU |

Total about 4220 s = 70 minutes: 53 minutes timed, 17 untimed. The owner was told "40 to 60 minutes plus 10 to 15":
the timed part is inside that range, the untimed part is a little above it, the total is at its upper end.
Under 2 hours, so no cooldown pause is due. Turbo and a quiet machine for the timed stages; no commits, no other
work while they run.

## 7. Owner points (multiple choice; no answer = the default)
- **P1, the gate.** A: reported only (a measurement; valid when the validity lines hold). B: the miss costs at most
  1.5 % more than the read (`miss_trees / read_trees`, median and upper end at or below 1.015). **C (default)**: even
  on a miss, faster or equal to the best constant within 1.5 % and 30 dB on every timed view, with B reported
  beside it with its own pass or fail. D: B and C must both hold.
- **P2, what a FAIL means.** **A (default)**: 231 stays a winner on its recorded gate; one caveat line with the
  measured figure goes to its book section, site page and app text (as idea 229 does for winner 169). B: reported in
  236's own pages only.
- **P3, the network pair.** **A (default)**: `miss_net` and `read_net` are timed and reported with their own pass or
  fail. B: left out (saves about 11 minutes; the network in a frame stays unmeasured).
- **P4, where the library code comes from.** **A (default)**: 236 compiles 231's unchanged `x231_*` sources by path,
  pinned. B: 236 keeps its own copies under `x236_*` names (the usual way of 229 to 231; the check then no longer
  runs the winner's own bytes).

## 8. Risks
- Garden: `onion` was 0.27 % slower than the constant in 231's run. A model answer there can land on either side of
  1.015; a FAIL would come from the answer the model gives, not from its inference time. The report keeps the two apart.
- The pair order is not fully random (miss always before read). The shared-cache warm state of the CPU could favour
  the second frame slightly; the twins bound that effect, and I state it in the report.
- 231's stored files are outputs, not committed files. If one was rewritten since the full run the pins stop the run.

**In force (the owner's goal of 2026-11-30, decision 404; the owner is away, so the other points take this plan's defaults):** the GATE is option 'reported only': the run is a measurement and is VALID when the twin controls and the picture checks hold; no arm passes or fails a speed criterion; the verdict is PASS when every validity line holds on all four scenes, and the summary still prints, per scene, whether miss_trees is at or below 1.015 against const_best, as a reported line with no criterion. The idea is a check, never graduates, and nothing of winner 231 is edited.
