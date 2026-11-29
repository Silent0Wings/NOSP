# Start here

The fastest way to pick NOSP up from a fresh session. Written 2026-11-09. Everything below links to the source it summarises, and the linked source wins if it disagrees. The latest handover and goal prompt are in [NEXT_SESSION.md](NEXT_SESSION.md).

## 1. What this project is

NOSP asks one question: **can knowing where the camera is make a spatial partition cheaper to trace than a good fixed tree?**

The main baseline is a default SAH tree (surface area heuristic; leaf 4, depth 48). The C++20 engine builds and counts trees. Each research question is one self-contained experiment, called an **idea**, in its own `playground/NN_name/` folder. An idea declares its pass condition, its **gate**, before any run. Its flow then measures the result and writes a `verdict.json`.

There are 223 ideas so far (2026-11-29), 36 of them winners.

## 2. Where things stand

Verdicts of full runs (2026-11-29): **86 PASS, 100 FAIL and 19 INCOMPLETE**; 13 ideas are not run and 5 are not implemented. See the [ideas index](ideas/README.md), which is generated and always current.

### The current lead: idea 75

[Idea 75](../playground/75_root_split_bvh_index/README.md) picks a root split plane per view, then builds the rest of the tree with `bvh-index`.

- On idea 72's nine meshes, on unseen directions, it costs 0.845-0.985 x the default SAH: **PASS 9/9**.
- It beats plain `bvh-index` on all nine (0.928-0.998), but much of the margin over SAH is `bvh-index` itself.
- On a wider set ([idea 78](../playground/78_root_bvh_wider_meshes/README.md), 24 Objaverse meshes plus one generated scene), it beats SAH on 24 of 25 but is **FAIL 20/25** under the stricter round 16 bar. Three meshes miss the fixed-plane check by 0.1-0.3 %, and the generated scene only ties `bvh-index`.
- **It held up in time.** [Idea 80](../playground/80_root_bvh_retime/README.md) timed real single-thread traversal on four meshes with a clean self-against-self control (0.999-1.000): **PASS 4/4**, 0.816-0.983 x the default SAH and 0.966-0.995 x plain `bvh-index`. [Idea 81](../playground/81_root_bvh_time_wider/README.md) timed 26 more meshes where counted cost predicted a gain: **PASS 26/26**, biggest on architecture and clutter scenes (median 0.84-0.86 x the SAH), and 0.885-1.0015 x plain `bvh-index`. [Idea 82](../playground/82_root_bvh_time_robust/README.md) is **FAIL 17/20**: the result does not depend on the order seed, but at 32 rays per side the gain against the SAH is gone on the three single-object meshes. [Idea 77](../playground/77_root_bvh_timing/README.md), the first timing, also passed 4/4, but its control read 0.989-0.994.
- **Cost not charged:** those times assume the 153 trees per mesh are prebuilt (17-564 MB). Compared with the default SAH, a joined tree pays back its build after 1.1-12 million rays.

### What the evidence says overall

| Finding | Source |
|---|---|
| Choosing a root split per view has little left to win on the tested meshes | [audit, 2026-11-08](../.ignore/audit/audit_inference_ideas_2026-11-08.md) |
| At leaf 4, depth 48, `bvh-index` beats the default SAH on the bunny and both dragons by 1.2-1.7 % | [idea 72](../playground/72_baseline_panel/README.md) |
| `flatbvh-sah` (bucket 8, depth 12) is a weak baseline. "vs SAH" numbers in ideas 14, 40, 44-46, 55 and 65 use it | [audit, 2026-11-08](../.ignore/audit/audit_inference_ideas_2026-11-08.md), and `structsel-sah-depth-cap` in the [backlog](../.ignore/todo/todo.md) |
| Best-plane labels are mostly ray-sampling noise, and on unseen directions the limit is extrapolation | [audit, 2026-11-09](../.ignore/audit/audit_2026-11-09_013620.md) |
| A plain nearest-neighbour lookup roughly ties the classifier, with no model | [idea 76](../playground/76_fair_knn_lookup/README.md) |

### Winners

Frozen records of earlier wins are in [`winning_ideas/`](../winning_ideas/README.md). Its index says how each win stands now. Idea 75 graduated on 2026-11-10, after its timing and the wider mesh test.

## 3. Read these, in this order

