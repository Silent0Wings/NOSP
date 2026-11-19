# Plan: idea 164, tiled light lists with a wide pose table (variant of idea 148)

Status (2026-11-18): folder built, tool source written, tests pass in Python; the C++ tool is NOT built yet (the build
step was refused by the auto-mode permission check this session). Nothing has been run, timed or measured. Idea 164 is a
variant (a child) of idea 148, not a root.

## 1. What it is

Idea 148 gated a camera-pose table of conservative per-tile light lists against the binned build. Its table served 33 %
of the held-out views: the direction range stopped at cap_y_max 0.7, and pole cells were skipped, because the view
parametrisation used the world up (undefined at the poles). The pre-check (`.ignore/audit/precheck_148_wider_table_2026-11-18.md`)
found the cause and the room:

- 53.3 % of held-out views have the eye above the cap; 13.7 % sit at a pole.
- With cap_y_max 1.0: 12 x 6 x 6 covers 94.1 % of held-out views at about 406 MB per mesh; 16 x 4 x 4 covers 95.3 % at
  about 269 MB (limit 512 MB).
- List growth over exact pairs: 4.2x (12 x 6 x 6), 5.5x (16 x 4 x 4). Idea 148's rule marked such a PASS unearned, since its
  extra pairs were not shaded in the timed work.

Idea 164 does three things:

1. **Pole fix.** The view axis is parametrised about the eye direction with a tangent frame of the cube face the
   direction lies on (`Tangents(u, axis)` in `x164_table.cpp`; `binned_core._tangents`). That frame needs no world up, so no
   pole is special. The cube-map cell key was already pole-free. Cells whose lattice contains an exactly vertical view axis
   (no camera basis) are the only skipped cells (counted as `skipped_degenerate`).
2. **Wider table.** cap_y_max 1.0 (no cap skip). Method layout `table` = 12 per cube face side, 6 bands, 6 x 6 angle cells
   (186 624 cells). Reported beside it: `table_16x4x4` (16 per side, 4 bands, 4 x 4) and `table_narrow148` (idea 148's own
   8 x 6 x 6 with cap 0.7).
3. **Earned pass.** After the list build or lookup, every arm runs the same per-tile light loop (`ShadeTiles`: for each
   tile, the sum of one per-light weight over its list), then the hand-off upload. Longer lists cost time in the gated
   number. The weights are computed once per view, untimed, the same for all arms.

## 2. Gate (PROPOSED, declared under the owner's standard-gate authorisation; the main session confirms)

Authority: PLAYGROUND_RULES sections 16 and 17, owner_decisions items 138 and 140. The gate text is `binned_core.GATE`.
Summary:

- Per size tier (T100k, T250k, T500k) on idea 96's 9 merged meshes, idea 106's light set (128 point lights), the held-out
  far cap views with idea 106's offsets, as idea 148 uses them (read from idea 140's recorded run, scene pins only).
- Each mesh enters with its worst of 3 draw-order seeds (1337, 2024, 7). The tables are built once per mesh.
- The median over the tier's meshes of the pooled whole cost of the method (key, lists or binned miss path, per-tile
  loop, hand-off) divided by the binned build's whole cost, is below 1; the upper end of the 95 % bootstrap CI (10 000
  resamples, seed 20261109, joint over the tier's meshes) is below 1.
- Zero missed (tile, light) pairs against the exact lists on the held-out views (hard condition).
- The table serves at least 50 % of the tier's held-out views, else INCOMPLETE.
- A/A control per tier (binned timed twice, alternating): CI half-width at most 0.5 %, ratio within 0.25 % of 1, else
  INCOMPLETE. Renderer must be the RTX 3080, else INCOMPLETE.
- Kept from idea 148: a PASS is unearned when the table lists hold more than 10 % more pairs than exact, or when the cold
  call (cell evicted) is not faster than the binned cold call.
- Reported only: the 16 x 4 x 4 and narrow layouts, the oracle, memory, growth, cold calls.

**Whole-frame plain arm: none.** The standard gate asks for the whole-mesh draw as well. This idea has no plain
(untiled) whole-frame arm, so that comparison is not made. The main session takes this to the owner.

