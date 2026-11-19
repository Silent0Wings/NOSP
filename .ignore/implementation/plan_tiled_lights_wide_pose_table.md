# Plan: idea 164, tiled light lists with a wide pose table (variant of idea 148)

Status (2026-11-19): built and tested, NOT RUN. The C++ tool compiles (build-variants/x164, cpp/build_tool.bat, exit 0), its
`--self-check` passes, the tool is pinned, 45 Python tests pass, integrity (static) is OK. No quick run, no full run, no
timed benchmark. The owner decided on 2026-11-19 (owner_decisions item 159): "Yes, build 164" and the gate "Add a plain arm".
Idea 164 is a variant (a child) of idea 148, not a root.

## 1. What it is

Idea 148 gated a camera-pose table of conservative per-tile light lists against the binned build. Its table served 33 % of the
held-out views: the direction range stopped at cap_y_max 0.7, and pole cells were skipped, because the view parametrisation
used the world up (undefined at the poles). The pre-check (`.ignore/audit/precheck_148_wider_table_2026-11-18.md`) found the
cause and the room:

- 53.3 % of held-out views have the eye above the cap; 13.7 % sit at a pole.
- With cap_y_max 1.0: 12 x 6 x 6 covers 94.1 % of held-out views at about 406 MB per mesh; 16 x 4 x 4 covers 95.3 % at about
  269 MB (limit 512 MB).
- List growth over exact pairs: 4.2x (12 x 6 x 6), 5.5x (16 x 4 x 4).

Idea 164 does four things:

1. **Pole fix.** The view axis is parametrised about the eye direction with a tangent frame of the cube face the direction lies
   on (`Tangents(u, axis)` in `x164_table.cpp`; `binned_core._tangents`). That frame needs no world up. A view or lattice pose
   whose view axis is exactly vertical has no camera basis, so its cell is not filled (`skipped_degenerate`) and such views
   are served by the binned build.
2. **Wider table.** cap_y_max 1.0. Method layout `table` = 12 per cube face side, 6 bands, 6 x 6 angle cells (186 624 cells).
   Reported: `table_16x4x4` (98 304 cells) and `table_narrow148` (idea 148's own 82 944 cells, cap 0.7).
3. **Earned pass.** Every arm except `plain` builds or looks up its lists, then runs the same per-tile light loop
   (`ShadeTiles`), then the hand-off upload. Longer lists cost time in the gated number.
4. **The plain arm** (owner, 2026-11-19). `plain` = no tiling: every tile's light loop runs over ALL lights of the scene (128),
   with no list build, no lookup and no hand-off upload. Its lists are prepared once, untimed. It is the tiled counterpart of
   drawing the whole mesh.

## 2. Gate: DECLARED by the owner 2026-11-19

"Add a plain arm": the standard gate with the plain arm as its whole-frame counterpart (PLAYGROUND_RULES sections 16 and 17).
The declared note: "DECLARED by the owner 2026-11-19 (multiple choice: 'Add a plain arm'; the standard gate, PLAYGROUND_RULES
sections 16 and 17)". The gate sentence is `GATE` in `scripts/binned_core.py`; config `declared: true`.

- Per size tier (T100k, T250k, T500k), idea 96's 9 merged meshes, idea 106's light set (128 point lights), the held-out far
  cap views of idea 140's run (pinned).
- Each mesh enters with its worst of 3 draw-order seeds (1337, 2024, 7), once against the binned build and once against the
  plain arm (`binned_core.worst_seed_median_ci`: the percentile CI of idea 93's statistic, resampled jointly across the tier's
  meshes, 10 000 resamples, seed 20261109).
- The method's whole cost (lookup or miss-path build + the per-tile light loop + hand-off) is below the binned baseline AND
  below the plain arm: median over the tier's meshes < 1 and CI upper < 1 against each.
- Zero missed (tile, light) pairs against the exact lists on the held-out views (hard condition).
- The table serves at least 50 % of the tier's held-out views, else INCOMPLETE.
- A/A control per tier (binned timed twice, alternating): CI half-width at most 0.5 %, ratio within 0.25 % of 1, else
  INCOMPLETE. Renderer must be the RTX 3080, else INCOMPLETE.
- Kept from idea 148: a PASS is unearned when the table lists hold more than 10 % more pairs than exact, or when the cold call
  (cell evicted) is not faster than the binned cold call.
- Reported only: the 16 x 4 x 4 and narrow layouts, the exact lists (oracle), memory, growth, cold calls.
- Holes (wrongly hidden parts) are never a criterion.

## 3. Baselines and what is counted