1. **This file.**
2. [`.agents/AGENTS.md`](../.agents/AGENTS.md): repository rules and what each directory is for.
3. [`playground/PLAYGROUND_RULES.md`](../playground/PLAYGROUND_RULES.md): the binding rules for every experiment.
4. [`.ignore/owner_decisions.md`](../.ignore/owner_decisions.md): every decision the owner has made, by round. **The latest rounds override anything older.**
5. [`doc/ideas/README.md`](ideas/README.md): every idea, its status and its links.
6. [`.ignore/todo/todo.md`](../.ignore/todo/todo.md): the backlog. High-priority work is at the top.

Going deeper:

| You want | Read |
|---|---|
| The author's intent, which outranks everything else | [`.ignore/design_intent.md`](../.ignore/design_intent.md) |
| System architecture | [`.ignore/architectural_solution.md`](../.ignore/architectural_solution.md) |
| Every dependency, pin and licence | [`external/dependency.md`](../external/dependency.md) |
| One idea's plan | `.ignore/implementation/plan_*.md`, linked from the idea's card |
| The written reports | `doc/repport/failed_ideas_report.pdf`, `doc/repport/winning_ideas_report.pdf` |
| Past audits | `.ignore/audit/` |
| Agent workflow prompts | `.agents/plan_prompt.md`, `execute_prompt.md`, `audit_prompt.md`, `parallel_prompt.md` |

## 4. Environment

Windows 11, 16 logical cores, Git Bash and PowerShell. Full pins are in [`external/dependency.md`](../external/dependency.md).

| Tool | Where | Notes |
|---|---|---|
| Canonical build | `build/`, `cmake --preset release`, MSVC 19.44 | Verdicts record hashes of `build/bin/*.exe`. Rebuilding it can invalidate them. |
| Other builds | `build-variants/<name>/` | Never create `build-*` at the repository root |
| Training Python | `tools/training/.venv/Scripts/python.exe` (3.9.13) | Never install anything into it |
| Other Python | `build/report_venv`, `build/objaverse_venv` | One environment per purpose |
| Node | on PATH | Backlog drift checks |
| PlantUML | `"/c/Program Files/Eclipse Adoptium/jdk-21.0.4.7-hotspot/bin/java.exe" -Djava.awt.headless=true -jar .agents/skills/plantuml/plantuml-mit-1.2026.5.jar -png <files>` | Diagrams |
| LaTeX | `latexmk` (MiKTeX) | Reports |

Run Python with `PYTHONIOENCODING=utf-8` and `-B`.

## 5. Build, test and verify

```
scripts\setup_dependencies.bat      restore external/
scripts\build.bat                   build/ (canonical)
scripts\run_tests.bat               the test suite
```

**GitHub CI is no longer checked** (owner, 2026-11-09). Verify a commit with this local run in a throwaway build, then delete the folder. It takes about 40 minutes, and the compiler is MinGW GCC 14.2:

```bash
VS="/c/Program Files/Microsoft Visual Studio/2022/Community/Common7/IDE/CommonExtensions/Microsoft/CMake"
export PATH="/c/mingw64/bin:$VS/CMake/bin:$VS/Ninja:$PATH"
B=build-variants/ci_local
cmake --preset gcc -B "$B" -DNOSP_BUILD_BENCHMARKS=OFF -DPython3_EXECUTABLE=tools/training/.venv/Scripts/python.exe
cmake --build "$B" --parallel 12 -- -k 0
ctest --test-dir "$B" -C Release -LE "gui|perf|pipeline" -E "^playground_integrity_selftest$" -j 4 --timeout 900 --no-tests=error --output-on-failure
```

Report it as a local run, naming the compiler. A heavily loaded machine can push `playground_rule9_lint` past its 120-second limit; re-run that test alone before treating it as a real failure, and never raise the limit.

**Before committing**, run these from the repository root with the training Python:

```bash
tools/docs/build_ideas_docs.py --refresh-integrity   # takes about 10 minutes
playground/_shared/integrity.py --json               # must report no BROKEN idea
tools/docs/build_ideas_docs.py --check
tests/lint/test_winning_ideas.py
tests/lint/test_root_hygiene.py
tests/lint/test_ideas_docs.py
tests/lint/test_dashboard_launcher.py .
tests/lint/test_todo_tick_consistency.py .
tests/lint/test_examples_manifest.py build .
```

Then `node .ignore/scripts/critical-path.mjs --check .ignore/todo/todo.md`.

## 6. How an idea works

```
playground/NN_name/run_all.bat         the only entry point. Add --quick for a wiring check, never a verdict
playground/NN_name/scripts/run_flow.py a Pipeline with a declared GATE and GATE_SPEC
playground/NN_name/configs/            the recipe, fixed before any run
playground/NN_name/README.md           generated card, then hand-written notes below the markers
playground/_output/NN_name/<mode>/     stages and verdict.json, the only source of a result
```

