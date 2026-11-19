# Plan: part level of detail as a table (variant of idea 154) - pre-check

Date: 2026-11-18. Todo: `part-lod-table-variant` (owner, multiple choice 2026-11-18 14:40: "Rest 150, table variant of 154").
Status: BUILT 2026-11-18 (playground/159_part_lod_table, sections 9-14). Tool built and self-checked; NO flow run, NO timed run. The gate is DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138): gate against the distance rule only, 40 dB floor, whole mesh reported only. Scripts: `C:\Users\Gica\AppData\Local\Temp\claude\a6b8ec732ca27106\ee711c67-63be-4980-a173-79cb51cd70d4\scratchpad\lod_table\` (`final.py`, `room.py`, `extra.py`, `analyse.py`, `load.py`; outputs `precheck_mesh.json`, `precheck_time_124.json`, `room_124.json`).

Verified = read from a recorded file or reproduced exactly. Inferred = estimated by a model stated below.

## 1. The idea in plain words

Idea 154 picks a level of detail (LOD) per mesh part from the camera position. Level 0 is the full part, level 1 about 50 % of its triangles, level 2 about 20 %, level 3 is not drawn. A network learned those choices, and at run time it ran on the GPU for every frame. The live network was 7 times slower than the plain distance rule (decision 170 us against 3.6 us, verified, T100k_1 quick run), so the live form is at rest.

The table variant changes only where the answer comes from:
- **Where a network runs:** only ahead of time, to label the poses. Labels can also come straight from the exact error fit (no network at all). At run time there is no network and no inference.
- **Run time:** the camera's region (a bucket) gives a row index; the row holds one level per part; a lookup of about 55 ns (idea 145's measured cost). The levels go to the draw as indirect draws.
- **Bucket:** the same keying as ideas 73 / 132 / 145 (cube cell of the unit direction from the rig centre, times a distance band of the shell). Verified in `playground/73.../table_core.py` and `132.../bucket_answer_core.py`.
- **Merge (safe rule):** per bucket and per part, the FINEST level any training pose of the bucket asks for (level 0 is finest, 3 coarsest). Verified definition: level = min over the bucket's poses.
- **Table T2 (keeps the distance rule's far coarsening):** per bucket, per distance band of the part (the distance rule's own level 0/1/2 for that pose and part), the finest level among poses of that band. Lookup then needs the part's band from the camera distance (the distance rule's per-part compute).

## 2. Pre-check tables

Data used (all recorded, nothing re-run):
- Idea 154 quick, real mesh T100k_1 (92,507 triangles, 1,464 parts): 1,471 labelled training poses (1,224 from idea 95 + 247 extra), 216 held-out cap views, recorded best-case, distance and learned/constant draws with per-view times, PSNR, kept triangles.
- Idea 124 full run, 9 meshes (T100k_1-3, T250k_1-3, T500k_1-3): 1,224 training poses per mesh, 216 cap views, labelled sse, recorded draw times for distance, learned (3 seeds), constant, full.
- Recorded checks: the best-case levels and the distance levels were recomputed from the stored label tables and match the recorded files exactly (100 %). The distance rule's kept triangles match (46,253 recorded against 46,253.5 nominal).

### 2.1 Triangles: what a table keeps (T100k_1, held-out views, nominal triangles)

| arm | triangles drawn (mean per view) | holes (visible parts dropped, mean) | estimated share under 40 dB |
|---|---:|---:|---:|
| whole mesh | 92,507 | 0 | 0 % |
| distance rule | 35,623 | 0 | 0 % (recorded) |
| best case (oracle labels) | 10,555 | 0 | 9.3 % recorded |
| T1 cube 2x2 x 3 bands (24 cells) | 15,042 | 41 | 48 % |
| T1 cube 4x4 x 3 bands (96 cells, the 73/132 key) | 15,973 | 35 | 39 % |
| T1 36 directions x 3 bands | 18,875 | 25 | 33 % |
| T1 cube 8x8 x 6 shells | 13,074 | 53 | 52 % |
| T2 36 directions x 3 bands | 16,732 | 30 | 36 % |

Notes: nominal triangles use the level fractions 1 / 0.5 / 0.2 / 0. The tool's own kept counts do not follow those fractions exactly (the best-case arm: recorded 15,757 against 10,555 nominal, i.e. +49 %; the distance arm: exact). So triangle counts below are nominal and carry that uncertainty.

### 2.2 Estimate of the 40 dB share (the estimator is biased)

The PSNR of a view is estimated from the stored squared-error table of its levels, anchored on the recorded distance-rule PSNR of the same view. Validation on the best case (recorded, T100k_1): estimate minus recorded has mean +6.0 dB and sd 4.4 dB. The estimate is therefore OPTIMISTIC: it puts the best case at 0 % under 40 dB where the recorded share is 9.3 %. All table shares below are LOWER BOUNDS (inferred).

Merging to finer levels can only reduce the error that the levels choose, but holes (a visible part dropped because no training pose of the bucket saw it) dominate the error. The counts in 2.1 show it: the oracle has 0 holes; the tables have 25 to 53 holes per view. Test (`extra.py`): a rule "never drop a part that some training pose sees" removes all holes. On T100k_1 with the 36-direction grid it lowers the estimated share under 40 dB from 33 % to 9 % (verified arithmetic on the same estimator), and it raises triangles to 27,587 (about 77 % of the distance rule's count). The share would shrink; it does not reach the 10 % best-case limit by the estimate alone, and that estimate is optimistic.

### 2.3 Coverage: the held-out views lie where no training pose is (verified)

The 216 held-out cap views have direction height y between 0.723 and 1.0 from the rig centre. Only 0.1 % of training poses have y above 0.7 (max 0.751). Consequence: 93 % to 94 % of held-out views fall in an empty bucket of the 96-cell key (99 % to 100 % of the 384-cell key) (filled from the nearest bucket, the same rule as idea 132); the 36-direction key has 36 % empty. This is a property of the gate's held-out set, not only of the table. A real table will meet views in regions its labels cover, so this part of the test is harsher than real use. Owner question (section 7).

### 2.4 Time: what the recorded arms say (verified arm times, inferred table times)

Recorded draw-only medians per tier (idea 124 run, per view median over views, mean over meshes): T100k: full 26.7 us, distance 17.2 us, learned 8.8 us, constant 8.1 us. T250k: full 51.0, distance 38.1, learned 15.4, constant 13.0. T500k: full 99.9, distance 59.6, learned 31.9, constant 19.2. Idea 124's gate tables pool these per view with PSNR charge; they show learned / full 0.69 at T250k only because 51-71 % of its views are charged at full time (verified in 124's gate summary).

Model (inferred): draw time = a + b x nominal triangles, fitted on the recorded arms per tier:
- T100k: a = 3.3 us, b = 0.33 ns per triangle, r2 0.73, median error 34 %.
- T250k: a = 4.8 us, b = 0.27 ns, r2 0.82, median error 33 %.
- T500k: a = 7.4 us, b = 0.25 ns, r2 0.90, median error 28 %.
Per-view error is large; sums over 216 views are more stable but still model-based.

Two tool builds disagree (verified): on T100k_1, idea 124 gives distance / full = 0.65 and constant = 8.1 us; idea 154 gives distance / full = 1.25 (30.7 us draw + 3.6 us decision) and constant = 29.9 us at the same 17,516 triangles. The levels path cost differs by about 20 us between the two tools. The table's time room therefore depends on the draw path, which is not settled. On 154's path the model has no triangle dependence at all (r2 0.03), so the T100k time room cannot be read from triangles there.

### 2.5 Room per tier (inferred from 124's arms, with the 40 dB floor charged at full time)

Frame time of a table = a + b x nominal triangles for views above the floor; the whole-mesh time for views estimated under the floor; ratio = sum over the 216 views of all meshes in the tier.

| tier | table variant | vs distance rule | vs whole mesh | estimated share under 40 dB |
|---|---|---:|---:|---:|
| T100k | T1, 36 dir x 3 bands (best of the set) | 0.74 (room 26 %) | 0.53 | 29 % |
| T100k | T1, 96 cells x 3 bands | 0.76 (room 24 %) | 0.54 | 35 % |
| T250k | T1, 36 dir x 3 bands (best) | 0.69 (room 31 %) | 0.49 | 24 % |
| T250k | T2, 96 cells x 3 bands | 0.73 (room 27 %) | 0.52 | 38 % |
| T500k | T1, 36 dir x 3 bands (best) | 0.84 (room 16 %) | 0.55 | 38 % |
| T500k | T2, 36 dir x 3 bands | 0.90 (room 10 %) | 0.59 | 47 % |

Measured on T100k_1 by idea 154's own path (not a table, the best-case oracle): 0.727 of the distance rule, 0.909 of the whole mesh. Under that path a table would sit near the whole-mesh time (room against the whole mesh about 9 %, or less after holes), not near the 53 % of 124's path. The room against the whole mesh is therefore between 9 % and 47 % depending on the tool path (inferred; not settled).

Per tier, "room above about 2 %" holds against the distance rule on every tier, on paper. The problem is quality, not time: every table variant is estimated under the 40 dB floor on 24 % to 72 % of held-out views, against a limit of 10 % that the oracle itself only meets at 9.3 %. A table cannot beat its own oracle's quality, so the best-case stage of the gate would stop it.

### 2.6 Table size and lookup (verified sizes; lookup from 145)

Table bytes = keys x parts (one byte per part, level in 2 bits would quarter it):
- 36 dir x 3 bands (108 keys), T1: 158 KB (T100k_1), about 0.2 MB (T100k_2), 0.68 MB (T500k_1). T2 is three times that.
- 96 cells x 3 bands (288 keys), T1: 0.42 MB (T100k_1), 1.8 MB (T500k_1). T2: 1.3 MB to 5.5 MB.
- 24 cells x 3 bands (72 keys), T1: 0.1 MB to 0.45 MB.
- 384 cells x 6 shells (2,304 keys), T1: 3.4 MB (T100k_1), 14.6 MB (T500k_1).
Lookup: about 55 ns (idea 145, measured). T2 also needs each part's distance band: the distance rule's compute, about 3.6 us at p50 on 154's GPU path (verified there) - this cost must be counted.

### 2.7 Poses per bucket (verified counts)

Training poses: 1,224 per mesh (quick run 1,471 with extras). Poses per filled bucket (median, min to max): 36 dir x 3 bands: 7 (2 to 32), 102 of 108 filled. 96 cells x 3 bands: 3 (1 to 20), 252 of 288 filled. 24 cells x 3 bands: 10 (1 to 48), all 72 filled. 384 cells x 6 shells: 1 (1 to 2), 1,170 of 2,304 filled. More poses are needed for coverage of the top cap (2.3), not for density in covered buckets. Idea 154's full run plan has 4,481 poses per mesh (1,224 + 3,257): 3.7 times the quick run.

## 3. Verdict

**REST at the pre-check, on the quality floor, not on time.**

- Room on time, from recorded arms and the model above: positive on every tier against the distance rule (about 16 % to 31 % for the best variant per tier, inferred). So the owner's room test alone would say build.
- Quality: every table variant is estimated under 40 dB on 24 % to 72 % of held-out views (lower bound). The oracle best case is at 9.3 %, which is already at the 10 % limit. A table adds holes on top of the oracle's labels, so it cannot pass the best-case stage that the owner's rule already sets.
- The table as specified would therefore be stopped at its first measurement. Building it is worth it only if the owner accepts one of: (a) a table that never drops a part any training pose sees (estimated share 9 % on T100k_1, triangles about 77 % of the distance rule's, inferred from the optimistic estimator); (b) training poses that cover the top cap (section 2.3), which the gate's held-out set currently lies outside.

Recommended granularity if built: 36 directions x 3 distance bands (108 keys). It has the fewest holes, the fewest empty held-out buckets (36 %) and the lowest estimated share under the floor of the sets tried. Its table is 158 KB on T100k_1.

## 4. Design, IF the owner declares a build

1. Label fit on the GPU: the margin labels (idea 154's `labels_margin`, 45 dB budget) on training poses, plus the never-drop rule (a part visible in any training pose is never level 3).
2. Bucket merge: per bucket and per part the finest level (T1); T2 adds the distance-band split. Empty buckets take the nearest filled bucket of the same band (as idea 132), and this share is reported.
3. Table file: one header (keys, parts, granularity name, source hash), then key x part uint8 (or 2-bit packed); written once per mesh and tier; read at start-up; no network file.
4. Tool arm: the levels for a view are looked up on the CPU (about 55 ns) and submitted as indirect draws. Draw path: merged ranges of one resident buffer, as idea 145 (not one indirect entry per part), because the per-part draw count set the time on 154's path. The levels are chosen before timing (CPU lookup), so the timed number includes the lookup, and the distance band compute for T2.
5. Baselines in the same run: the distance rule on the same draw path (its levels computed on the GPU, as 154), and the whole mesh in one draw call. The best case (oracle labels) is reported as an arm.
6. Floor: a view under 40 dB PSNR against the full-detail render is charged the whole mesh's time for that arm (as 124 and 154).

## 5. Gate (DECLARED 2026-11-18)

DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138): gate against the distance rule only, 40 dB floor, whole mesh reported only.

Owner's standard gate (2026-11-18): the whole frame time below the strongest baseline (the distance rule) AND below the plain whole-mesh draw; every mesh size (T100k, T250k, T500k); worst of 3 seeds per mesh; the 95 % bootstrap CI upper end below 1 (10,000 resamples, whole directions, seed 20261109); every cost counted inside the timed number (lookup, distance band compute for T2, level upload if any); the baseline on the same device path; holes reported only.

Quality floor: keep the 40 dB floor with the whole-mesh charge. It is stricter than the standard template, so it fits the template as a charge. Note the owner's list puts "a quality floor" outside the template; the owner should confirm this once. Recommendation: keep it. Without it the table would look better by dropping visible parts (2.2).

Pooled A/A control per tier (two uploads of the full mesh): half-width at most 0.5 %, ratio within 0.25 % of 1 (as 124 and 154).

## 6. Measurement risks (verified)

- Two tool builds time the same arm differently by about 20 us (section 2.4). The table must be timed in its own tool; the numbers in 2.5 are estimates from 124's path.
- Tool kept counts are not reproducible from `groups.csv` with nominal fractions (best case +49 %). The triangle counts are nominal.
- The estimator is biased (+6 dB on the best case). Any PSNR claim needs a measured PSNR in the table's own run.
- The gate's held-out set is outside training coverage (2.3).

## 7. Open questions (for the owner, multiple choice when built)

1. Quality rule: keep the 40 dB floor with the whole-mesh charge (recommended), or relax it? The floor alone decides the verdict.
2. Coverage: add training poses over the top cap (y above 0.7), or keep the held-out set outside coverage on purpose? The second makes the table look worse than real use.
3. The "14-row" granularity named in the request: no such key was found in 73, 132, 145 or 154. Used the 24-cell grid (6 faces x 2 x 2) instead. Owner to say if a different key was meant.
4. The never-drop rule (section 3, option a): accept it as the table's rule?
5. Draw path: merged ranges (145) or per-part indirect (154)? Recommended: merged ranges.

## 8. Not done

- No table was built, no tool run, no flow run, no git change, no edit to any idea folder or to the todo file.
- Idea 154 was not re-run. The T250k and T500k times are 124's recorded arms; no per-view levels were recorded for them, so their kept counts are nominal from the stored labels and their floor shares are estimates.
- The 154 quick run has one tier mesh; the table claims for T100k_1 use it and T100k_2 / T100k_3 from 124.


## 9. Build (2026-11-18, the build wave)

- Folder `playground/159_part_lod_table/`: README card, `configs/part_lod_table.json` (pins filled by `.ignore/context/tools/pin_config.py`; `gate.declared` false), `scripts/run_flow.py` (shared pipeline), `scripts/table_core.py`, `cpp/` (tool, `x159_table.hpp`, shaders, CMake, `build_tool.bat`), `tests/test_part_lod_table.py` (21 tests), `run_all.bat`.
- Tool: `build-variants/x159/bin/nosp_x159_part_lod_table.exe` (MSVC, Release, built with `build_tool.bat`; no warnings in the build log). `--self-check` ok; `--gpu-check` ok (a 128 x 128 hidden-window render of the select pass and the indirect draw against the CPU; not timed).
- Checks run: `integrity.py --static 159_part_lod_table` OK (no-fake-data, launcher, verdict-matches-gate); CPU-network scanner `tests/lint/test_no_cpu_network_work.py` 10 of 10; unit tests 21 of 21.
- Not run: any flow (quick or full), any training, any timed benchmark, any git change.

## 10. Design as built (where it differs from the pre-check, section 4)

- Key: 36 directions (a fixed Fibonacci lattice, unit vectors from the rig centre) x 3 distance bands (edges at the one-third and two-third quantiles of the label poses' distances to the rig centre). Row = 3 x direction + band, rows 0 to 107. Held-out views are used for nothing in the build.
- Label poses (new, for the top cap, section 2.3): per seed, a lattice over the WHOLE sphere on every shell of the mesh, kept only when at least `cap_guard_deg` (6) from every held-out direction. The parent's `extra_poses` rule (the nearest pose must be a training pose) is NOT used: it removes every direction near the cap, which is why idea 154 has no top-cap labels. The seed is the lattice's phase (`seed_phase`); there is no network to seed.
- Labels: the margin labels at 45 dB (154's `labels_margin`; a visible part is never dropped); the distance rule fitted on the training views at 40 dB, unchanged from 154.
- Merge: per row the finest level of its label poses (min); then the never-drop rule: a part visible in any label pose is at most level 2 in every row; an empty row copies the nearest filled row (direction first, then band) and is counted.
- Tool: the table (every row, packed 4 levels per word) is uploaded ONCE. Per frame: the CPU lookup of the camera's row (timed), the row's word offset as one uniform, the select pass (mode 2 reads `levelWords[wordBase + g/4]`), one indirect multi-draw. The draw path is 154's per-part indirect commands (one command per part), not 145's merged ranges: pre-check question 5 is still open and was not decided here.
- Self-check of the arms: the table arm's levels are read back after each view and compared with the table row on the CPU (a difference ends the run); the flow compares the tool's chosen row with the numpy lookup on every view.
- Timing: 512 draws per timer query, warm-up 5, 20 rounds (quick: 3); frame = max(GPU time, CPU time without the lookup) + the lookup, corrected by one calibrated clock pair; the sum (GPU + CPU without lookup + lookup) is reported beside it (idea 147's habit).
- Arms: full, full_b (A/A), the distance rule (GPU, no lookup), one table arm per seed, the best case (per-view labels, an oracle).
- Gate: DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138): gate against the distance rule only, 40 dB floor, whole mesh reported only. Per tier, worst of the seeds: table / distance rule below 1 (median over the tier's meshes), its CI upper below 1, and the 40 dB floor holds (at most 10 % of the tier's table views under 40 dB; a view under 40 dB is charged the whole mesh's time). The whole mesh ratio is reported beside it, never gated. Holes reported only. `model_scored=False`. The A/A control and the RTX 3080 check stay (INCOMPLETE when they fail).

## 11. What was copied, from where

- From idea 154 (parent): the margin labels, the distance rule and its fit, the level and hole shares, the PSNR floor charge, the best-case findings, the percentiles, the quick-run scaling, the pose CSV writer (`table_core.py`, copied by AST, network parts left out); the tool's labels mode, its draw CSV layout, its GL helpers, geometry and scene code, its frame timer (`nosp_x159_part_lod_table.cpp`, copied by line ranges); the select shader (edited: word offset instead of the network).
- From winner 145 (read; the pattern copied, not the code): the keyed direction-and-band table with a nearest-row lookup, the frame cost rule (the longer of GPU and CPU per draw, plus the decision), the 55 ns lookup figure. The lookup is written again in `x159_table.hpp`.
- From idea 147: the table gate declared not model-scored; the sum of the parts reported next to the gated time.
- Shared pipeline pieces, loaded by path from idea 96's flow: the GPU CSV checks, the pooled ratio and CI, the mesh source, the tier list.

## 12. Estimate (planned from the rates in the config, NOT measured)

- Quick run (T100k_1, 1 seed, 3 rounds, about 1,590 label poses assumed: 1,224 training + 216 cap + about 150 sphere): labels about 57 s, best case about 46 s, draw about 80 s, total about 3 min. Under the 5 min quick limit on paper.
- Full run (9 meshes: three tiers at 100k, 250k and 500k triangles assumed; about 7,140 label poses per mesh; 3 seeds; 20 rounds): labels about 0.64 h, best case about 1.1 h, draw about 3.0 h, total about 4.8 h. OVER the 3 h rule (owner, 2026-11-18): the estimate stage BLOCKS a full run. With 10 rounds instead of 20 the same arithmetic gives about 2.7 h. That change is the owner's decision (timing settings), not made here.
- The estimate stage of the flow prints the real figures from a completed quick run; the full run takes no number without one.

## 13. Risks

- Quality first: the pre-check found the best case itself at 9.3 % of views under 40 dB on T100k_1 (limit 10 %). A table cannot beat its own labels, so the `best_case` stage may stop the full run with FAIL. This is the decisive risk and is not measured yet.
- Holes: a part no label pose saw can be dropped by the table; the never-drop rule covers only the parts the label poses saw. Holes are reported, never pass / fail.
- Time: the pre-check's room (16 % to 31 % on paper) came from idea 124's recorded arms; two tools disagreed by about 20 us on the same arm (section 2.4). The table's room is settled only by this tool's own run.
- Clock reads inside the frame: each timed lookup has two clock reads; the correction is one calibrated pair. A residual error is possible.
- Coverage: the top-cap label poses depend on the guard angle; their share is reported by the poses and table stages, not known yet.
- Seeds are lattice phases: the worst of three may be close to the median; they are not independent samples.
- Full run over 3 h (section 12).

## 14. Unverified before the quick run

- Table coverage per row (poses per row, empty rows, top-cap rows): needs the poses and labels stages.
- The lookup's real cost in this tool and the clock-pair correction.
- Frame times of the table, the rule and the whole mesh on T100k_1 (the best-case stage is the first test).
- PSNR and holes of the table arms.
- The planning rates in the config (`render_s`, `table_pose_s`, `frame_triangle_s`): the quick run's recorded seconds replace them.
- The sphere label-pose counts and the kept share (guard 6 degrees).
- The flow's CSV reading (`read_draw`) against a real draw run: never run.

## Execution log

- 2026-11-19 (tools/runq/record_verdict.py): full run FAIL: best_case_vs_distance 0.7267 at T100k, 0.7848 at T250k, 0.8668 at T500k; best_case_floored_share 0.2546 at T100k, 0.5509 at T250k, 0.4660 at T500k. Hardware record VALID. owner_decisions item 161.
