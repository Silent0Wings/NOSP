# Gate v2 back-test: pre-registration

Frozen on **2026-11-16**, before any real idea is scored. Sources: owner decisions items 65-69 (with the item 68
addendum) and the backlog task `near-miss-retest-and-gate-v2`, rules (0)-(10a). The code that applies these rules
is `tools/gate_v2/backtest.py`. Its constants match the numbers below, and a test checks them.

Order: the main session commits this folder. Then it runs the back-test once on the recorded outputs. The CLI
refuses to score unless `--i-have-committed` is passed and `git status` shows `tools/gate_v2` clean. The report
records the commit hash. If any rule or constant changes after that commit, the back-test is void and must be
pre-registered again.

General rules: decide before running. Apply every rule to every idea, never because of one mesh. Never drop or
swap a failing mesh. Keep the old verdicts on record beside the new ones.

## (a) Claim per idea

Each idea is scored on its headline claim and the baseline that claim names (the first criterion of its v1 gate).
Example: 46 is scored as "selector vs one global-best structure", not "regret vs CE".

- A group is a split or tier that the v1 gate decides separately (102's tiers, 46's two splits). Each group is
  scored as its own claim.
- An idea passes only if every group passes.

## (b) Gate v1

Each idea's declared gate, verdict and detail are read from its `verdict.json` and printed exactly as recorded.

## (c) Candidate gate P: pooled average

1. **Per mesh**, the cost ratio is pooled over views and over seeds: sum of learned cost / sum of baseline cost
   (owner item 68 (2)). The worst seed and the per-seed ratios are printed beside it, but they do not decide.
2. **Across meshes**, the result is the mean of the per-mesh ratios, each mesh with **equal** weight. The
   cost-weighted version (sum over meshes / sum over meshes) is printed beside it.
3. **Bootstrap**: 10000 resamples, seed 20261109, percentile 95 % CI.
   - Whole directions are resampled within each mesh. Views of one direction at several shells move together, and
     all seeds use the same draws.
   - Then meshes are resampled with replacement. A mesh drawn twice in one resample reuses that resample's
     direction draw.
4. **Pass**: the equal-weight ratio is below 1, its CI upper bound is below 1, AND no mesh trips the loss guard.
5. **Loss guard** (item 68 (1), corrected by the addendum and rule (u)). Inside a pooled pass, one mesh fails the
   whole idea if:
   - **strict form**: its CI lower bound is above 1; OR
   - **margin form**: its point ratio is above 1 + margin.

   Both forms are always reported side by side. The margin form decides. The margin depends on what was measured:
   - counted-cost (proxy) ratios: margin 0.002;
   - timed ratios: margin = the measured A/A CI half-width of that test;
   - a timed test with no recorded A/A: strict form only.

   The report prints which margin applied to each mesh and tier. It prints the exact CI lower and upper bounds for
   each mesh. A mesh within 0.0005 of a guard boundary (CI lower near 1, or point near 1 + margin) is flagged
   "on the boundary".
6. **Honesty note on the margin**: the 0.002 margin was chosen AFTER seeing ideas 76, 74 and 69. It is not
   independent evidence. As a check, the report computes a principled margin from data the gate does not decide
   on: the median recorded A/A (or tie) CI half-width across all ideas. These come from the `*aa*half_width*`
   keys in each `verdict.json`. The report shows which verdicts change when 1 + that value replaces 1.002.
7. **Calibration list** (item 68). These are expected outcomes. The rules are NOT tuned to them; each one is
   reported as held or BROKEN:
   - 76 curved_torus 1.0020: guard does not trip;
   - 74 curved_torus 1.0037: trips;
   - 69 curved_torus 1.0135: trips.

   The comparison uses raw values. 76's recorded value is 1.0020164, which is above 1.002, so on its point alone
   the margin form trips and this expectation is expected to read BROKEN. It will be flagged "on the boundary".
   The owner decides how to read it. The rule was not changed to make it hold.

## (d) Candidate gate C: per mesh, Holm-corrected

1. For each mesh, a one-sided bootstrap p-value: (1 + number of resamples with ratio >= 1) / (10000 + 1). The
   ratio is pooled over seeds.
2. Holm step-down correction at a one-sided alpha of 0.025 (the same level as "95 % CI upper bound < 1").
3. Pass: every mesh rejects "ratio >= 1" after the correction.
4. The uncorrected per-mesh result is printed beside it. Note: for an "every mesh" claim, an intersection-union
   test is already valid without correction, so Holm makes gate C conservative. It is applied anyway, as the
   owner asked.

## (e) Statistic choices, each scored both ways

- Pooled ratio vs the mean of per-view ratios (both pooled over seeds).
- Equal vs cost weight across meshes.
- The median over meshes, for 3-mesh medians, with the share of resamples whose median is below 1. This is
  reported for every idea, together with the share of resamples below 1 for the mean.
- A verdict that flips with the weighting or the statistic is flagged "fragile".

## (f) DEGENERATE: a third outcome, neither pass nor fail

A mesh is degenerate if any of these holds:

