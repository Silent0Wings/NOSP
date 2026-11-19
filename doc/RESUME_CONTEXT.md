# Resume context

Updated 2026-11-13, after the session on ideas 93 to 96: ideas 93 and 94 PASS, idea 95 BLOCKED by a hole rule it should not have kept, idea 96 PASS (the occlusion mesh draws 31-52 % faster than exact back-face culling at 100k-500k triangles). It holds what a fresh session needs to recover the state and the goal. Paths are from the repository root. A linked source wins if it disagrees with this file, and the repository's current state wins over both.

## 1. Goal prompt to paste

Clear any old goal first, then paste this (under 4,000 characters, as `/goal` requires). It declares the gates of ideas 97 and 98; edit them before pasting if they are not what you want.

```
/goal Unattended NOSP session: check idea 96's GPU gain once the CPU work and a real single model are counted. Build, audit and run ideas 97 and 98, one heavy job at a time, without waiting on me.

Read doc/RESUME_CONTEXT.md and .ignore/owner_decisions.md rounds 45-48 (latest wins). Run git log -3 and git status -sb; note any difference from section 2 in one line and go on.

Gates, declared by me here before any code (record them as round 49). Timing is on idea 89's far cap views, worst of 3 seeds, a 95 % whole-direction bootstrap CI (10000 resamples, seed 20261109), and a pooled A/A control (half-width at most 0.5 %, ratio within 0.25 % of 1) or INCOMPLETE. Holes are reported only, never a demotion, on every idea.
- Idea 97, per-view pick cost: on idea 96's 9 merged meshes with idea 95's masks, per size tier: the median over the tier's meshes of (CPU time per view to find the entry from the camera pose and bind its kept mesh + the network kept mesh's GPU draw time) / the full mesh's GPU draw time < 1, and CI upper < 1. The CPU part is timed in a small C++ tool in build-variants/x97, single thread. The back-face arm is reported.
- Idea 98, one real model: one single Objaverse or on-disk model of 200k to 300k triangles with a closed share of at least 50 % (pick it by a fixed seed among those that fit, write the choice and sha256 in the plan before any run), idea 95's recipe (datagen, labels, training, masks) and idea 96's draw: network / exact back-face GPU time < 1, and CI upper < 1, with its own A/A control. If no model fits, record BLOCKED.

Before any gate is used, list every rule inherited from reused ideas that can drop meshes or stop the run, and drop any that enforce holes.

For each idea: write the plan with its gate quoted. Haiku workers (medium effort) write the code against frozen interfaces; only you build and run. A fable read-only audit runs before any full run; fix every S0 and S1. Run quick, then full. Record the verdict in the plan, README, backlog, catalog and RESUME_CONTEXT, and regenerate the docs.

Run rules:
- Timing runs go through playground\run_measured.bat, after the scratchpad GPU-aware watcher (watch_quiet_gpu.ps1 -Need 6 -Threshold 1.5), on AC power. Re-arm it up to 3 times, then run anyway and say so in the log.
- Every run gets a heartbeat, elapsed time, a stall check by CPU time and output files (the tool log is quiet while it draws) and a re-armed monitor.
- A PASS or FAIL is final. An INCOMPLETE or ERROR may be re-run once after a fix inside the idea; then record it BLOCKED and go on.

When something is unclear, choose the conservative reading, tag it [ambigious] [need revision] in owner_decisions.md and keep going. Don't ask me. Stop early only on a BROKEN integrity check, or another session writing the same files.

Rules: never edit another idea, the engine, playground/_shared or build/. Nothing graduates. Reserve backlog entries with [currently being worked on , avoid edits ]. Run each idea's tests in its own process. Workers never run builds, Python, tests or git. At most 20 agents. Close every background shell.

At the end: run build_ideas_docs.py --check, test_ideas_docs, test_todo_tick_consistency, test_winning_ideas and critical-path --check; commit once, title only, no co-author line, no push. Reply in plain short language: did each idea pass, how much faster in %, what is still open.
```

