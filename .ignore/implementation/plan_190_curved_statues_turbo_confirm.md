# Plan: idea 190, winner 183 re-timed in Turbo

Owner, 2026-11-25 (multiple choice): winner 183's full run was recorded with the laptop in Silent mode. Confirm it in
Turbo in a new folder, the winner untouched. Scope: **re-time only**. If the Turbo timing fails the gate: **the owner
decides then** (183 stays as it is until that decision).

## What changes against 183, and what does not

Only the power mode changes. Everything else is the frozen record of winner 183:

- the tool binary (`build-variants/x179/bin/nosp_x179_curved_field.exe`, sha256 as in 183's verdict);
- the 5 meshes, the 108 held-out views per mesh, the 3 seeds;
- the trained fields, the stored masks and the widened stored masks, read from
  `winning_ideas/_output/183_curved_occlusion_statues/full/`, each file checked against
  `winning_ideas/183_curved_occlusion_statues/MANIFEST.sha256` before use;
- the exact tool commands of 183's full run (`configs/commands_from_183.json`: 15 timing commands, 5 profile
  commands, 5 screenshot commands; only the output prefix differs);
- the statistics: 183's `gate_math.py` and idea 179's `flow_math.aa_check`, imported by path, never copied or edited.

No labels, no training, no network is fitted: nothing here can train on the CPU.

## Gate

The same as 183's, option A, confirmed by the owner for 183 on 2026-11-25 and named again for this re-time:
arm `field` faster than the whole-mesh draw on at least 4 of the 5 large self-hiding meshes; a mesh passes when, for
the worst of the 3 seeds, the median over the 108 held-out views of field / whole is below 1 and the 95 % bootstrap
upper end is below 1. A/A control (`whole_b` / `whole`): within 0.25 % of 1 with a half-width of at most 0.5 %, else
INCOMPLETE. Renderer RTX 3080 required, else INCOMPLETE. Power plan Turbo required: the flow calls
`playground/_shared/power_guard.require_turbo()` before anything else. Holes are reported only.

PASS here means: winner 183's result holds in Turbo. FAIL means: it did not hold in Turbo; the owner decides.

## Stages

1. guard: power plan Turbo (seconds).
2. inputs: the tool's sha256 against 183's verdict; every input file against the winner's manifest; meshes present.
3. timing: the 15 commands, one at a time, each with a timeout and a stall check.
4. profile: the 5 cost-breakdown commands (reported).
5. screenshots: the 5 commands, 3 views per mesh (to be read before the result is accepted).
6. gate: per mesh cell, A/A, verdict; a summary that puts the Turbo numbers beside 183's Silent numbers.

Quick run (`--quick`): armadillo and dragon_res1, seed 1337, 2 warm-up and 3 timed rounds; ends INCOMPLETE by design and
writes a time estimate for the full run. Expected full time: 183's timing took 76 minutes in Silent; about 1 hour.

## Records

Todo and queue: `idea-190-plan`, `idea-190-build`, `idea-190-run`. After the verdict: the follow-up entries
(the mode joins 183's disclaimer on the site and in the book).