Exit codes: 0 PASS, 4 FAIL, 3 INCOMPLETE, 1 ERROR, 2 environment missing.

**Adding an idea:** write `.ignore/implementation/plan_<name>.md` first, with the gate. Record the decision in `.ignore/owner_decisions.md`. Build a new folder that calls existing code; never edit another idea. Add it to `doc/ideas/catalog.json`, then run `build_ideas_docs.py`. Idea-local C++ is a standalone CMake project in `cpp/`, built into `build-variants/<idea>/` against `build/nosp_core.lib`; see `playground/72_baseline_panel/cpp/` for the pattern.

**Useful shared code, for calling and not copying:**

| What | Where |
|---|---|
| Win-bar scoring on idea 72's nine meshes | `playground/73_direction_distance_table/scripts/bar_core.py` |
| Fair nearest-neighbour lookup | `playground/76_fair_knn_lookup/scripts/knn_core.py` |
| Panel of partitioners on given views | `playground/72_baseline_panel/scripts/baseline_panel.py` |
| Whole-direction bootstrap CIs | `playground/56_classifier_vs_sah/scripts/classifier_core.py` |
| Fetch test meshes | [`tools/meshes/`](../tools/meshes/README.md) |

**The current win bar for new gates** (round 16): for every mesh, on unseen directions, cost / default SAH below 1, CI upper below 1, below more than half the panel, and below both `bvh-index` and the best fixed plane.

**Vocabulary.** *cost / SAH*: lower is better, below 1 beats it. *cap_holdout*: directions with y > 0.7 are never seen in training, the hard test. *interleaved*: every fifth direction held out, the easy test. *counted cost*: `Ct x node tests + Ci x triangle tests` with Ct 1.0 and Ci 1.2, not time.

## 7. Rules that catch people out

- A PASS or FAIL is final. Never re-run hoping for a different result, and never hand-edit a verdict.
- Never change a threshold, limit, view count, seed count or gate of an existing run.
- Declare a gate before any code or run.
- Never edit the frozen idea copies in `winning_ideas/` (checksum-locked; only its `README.md` index may change), or `playground/_shared` (it makes every verdict stale).
- Never hand-edit generated text: `doc/ideas/README.md`, the idea cards, or the idea list in `AGENTS.md`.
- Commit messages are a title only, with no body and no co-author line.
- Timing needs a quiet machine. Counted cost does not.
- CPU-bound work runs one at a time, and every background run gets a heartbeat and a stall check.
- Subagents never run git or builds, and never leave a background shell open.
- Never scan a whole drive, and never search `tools/training/.venv`.

## 8. Traps already paid for

| Trap | Fix |
|---|---|
| Backslashes in Bash heredocs get halved | Write such text with the file tool, or `chr(92)` in Python |
| A tool calling the header's `AssignNearFirstHints` fails to link (LNK2005), because `build/nosp_core.lib` predates its inline definition | Keep a local copy, as idea 72 does |
| A `tail -f` monitor stayed silent on Windows | Poll the log file in a loop |
| Free disk swung between 4 and 90 GB, partly because of the page file and other projects | Check free space before every run |
| The integrity check rejects a gate whose `quantifier_phrase` doesn't name the unit | Write `for every mesh (a, b, c)`, not `for every one of a, b, c` |
| `json.dump` of `doc/ideas/catalog.json` reformats the whole file | Insert entries as text |
| A flow change invalidates every stage, so a small fix can mean a full re-run | Get the flow right before the run |

## 9. What to do next

In priority order. Details are in the backlog.

1. **Make the win practical.** Try a small fixed tree library in place of 153 trees per mesh, timed with `run-per-frame-budget`, and find out why the gain disappears at 32 rays per side. Idea 81 reports scene type on 3-4 meshes each, so a scene-type claim still needs its own gate on more meshes. The mesh reading 0.119 is a poor default SAH tree, not a gain from the pick. `run-proxy-vs-time` is covered by idea 77's report, for the owner to close.
2. **Decide on graduating idea 75** (owner). Timing passed 4/4 twice; the wider mesh test failed 20/25.
3. **Understand idea 78's five failures**, especially why the generated scene's picks were all rejected planes.
4. **Try a bigger jump.** Compressed wide BVHs are reported at 1.9-2.1 x on incoherent GPU traversal, far above the tree-quality gains here. Those are others' numbers and we haven't measured them.
5. **Other leads:** make `nosp_datagen --seed` real (an engine edit, for the owner to approve), and test a mesh held out entirely.