## 2. Repository state

- Branch `master`, pushed to GitHub up to the idea 96 PASS commit (2026-11-13).
- Idea 95's large run outputs (datasets, masks, meshes) are on disk under `playground/_output/95_occlusion_mesh_size_tiers/`, untracked; idea 96 pins and reads them, so do not delete them.
- Other Claude sessions can run on this machine. Check `git status` first, and the reservation tags in `.ignore/todo/todo.md`.

## 3. What the work is

NOSP asks whether knowing where the camera is can make a spatial partition cheaper to trace than a good fixed tree. The view-dependent lead, **idea 75** (one of 153 prebuilt root splits per view over `bvh-index`), **graduated on 2026-11-10 with a limited claim** (round 36), together with idea 81, its confirmation in time.

| Idea | Question | Verdict or state |
|---|---|---|
| 75, 81 | Per-view root split, counted (9 meshes), then in time (26 meshes) | PASS 9/9, PASS 26/26; **graduated** (limited claim) |
| 83, 84 | 8-tree library; idea 82's 32-ray failures | PASS 4/4, PASS 3/3 |
| 85 | Scene types against single objects, 48 new meshes | INCOMPLETE four times (48 per-mesh controls) |
| 88 | Idea 85's question with one pooled A/A per type | **FAIL 0/3**: controls fine; scene types do not gain more than single objects; the pick beats the default SAH on every type at the median (0.926-0.985) |
| 86 | tinybvh's 8-wide CPU BVH against the default SAH tree | PASS 9/9: 0.23-0.40 x the default SAH |
| 79 | View-culled imposter buckets on idea 72's meshes | INCOMPLETE at prepare: only 3 of 9 closed enough |
| 89 | Idea 79's recipe on 81 meshes, 35 gated | **FAIL 24/35**: the network arm beats the default SAH on 34 of 35 (median 0.961) but exact back-face culling by only 1.7 % at the median; `x79-far-shell-ray-grid` closed |
| 87 | GPU draw time of idea 89's kept meshes | **INCOMPLETE, BLOCKED**: A/A failed on 33 of 35, one draw per timer query is too short |
| 90 | Idea 75's root split with a BVH8_CPU under each side, against one plain BVH8_CPU | **INCOMPLETE twice, BLOCKED**: A/A 0.25 % off on 2 meshes; reported split8 / plain8 1.06-1.66 on all 9 meshes (the split is slower) |
| 91 | BVH8_CPU over idea 89's culled kept meshes, against one BVH8_CPU over the full mesh | **INCOMPLETE three times, BLOCKED**: A/A failed on 4, 2 and 2 of 35 (the last on a quiet machine, on other meshes: per-mesh controls fail by chance); reported net8 / full8 median 0.991-0.993 |
| 92 | GPU draw time with 512 draws per timer query | **INCOMPLETE three times, BLOCKED**: A/A failed on 9, 1 and 3 of 35 (the last on a quiet machine); one tiny lowpoly mesh fails every run; reported net / back-face median 0.984-0.986, below 1 on 32-33 of 35, none submission-bound |
| 93 | Idea 92's question re-timed, decided by one pooled statistic (median over 35 meshes, joint whole-direction CI, pooled A/A) | **PASS** (2026-11-12, quiet machine): net / back-face GPU time 0.982, CI upper 0.985; pooled A/A 0.9999; per mesh below 1 on 28 of 35 |
| 94 | Idea 91's question re-timed the same way (BVH8_CPU over the kept mesh against BVH8_CPU over the full mesh) | **PASS** (2026-11-12, quiet machine): net8 / full8 0.9935, CI upper 0.9948; pooled A/A 1.0000; per mesh below 1 on 29 of 35 |
| 95 | Idea 93's GPU question per size tier (3 merged meshes each at about 100k, 250k and 500k triangles; round 46) | **BLOCKED** (2026-11-13): 2 of 9 merged meshes demoted for back-face holes, so 2 tiers have 2 of 3 meshes; nothing drawn on the GPU (round 47) |
| 96 | Idea 95's size tiers with all 9 merged meshes drawn, idea 89's hole demotion dropped (round 48) | **PASS** (2026-11-13): network / exact back-face GPU time 0.479 at T100k, 0.690 at T250k, 0.664 at T500k (52 %, 31 %, 34 % faster); A/A within 0.02 % (round 48) |
| 97 | Idea 96's gain with the CPU pick counted (find the entry, bind the kept mesh; round 49) | **PASS** (2026-11-13): (pick + net GPU) / full GPU 0.414, 0.552, 0.548 per tier (59 %, 45 %, 45 % cheaper); the pick is about 0.2 microseconds per view |
| 98 | Idea 96's question on one real model (an Objaverse scan of 290k triangles; round 49) | **PASS** (2026-11-13): net / back-face 0.9595 (4 % faster), CI upper 0.962, A/A 1.0002 |
| 99 | Idea 79's network run live with an onion cache on moving-camera paths (round 50) | **FAIL** (2026-11-13): a frame costs about 17x the full mesh's draw; cache misses (6 % of frames) cost 5-28 ms each on the CPU |
| 100 | A network maps the camera position to keep or drop per node of a tree over idea 79's groups (round 50) | **PASS** (2026-11-13): 3 %, 10 %, 18 % faster than exact back-face culling at the camera point at 100k, 250k, 500k triangles |
| 101 | Learned skipping of GPU occlusion queries over idea 100's tree (round 50) | **PASS by the gate, unearned** (2026-11-13): the learned arm skipped every query and drew the whole mesh, which cost 45-57 % of querying every node; the network did not decide anything (tool keeps a kept node's whole subtree) |
| 102 | A level of detail per tree node from the camera position, against a fitted distance rule (round 50) | **FAIL** (2026-11-13): the network chose one level per view at the root, tying the distance rule (ratio 0.99-1.00); both are 55-66 % faster than the full mesh Re-timed 3 times 2026-11-14: FAIL each time (a tie with the distance rule); record still INVALID (last re-time: one end-of-run sample from the desktop app's git refresh). Re-time 5 (2026-11-14): FAIL on a VALID record. |
| 103 | Learned skipping of BVH subtrees for primary rays, with idea 100's networks (round 50) | **BLOCKED** (2026-11-13): idea 100's seed-1337 network on T100k_1 removes nothing (guard); on the other mesh-seeds skipping saved nothing (0.99-1.03 of the full walk), the skipped subtrees are never entered |
| 104 | A learned draw order per view against front-to-back, depth cleared per draw (round 50, redesigned round 51) | **FAIL** (2026-11-13): learned order 1.0001-1.0005 of front-to-back, with more overdraw; the network did not beat sorting by distance Re-timed 2026-11-14 on a quiet machine: FAIL again, hardware record VALID (learned 1.0001-1.0003 of front-to-back). |
| 105 | Learned prefetch of tree nodes under a 50 % GPU budget (round 50, budget round 51) | **BLOCKED** (2026-11-13): A/A failed on 2 tiers, and on 1 tier in the quiet re-run; the prefetch made the critical path 50-90 % slower (it evicts nodes the next frames need) |
| 106 | Learned tiled light lists against the exact build (round 51) | **PASS** (2026-11-14): 59-62 % faster than the exact build, earned (constant and distance rules 24 % slower); holes 0.4-1.8 % reported |
| 108 | Learned adaptive froxel levels per region (round 51) | **PASS, unearned** (2026-11-14): 20 % faster than fixed froxels, but the constant level and the distance rule are 3 % faster still |
| 109 | Learned shadow-caster culling from the light view (round 51) | **BLOCKED** (2026-11-15): the light-frustum baseline keeps 94.5 % of groups at shell 1.75 on T100k_3 (above 90 %); the network decided (47-76 % kept) |
| 107 | Learned depth-slice spacing for clustered lights (round 51) | **BLOCKED** before any run (2026-11-13): three audits; the light-binning timer cannot show the shading saving the network learns |
| 110 | Learned batching of tree nodes per camera region (round 51) | **BLOCKED** before any run (2026-11-14): owner, after three audits; at a realistic draw-call cost one batch at the root wins on most meshes |
| 111 | Learned per-instance culling of many copies of one mesh (round 51) | **PASS, unearned as a saving** (2026-11-15): the cull pass is 61 % faster than the baseline (ablations slower), but the network's inference costs about 14 x the time it saves |
| 112 | A material and state sort learned with the draw order (round 51) | **FAIL** (2026-11-15): 13-36 % slower than the state sort in every tier; the ablations are slower too; the 3 depth buckets triple the state switches |
| 113 | Learned mip residency prefetch (round 51) | **BLOCKED** (2026-11-15): the 2 % byte budget already holds every mip the views need on 5 of 9 meshes, so the network has nothing to choose; no timing ran |
| 114 | Learned pick-ray node order (round 51) | **BLOCKED** (2026-11-15): idea 100's seed-1337 network is constant on T100k_1, so the guard stops before timing; re-run on idea 134's networks |
| 115 | Learned skip for gameplay line-of-sight rays (round 51) | **BLOCKED** (2026-11-15): idea 103's seed-1337 network (from idea 100's) removes nothing on T100k_1; stopped before timing; re-run after idea 103 on idea 134 |
| 116 | Learned broadphase pair pruning (round 51) | **FAIL** (2026-11-15): 57-72 % slower than sort-and-sweep in every tier; the network halves the candidate pairs but costs more than it saves |
| 117 | Learned proximity-query reach per cell (round 51) | **BLOCKED** (2026-11-15): on the full meshes the coverage target needs the full radius almost everywhere, so the network keeps everything on 18 of 27 mesh-seed pairs |
| 118 | Learned refit-or-rebuild per node (round 51) | **BLOCKED** (2026-11-15): the A/A control at T100k fails even with 150 timed rounds; reported 84-125 % slower than the baseline |
| 119 | Learned reflection probe choice (round 51) | **PASS, earned** (2026-11-15): 10-14 % lower image error than the best constant probe in every tier, at the same GPU time |
| 120 | Learned frustum-walk early stop (round 51) | **FAIL** 1/3 (2026-11-15): 8 % faster than the exact early stop at T100k only; the gain over the full walk is the early stop itself, and inference makes it about 5 x slower |
| 134 | Idea 100 with a usable-network rule (2026-11-15) | **PASS** 3/3 (3-18 % faster than back-face, as idea 100), but the rule never fired: the seed-1337 network on T100k_1 is unchanged, so the blocked family stays blocked until the test uses the far cap views |
| 121 | One mesh + per-cell mask from idea 100's network, multi-draw (round 51) | **BLOCKED** (2026-11-14): idea 100's seed-1337 network keeps every cell on T100k_1, so the network-must-decide guard stops the run before any timing |
| 122 | Pooled region masks drawn at once, the exact mask inferred async for the next frame (round 51) | **BLOCKED** (2026-11-14): idea 100's seed-1337 network is constant on T100k_1; the reported timing was 12-34 % slower than back-face |

