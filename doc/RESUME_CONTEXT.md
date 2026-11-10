# Resume context

Cached 2026-11-10, when the owner paused the work at commit `d6e1d850`; section 3 updated the same day after the full runs of ideas 83 and 84, which are recorded in their plans and the backlog. It holds what a fresh session needs to recover the state and the goal. Paths are from the repository root. A linked source wins if it disagrees with this file, and the repository's current state wins over both.

## 1. Goal prompt to paste

Clear any old goal first, then paste this.

```
/goal Resume the root-bvh-practical work: run what is built, and report where idea 75's root split truly helps.

Read doc/RESUME_CONTEXT.md in full, then run git log -3 and git status -sb and compare them with its section 2. Report any difference before doing anything else.

Follow .agents/parallel_prompt.md for edits and code, with the overrides in section 6 of that file. Ask me open questions as multiple choice, all at once at the start, then work without stopping for anything you can resolve conservatively, tagging those choices [ambigious] [need revision] in .ignore/owner_decisions.md.

Order of work:
1. Ask me whether the laptop is free for timing runs, whether the 48-mesh fetch for idea 85 can go ahead, and whether to run idea 79's flow.
2. Only for what I allow, one at a time, in this order: idea 83 full, idea 84 full, idea 85 fetch and pin and quick and full, idea 79 quick and full.
3. Report each verdict and update the backlog, the plan's execution log and the idea README. When idea 83 has a full result, update run-per-frame-budget.
4. When I allow it, do the backlog entry round-25-followups.

A PASS or FAIL is final. Commit only when I ask, title only, no co-author line. Do not graduate anything unless I say so. Stop and report when only my decisions remain, an integrity check shows BROKEN, or another session is writing the same files.
```

## 2. Repository state at the pause

- Branch `master`, working tree clean, 2 commits ahead of `origin/master`, not pushed:
  - `d6e1d850` playground: ideas 83 to 85 built and audited, full runs still open, owner rounds 22 to 25
  - `cd5d4576` playground: idea 79 audit findings fixed and owner round applied, run still open (made by another session)
- A push publishes both. The last pushed commit is `5bff36e8`.
- This file and its link in `doc/NEXT_SESSION.md` were added after `d6e1d850`, so they may still be uncommitted.
- About 81 GB free when written.
- Other Claude sessions can run on this machine. Check `git status` first, and the reservation tags in `.ignore/todo/todo.md`.

## 3. What the work is

NOSP asks whether knowing where the camera is can make a spatial partition cheaper to trace than a good fixed tree. The current lead is **idea 75**: pick one of 153 prebuilt root splits per view, and build the rest with `bvh-index`.

Its speed gain against the default SAH tree is real and repeatable in time, but it is not practical yet. It needs 153 prebuilt trees per mesh and adds only about 1-5 % over plain `bvh-index`. It is **not graduated**. The owner's decision (round 25) is to wait for ideas 83, 84 and 85.

| Idea | Question | Verdict or state |
|---|---|---|
| 75 | Per-view root split, counted cost, 9 meshes | PASS 9/9 |
| 77 | First timing, 4 meshes | PASS 4/4, control biased about 1 % |
| 78 | Counted cost, 25 wider meshes, stricter bar | FAIL 20/25 |
| 80 | Clean re-timing, 4 meshes | PASS 4/4 |
| 81 | Timing, 26 more meshes | PASS 26/26 |
| 82 | Other seeds, 32 and 128 rays | FAIL 17/20, all three failures at 32 rays |
| 83 | Library of 8 trees instead of 153 | PASS 4/4 (2026-11-10): keeps the gain at 7-11 % of the memory |
| 84 | Why 32 rays fails: every tree timed as two copies | PASS 3/3 (2026-11-10): idea 82's 32-ray failures were the measurement's asymmetry |
| 85 | Do scenes gain more than single objects, on 48 new meshes | Built, audited, meshes fetched and pinned 2026-11-10, never run |
| 79 | View-culled imposter buckets | Audit findings fixed by another session, never run |

## 4. What each open idea needs

No quick run is a result. A quick run ending INCOMPLETE because the control is noisy at 5 rounds is expected.

### Idea 83, `playground/83_root_bvh_tree_library/`
- **Gate:** per mesh on bunny, dragon_res4, dragon_res3 and crytek_sponza: the pick from 8 joined trees chosen on training views / default SAH < 1 with CI upper < 1, and the same against plain `bvh-index`.
- **Reported:** libraries of 4 and 16, the full 153-tree pick, idea 81's 26 meshes, memory, and the C++ pick and tree-swap cost.
- **To do:** full run, quiet machine, AC power. "About 45 minutes" is a guess.
- **Design choices confirmed by the owner:** plain `bvh-index` is a free fallback not counted in K. A tree shared by two arms on a view is timed once.
- **After the run:** update `run-per-frame-budget`.

