# Idea 238: winner 232's rule with a 28 dB floor

**Abstract:** Winner 232 skips the splat cells outside the view and gives each view its own pixel stop level, holding every judged view at 30 dB or more. This variant moves the floor to 28 dB, which the owner accepts when it buys speed (decision 405), and measures how much speed the 2 dB buy. Same tool, same views, same flow as winner 232; winner 232 is not edited.

**Current status:** **NOT RUN** (built 2026-11-30; quick wiring run only).

## Gate

> Idea 238 gate (decision 407, fixed before any full run; a variant of winner 232 with a looser floor, which the owner accepts for speed). PASS when, on all four real scenes, the deciding arm's (frustum_level) median per-view frame time ratio against the best constant stop level of that scene at the same floor (arm const_best) and the upper end of its 95 % range are at or below 1.015 (faster or equal, within the 1.5 % stopwatch tolerance), and every judged view is at 28 dB or more against the full sort, with the cache lookup and the model's inference time counted inside the frame time. The best constant of a scene is the loosest level of the ladder that keeps every calibration view at 28.5 dB or more, chosen on calibration views only before any timing. The best constant of the 30 dB floor (winner 232's baseline) is timed in the same run as a fixed arm and the time against it is reported, not a criterion. Winner 220's arm (stop 0.03) is timed and reported, not a criterion. A quality loss down to the floor and a larger memory use do not fail the arm: both are measured and stated. Arm level is evaluated with the same function and reported with its own pass or fail; arm frustum_level decides the idea. Holes (wrongly hidden parts) are reported only, never a criterion, but the 28 dB bar is a criterion.

Baseline: the best constant stop level of each scene at the 28 dB floor (arm const_best): the loosest ladder rung that keeps every calibration view at 28.5 dB or more, chosen on calib views before any timing; timed on the same views of the same scene in the same run.

Note: the gate is winner 232's gate with the floor at 28 dB (decision 407). The best constant of the 30 dB floor (stop 0.065, 0.05, 0.08, 0.10 for bonsai, truck, garden, stump) is timed in the same run as a fixed arm; the time against it is the speed the looser floor buys, reported and not a criterion.

- **Folder:** [`playground/238_splat_view_stop_floor_28/`](./)
- **Parent:** winner 232, `winning_ideas/232_splat_frustum_cells_view_stop/` (read only)
- **Backlog:** `idea-splat-looser-floor-variant` in `.ignore/todo/todo.md`

## What changed against winner 232

- `quality.level_db` 28 (was 30), `quality.calib_level_db` 28.5 (was 30.5).
- Four reported fixed arms: `fixed_t05`, `fixed_t065`, `fixed_t08`, `fixed_t10` (the ladder levels that were the best constants at 30 dB).
- A report section: time of `frustum_level` against the scene's 30 dB best constant.
- Nothing else: the ladder, the cells, the zone key, the views (same seeds), the tree sizes and the timing protocol are winner 232's.

## Arms

- `full` (`none`): the reference picture
- `base_t03` / `base_twin` (`stop:0.03`): winner 220's arm and its control
- `const_best` / `const_twin` (`const`): gated baseline (loosest ladder rung holding 28.5 dB on all calib views)
- `frustum_t03` (`frustum:0.03`): cells in view only
- `level` (`level`): stop level per view, no cells; judged, own verdict
- `frustum_level` (`both`): cells in view and stop level per view; DECIDES
- `frustum_level_model` (`both_model`): the level trees answer every view, no cache
- `oracle_frustum_level` (`oracle_both`): reported ceiling
- `fixed_t05`, `fixed_t065`, `fixed_t08`, `fixed_t10`: reported fixed levels

## Not done here

- No 25 dB arm: it needs its own policy and a second run.
- No GPU or multi-thread renderer, no view from inside the scene: as winner 232.

## Run

```
playground\238_splat_view_stop_floor_28\run_all.bat --list
playground\238_splat_view_stop_floor_28\run_all.bat --quick
playground\238_splat_view_stop_floor_28\run_all.bat --full
```

Tests (no GPU, no scene files): `python -m pytest playground/238_splat_view_stop_floor_28/tests`.