**Interpretation to confirm:** "each mesh's worst of 3 seeds" is read as 3 draw-order seeds of the timing (each seed a full
timed run of the mesh's views), the worst ratio per mesh enters the gate.

## 3. Baselines and what is counted

- Gated baseline: the binned build (boundary planes, column and row bit sets, AVX2, single thread), with the per-tile
  loop and the same upload. Same views, same rounds, same timer.
- Method: the wide table (key, lookup or binned miss path, per-tile loop, upload).
- Reported arms: 16 x 4 x 4, narrow148, the oracle (finished lists copied, then the same loop and upload), A/A twin.
- Counted in the gate: every cost of the method. Holes are not a criterion.

## 4. The four failure sources (pre-check)

1. **Model fits the data?** No network. The table is built by geometry; there is no training and no model.
2. **Data dense and good enough?** The table is built for every cell by geometry (no training views needed). Coverage was
   measured in the 2026-11-18 pre-check: 94.1 % (12 x 6 x 6), 95.3 % (16 x 4 x 4) of held-out views. The gate requires 50 %.
3. **Inference format fast?** The lookup is one key computation, a prefix sum over 256 counts and one copy. The miss path is
   the binned build (native, AVX2).
4. **No CPU inference for GPU work, hand-off included?** The method is CPU work (the binned build's own work, the lookup);
   the hand-off uploads the lists to two GL buffers, counted in the timed call. No network runs on any device.

Room: pre-check numbers only. Table-path list gain over binned, on the list path, 55.9 % (8 x 6 x 6), 61.5 % (12 x 6 x 6),
61.3 % (16 x 4 x 4). Whole-frame room is not stored (the parent did not store frame time), and extra pairs cost shading
time, so the pre-check cannot say how much of the list-path gain survives the per-tile loop. The full run answers that.

## 5. Build and checks

- Tool: `cpp/nosp_x164_wide_pose_table` (standalone, `build-variants/x164`). Compiled by path: idea 106's `x106_tiles`,
  idea 97's `x97_gl_timer` (GlString) and `src/tools/PowerStatusWin.cpp`. No ONNX Runtime, no idea 140 code.
- Self-check: binned = brute force on random lights (AVX2 and scalar); table: no missed pair on random poses of its cells,
  pole-face cells filled (at least 90 %), poses straight above and below the ball and just off them keep every exact pair,
  the per-tile loop sums each tile's list; file round trip; draw-order rule.
- Python tests (`tests/test_wide.py`, 23 tests, run now and passing): face frame orthonormal at the poles; pole cells round-trip
  their keys; numpy mirror of the fill keeps every exact pair at and near the pole; memory formula and limit; estimate scale
  and the 3-hour stop; gate pass, fail, missed-pair fail, the 50 % coverage guard, the CI upper end; unearned rules; table
  magic; the config layouts and pins; no network in the config.
- The tool's own `--self-check` must be run after the build (the main session), and the tool pinned in the config
  (`tool_sha256` is empty; the flow stops INCOMPLETE until then).

## 6. Quick and full runs

- Quick: `run_all.bat --quick` times one real tier mesh (T100k_1) with the real layouts and one seed. It writes
  `quick/estimate.json`: full-run minutes scaled from the quick timings (9 meshes x 3 seeds, the three fills per mesh).
- Full: starts only when `quick/estimate.json` exists and says 180 minutes or less. Otherwise the guard stops it loudly.
  A run passing 150 % of its estimate is to be stopped and parked (the main session watches it; the runner does not
  enforce it yet).
- Reference: idea 148's full run took 1383 s (23 min) for one timed run per mesh with three net units, and ended at its
  score stage; idea 164 times three seeds per mesh with three table layouts, so its estimate will be several times that.

## 7. Known limits

- The per-tile loop is a stand-in for shading (one weight per light summed per tile), not the renderer's shading.
- Warm cache for the gated sample (the cell is reused); the cold calls are reported with the cell evicted.
- Growth above 10 % still makes a PASS unearned; the list growth is measured per mesh and reported.
- The table is conservative by its lattice bound and by the count on held-out views, not by a proof over every pose.
- No depth bins (idea 106's tile test has no near or far plane).
- The tool's pole fix is tested in Python (mirror) and must be tested in C++ by the main session's `--self-check`.
