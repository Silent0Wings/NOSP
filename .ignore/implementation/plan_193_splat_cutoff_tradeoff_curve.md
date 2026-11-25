# Plan: idea 193, splat cutoff trade-off curve (variant of loser 185)

Status: PLAN, 2026-11-25. Folder `playground/193_splat_cutoff_tradeoff_curve/`. Owner, multiple choice, 2026-11-25: he
accepts a drop in picture quality for a speed-up; for this retry he chose **no quality bar, a trade-off curve**, counted
sort keys first (a timed check would be its own later step). A measurement, not a verdict on a method. Idea 185 stays a
loser as recorded. Nothing built, nothing run.

## Why

Idea 185 failed because its quality bar (99 % of views at 40 dB) made the safety margin as wide as the single worst
calibration view. The network's plain error is smaller than the pose table's. The open question is what each method
removes when some quality may be given up.

## What it does

- Nothing is trained. It reads idea 185's second full run (`playground/_output/185_splat_cutoff_matched_quality/full/`):
  the chosen network's raw predictions (before the margin), the pose table's and the constant's raw cutoffs, the splits,
  and idea 33's dataset. Every file it reads is pinned by sha256.
- For each arm (network scalar head, network grid head, pose table, constant) and each margin in a fixed list
  (0.00, 0.01, 0.02, 0.03, 0.05, 0.07, 0.10; plus each arm's own 185 margin), it writes a predictions file
  (raw cutoff plus the margin, clipped to 1) and scores it with the real evaluator
  (`build/bin/nosp_splat_datagen.exe --eval`) on 185's 309 test views.
- Per arm and margin it reports: sort keys removed against no cutoff (percent); share of views at 40, 35 and 30 dB or
  more; worst view and mean PSNR.
- Read at matched quality: at each quality level (99 % at 40 dB; 95 % at 35 dB; 90 % at 30 dB) the largest removal each
  arm reaches, and the network minus the table in points.

## Verdict

PASS means only that the measurement is valid (pins match, the evaluator ran every file, the oracle and no-cutoff rows
equal 185's record). The curve is in the report and the key metrics, never in the verdict word. It is never a win and is
not graduated.

## Limits, stated in the report

- The 309 test views were already read twice by idea 185: this is a description of those views, not fresh evidence.
- Counted sort keys, not time. The network's feature build takes 1.2 ms per view today; a time claim needs that fixed.
- One mesh (bunny splats), 256 x 256.

## Stages

| stage | what | estimate | timeout |
|---|---|---|---|
| source | pins, 185's files present | 5 s | 1 min |
| predictions | one CSV per arm and margin | 10 s | 2 min |
| eval | about 32 evaluator runs of 309 views, about 45 s each | 25 min | 50 min |
| summary | tables, matched-quality read | 5 s | 1 min |

Quick mode: two margins, the scalar head and the table, on 33's quick dataset; wiring only.

## Files

`README.md`, `run_all.bat`, `configs/curve.json`, `scripts/run_flow.py`, `scripts/curve_core.py`, `tests/test_curve_core.py`.