- Gated baselines: the binned build (boundary planes, column and row bit sets, AVX2, single thread) with the per-tile loop and
  the same upload; and the plain arm (every tile's loop over all lights, nothing else).
- Method: the wide table (key, lookup or binned miss path, per-tile loop, upload).
- Reported arms: 16 x 4 x 4, narrow148, the oracle (finished lists copied), the A/A twin (binned_b; a control, not a method).
- Counted in the gate: every cost of the method. Same views, same rounds, same timer for every arm.

## 4. The four failure sources (pre-check)

1. **Model fits the data?** No network. The table is built by geometry; there is no training and no model.
2. **Data dense and good enough?** The table is built for every cell by geometry. Coverage was measured in the 2026-11-18
   pre-check: 94.1 % (12 x 6 x 6), 95.3 % (16 x 4 x 4) of held-out views. The gate requires 50 %.
3. **Inference format fast?** The lookup is one key computation, a prefix sum over 256 counts and one copy. The miss path is the
   binned build (native, AVX2).
4. **No CPU inference for GPU work, hand-off included?** The method is CPU work (the binned build's own work, the lookup); the
   hand-off uploads the lists to two GL buffers, counted in the timed call. No network runs on any device.

Room: the pre-check gives list-path numbers only (table-path list gain over binned: 55.9 % (8 x 6 x 6), 61.5 % (12 x 6 x 6),
61.3 % (16 x 4 x 4)). Whole-frame room is not stored; the full run answers it against both baselines.

## 5. Build and checks (done 2026-11-19)

- Build: `cmd //c "playground\164_tiled_lights_wide_pose_table\cpp\build_tool.bat"` (configures and builds into
  `build-variants/x164`). The first build failed on one undeclared name (`table` in the profile pass; the flush used a name
  out of scope). Fixed: the flush takes the unit's own table. The table magic was written as `X148` and read as `X164`
  (fixed to `X164`). The pole self-check expected every pole view to hit; a view whose cell has an exactly vertical centre or
  lattice pose is not filled by design, so the check now requires that a hit keeps every exact pair and a miss is served by the
  binned build.
- Self-check (`--self-check`): binned = brute force pair for pair (AVX2 and scalar); table no missed pair on random poses of
  its cells; pole cells 560 of 576 filled; 1500 pole poses with 224 997 exact pairs and 0 missed; the four pole views all miss
  (their cells are not filled); the per-tile loop sums each tile's list; the table file round trips. The one table it builds
  (4 x 2 x 3 cells, 64 lights): 1728 cells, 1712 filled, 6.49 MB. No layout size is measured by the self-check.
- Python tests (`tests/test_wide.py`): 45 pass.
- Pins: `pin_config.py` filled the tool's pin (sha256 of the built exe) and the rest; `--check`: 62 keys, 0 changed, 0 problems.
- Integrity: `integrity.py --static 164_tiled_lights_wide_pose_table`: OK.

## 6. Quick and full runs (not started)

- Quick: `run_all.bat --quick`. One real tier mesh (T100k_1), 36 views (the head of the held-out files), the full-run rounds
  (warm-up 5, 20 rounds, inner 512), the real layouts, all 7 arms (binned, binned_b, oracle, plain, table_wide, table_16x4x4,
  table_narrow148), one seed. Writes `quick/estimate.json`, `quick/reported_arms.json`, `quick/verdict.json`.
- Estimate: taken from idea 148's COMPLETED full run (pinned state.json: measured seconds per mesh, its table fills), scaled by
  views, picks (256 to 512), arms and cells; all 9 meshes, 3 seeds, all 7 arms and the 3 fills per mesh. The quick run's own
  times are a cross-check only (start-up included). Computed from 148's record: about 87 minutes (timed about 78, fills about
  8); a run passing 150 % of it (about 130 min) is stopped and parked. Over 3 hours: loud, and the arms to drop first are
  table_narrow148, then table_16x4x4.
- Full: `run_all.bat`, starts only when `quick/estimate.json` says 180 minutes or less.

## 7. Known limits

- The per-tile loop is a stand-in for shading (one weight per light summed per tile), not the renderer's shading.
- Warm cache for the gated sample (the cell is reused); the cold calls are reported with the cell evicted.
- Growth above 10 % still makes a PASS unearned; the list growth is measured per mesh and reported.
- The table is conservative by its lattice bound and by the count on held-out views, not by a proof over every pose.
- No depth bins (idea 106's tile test has no near or far plane).
- The estimate's fill part is scaled from idea 148's narrow table; the quick run's fills are the check.
- The catalog card of the README is generated from `doc/ideas/catalog.json` and still reads "not declared" until the main
  session updates the catalog.

## Execution log

- 2026-11-19 (tools/runq/record_verdict.py): full run PASS 3/3: median_ratio_vs_binned 0.5620 at T100k, 0.5754 at T250k, 0.5798 at T500k; ci_upper_vs_binned 0.6098 at T100k, 0.6213 at T250k, 0.6317 at T500k; median_ratio_vs_plain 0.1300 at T100k, 0.1333 at T250k, 0.1351 at T500k; ci_upper_vs_plain 0.1410 at T100k, 0.1443 at T250k, 0.1470 at T500k; missed_pairs 0 at T100k, 0 at T250k, 0 at T500k; pooled A/A ratio 0.9997-1.0005, half-width 0.0005653-0.000726. Hardware record VALID. owner_decisions item 164.
