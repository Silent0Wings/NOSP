# Idea 233: the first share of every cell's splats, per view (ceiling run)

**Abstract:** A knob on top of winner 232's rule (cells in view and a pixel stop level per view): the renderer keeps only the first share of every cell's splats, the splats inside a cell sorted by contribution (largest first), one share per view. This run is a ceiling: each view gets the best setting that keeps the frame at 30 dB, found from a truth pass on that same view, with no cache and no model. It answers one question from data: can this knob beat the best that winner 232's own knob could ever do?

**Current status:** **NOT RUN** (built 2026-11-30; quick wiring run only).

## Gate

> Idea 233 gate (decision 407, my reading of decision 405, fixed before any full run). A ceiling run: speed is reported only, and no arm passes or fails a speed criterion. PASS when, on all four real scenes, the validity lines hold: the pins hold, the replay of const_best and frustum_level equals winner 232's rows, const_twin's picture is equal and its time within 1.5 % of const_best, and every judged view of every knobs arm is at 30 dB or more against the full sort. Stated beside it before the run: the knob has headroom when arm cell_prefix is more than 1.5 % faster than arm oracle_uniform (median per-view ratio at or below 0.985) on at least 3 of the 4 scenes. Every setting comes from a truth pass on the view itself, so the result is a ceiling and is never graduated. Holes (wrongly hidden parts) are reported only, never a criterion.

Baseline: arm oracle_uniform (the ceiling of winner 232's own knob) for the headroom statement; arm const_best (winner 232's best constant of the scene) and arm frustum_level (winner 232's rule) are timed on the same views in the same run and reported.

Note: a ceiling is not a method. If the ceiling has no headroom, no cache or model can make the knob win and none is built. If it has, the cache and the model are a new decision.

- **Folder:** [`playground/233_splat_cell_prefix_lod/`](./)
- **Plan:** [`plan_233_235_splat_knobs.md`](../../.ignore/implementation/plan_233_235_splat_knobs.md)
- **Backlog:** `idea-233-splat-cell-prefix-lod` in `.ignore/todo/todo.md`

## How it works

The tool `nosp_x233_splat_knobs` lives in this folder (`cpp/`, built by `cpp/build_tool.bat` into `build-variants/x233`); it is a copy of idea 230's tool with the three knobs added. The flow `scripts/knob_flow.py` and `scripts/knob_core.py` serve ideas 233, 234 and 235.

1. `truth`: for each of winner 232's 96 judged views, one pass per setting ladder gives, per screen region, the squared error and the blend loop length of every setting.
2. `oracle`: per view, the cheapest setting whose frame stays at 30.05 dB or more (a greedy choice that starts from the best uniform stop level, so it is never worse than it).
3. `quality`: every arm on the 96 judged views, untimed; the replay of winner 232's arms must equal its record.
4. `time`: every arm on winner 232's 32 timed views, 4 repeats, shuffled order, Turbo.

## Arms

- `full` (`none`): the reference picture
- `const_best` / `const_twin` (`const`): winner 232's best constant of the scene and its control
- `frustum_level` (`both`): winner 232's rule with its own policy file
- `oracle_uniform` (`knobs:0`): the ceiling of winner 232's own knob
- `cell_prefix` (`knobs:1`): the idea's ceiling

## Not done here

- No cache and no model. No GPU or multi-thread renderer. Orbit views looking at the scene centre only.
- One share per view for every cell, not a share per cell.

## Run

```
playground\233_splat_cell_prefix_lod\run_all.bat --list
playground\233_splat_cell_prefix_lod\run_all.bat --quick
playground\233_splat_cell_prefix_lod\run_all.bat --full
```

Tests (no GPU, no scene files): `python -m pytest playground/233_splat_cell_prefix_lod/tests`.
