# Resume context

Updated 2026-11-10, evening, after the timing runs of ideas 83 to 86 and idea 79's full run. It holds what a fresh session needs to recover the state and the goal. Paths are from the repository root. A linked source wins if it disagrees with this file, and the repository's current state wins over both.

## 1. Goal prompt to paste

Clear any old goal first, then paste this (under 4,000 characters, as `/goal` requires).

```
/goal Continue the NOSP work: get my gates for the two new ideas, build them, and run what I approve, one heavy job at a time.

Read doc/RESUME_CONTEXT.md in full, then .ignore/owner_decisions.md rounds 27-34 (latest wins). Run git log -3 and git status -sb and compare them with section 2; report any difference first.

Ask me once, by multiple choice: the gate of scene-type-pooled-control (round 32: idea 85's costs and picks, one A/A control pooled per category); the gate and mesh source of view-culled-closed-meshes (round 32: idea 79's recipe on closed meshes); whether idea 75 graduates now; what to commit and whether to push. Then build what I approve as new idea folders (gate in a plan first, haiku workers with allow-lists, a fable read-only audit before any full run), and run only what I approve.

Rules: .agents/parallel_prompt.md with the overrides in RESUME_CONTEXT section 6. Timing runs need a quiet machine (scratchpad watcher, -Need 6) and go through playground
un_measured.bat. A PASS or FAIL is final. Commit only when I say, title only, no co-author line. Reply in STAR form. Stop and report when only my decisions remain, an integrity check shows BROKEN, or another session is writing the same files.
```

## 2. Repository state

- Branch `master`. Last pushed commit `c178c814`. Committed locally, not pushed: `9313e569` (ideas 86 and 87 built, ideas 79 and 85 incomplete, round 25 follow-ups, rounds 28 to 32). Also local, not pushed: `31c41d4f` (idea 86 PASS 9/9, round 33). Round 34 (owner_decisions.md and todo.md) may be uncommitted.
- Other Claude sessions can run on this machine. Check `git status` first, and the reservation tags in `.ignore/todo/todo.md`.

## 3. What the work is

NOSP asks whether knowing where the camera is can make a spatial partition cheaper to trace than a good fixed tree. The view-dependent lead is **idea 75**: pick one of 153 prebuilt root splits per view, and build the rest with `bvh-index`. It is **not graduated**; the owner waits for a scene-type answer (round 32).

| Idea | Question | Verdict or state |
|---|---|---|
| 75 | Per-view root split, counted cost, 9 meshes | PASS 9/9 |
| 80, 81 | Timing, 4 then 26 meshes | PASS 4/4, PASS 26/26 |
| 82 | Other seeds, 32 and 128 rays | FAIL 17/20, all three failures at 32 rays |
| 83 | Library of 8 trees instead of 153 | PASS 4/4: keeps the gain at 7-11 % of the memory |
| 84 | Every tree timed as two copies at 32 rays | PASS 3/3: idea 82's 32-ray failures were the measurement's asymmetry |
| 85 | Scene types against single objects, 48 new meshes | INCOMPLETE four times: with 48 per-mesh A/A controls a few fail by chance each run, on different meshes |
| 86 | tinybvh's 8-wide CPU BVH against the default SAH tree | **PASS 9/9: 0.23-0.40 x the default SAH** in time; about half of that is tinybvh's faster code (its binary BVH reads 0.53-0.72), the wide layout gives 0.40-0.75 with the code held fixed |
| 79 | View-culled imposter buckets | INCOMPLETE at prepare: only 3 of idea 72's 9 meshes are closed enough (floor 5), a topology result |
| 87 | GPU draw time of idea 79's kept meshes | Built and audited, cannot run until a closed-mesh version of idea 79 exists |

## 4. What is open

- `scene-type-pooled-control` (round 32): a new idea reusing idea 85's recorded costs and picks with a pooled control. Gate not yet asked. Idea 75's graduation waits for it.
- `view-culled-closed-meshes` (round 32): idea 79's recipe on closed meshes. Gate and mesh source not yet asked. Idea 87 then runs on its masks.
- `compressed-wide-bvh`: idea 86 answered the CPU question. Next steps (a wide tree under idea 75's root split, or a GPU CWBVH) are not planned.
- `x79-far-shell-ray-grid`: needs a measure run of a closed-mesh idea 79.
- `nosp-app-link-failure`, `orbit-allocation-guard`, `audit-cheap-checks`, `new-idea-baseline-rules`: backlog entries from round 25.
- Idea 87 limits: a real Radeon measurement needs a second build without the discrete-GPU exports, and GPU time is not checked against CPU submission time.

## 5. Owner decisions to know

Full text: `.ignore/owner_decisions.md`, rounds 22 to 26. The latest round overrides older ones.

- **New gates:** worst of seeds with a CI as well. Leave-one-mesh-out is optional. The bunny has no special weight. A rejected candidate is priced as the tree a deployed builder falls back to, and each gate names it. "P99 latency" means warm runs, with the cold start reported apart.
- **New ideas:** count octree and kdtree, never skip a mesh on projected time, time a rejected pick as its own copy, and add a closed scene with interior cameras. Ideas 83 and 84 keep their own rule on rejected picks: idea 83 reuses plain's time by the owner's choice, and idea 84 cannot do otherwise, because four plain copies on a view have no legal order in the timer.
- **Older ideas:** verdicts stand. Only notes change, listed in `round-25-followups`.
- **Closed:** `run-proxy-vs-time` (the counted proxy holds at 64 rays).
- **Left alone:** `nosp_datagen --seed`, and the legacy demos' mouse feel.
- **Rules:** parallel editors share one tree with disjoint files. The reservation tag is `[currently being worked on , avoid edits ]`. Agents never commit unless the owner asks for that commit. Audits go in `.ignore/audit/`.

- **Rounds 27-33 (2026-11-10):** idea 85 got three more timings (round 29 asked for the fourth) and stays INCOMPLETE; idea 79's full run then ran and blocked on topology; ideas 86 and 87 were declared (28, 31), idea 87 measures the GPU side of view culling (30); round 32 chose the two new ideas above and to keep waiting on idea 75; round 33 allows at most 1 differing ray in 10,000 for idea 86, because BVH8_CPU's triangle test is not watertight on shared edges. Round 34: idea 79 continues through `view-culled-closed-meshes` (which also does the hit_rays read per far shell); `scene-type-pooled-control`'s gate is one pooled A/A per category vs the default SAH; idea 75 keeps waiting; no push yet.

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