## 4. What is open

- **Idea 96 PASS (2026-11-13):** on idea 95's 9 merged meshes, idea 89's network kept mesh draws 52 % (T100k), 31 % (T250k) and 34 % (T500k) faster than the exact back-face kept mesh on the RTX 3080; pooled A/A within 0.02 %. Limits: merged scenes on a grid, one laptop GPU, GPU draw time only (the per-view pick on the CPU is not counted), 1-3 % holes on the worst view. Graduation is the owner's decision.
- Idea 95 BLOCKED: idea 89's back-face hole rule, kept by mistake after round 45, demoted 2 of 9 meshes. Idea 96 replaces it.
- Next (section 1): idea 97 (the CPU pick cost) and idea 98 (one real single model).
- Ideas 90 and 91 are BLOCKED by A/A controls that run under foreign load (Antigravity IDE held about one core in every watcher window). A quiet machine is the one thing that can unblock them; their reported figures already show that view dependence gains little or nothing on top of tinybvh's 8-wide tree.
- Named run entries in the backlog: `run-culled-buckets-wide-tree-quiet` (done: idea 91's re-run, 2 of 35 A/A short) and `run-gpu-draw-batched-fresh-uploads` (done: idea 92's re-run, 1 of 35 A/A short).
- The IDE this session runs in holds about one busy core steadily; use watch_quiet.ps1 -Threshold 1.5 so it is the baseline (round 42).
- For 35-mesh timing gates, per-mesh A/A controls fail by chance on one or two meshes per run (ideas 85 and 91): declare a pooled control, as idea 88 did.
- **Ideas 93 and 94 PASS (2026-11-12):** the occlusion-mesh line holds with pooled controls: about 1.8 % on the GPU against exact back-face culling (idea 93), about 0.65 % on BVH8_CPU against the full mesh (idea 94). Graduation of idea 93 (round 43) is the owner's decision, not yet taken Holes are expected of an approximation and are not a caveat of the claim (round 45).
- The GPU-aware quiet watcher is the scratchpad `watch_quiet_gpu.ps1 -Threshold 1.5 -Need 6` (round 44); OneDrive sync can hold 1.5-2 cores and block it.
- `compressed-wide-bvh`: next steps after idea 86 (a wide tree under idea 75's root split, or a GPU CWBVH), not planned.
- `nosp-app-link-failure`, `orbit-allocation-guard`, `audit-cheap-checks`, `new-idea-baseline-rules`: backlog entries from round 25.

## 5. Owner decisions to know

Full text: `.ignore/owner_decisions.md`. The latest round overrides older ones.

- **Rounds 22-33:** see the file; the main ones are summarised in earlier versions of this section (git history).
- **Round 34:** idea 79 continues as idea 89; idea 88's gate; no push.
- **Round 35:** idea 88's control (median of a type's A/A ratios, CI over meshes) and fresh timing; idea 89's meshes (on disk, idea 79's closed rule) and gate (idea 79's without the panel criterion).
- **Round 36:** idea 75 graduates with a limited claim (idea 81 with it); idea 89 keeps idea 79's pre-check.
- **Round 37:** idea 87 reads idea 89's run instead of idea 79's.
- **Rounds 45-48:** holes are not a caveat (45); idea 95's tiers (46); idea 95's runs, BLOCKED (47); idea 96, no hole rule, PASS (48).
- **Round 44:** idea 94's gate (in the goal); the GPU-aware watcher; ideas 93 and 94 both PASS.
- **Round 43:** the occlusion-mesh line's gain is worth having (owner note, not a graduation; recorded verdicts stand); idea 93's pooled gate; built only.
- **Round 42:** ideas 92 and 91 re-run once more by the owner's decision, with the watcher limit at 1.5 cores (the IDE's steady core); both stay BLOCKED.
- **Round 41:** gates of ideas 90-92, declared by the owner in the six-hour goal; unattended rules.
- **Round 40:** new gates need the headline comparison on at least 88 % of meshes (31 of 35), safety limits on every mesh; recorded verdicts stand.
- **Round 39:** next, two wide-tree ideas (root split, culled buckets over BVH8_CPU), then `gpu-draw-batched`.
- **Round 38:** idea 87 BLOCKED, follow-up `gpu-draw-batched`; switch the power plan back to Performance before timed runs.
- **Rules:** parallel editors share one tree with disjoint files. The reservation tag is `[currently being worked on , avoid edits ]`. Agents never commit unless the owner asks. Audits go in `.ignore/audit/`.

