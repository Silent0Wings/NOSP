# Plan: idea 187, untimed headroom count for loser 113

Status: PLAN, 2026-11-25. **OWNER'S CHOICE (multiple choice, 2026-11-25): room rule: above 2 % in every tier = propose a timed retry; under 2 % in every tier = 113 rests; mixed = to the owner; denominator = needed bytes, 1 % budget.** (The line that follows was written before that choice.) Folder `playground/187_mip_residency_headroom/`. The room rule below waits for the owner's
multiple choice. Nothing built, nothing run. While planning, 113's nine stored `data.npz` files were read for shapes and
byte shares only; the baseline's missed bytes (the result itself) were not computed.

## 1. What 113 did and why it stopped

- **Aim:** a small numpy network reads the two previous camera poses and picks which texture mips to keep resident. It is
  compared with previous-frame feedback at the same byte budget. Only the synchronous upload stall is timed, by its own GL tool.
- **Content is synthetic:** texture patches come from `split_textures` (`scripts/mip_residency_prefetch_core.py:100-110`).
  The path is a greedy nearest-neighbour walk over idea 96's cap views (`core:161-170`), not a recorded trajectory.
- **Budget:** 2 % of all mip bytes (`configs/mip_residency_prefetch.json:24`).
- **It never timed anything, so it is not a measured loss.** The budget guard `Q.budget_binding` (`core:225-230`) raised
  in the schedule stage at `scripts/run_flow.py:306-308`, on the first mesh in order, T100k_3.
- **Verdict:** INCOMPLETE, exit 3, "T100k_3's byte budget holds every mip the scored views need".
- **Cause:** the union of the mips the scored views need is smaller than the budget, so every arm can hold everything.
  Union shares read from the stored files:

| Tier | Mesh 1 | Mesh 2 | Mesh 3 |
|---|---|---|---|
| T100k | 1.68 % | 2.35 % | 1.56 % |
| T250k | 1.24 % | 2.08 % | 1.25 % |
| T500k | 3.70 % | 1.98 % | 2.77 % |

Five of nine are under 2 %, which matches `README.md:26`.

## 2. Where the 1 % comes from

- 113's code and config hold no 1 % value. It appears as text in the card (`README.md:26`: "Owner option: a smaller budget
  (e.g. 1 %), confirmed on fresh seeds"), in `.ignore/owner_decisions.md` item 42; the owner's yes is item 263.
- 1 % is below the smallest union share (1.24 %, T250k_1), so it binds on all nine meshes. The margin on T250k_1 and
  T250k_3 is only about 0.25 points.

## 3. What the code contradicts in the backlog brief

1. **"Oracle plan" does not exist in 113.** Idea 187 must define it.
2. **The oracle misses nothing at 1 %.** The largest per-view need is 0.30 to 0.79 % of all mip bytes on every mesh, so an
   oracle that knows view v holds all of it. Room relative to the baseline's own miss is then 100 % by construction and
   says nothing. The 2 % threshold needs another denominator (section 4).
3. **113 counts missed mips, not bytes** (`run_flow.py:361-362, 375-376`). Idea 187 counts bytes itself.
4. **"CPU minutes only" holds for the count, not for timing.** 113's tool times `glTexSubImage2D` and needs the RTX 3080.
5. **"Fresh seeds":** the stored path uses texture seed 20261313. Reading it is not a fresh-seed confirmation.
6. **"Nothing is trained" holds.** 113's 27 trained models are stored and can be scored without training, as a reported arm.
7. **The baseline loop is inline** in 113's schedule stage (`run_flow.py:312-317`), not a function. Idea 187 re-writes
   those six lines; importing 113's flow would drag in ideas 96, 95, 93 and 92.

## 4. Room, as a formula

