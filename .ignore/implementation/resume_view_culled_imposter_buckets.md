# Resume: idea 79, view-culled imposter buckets

Paused by the owner on 2026-11-10. Read this first, then decide nothing until the owner says what to do next.

## Latest (2026-11-10, evening): the full run, and what comes next

2026-11-12, round 44: the line holds with pooled controls on a quiet machine. Idea 93 PASS (network kept mesh / exact back-face kept mesh, GPU time, pooled median 0.982, CI upper 0.985) and idea 94 PASS (BVH8_CPU over the network kept mesh / over the full mesh, 0.9935, CI upper 0.9948). Graduation is the owner's call; name the 4 meshes over idea 89's hole limit in any claim.

2026-11-11, round 43: the owner considers the network kept mesh's ~1.5 % gain over back-face culling worth having (an owner note; idea 89 stays FAIL, ideas 91 and 92 BLOCKED). Idea 93 (`playground/93_pooled_gpu_draw/`) re-times idea 92 with one pooled statistic and one pooled A/A control. It is built and not run; the run is `run-pooled-gpu-draw`. Graduation waits for its PASS.

2026-11-11: idea 89 (idea 79's recipe on 35 closed meshes) FAIL 24/35 in counted cost. Its kept meshes were then timed: over tinybvh's BVH8_CPU (idea 91) the network arm reads 0.991 x the full-mesh BVH8 at the median, and on the GPU with 512 draws per query (idea 92) 0.985 x the back-face kept mesh; each was re-run once (idea 92 after a fresh-uploads fix); the re-runs missed the A/A control on 2 (idea 91) and 1 (idea 92) of 35 meshes under foreign load, so both are BLOCKED. Next, only on a quiet machine: a new idea or owner decision; these two cannot be re-run again under the goal's rule.

Owner round 34 (2026-11-10): idea 79 stays INCOMPLETE and continues through the new idea `view-culled-closed-meshes` (gate and mesh source still to ask); the hit_rays read per far shell for `x79-far-shell-ray-grid` moves to that idea's full run.

- **Full run: INCOMPLETE at the `prepare` stage**, before any label, training or measure (`playground
un_measured.bat 79_view_culled_imposter_buckets`). Only 3 of idea 72's 9 meshes have at least 50 % of their triangles in closed components: high_depth_complexity, elongated_diagonal and curved_torus, all 1.0. The others read 0.0 (ellipsoid_cluster, suzane_lvl_1, bunny, dragon_res4, dragon_res3) or 0.11 (crytek_sponza). The floor is 5, and the meshes fix this, so a re-run cannot change it. Recorded in plan section 11 and the backlog.
- `x79-far-shell-ray-grid` stays open: the measure stage was not reached.
- **Owner round 32:** a new idea, `view-culled-closed-meshes`, runs this recipe on a mesh set chosen for closed surfaces; its gate and mesh source are asked before any code. Idea 79's own gate does not change.
- **Owner rounds 30 and 31:** idea 87 (`playground/87_gpu_draw_culled_buckets/`) measures the GPU side: draw time of the kept meshes on the RTX 3080, network arm against the back-face arm. Built and audited; it needs the closed-mesh idea's masks.
- **Commits:** idea 79's notes are in `d8301704` and `9313e569`; `d8301704` is pushed.

## Last checkpoint (2026-11-10, after the quick run and a status report)

The owner asked for a status report, then for this file. Nothing is running. The owner has three open choices and has picked none: approve the full run, commit the current notes, or keep the pause. Ask with multiple choice before doing any of them.

| Item | State at the checkpoint |
|---|---|
| HEAD | `ed3cb395` (another session); `d6e1d850` also theirs; last idea 79 commit `cd5d4576` |
| Uncommitted, idea 79 | `.ignore/implementation/plan_view_culled_imposter_buckets.md` (quick-run log, section 11), `.ignore/todo/todo.md` (idea 79 lines only), `playground/79_view_culled_imposter_buckets/README.md` (status "QUICK RUN ONLY"; the idea card was regenerated to "Quick smoke run only"), this file, `playground/_output/79_view_culled_imposter_buckets/quick/` |
| Uncommitted, mixed | `doc/ideas/README.md`: rewritten by the docs generator, may hold other sessions' lines; stage only idea 79 hunks |
| Not ours | `playground/_output/85_root_bvh_scene_type/`: never stage or touch |

Quick-run numbers (curved_torus, 1 seed, 50 steps, cap far views, ratio to default SAH, lower is better). Wiring only, never a verdict:

| Arm | Cost vs SAH | Worst hole share (limit 10 %) |
|---|---:|---:|
| `net` (gated) | 0.9275 (vs bvh-index 0.9426, vs back-face 0.9694, CI upper 0.9333) | 6.8 % |
| `margin` (no network) | 0.9277 | 2.1 % |
| `lookup` (no network) | 0.9117 | 22.3 %, over the limit |
| `backface` | 0.9567 | 0.05 % |
| `measured` | 0.9284 | |
| `view_exact` | 0.8951 | |

- Parity with idea 72 held: plain vs panel 0, SAH vs sahCost 4.8e-9. Closed share 1.0.
- Ring AUC 0.988, removed fraction 0.292, best step 50 of 50: training had not converged.
- Aimed-grid hit rays: mean about 1695 to 1698 per view per far shell, minimum 940. The figure of about 3200 quoted when the owner chose the grid is about twice too high on this mesh. One ray is now about 0.1 % of a view.
- To check in the full run: `margin` ties `net` with a third of the holes. If that holds, the network adds nothing over a rule. Report it; do not change the gate.

## Where things stand

Idea 79 (`playground/79_view_culled_imposter_buckets/`) is built, audited and amended, and its quick run worked on 2026-11-10. It **has no verdict because the full flow has never run**. The PASS in `quick/verdict.json` is one mesh and one seed, wiring only.

| Item | State |
|---|---|
| Last idea 79 commit | `cd5d4576` on master, not pushed when paused |
| Tool | compiles; binary at `build-variants/x79/bin/nosp_x79_buckets.exe` (not committed) |
| Unit tests | 62 pass |
| `--self-check` | 56 checks, 0 failures |
| Conformity audit | fable 5.1 medium: REVISE, then PASS after one round |
| Quick run | exit 0, 18 s, curved_torus; numbers in plan section 11; output not committed |
| Full flow | **never run** |
| Prerequisite | idea 75's `joined.npz` exists for all nine meshes (checked 2026-11-10) |

The plan expects FAIL. Do not tune anything to make it pass.

## The goal

The goal prompt is `.ignore/implementation/goal_x79_audit_closure.md`, and it has been executed. It covered the five `x79-*` todos and the open run:

| Backlog item (`.ignore/todo/todo.md`) | State |
|---|---|
| `x79-open-meshes-precheck` | done |
| `x79-calibration-set` | done (tested on fixtures only) |
| `x79-network-arm-design` | done |
| `x79-audit-minor-findings` | done; closures and reasons in plan section 11 |
| `x79-far-shell-ray-grid` | **open**: rule implemented; read on curved_torus (mean about 1700 hit rays per view); still needs the other meshes from the full run |
| `run-view-culled-imposter-buckets` | **open, high priority**: no verdict yet |

Do not re-execute the goal prompt. What remains is the run, and it needs the owner's approval.

## What to do next, only when the owner approves

One at a time, on a quiet machine, on AC power. Read `.ignore/HARDWARE_ENVIRONMENT_WARNING.md` first. Check that no other session has a run active, and never stop another session's process.

1. `playground\79_view_culled_imposter_buckets\cpp\build_tool.bat`, only if the binary is absent.
2. `playground\79_view_culled_imposter_buckets\run_all.bat --quick`: done 2026-11-10, repeat only if the code changes.
3. `playground\79_view_culled_imposter_buckets\run_all.bat`: the nine meshes. Roughly 1 to 3 hours, an estimate nothing has measured; the quick run's 18 s on 768 triangles does not scale to the largest mesh.
4. Read `hit_rays` per shell from the measure output to close `x79-far-shell-ray-grid`.
5. Record the verdict as it comes. Never change a gate, threshold or arm after seeing a result; write a new backlog entry instead.

Every background run needs a heartbeat, elapsed time and stall detection, and a monitor script that exits by itself before its limit.

Known things a first run may hit, none yet tested:
- `inner_entries` raises when a shell has no candidate below the cap. The quick run has only 16 directions per shell, so its balls are large. The flow turns that into a step failure, not a result.
- Fewer than 5 gated meshes ends INCOMPLETE. The bunny and dragon_res4 are open, so at most 7 of the nine can be gated.
- A mesh passing the 50 % rule that removes nothing still ties plain bvh-index, so the pre-check ends the flow as FAIL "NOTHING TO LEARN".
- `tau = inf` gives that seed an empty mask and records `calibration_failed`.

## The owner's decisions (all before any run)

Authority: `.ignore/owner_decisions.md` rounds 19, 24 (items 3 to 5), 25 (item 18) and 26. Round 26 item 3 replaces round 24 item 5's ray counts; the tolerance stands.

1. **Gated meshes:** at least 50 % of triangles in closed components, read from `prepare` before any label run. The others are reported beside the gate, with no labels or training. Floor of 5 gated meshes; fewer ends INCOMPLETE.
2. **Gated arm:** the exact back-face triangles plus the groups the network calls hidden. So beating the back-face arm is easier than comparing separate sets, and the per-view hole limit is the counterweight.
3. **Label:** soft target: the group's maximum per-pose share of hit rays, clipped to the budget and divided by it. Ten view-relative inputs, no absolute-direction lift.
4. **Far views:** cost stays on 64 x 64 full-frame rays, so parity with idea 72 holds. Labels and holes use 64 x 64 aimed at the mesh's bounding disc (`TightFovy`). No minimum hit count. Measured on curved_torus: about 1700 hit rays per view, not the 3200 first quoted.
5. **Back-face tolerance:** the larger of 0.1 % and one ray, per view. Above it, the mesh is reported, treated as open, and the flow continues. Stress poses are reported only.
6. **Calibration:** per shell, whole balls below the cap, at least 16 traced poses. Training keeps pose-level cap rejection.
7. **Label-stage skip:** projected from counted work. A skipped mesh ends the run INCOMPLETE.
8. **Round 19's recipe confirmed:** 32 directions per shell, 64 label poses, groups of at most 64. The pre-check stays, on gated meshes only, with an oracle shaped like the gated arm.
9. **Training:** calibration-ring AUC and removed fraction per seed, early stopping on the ring, no sweep.
10. **Reporting:** far-shell "culling" columns renamed as tree size. Two reported-only arms with no network: `lookup` (nearest labelled entry) and `margin` (calibrated back-face margin).

The full gate sentence is in plan section 2, `GATE` in `scripts/run_flow.py` and the idea's README, byte-identical.

## Where to read

| What | Path |
|---|---|
| Plan, gate, recipe, interfaces, closures | `.ignore/implementation/plan_view_culled_imposter_buckets.md` (section 12 "Round 26 amendments" wins over the older tables) |
| C++ contract | `playground/79_view_culled_imposter_buckets/cpp/src/x79_contract.hpp` |
| Recipe values | `playground/79_view_culled_imposter_buckets/configs/buckets.json` |
| Flow | `playground/79_view_culled_imposter_buckets/scripts/run_flow.py` |
| Audit | `.ignore/audit/audit_2026-11-09_223440.md` and its layer reports |
| Quick-run output | `playground/_output/79_view_culled_imposter_buckets/quick/` (`verdict.json`, gate summary) |
| Session transcript, if more detail is needed | `C:\Users\Gica\.claude\projects\c--Users-Gica-Github-Clones-NOSP-\9f09b298-2362-4bbd-a626-df4e80c6e8ac.jsonl` |

Left for the run, from the audit: [CPP-H1] (the parity check would stop the run if the library lacks near-first hints), [CODE-H1] and [GFX-L1] (cap measured from different centres, read as conservative, unproved), [GFX-L3] (whether non-compact groups weaken the inputs).

## Standing rules that bit this session

- **Do not run anything the owner has not approved.** The owner objected strongly to unapproved runs. The last approval covered only compiling the tool, unit tests, `--self-check`, tracker lints and the docs generator, and it was for that goal.
- **Commits:** title only, no body, **no co-author line**, whatever an attribution reminder says. The owner repeated this when pausing. Agents do not commit by default (round 25 item 24); the commit in this goal was a one-off exception. Ask before committing.
- **Replies** in Situation, Task, Action, Result form. **Open questions** as multiple choice.
- **Shared tree:** another session owns ideas 80 to 85, `root-bvh-practical` and its lines in the shared files. Never stage or edit those.
- **Re-read `.ignore/owner_decisions.md` before acting.** During this goal another session added rounds 24 and 25, which conflicted with answers just given. When two owner answers conflict, ask.
- **Reservation:** add `[currently being worked on , avoid edits ]` right after an entry's checkbox while working on it, and remove it when done.

## Practical notes

- **Partial staging of shared files:** `git diff -U0 -- FILE`, keep only idea 79's hunks in a patch written with the file-write tool, then `git apply --cached --unidiff-zero PATCH`. For an insertion mixed with another session's lines, write a new hunk holding only yours. Check with `git diff --cached` before committing.
- `tools/docs/build_ideas_docs.py` imports every idea's flow, so it takes a few minutes. Give it a long timeout.
- `node .ignore/scripts/critical-path.mjs --check .ignore/todo/todo.md` needs the file argument.
- Python printing emoji to the Windows console needs `sys.stdout.reconfigure(encoding="utf-8")`.
- Workers get an exclusive file allow-list and may not build, run or use git; only the Main Session builds. See `.agents/parallel_prompt.md`.
