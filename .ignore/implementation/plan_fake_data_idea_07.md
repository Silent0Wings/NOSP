# Plan: Finish the idea 07 (asymmetric split depth) rebuild

- **Feature:** `fake-data-idea-07` (with the parent's sub-task `idea-07-real-sweep`)
- **Plan Status:** 🟢 Completed (2026-10-10; V4 and V5 wait on `asymmetric-split-depth-experiment`, which owns the sweep tool)
- **Written:** 2026-10-10
- **Parent:** `plan_playground_fake_data_purge.md` (void protocol; `nosp_pred_eval` side-budget mode for the optional model stage)
- **Playground:** `playground/07_asymmetric_split_depth/`
- **Measurement owner:** `asymmetric-split-depth-experiment` → `plan_asymmetric_split_depth_experiment.md` (`SideBudgetBuilder`, `DepthBudgetSweep`, CLI `nosp_depth_budget_sweep`, decision gate §5). This plan does **not** re-specify the sweep; it makes the flow honest around it.
- **Target files:** `playground/07_asymmetric_split_depth/run_all.bat`, `.../scripts/run_flow.py`, `.../README.md`, `playground/_output/07_asymmetric_split_depth/{full,quick}/verdict.json` (archived)
- **Architectural references:** `architectural_solution.md` §3.1, §3.2; `PLAYGROUND_RULES.md` rules 2, 8, 9

## 1. State found on 2026-10-10

The flow was already rebuilt on 2026-10-09 to call the real sweep, and the README is already VOID-stamped. What is still wrong:

| # | Problem | Evidence |
|---|---|---|
| a | The sweep binary does not exist: no `src/tools/DepthBudgetSweepMain.cpp`, no `src/spatial/SideBudgetBuilder.cpp`, no CMake target | `ls src/tools`, `grep nosp_depth_budget_sweep CMakeLists.txt` → none |
| b | A missing binary raises `fc.StepFailed` → verdict **ERROR** (exit 1). Rule 8: a step that is not built is **INCOMPLETE** (exit 3) | `run_flow.py` `sweep_preflight` |
| c | The fake flow's verdicts are still on disk: full **PASS 6/6** (2026-10-09T19:49), quick PASS 4/4. `compare_all.bat` still shows PASS | `_output/07_asymmetric_split_depth/{full,quick}/verdict.json` |
| d | Launcher bug: `exit /b %errorlevel%` inside `if exist (...)` expands at parse time → returns 0 on FAIL | `run_all.bat` (still the block form) |
| e | `_mesh_verdict` falls back to regex-scraping `report.md` when no JSON exists, i.e. the gate can be decided from prose | `run_flow.py` `_mesh_verdict` |
| f | Downstream: idea 08 dropped per-side budgets partly because of this idea's fake PASS | `todo.md` `fake-data-idea-07` |

## 2. Gate (declared, unchanged)

README (fixed before the first rebuilt run): asymmetric budgets are useful only if, at equal plane/node budget, some asymmetric setting beats the best symmetric setting by ≥ 1 % mean C/C_SAH on ≥ 2 of 6 shells, on the bunny **and** at least one contrasting mesh, with the build-time increase reported. Computed by the C++ sweep; the flow never re-derives it.

## 3. Changes

**Item 1 — void (parent Stage 2 Item 1).** Rename both stale `verdict.json` files to `verdict.voided-20261010.json`. README keeps its VOID paragraph and adds: "the 2026-10-09 rebuild has not produced a verdict yet; the sweep tool is not built".

**Item 2 — launcher.** Replace `run_all.bat` with idea 08's `goto :stub` form (comment block included). Test: a stub `run_flow.py` that exits 4 → `run_all.bat` returns 4.

**Item 3 — missing tool is INCOMPLETE.** `sweep_preflight`: missing binary → `raise Incomplete("nosp_depth_budget_sweep not built; owner: asymmetric-split-depth-experiment")` (use the parent's `S.require_binary`). A binary whose `--help` lacks a required flag stays `StepFailed` (that is a real defect, not an unfinished step).

**Item 4 — JSON only.** Delete the `report.md` regex fallback in `_mesh_verdict`. No `verdict.json`/`report.json` from the tool → `StepFailed("gate cannot be decided without the tool's JSON")`. The required JSON keys (`gatePassed`, `bestGainPct`, `passingShells`, `buildTimeIncreasePct`) are asserted present.

**Item 5 — mesh list from the tool.** `MESHES` names (`elongated_diagonal`, `high_depth_complexity`) must match what `nosp_depth_budget_sweep --help` lists; the flow reads the documented names instead of hard-coding them, and a mismatch is `StepFailed`.

**Item 6 — no model stage in this flow (decision).** The todo's fix list says "only if that gate passes, train on measured budget labels and score the model's predicted budgets by rebuild + rays". Adding that stage here would turn a sweep PASS into INCOMPLETE and change the gate declared in the README (rule 4), and the asymmetric plan lists model training as a non-goal. The budget model therefore lives where the plan already routes it: `depth-and-plane-predictor` (idea 08), which takes this experiment's measured best budgets as its label space and scores them with `nosp_pred_eval --mode side_budget` (parent Stage 1 Item 6). This plan records the hand-off in the README; the todo checkbox is ticked by that entry.

**Item 7 — splits (for the hand-off).** Whoever trains on these labels must give `interleaved` and `cap_holdout` different index sets (the fake flow used one permutation for both, so they were the same split). Written into the hand-off note.

## 4. Verification

- V1: `run_all.bat --quick` today → exit 3, `verdict.json` `INCOMPLETE`, message names `asymmetric-split-depth-experiment`.
- V2: launcher propagation test (exit 4 → 4, exit 3 → 3, exit 0 → 0).
- V3: lint green for this folder (already true on the rebuilt code; keep it so).
- V4: after the sweep tool lands: quick run produces a verdict from the tool JSON only; deleting `verdict.json` from a mesh's output dir makes the flow ERROR, not decide from markdown.
- V5: full run only after asking the user (6 shells × ≥ 256 directions × 3 meshes × modes A+B).

## 5. Acceptance

1. `compare_all.bat` shows no PASS for 07 until a fresh full sweep run.
2. Missing tool → exit 3; launcher returns the flow's exit code.
3. The verdict comes only from the C++ sweep's JSON.
4. The idea-08 per-side-budget decision is listed in the parent's downstream-recheck table.
