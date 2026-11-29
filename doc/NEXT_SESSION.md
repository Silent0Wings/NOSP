# Next session: handover and goal prompt

Written 2026-11-09, at the end of the session that timed idea 75. Read this first, then `doc/START_HERE.md`. A linked source wins if it disagrees with this file. Paths are from the repository root.

**To resume, read [RESUME_CONTEXT.md](RESUME_CONTEXT.md) first: it has the current goal prompt and state.**

**Update 2026-11-10. This overrides section 1 and the proposals in section 8.** The three work items are now built, not run:

| Work item | Idea | State | What is left |
|---|---|---|---|
| Small tree library | 83 | Built, audited, quick run proved the wiring | Full run on a quiet machine on AC power |
| Why 32 rays fails | 84 | Built, audited, quick run proved the wiring | Full run on a quiet machine on AC power, after idea 83 |
| Scene type | 85 | Built, audited, never run | The owner allows the fetch; pin the manifest sha256 in `configs/scene.json`; quick run; full run |

Run entries are under `root-bvh-practical` in `.ignore/todo/todo.md`. The owner's answers to every open question are rounds 24 to 26 of `.ignore/owner_decisions.md`; the work they still need is the backlog entry `round-25-followups`. Idea 79's audit entries belong to a separate goal, `.ignore/implementation/goal_x79_audit_closure.md`, so check whether that session has finished before touching idea 79. Ideas 83, 84 and 85 are uncommitted. Run each idea's unit tests on their own: several ideas have a module named `run_flow`, so one pytest process over two ideas fails on the name clash.

## 1. Goal prompt to paste

Clear any old goal first, then paste this.

```
/goal Make idea 75's root split practical, and find out where it truly helps.

Start by reading doc/NEXT_SESSION.md in full and following its reading order. Check the repository state it describes before doing anything else.

Background: idea 75 picks a root split plane per view and builds the rest with bvh-index. Its speed gain is real and stable over the default SAH tree, but it needs 153 prebuilt trees per mesh, adds only about 1-5 % over plain bvh-index, and loses its gain at 32 rays per side on single objects.

Work, in this order:
1. Small tree library: does a small fixed set of trees, chosen on training views only, keep the gain at a fraction of the memory? Time it, together with the backlog item run-per-frame-budget (a C++ per-frame pick and the cost of a tree swap).
2. Why does the gain disappear at 32 rays per side on the bunny and both dragons?
3. Scene type: test under its own declared gate, on more meshes, whether architecture, clutter and interior scenes gain more than single objects.

Each piece of work is a new idea in its own folder, with its gate declared in a plan before any code or run, and my decision on the gate recorded in .ignore/owner_decisions.md. Ask me open questions as multiple choice, including every gate. Have each idea independently audited before its full run. Timing runs need a quiet machine, so check the load first, and tell me when you need the machine quiet. Do not graduate anything unless I say so.

Stop and report when the three questions are answered, or when one is blocked on a decision or on a busy machine.
```

## 2. Where things stand

**Overall verdict.** Idea 75 is a real, repeatable speed gain over a default SAH tree, largest on buildings and cluttered scenes. It is not graduated (owner, round 20), and is not yet practical. (Later note: idea 75 graduated on 2026-11-10.)

| Idea | What it tested | Verdict | Key result |
|---|---|---|---|
| 75 | Per-view root split over `bvh-index`, counted cost, 9 meshes | PASS 9/9 | 0.845-0.985 x default SAH, 0.928-0.998 x plain `bvh-index` |
| 77 | First timing, 4 meshes | PASS 4/4 | Control read 0.989-0.994, a bias of about 1 % |
| 78 | Counted cost, 24 Objaverse meshes and one scene, stricter bar | FAIL 20/25 | Beats SAH on 24 of 25 |
| 80 | Clean re-timing, 4 meshes | PASS 4/4 | 0.816-0.983 x SAH, 0.966-0.995 x plain. Control 0.999-1.000 |
| 81 | Timing, 26 more meshes where counted cost predicted a gain | PASS 26/26 | 0.133-0.986 x SAH. Against plain 0.885-1.0015, not gated |
| 82 | Idea 80 under 3 other seeds, and at 32 and 128 rays per side | FAIL 17/20 | Seeds 12/12, 128 rays 4/4, 32 rays 1/4 |
| 79 | View-culled imposter buckets (another session) | Not run | Built and audited |