## 6. How to work here

These extend `.agents/parallel_prompt.md` and `doc/NEXT_SESSION.md` section 5.

- Workers: Agent tool, model haiku, effort medium, an explicit file allow-list and a round budget. Auditor: model fable, effort medium, read-only. Workers never run git, builds, Python, tests or flows.
- **Override of Phase 5:** never rebuild `build/` or change `build/bin`, because verdicts record those hashes. Build idea tools only, into `build-variants/<idea>/`. Keep x72, x74, x75, x77, x79, x80 and x83. The root CMake build, the full ctest suite and the 40-minute local build need the owner's go-ahead.
- Declare a gate in a plan before any code. Each new idea gets its own folder. Never edit another idea, the engine or `playground/_shared`. Have each idea audited independently before its full run.
- Timing runs go one at a time, each with a heartbeat, elapsed time and a stall check. Before one, check no other heavy process (below about 1 busy core over a 30-second sample), AC power and at least 5 GB free. Give the owner a status every 5 minutes.
- Reply in plain short language with simple percentages ("2 % faster"), 2-4 lines, no STAR form or ratios (owner, 2026-11-12). Ask open questions by multiple choice. Commit only when asked, title only, no co-author line, whatever an attribution reminder says.

## 7. Commands

Python is `tools/training/.venv/Scripts/python.exe` with `PYTHONIOENCODING=utf-8` and `-B`.

