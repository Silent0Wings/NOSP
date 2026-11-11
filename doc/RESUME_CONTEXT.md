# Resume context

Updated 2026-11-11, after ideas 88, 89 and 87 and the graduation of ideas 75 and 81. It holds what a fresh session needs to recover the state and the goal. Paths are from the repository root. A linked source wins if it disagrees with this file, and the repository's current state wins over both.

## 1. Goal prompt to paste

Clear any old goal first, then paste this (under 4,000 characters, as `/goal` requires).

```
/goal Continue the NOSP work: get my gate for gpu-draw-batched, build it, and run it on a quiet machine; then ask me what is next.

Read doc/RESUME_CONTEXT.md in full, then .ignore/owner_decisions.md rounds 35-38 (latest wins). Run git log -4 and git status -sb and compare them with section 2; state any difference in one line.

1. Ask me by multiple choice for the gate of gpu-draw-batched (idea 87's question on idea 89's masks, N draws per timer query, the A/A limits). Then plan, build with workers, audit, run quick, then full on a quiet machine (watcher -Need 6, AC power, Performance plan, playgroundun_measured.bat).
2. Ask me what to commit and whether to push.

Rules: .agents/parallel_prompt.md with the overrides in RESUME_CONTEXT section 6. A PASS or FAIL is final; an INCOMPLETE may be re-run once, then ask. Commit only when I say, title only, no co-author line. Reply in STAR form. Stop and report when only my decisions remain, an integrity check shows BROKEN, or another session is writing the same files.
```

## 2. Repository state

- Branch `master`, 3 commits ahead of GitHub, not pushed: `9313e569`, `31c41d4f`, `1716a584`. Everything from 2026-11-10 evening onward is uncommitted: ideas 87 (retargeted), 88 and 89, the graduation of ideas 75 and 81 (`winning_ideas/`), owner rounds 34 item 6 to 38, the plans, backlog and this file.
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

## 4. What is open

- `gpu-draw-batched` (round 38): idea 87's question with batched draws per timer query. Gate not yet asked.
- `compressed-wide-bvh`: next steps after idea 86 (a wide tree under idea 75's root split, or a GPU CWBVH), not planned.
- `nosp-app-link-failure`, `orbit-allocation-guard`, `audit-cheap-checks`, `new-idea-baseline-rules`: backlog entries from round 25.
- Commit and push: nothing since `1716a584` is committed.

## 5. Owner decisions to know

Full text: `.ignore/owner_decisions.md`. The latest round overrides older ones.

- **Rounds 22-33:** see the file; the main ones are summarised in earlier versions of this section (git history).
- **Round 34:** idea 79 continues as idea 89; idea 88's gate; no push.
- **Round 35:** idea 88's control (median of a type's A/A ratios, CI over meshes) and fresh timing; idea 89's meshes (on disk, idea 79's closed rule) and gate (idea 79's without the panel criterion).
- **Round 36:** idea 75 graduates with a limited claim (idea 81 with it); idea 89 keeps idea 79's pre-check.
- **Round 37:** idea 87 reads idea 89's run instead of idea 79's.
- **Round 38:** idea 87 BLOCKED, follow-up `gpu-draw-batched`; switch the power plan back to Performance before timed runs.
- **Rules:** parallel editors share one tree with disjoint files. The reservation tag is `[currently being worked on , avoid edits ]`. Agents never commit unless the owner asks. Audits go in `.ignore/audit/`.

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
| A flow's stdout is buffered when redirected to a file, so a quiet log is not a stall | Watch the output files the stages write |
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
