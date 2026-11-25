# Plan: idea 191, winner 81 re-timed in Turbo

Status: PLAN, 2026-11-25. **OWNER'S CHOICE (multiple choice, 2026-11-25): the three checks on the poses files are accepted; on a FAIL the owner decides; an INCOMPLETE from the A/A control gets one re-run after a cooldown, then the owner decides.** Folder `playground/191_root_bvh_time_wider_turbo_confirm/`. The owner approved the re-time
(multiple choice, 2026-11-25): new folder, winner 81 untouched, the same gate, re-time only. Nothing built, nothing run.

## Findings for winner 81

- **Gate** (`winning_ideas/81_root_bvh_time_wider/scripts/run_flow.py:28-34`, the same in `GRADUATION.md:11`):

  > "for every mesh in the pre-listed set of 26 meshes (the meshes of ideas 75 and 78, other than idea 80's four, whose recorded counted pick / default SAH is below 0.98), on the held-out unseen directions (cap_holdout): pooled median traversal time of the per-view pick / pooled median traversal time of the default SAH tree < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED."

- **GateSpec** (`run_flow.py:37-45`): every mesh, `ratio_vs_sah < 1` and `ci_upper_vs_sah < 1`, `min_units=26`.
- **Tool:** `build-variants/x80/bin/nosp_x80_timer.exe` (idea 80's timer). Present; its sha256 equals the one in 81's
  verdict and the pin in `sweep.json:371`. No rebuild.
- **Pinned scripts:** the 9 files of ideas 80, 78, 77, 73, 76, 56 and 75 all still match their pins.
- **CPU or GPU:** CPU, one thread, traversal only. No GPU and no network anywhere: nothing can train.
- **Power plan of the record:** "Performance", on mains.
- **Timed inputs:** `02_picks/<mesh>/picks.npz` and `03_time/<mesh>/arms.csv` for all 26 meshes are stored and listed in
  `MANIFEST.sha256`. The picks stage does not run again.
- **Meshes:** all 26 present and matching the sha256 in `sweep.json`.
- **Run log:** none exists. The commands must be rebuilt (below).
- **Time:** 81's timing stage took 1189.7 s, about 20 minutes. The largest mesh took 286 s.
- **A/A control:** yes, arm `sah_b` (a second copy of the default SAH tree).
- **Margins in the record:** worst A/A error 0.00229 against the limit 0.0025; worst half-width 0.0032 against 0.005;
  worst CI upper 0.9899. An INCOMPLETE from the A/A control in Turbo is a real risk.

## What cannot be reused, and what that forces

1. **The exact commands are not recorded.** They are rebuilt from `sweep_core.py:206-209`, `sweep.json` and the poses
   paths in the frozen `state.json`. Each rebuilt command is checked against lines 4 and 5 of that mesh's frozen
   `timing.csv` (`rays=64 warmup=20 repeats=50 bucket=4 bins=16 ct=1 ci=1.2 order_seed=20261110`, `allow_battery=0`).
   The order is 81's: by triangles.
2. **The 26 `poses.csv` files are not in 81's frozen output or manifest.** They sit in idea 72's and idea 78's playground
   output. All are present, but 81 recorded no hash for them. Three checks stand in:
   - their sha256 as of today is pinned in the new config;
   - 81's counted parity check against the manifest-checked `picks.npz` is kept;
   - the new `composite` and `rejected` columns must equal the frozen `timing.csv` exactly, per view and arm. These are
     counted values, so equality shows the same poses, mesh, arms and tool.
3. **The frozen copy of `sweep_core.py` cannot be imported** (its relative path to `_shared` breaks under
   `winning_ideas/`). The playground copy is imported by path after its sha256 is checked against the manifest, as 190 does.
4. Absolute paths in `state.json` are rewritten to `{REPO}`.

No retraining and no rebuild is forced.

## Same and changed

- **Same:** tool binary, 26 meshes, 216 cap views, 64 rays, warm-up 20, repeats 50, seed 20261110, arms, picks, gate text
  and GateSpec, A/A limits, bootstrap.
- **Imported by path, never copied:** the gate and row keys from playground 81's `run_flow.py`; the A/A check and pin
  checks from its `sweep_core.py`; scoring and parity from idea 80's flow.
- **Reported from the record:** the kNN fit-and-predict time per view comes from the frozen `state.json`, labelled
  "81's record, Performance". Reported, never gated.
- **Changed:** only the power mode, and the output and log paths. `power_guard.check(mode)` runs first and again after timing.

## Stages

| # | Stage | What | Estimate | Timeout |
|---|---|---|---|---|
| 1 | guard | Power plan reads Turbo, else INCOMPLETE with nothing timed | 2 s | 10 s |
| 2 | inputs | Tool sha against 81's verdict; pins; frozen files against the manifest; 26 mesh and 26 poses hashes; commands against frozen headers; `--self-check` | 30 s | 60 s |
| 3 | timing | 26 commands, one at a time, 81's order | 20 min | 40 min |
| 4 | parity | Header check, counted parity, exact match of the counted columns with the frozen CSV | 5 s | 30 s |
| 5 | gate | Power plan read again, scoring, A/A, GateSpec with 26 units, summary with Turbo beside Performance | 10 s | 60 s |

- Per-command timeout in stage 3: 2 times that mesh's frozen seconds, floor 60 s. Stall limit 300 s (the tool writes
  progress every 10 views).
- Full run about 21 minutes; refused above 45 minutes projected. Not on mains: INCOMPLETE.
- Quick run: 81's `quick_units` at 5 repeats, about 1 minute; ends INCOMPLETE by design and writes `quick_projection.json`.

## PASS and FAIL

- **Gate:** the text quoted above, unchanged, plus "power plan Turbo required, else INCOMPLETE".
- **PASS:** 26 of 26 meshes pass and the A/A control is clean. Winner 81's result holds in Turbo. It graduates as a
  confirmation of 81 (owner: anything that wins graduates).
- **FAIL:** at least one mesh has a ratio or CI upper at or above 1 with a clean A/A. Winner 81 stays as it is; the owner
  decides (as for 190).
- **INCOMPLETE:** A/A outside its limits, wrong power plan before or after, not on mains, or a quick run.

## Files in the new folder

- `README.md` (with the idea-card markers), `run_all.bat` (as 190's).
- `configs/retime.json`: limits, timeouts, quick settings.
- `configs/commands_from_81.json`: 26 commands with `{REPO}`, `{SRC}`, `{OUT}`; the tool sha; the poses sha pins; a note
  that they were rebuilt, not logged.
- `scripts/run_flow.py`, `scripts/retime_core.py` (pure helpers).
- `tests/conftest.py`, `tests/test_retime_core.py`, `tests/test_flow_static.py`.

## Tests

- Core: manifest loader; token expansion; the quick mode changes only `--repeats`; header comparison; exact-column
  comparison catches one changed value; projection arithmetic; the summary contains every mesh.
- Real data: 26 commands; every `{SRC}` input is in the real manifest; every rebuilt command equals its frozen header;
  the order equals 81's triangle order.
- Gate: the gate string equals the `gate` field of the frozen `verdict.json`.
- Static: the power guard appears twice; no `torch` import; no write under `winning_ideas/`; no tool build; no
  `--allow-battery`; the batch uses `-B`.

## Open points for the owner

1. The poses files have no hash in 81's record: accept the three checks above as proof they are unchanged?
2. If the A/A control ends the run INCOMPLETE: one full re-run after a cooldown, then the owner decides (proposed).