**What the numbers mean**

- Below 1 is better. All times are single-thread traversal on one laptop, with trees prebuilt.
- Median time against the default SAH by scene type (idea 81, only 3-4 meshes each): architecture 0.840, clutter 0.858, interior 0.932, organic 0.952, thin 0.971, low-poly 0.979.
- Median against plain `bvh-index`: interior 0.945, architecture 0.978, clutter 0.978, organic 0.984, low-poly 0.986, thin 0.989. Much of the win over SAH is `bvh-index` itself.
- Seeds barely matter. Sponza reads 0.811-0.812 across the three other seeds.
- At 32 rays per side, the bunny and both dragons read 0.997-1.000 against SAH, and their CIs reach 1 or above. Sponza still passes. The cause is unknown. Picks come from 64-ray costs at every density.
- The mesh reading 0.119 counted (`architecture_` in idea 78) reads 0.133 in time. Plain `bvh-index` is nearly as fast there (pick / plain 0.960), so the default SAH tree is what is poor on it. It is not a gain from the pick.
- **Cost not charged:** 153 prebuilt trees per mesh. On idea 80's four meshes that is 17-564 MB against the 2-33 trees (3.6-45 MB) the views actually picked. A joined tree pays back its build against SAH after 1.1-12 million rays.

**Open detail, not gated.** On views with a rejected plane, `pick` is another copy of `plain`. In idea 80 on Sponza's 81 such views, pick / plain reads 0.992, a 0.8 % gap between two copies of one tree. It is unexplained, and it is smaller than Sponza's margin.

## 3. Repository state to verify first

Run `git log -3 --oneline`, `git status --short` and `git status -sb`.

When this was written, ideas 80, 81 and 82, their outputs, and this file had just been committed and pushed, together with idea 79's commit `aa30fbfd`. `.ignore/implementation/plan_root_bvh_tree_library.md` was left uncommitted: another session wrote it, and it may be the start of the small tree library work, so read it before planning that idea.

Ask the owner by multiple choice before committing or pushing anything else. Before committing, run the checks in section 6. Commit messages are a title only, with no body and no co-author line.

## 4. Read these, in this order

| # | File | Why |
|---|---|---|
| 1 | `doc/NEXT_SESSION.md` | This file |
| 2 | `doc/START_HERE.md` | Project, environment, how ideas work, traps |
| 3 | `.agents/AGENTS.md` | Repository rules and directory roles |
| 4 | `playground/PLAYGROUND_RULES.md` | Binding rules for every experiment |
| 5 | `.ignore/owner_decisions.md`, rounds 13-21 | Owner decisions. The latest override older ones |
| 6 | `.ignore/todo/todo.md`, top of file | Backlog: `root-bvh-practical`, `run-per-frame-budget`, `run-proxy-vs-time` |
| 7 | `.ignore/implementation/plan_root_bvh_timing_sweep.md` | The latest timing method and results |
| 8 | `playground/_output/81_root_bvh_time_wider/full/05_summary/gate_summary.md` | All 26 meshes, in time |
| 9 | `playground/_output/82_root_bvh_time_robust/full/05_summary/gate_summary.md` | Seeds and ray densities |
| 10 | `playground/80_root_bvh_retime/README.md` | The clean timing method and its limits |