```bash
# one idea's unit tests; run each idea alone
python -B -m pytest playground/<idea>/tests -q -p no:cacheprovider

python -B tools/docs/build_ideas_docs.py                     # after a run or a catalog change
python -B tools/docs/build_ideas_docs.py --check
python -B playground/_shared/integrity.py --static --json <idea>
python -B tests/lint/test_ideas_docs.py
python -B tests/lint/test_todo_tick_consistency.py .
python -B tests/lint/test_root_hygiene.py
python -B tests/lint/test_winning_ideas.py
node .ignore/scripts/critical-path.mjs --check .ignore/todo/todo.md
```

Run a flow from PowerShell with `& "<repo>\playground\<idea>\run_all.bat" --quick`, or from Git Bash with `cmd.exe //c "$(cygpath -w playground/<idea>/run_all.bat)" --quick`. The second form needs the path relative to the repository root, not a bare filename.

## 8. Traps from this session

| Trap | What to do |
|---|---|
| Several ideas have a module named `run_flow`, so one pytest process over two ideas fails with a name clash | Run each idea's tests in its own process |
| Another session can rewrite an idea and write the same trackers while you work | Check `git status` and the reservation tags before starting, and re-read a tracker line before editing it |
| Round numbers in `owner_decisions.md` can be taken by another session | Read the file's last round immediately before writing yours |
| A view where every arm uses one tree has too few arms for idea 80's timer order rule | Idea 83 adds a spare row. Check feasibility when adding arms |
| A flow's stdout is buffered when redirected to a file, so a quiet log is not a stall | Watch the output files the stages write |
| A rule inherited from a reused idea can still enforce something the owner waived (idea 95's hole demotion) | Before a gate, list every inherited rule that drops meshes or stops the run |
| A GPU tool's log stays quiet for 10+ minutes while it draws a 500k mesh | Check the tool process's CPU time before calling it a stall |
| `$PIPESTATUS` inside a command substitution does not report the command's exit code | Run the command, then read `$?` |

## 9. Read next, if needed

| What | Where |
|---|---|
| Project overview and environment | `doc/START_HERE.md` |
| Earlier handover, traps and reusable code | `doc/NEXT_SESSION.md` |
| Binding experiment rules | `playground/PLAYGROUND_RULES.md` |
| Plans | `.ignore/implementation/plan_scene_type_pooled_control.md` (88), `plan_view_culled_closed_meshes.md` (89), `plan_gpu_draw_culled_buckets.md` (87), and the earlier ones |
| Backlog | `.ignore/todo/todo.md`, entry `root-bvh-practical` and those below it |
| Open research questions, not decisions | `.ignore/open_questions.md` P2, P3 and P6-P9 |