1. mean nodes visited per view is below 2, where recorded (averaged over seeds);
2. the learned arm gives the baseline's answer on at least 99 % of views (averaged over seeds). Where only costs
   are recorded, "same answer" means the same cost on that view;
3. the ratio is exactly 1.0000 (|r - 1| < 5e-5) with zero spread across seeds and resamples.

- A group is DEGENERATE when more than half of its meshes are degenerate.
- Across groups: any FAIL makes the idea FAIL; otherwise UNRESOLVABLE (rule s); otherwise DEGENERATE; otherwise
  PASS.
- DEGENERATE is never a pass and is never counted as a verdict that moved.

## (g) Bucket rubric (fixed now, evidence recorded for every assignment)

Each unit (group x mesh, or one per-seed check) gets a label. Tie evidence is checked before pass/fail. The other
labels apply to failing units, in this fixed order:

| label | evidence fields it needs |
|---|---|
| tie | nodes visited < 2, OR same answer on >= 90 % of views, OR an exact 1.0000 with zero spread |
| ceiling | oracle (ceiling) ratio recorded, and it cannot clear the v1 threshold, OR room (1 - oracle ratio) < 0.5 % |
| seed-split | at least 2 seeds; some seeds pass and some fail the threshold; the median over seeds passes; the deciding value fails |
| loss | CI lower bound above the threshold, OR every seed on the losing side (rule n), OR more than 1 % worse with no CI recorded |
| near | within 1 % of the threshold and not significantly worse |
| other | fits none of the above |

Idea bucket:

- **structural tie**: more than half of the units are ties;
- **degenerate**: otherwise, if the outcome is DEGENERATE;
- **pass**: every unit passes;
- otherwise one label shared by every failing unit gives **ceiling-limited**, **seed variance**, **real loss**,
  **near miss** or **unclassified**;
- **mixed**: failing units carry different labels (the composition is printed).

The rubric uses each idea's v1 threshold (for example 0.97 for 65), because buckets explain v1 failures. Gate v2
itself always tests "ratio < 1".

## (h) Controls and acceptance

Under every candidate:

- 102 must be DEGENERATE or FAIL;
- 46's unseen cap split must be DEGENERATE or FAIL;
- 67 must be FAIL (a real loss on the bunny);
- 04 and 41 must stay STOPPED AT PRE-CHECK or FAIL (rule o).

A control that is not scored counts as broken.

**Gate P is accepted only if** every control holds AND it rescues at least one FAIL AND it demotes at least one
past PASS that is independent (rule t). Otherwise P is rejected and the default is **gate C** (the tie-break of
item 66).

## (i) Headroom

Headroom (the oracle ceiling, the perfect per-view pick vs the baseline) is printed beside every ratio where it is
recorded, together with the share of the available gain that was captured.

## (j) Old verdicts

The v1 verdict is always printed beside v2, in the summary table and for every idea.

## (k) Leave one mesh out

For every pooled result, gate P is scored again with each mesh dropped in turn (direction draws reused, a new mesh
draw). The report states whether the pass holds for every drop.

## (l) CI bounds

Each mesh's CI lower bound is always printed beside its upper bound.

## (m) One-sidedness

The report counts rescues (FAIL to PASS) and demotions (PASS to FAIL). Moves to DEGENERATE and UNRESOLVABLE are
counted separately, never as moves. If there is no independent demotion, or no rescue, the report says
"one-sided: candidate rejected" and the default is gate C.

## (n) Consistency across seeds

Where an idea has seeds, the report states whether all seeds fall on the same side of 1. The bucket rubric uses
this: a consistent small loss is a real loss, not noise. Example: 74 curved_torus 1.0030 / 1.0035 / 1.0037.