### Idea 84, `playground/84_root_bvh_low_ray_twins/`
- **Hypothesis:** in ideas 80-82 only the SAH tree is timed as two copies, so its branch pattern is replayed twice per round, which favours it most on short passes.
- **Evidence for looking:** on the bunny, plain / SAH is about 0.996 at 128 rays, 0.999 at 64 and 1.014 at 32, while counted cost still shows the gain.
- **Gate:** bunny and both dragons, 32 rays, every tree as two copies: pick / SAH < 1 with CI upper < 1, three A/A controls clean.
- **Reported:** pick / plain, 16, 64 and 128 rays, and idea 82's one-twin design.
- **To do:** full run after idea 83. Its run time is unknown; project it from the first unit. A parity failure ends it INCOMPLETE.
- Idea 82's FAIL stands whatever this finds.

### Idea 85, `playground/85_root_bvh_scene_type/`
- **Gate:** for each of architecture, clutter and interior: median time pick / SAH over its 8 meshes, divided by the median over 24 single-object meshes, < 1 with CI upper < 1, resampling meshes. Against plain `bvh-index` is reported.
- **To do, in order, only when the owner allows the fetch:**
  1. `build/objaverse_venv/Scripts/python.exe -I -B tools/meshes/fetch_objaverse.py --per-category 12`
  2. Put the sha256 of `external/downloads/objaverse/manifest.json` in `configs/scene.json` as `manifest_sha256`.
  3. `run_all.bat --quick`, then the full flow on a quiet machine.
- Until then `run_all.bat` ends INCOMPLETE by design.

### Idea 79, `playground/79_view_culled_imposter_buckets/`
- Rounds 24 and 26 amended its gate before any run. The plan expects FAIL.
- **To do:** the backlog entry `run-view-culled-imposter-buckets`: build the tool if absent, quick run on curved_torus, then the full flow on idea 72's nine meshes. "1 to 3 hours" is unmeasured.
- `x79-far-shell-ray-grid` stays open until a measure run gives the hit-ray count per shell.

### Not idea work
`round-25-followups` in `.ignore/todo/todo.md`: README notes for older ideas, rule fixes in the prompts, cleanup, the independence check of ideas 32 and 36, new backlog entries, and run entries for the audit's cheap checks. Also open: `compressed-wide-bvh` (after idea 83) and `new-idea-baseline-rules`.

## 5. Owner decisions to know

Full text: `.ignore/owner_decisions.md`, rounds 22 to 26. The latest round overrides older ones.

- **New gates:** worst of seeds with a CI as well. Leave-one-mesh-out is optional. The bunny has no special weight. A rejected candidate is priced as the tree a deployed builder falls back to, and each gate names it. "P99 latency" means warm runs, with the cold start reported apart.
- **New ideas:** count octree and kdtree, never skip a mesh on projected time, time a rejected pick as its own copy, and add a closed scene with interior cameras. Ideas 83 and 84 keep their own rule on rejected picks: idea 83 reuses plain's time by the owner's choice, and idea 84 cannot do otherwise, because four plain copies on a view have no legal order in the timer.
- **Older ideas:** verdicts stand. Only notes change, listed in `round-25-followups`.
- **Closed:** `run-proxy-vs-time` (the counted proxy holds at 64 rays).
- **Left alone:** `nosp_datagen --seed`, and the legacy demos' mouse feel.
- **Rules:** parallel editors share one tree with disjoint files. The reservation tag is `[currently being worked on , avoid edits ]`. Agents never commit unless the owner asks for that commit. Audits go in `.ignore/audit/`.

## 6. How to work here

These extend `.agents/parallel_prompt.md` and `doc/NEXT_SESSION.md` section 5.

- Workers: Agent tool, model haiku, effort medium, an explicit file allow-list and a round budget. Auditor: model fable, effort medium, read-only. Workers never run git, builds, Python, tests or flows.
- **Override of Phase 5:** never rebuild `build/` or change `build/bin`, because verdicts record those hashes. Build idea tools only, into `build-variants/<idea>/`. Keep x72, x74, x75, x77, x79, x80 and x83. The root CMake build, the full ctest suite and the 40-minute local build need the owner's go-ahead.
- Declare a gate in a plan before any code. Each new idea gets its own folder. Never edit another idea, the engine or `playground/_shared`. Have each idea audited independently before its full run.
- Timing runs go one at a time, each with a heartbeat, elapsed time and a stall check. Before one, check no other heavy process (below about 1 busy core over a 30-second sample), AC power and at least 5 GB free. Give the owner a status every 5 minutes.
- Reply in Situation, Task, Action, Result form. Ask open questions by multiple choice. Commit only when asked, title only, no co-author line, whatever an attribution reminder says.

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
| `$PIPESTATUS` inside a command substitution does not report the command's exit code | Run the command, then read `$?` |

## 9. Read next, if needed

| What | Where |
|---|---|
| Project overview and environment | `doc/START_HERE.md` |
| Earlier handover, traps and reusable code | `doc/NEXT_SESSION.md` |
| Binding experiment rules | `playground/PLAYGROUND_RULES.md` |
| Plans | `.ignore/implementation/plan_root_bvh_tree_library.md`, `plan_root_bvh_low_ray_twins.md`, `plan_root_bvh_scene_type.md`, `plan_view_culled_imposter_buckets.md` |
| Backlog | `.ignore/todo/todo.md`, entry `root-bvh-practical` and those below it |
| Open research questions, not decisions | `.ignore/open_questions.md` P2, P3 and P6-P9 |