Per mesh, over the scored views v = 2..107 (113's `FIRST_SCORED_VIEW`), with b_j = 4 x (512 >> j)^2 bytes:

- Budget = 0.01 x textures x sum of b_j.
- Miss_arm = sum over v and (t, j) of need[v,t,j] x not plan_arm[v,t,j] x b_j.
- Need = sum over v and (t, j) of need[v,t,j] x b_j.
- **room = (Miss_feedback - Miss_oracle) / Need**, in percent of the needed bytes.

The plans:
- **Feedback:** 113's rule, `Q.baseline_score(need[v-1], resident_prev)` then `Q.plan_residency`.
- **Oracle:** the same call with `need[v]` in place of `need[v-1]`. The only change is the one-view lag.

Per tier: the median over its 3 meshes, with a 95 % bootstrap interval over the 36 direction ids (10000 resamples, seed
20261109, as in 113's gate text).

Reported beside it, never deciding: the relative room 1 - Miss_oracle / Miss_feedback (expected 100 %); the share reached
by 113's distance rule, its constant plan and its stored models; prefetch bytes per view for each arm; missed counts per
mip level.

## 5. How 1 % and 2 % enter

- `budget_share: 0.01` lives in 187's own config. 113's config stays at 0.02.
- **Guard:** `Q.budget_binding` must be true on all nine meshes, else BLOCKED.
- **Threshold:** `room_threshold_pct: 2.0` (`playground/PLAYGROUND_RULES.md:293-294`).
- **Proposed rule (owner to confirm):** room above 2 % in every tier means "room"; under 2 % in every tier means "rest";
  mixed goes to the owner.
- A budget sweep of 0.5, 1 and 1.5 % is reported only.

## 6. Stages

| Stage | What it does | Estimate | Timeout |
|---|---|---|---|
| source | sha256 pins of the files it reads; shapes checked | 5 s | 2 min |
| recheck | recompute `need` from the stored poses and patches with `Q.wanted_mips`; must equal the stored `need` | 10 s | 2 min |
| count | plans and missed bytes per mesh and arm at 1 %; guards | 1 min | 10 min |
| fresh | 5 fresh texture seeds through `Q.split_textures` on the stored poses; feedback and oracle only; reported | 2 min | 10 min |
| score | tier medians, intervals, split by step kind | 20 s | 5 min |
| summary | `gate_summary.md`, `breakdown.json`, verdict | 5 s | 2 min |
| stall probe | OFF by default; only with room above 2 % and the owner's flag; 113's tool times feedback twice (A/A) and the distance rule | prints its own estimate; refuses above 30 min | 60 min |

- Whole run without the probe: about 4 minutes, timeout 20 minutes, CPU only.
- Quick mode: reads `quick/03_data/quick_pair/data.npz`, about 20 s, timeout 5 minutes.
- Stall probe: GPU, quiet machine, Turbo (the shared guard first).

## 7. What it reads

- `playground/_output/113_mip_residency_prefetch/full/03_data/<mesh>/data.npz` for the 9 meshes (keys `need`, `views`,
  `direction_index`, `pos`, `fwd`, `rig`, `radius`, `fovy`, `centres`, `sizes`).
- Optional stored models: `full/04_train/<mesh>/model_seed{1337,2024,7}.npz`.
- Code: `playground/113_mip_residency_prefetch/scripts/mip_residency_prefetch_core.py`, loaded by path under a private
  name. From `_shared`: `flow_common`, `pipeline`, `gate_spec`.
- No new tool build. The stall probe would use the existing `build-variants/x113/bin/nosp_x113_mip_residency_prefetch.exe`.
- Nothing of 113, 96, the engine or `_shared` is edited.

## 8. Outcomes

- **Room above 2 % in every tier:** propose a timed retry as a new idea (1 % budget, fresh texture seeds, a gate fixed
  before the run). Say whether any existing arm reaches the room.
- **Room above 2 % but the distance rule and the stored models reach none of it:** room exists, unproven as reachable.
  The owner decides.
- **Room under 2 %:** 113 rests, recorded as `no_headroom`.
- **Guard fails:** BLOCKED, no number read.
- A "room" result is never a win. It only permits a proposal.

## 9. Risks: how the count could mislead

- **Zero-miss oracle:** the room equals the feedback plan's missed share, so the 2 % test is easy to pass. A pass is weak evidence.
- **Coarse path:** steps are about 13.6 degrees with shell jumps (`core:113-118`). A real camera moves far less per
  frame, so the feedback plan looks worse here than in a renderer. The score stage splits room by same-shell steps and
  shell changes.
- **Bytes are lumpy:** one mip 1 is 4 times a mip 2. On T100k_3 the 1 % budget is about four mip 1 levels. A few near
  views can carry the result.
- **The oracle moves uploads, it does not remove them.** Prefetch bytes are free in this count.
- **Bytes are not time.** Upload cost per byte is not linear across mip sizes.
- Synthetic textures, centre-only visibility, one mip per texture (`run_flow.py:588`).
- The two T250k meshes sit near the 1 % edge. A fresh texture seed may stop binding there.
- Drift: the re-written baseline loop could differ from 113's inline one (a test covers it).

## 10. Files for the new folder

- `README.md`, `run_all.bat`
- `configs/mip_residency_headroom.json`: budget, threshold, pins, fresh seeds, probe flag.
- `scripts/run_flow.py`, `scripts/headroom_core.py`
- `tests/test_mip_residency_headroom.py`

## 11. Tests (pure, no binaries)

- The oracle misses nothing when a view's need fits the budget.
- Feedback equals the oracle on a path that repeats one view.
- A toy case with hand-computed missed bytes.
- The re-written feedback loop reproduces 113's rule on a toy path, including the empty first two views.
- The room formula, its denominator, and the scored-view start.
- The binding guard blocks a loose budget.
- The bootstrap is deterministic for its seed.
- The config holds 0.01 and 2.0; the stall probe is off by default.
- No file of 113 is opened for writing (static scan).

## 12. Open points for the owner

1. The denominator of section 4 (missed bytes over needed bytes).
2. The every-tier rule of section 5.