Deterministic ideas with no seeds (73, 76's lookup) are marked "no seeds: CI covers direction sampling only".
They are never compared with worst-of-seeds figures.

## (o) Pre-check stops

An idea that stopped at a pre-check carries the flag STOPPED AT PRE-CHECK. Examples:

- 41: the M3 / M0 bound was 0.99576 / 0.99956 / 0.99509 against <= 0.99;
- 04: the G1 mean headroom was +0.969 % against 1 %.

These ideas are:

- never scored as if they had a full gate ratio;
- never counted as verdicts that moved;
- listed as ceiling-limited controls that must stay FAIL.

The flag is set from the registry and also when the recorded v1 detail starts with "stopped early".

## (p) One headroom section per idea

Each idea gets one headroom section: ceiling vs baseline for every mesh, with a direction-bootstrap CI where
recorded, the pooled and mean-of-per-view readings, all seeds and the best seed. "No room" is read once there, not
found again elsewhere.

## (q) Selection / inference time charged

Where an idea recorded its selection or inference time in the same unit as its cost, the headline ratio includes
that time (the charged ratio). The uncharged ratio is printed beside it.

## (r) Proxy-only PASS

A PASS that was decided on counted (proxy) cost, with a gain under 1 % and no timed check, is flagged
"proxy-only PASS". This applies to both the v1 and the v2 verdict.

Example: 56. Its timed follow-up 58 (as the owner recorded it): wall / SAH 0.9943-1.0046, CI upper 1.006-1.011;
1.024-1.034 with about 16 us of inference charged.

## (s) Power rule

Where the check is timed and its CI half-width is larger than the gain being tested (|1 - ratio|), the group
reads UNRESOLVABLE instead of FAIL. UNRESOLVABLE is not a verdict that moved.

## (t) Honesty note on independence

Some rules were written after seeing certain ideas' results:

- (q)-(r) after seeing 56 and 58;
- the 0.002 margin after seeing 76, 74 and 69;
- (u)-(x) after seeing 120;
- the gate itself after seeing the near-miss list: 66, 65, 67, 102, 04, 21, 46, 73, 41.

A demotion of any of these ideas is reported, but it does NOT count as the independent demotion that (h) and (m)
require. The one-sidedness check must find a demotion among ideas whose results did not shape the rules.
Otherwise it reports "one-sided". The list is `SHAPED_RULES` in the code.

## (u) Margin per measurement

See (c)5: counted ratios use 0.002, timed ratios use their own A/A half-width.

## (v) Charged ratio required

Where selection or inference time is recorded, "charged ratio < 1" is a second required condition for a pass.
Examples: 120 at 4.9-5.6x and 58 at 1.024-1.034 fail for a clear reason, whatever the guard says.

## (w) Strongest model-free baseline

Where model-free baselines are recorded on the same views, the gate's baseline is the strongest of them: the one
with the lowest total cost over the group, chosen from the declared baseline and every model-free baseline
recorded on every mesh. The ratio against the declared baseline is printed beside it. This handles cases where
most of the per-tier gain belongs to the model-free baseline (120: the exact early stop alone gives 0.22-0.32 of
the hierarchical walk).

Wired today:

- 66, 69: the constant cell;
- 56: the constant plane;
- 76: the constant plane.

## (x) Example

120's T250k reads 1.0129 with CI upper 1.0332 (lower about 0.993). Under the strict form, that is "not clearly a
loss". Under (s), if the check is timed, the half-width of about 0.020 exceeds the gain of 0.013, so it reads
UNRESOLVABLE.

## What the loaders can read (from reading the folders, before any scoring)

| idea | v1 | per-direction data the loader reads | clusters |
|---|---|---|---|
| 66 | FAIL | `06_score/{mesh}_cap_holdout_seed{s}_table_views.csv` (table vs SAH, oracle) + constant | directions from `idea51_poses.csv` |
| 67 | FAIL | `07_score/{mesh}_seed{s}_merged_views.csv` | directions from `02_poses/{mesh}_poses.csv` (v1 used cell clusters) |
| 69 | PASS | `06_score/{mesh}_cap_holdout_seed{s}_merged_views.csv` + constant | directions |
| 56 | PASS | `05_score/cap_holdout_seed{s}_classifier_views.csv` + constant | directions |
| 74 | FAIL | `04_score/{mesh}_seed{s}_gated_views.csv`, 9 meshes | directions from `02_measure/{mesh}/poses.csv` |
| 43 | PASS | learned vs no_rollback views CSVs, per seed | views (no pose file) |
| 47, 61 | PASS | H1 vs H0 views CSVs, per seed | views (no pose file) |
| 76 | FAIL | `02_score/{mesh}/arrays.npz` (lookup, sah_cap, oracle, const, cap_direction), no seeds | recorded cap_direction |
| 102 | FAIL | `08_draw/{mesh}/run_draw.csv` per-view draw times (40 dB floor applied), nodes visited from `state.json`, A/A half-width per tier from `scores.json` | views (no pose file) |
| 46 | FAIL | `05_score/{split}_seed{s}_regret.csv` + global-best per view from `structures.nospstruct` (read with `tools/training/nosp_struct_schema.py`) | directions from `01_poses/poses.csv` |
| 41 | FAIL (pre-check) | `04_score_bound/M3` vs `M0` views CSVs, per seed | views |
| 04 | FAIL (pre-check) | `02_ordering_residual/oracle_views.csv` (ceiling only) | views |
| 65 | FAIL | none: the table's per-view picks are not recorded | - |
| 21 | FAIL | none: per-view costs are not recorded; the per-seed etas in verdict.json feed the bucket only | - |
| 73 | FAIL | none: aggregate `scores.json` only | - |

Every loader cross-checks its recomputed pooled ratio against the idea's own recorded number where one exists
(`costRatio`, `ratio_vs_sah`, the global-best mean). On a mismatch it reports the idea as unreadable and does not
score it. No loader invents a number. Ideas not in the registry get "no per-direction data".

Known limits, stated before the run:

- 102, 43/47/61, 41 and 04 have no pose file in their outputs, so their CI treats each view as its own direction.
  This may be narrower than a whole-direction CI.
- No registry idea records selection or inference time in cost units, so (q)/(v) are wired but not used by any
  current loader. 120 and 58 are not in the registry.
- The 04 containment puzzle (backlog 10a) is not resolved here, because the axis family's per-view oracle is not in
  04's folder.