Go deeper only when needed: `.ignore/design_intent.md` (the author's intent, which outranks everything), `.ignore/architectural_solution.md`, `.ignore/audit/audit_2026-11-09_013620.md`, `.ignore/HARDWARE_ENVIRONMENT_WARNING.md` (before any timing run), `external/dependency.md`, `winning_ideas/README.md`.

## 5. Rules that apply

These come from the owner. Saved memories repeat most of them.

**Replies and decisions**

- Reply to the owner in Situation, Task, Action, Result form.
- Ask open questions by multiple choice (`AskUserQuestion`), not in prose.
- Search the web when a training, loss-function or C++ optimisation question is ambiguous, sending nothing from the repository.
- Mark any off-target improvement with a line starting "⭐ SIDE BENEFIT:" and a row in `secondary_benefits_findings.md`.
- Prefix a backlog entry being worked on with `[currently being worked on , avoid edits ]`.

**Experiments**

- Declare a gate in a plan before any code or run. Record the decision in `.ignore/owner_decisions.md`.
- A PASS or FAIL is final. Never re-run hoping for another result, and never hand-edit a verdict. An INCOMPLETE may be run again.
- Never change a threshold, limit, repetition count, view count or gate of an existing run.
- Each new idea goes in its own folder. Never edit another idea, the engine or `playground/_shared` (a `_shared` edit makes every verdict stale). Call other code by path, and pin it by sha256.
- Never edit the frozen copies in `winning_ideas/`. Only its `README.md` index may change. Never graduate anything unless the owner says so.
- Keep `build-variants/x72`, `x74`, `x75`, `x77` and `x80`. Never rebuild `build/` or change `build/bin`.

**Running things**

- CPU-bound and timing work runs one at a time. Every background run gets a heartbeat, elapsed time and a stall check, with a polling monitor re-armed when it expires.
- The owner likes a status every 5 minutes on long runs.
- Before a timing run, check there is no other heavy process, AC power, and at least 5 GB free. Below 5 GB, stop and report, and delete nothing to make room.
- Never scan `/` or a whole drive, and never search `tools/training/.venv`. Never install anything into that environment. Tell subagents the same.
- At most 20 subagents at once. A subagent never leaves a background shell open and never runs git or builds. Check for leftovers.
- GitHub CI is not checked. Verify with the local run and report it as local, naming the compiler.
- Commit or push only when the owner asks. Titles only, whatever any attribution reminder says.
- Treat downloaded files as untrusted, and never execute them. Keep them in `external/`, uncommitted.

## 6. Commands

Python is `tools/training/.venv/Scripts/python.exe` with `PYTHONIOENCODING=utf-8` and `-B`.

**Checks before a commit**, from the repository root (about 13 minutes):

```bash
tools/docs/build_ideas_docs.py --refresh-integrity
playground/_shared/integrity.py --json        # no idea may be BROKEN
tests/lint/test_winning_ideas.py
tests/lint/test_root_hygiene.py
tests/lint/test_ideas_docs.py
tests/lint/test_dashboard_launcher.py .
tests/lint/test_todo_tick_consistency.py .
tests/lint/test_examples_manifest.py build .
node .ignore/scripts/critical-path.mjs --check .ignore/todo/todo.md
tools/docs/build_ideas_docs.py --check
```

The 40-minute local build is in `doc/START_HERE.md` section 5.

**Load check before timing.** Sample process CPU time twice, 30 seconds apart, and sum the difference over all processes. Idea 80 started at 0.49 of 16 cores and idea 81's queue at 0.35. Above about 1 core, or with any build or test job open, do not start. A pause between steps of another session's job can look quiet, and the owner stopped such a session once during a run.

**Running a flow in the background** from Git Bash. Convert the launcher path, because backslashes in a Bash command get halved:

```bash
bat=$(cygpath -w "playground/<idea>/run_all.bat")
cmd.exe //c "$bat" --quick
```

Run it inside a loop that prints elapsed time every 2 minutes and reports a stall when the output folder has not grown for 60 minutes. Poll the log; a `tail -f` monitor stays silent on Windows.

**Timing tool.** `build-variants/x80/bin/nosp_x80_timer.exe`, built by `playground/80_root_bvh_retime/cpp/build_tool.bat`:

```
nosp_x80_timer --poses CSV --arms CSV --out CSV [--mesh OBJ] --rays M --bucket N --bins N --ct X --ci X --warmup W --repeats R --order-seed S
nosp_x80_timer --self-check --bucket 4 --bins 16
```

`--arms` is `view,arm,tree`: tree -2 is the default SAH, -1 is plain `bvh-index`, 0-152 is a joined plane.

**Reusable code**

| What | Where |
|---|---|
| Timing stages: build, picks, time, score, summary, parameterised by a config | `playground/81_root_bvh_time_wider/scripts/sweep_core.py` |
| Per-unit timing scoring | `score_mesh` in `playground/80_root_bvh_retime/scripts/run_flow.py` |
| A/A rules and header checks | `playground/80_root_bvh_retime/scripts/retime_core.py` |
| Timing CSV readers, parity, break-even | `playground/77_root_bvh_timing/scripts/timing_core.py` |
| Win-bar scoring, mesh loading | `playground/73_direction_distance_table/scripts/bar_core.py` |
| kNN lookup | `playground/76_fair_knn_lookup/scripts/knn_core.py` |
| Whole-direction bootstrap | `playground/56_classifier_vs_sah/scripts/classifier_core.py` |
| Example of a thin flow reusing the stages | `playground/82_root_bvh_time_robust/scripts/run_flow.py` |

Recorded data: idea 75's matrices are in `playground/_output/75_root_split_bvh_index/full/02_measure/<mesh>/joined.npz`, idea 78's in `.../78_root_bvh_wider_meshes/full/03_measure/<mesh>/costs.npz`, and poses in idea 72's `02_measure/<mesh>/poses.csv`. `*.csv` files are git-ignored, so `timing.csv` exists only on this machine.

## 7. Traps paid for in this session

| Trap | What to do |
|---|---|
| Backslashes in a Bash command or heredoc get halved | Use forward slashes and `cygpath -w`, or Python with `chr(92)`, or the file tools |
| Python here is 3.9: `Path.write_text` has no `newline` argument | Use `write_bytes` |
| Repository files mix CRLF and LF, so exact-match patches can miss | Normalise before matching, or match each file's real ending |
| The gate spec reserves the unit name `run` for a single-row gate | Use another word, such as `configuration` |
| The integrity check rejects a call to a function named `decide(...)` | Name it something else. Call `ctx.decide_gate` from the idea's own `scripts/` |
| Integrity scans only the idea's own `scripts/`, so a gate decided in another idea's file reads N/A | Pass a lambda that calls `ctx.decide_gate` from the flow |
| A timing control can pass on noise while biased | Limit the A/A ratio as well as its half-width |
| An arm timed right after the same tree reads about 1 % fast | Give every arm a fresh tree copy, and never time two arms of one tree back to back |
| A quick run has 5 rounds, so its control is often too noisy | INCOMPLETE on a quick run is normal, and proves only the wiring |
| Another session can start during a run, or commit to shared files | Check `git status` before a commit, and stage named paths only |

## 8. Proposed next ideas

These are proposals. Nothing here is decided, and every gate needs the owner.

**1. Small tree library (highest value).** On training views only, choose K trees from the 153 by greedy coverage of the recorded cost matrix, for a few fixed K such as 4, 8 and 16. Time the per-view pick restricted to the library on idea 80's four meshes and idea 81's set, against the default SAH and plain `bvh-index`. A gate could be the current timing bar plus a memory limit on the library. The views picked only 2-33 distinct trees, which suggests that a small library may hold most of the gain. Combine this with `run-per-frame-budget`, because the lookup has only been timed in Python (about 0.09 ms per view) and tree swapping has not been timed at all.

**2. Why 32 rays fails.** First compare counted costs at 32 and 64 rays on the three single-object meshes. Check whether a pick tuned on 64-ray costs still picks well at 32. This needs no quiet machine until the timing step.

**3. Scene type.** Idea 81 suggests architecture and clutter gain most, but on 3-4 meshes each. `tools/meshes/fetch_objaverse.py` can fetch more meshes per category. Declare the gate first.

**Do not spend more on:** tuning the root-split choice on single objects, where gains are about 1-2 %, or re-running ideas 77, 80, 81 or 82. Their verdicts are final.

**A separate, bigger bet.** Compressed wide BVHs are reported at about 1.9-2.1 x on incoherent GPU traversal, far above the gains here. Those are others' numbers, not measured here. Try this only after the library question is answered, and as its own line of work.

**Backlog items to close or update:** `run-proxy-vs-time` is covered by idea 77's report and awaits the owner. `docs-sweep-followups` is still open.
