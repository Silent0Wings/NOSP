# Audit: Dispatch Debris Cleanup

> [!IMPORTANT]
> **Agent Action Directives**:
> - If verdict is GOOD and alignment is 100%: no action needed, implementation matches plan.
> - If verdict is GOOD with minor gaps: proceed, but file the noted gaps as follow-ups.
> - If verdict is MEDIUM or NEEDS WORK: do not mark the plan/todo item done; address "Needs Work" items first.
> - If verdict is BAD: stop, do not ship; re-plan before continuing — **this is the case here**.
> - If Verification Blocked: re-run audit once the blocker (build/tooling) is resolved before trusting this report.

- **Date:** 2026-10-08 00:15 (local)
- **Scope:** repo root (`ls -la`, `git status -uall`), `.gitignore`, `build-*`/`build-*.log`, `.ignore/agent_patches/`, `.ignore/benchmark_results/demo_scenedraw_parity/`
- **Target/Oracle:** `.ignore/implementation/plan_dispatch_debris_cleanup.md`
- **Method:** Static. Listed every path the plan names for deletion and confirmed presence/absence directly (`ls -la`, `du -sh`, `find`); read `.gitignore` directly and confirmed via `git diff -- .gitignore` (empty) and `git ls-files .gitignore` (tracked, unmodified) that no `build-*.log` line was added; cross-checked `.ignore/todo/todo.md` and `todo_raylib_integration.md` for a completion marker.
- **Overall verdict:** BAD
- **Alignment score:** 0% (0 met, 0 partial, 3 missed of 3 — plus a new-debris regression)

## Summary
**None of the plan's claimed cleanup happened.** Every single item the plan's §1.1 table lists for deletion is still present, unchanged, at full size:
- `build-g/` (422M), `build-h/` (583M), `build-i/` (189M), `build-j/` (506M), `build-final/` (188M) — all five still exist, ~1.9GB total, exactly as inventoried in the plan.
- All 7 named root log files (`build-h_build1.log`, `build-h_build2.log`, `build-h_build3.log`, `build-h_build_full.log`, `build-h_configure.log`, `build-h_ctest1.log`, `build-h_ctest_final.log`) are still present, untracked, at repo root.
- All of the named probe files (`.ignore/agent_patches/deepseek_probe.txt`, `.ignore/agent_patches/logs/probe_deepseek.log`, `.ignore/agent_patches/logs/probe_xiaomi_flash.log`, `.ignore/agent_patches/logs/probe_xiaomi_pro.log`, `.ignore/agent_patches/xiaomi_probe.txt`, `.ignore/agent_patches/tasks/probe_xiaomi.md`) are still present.
- All 9 named parity debug images in `.ignore/benchmark_results/demo_scenedraw_parity/` are still present (`new/instanced_dbg.png`, `new/vp_dbg.png`, `base/meshsplitter_again.png`, `base/meshsplitter_test.png`, `base/telemetryhud_again.png`, `neuralruntime_diff.png`, `viewerpresets_diff.png`, `new/viewerpresets_rawmodel.png` — all confirmed present by direct listing).
- `.gitignore` is tracked and **unmodified** (`git diff -- .gitignore` returns nothing; the file contains only the pre-existing `build-*/` pattern, no `build-*.log` line was ever added).

This matches `.ignore/todo/todo.md:2581` and `todo_raylib_integration.md:179`, both still unchecked (`[ ]`) — so by the project's own tracking this was never claimed done either; the plan document exists but execution never happened.

**Beyond the unfinished original cleanup, new debris of the exact same class is actively recurring at repo root right now**: `bench_out.txt`, `e00_out.txt`, `e04_debug.txt`, `e04_full.txt`, `e04_out.txt`, `e04_tail.txt`, `e07_out.txt`, `e11_out.txt`, `fib_out.txt`, `mesh_out.txt`, `mutation_out.txt`, `smoke_out.txt` (untracked, timestamps Oct 7 21:14–22:42, up to 3.2MB each) plus `Testing/Temporary/LastTest.log`, `cmake/scripts/neural_index_demo_check.cmake` (untracked loose script, unrelated to this plan's scope but also sitting at root-adjacent paths), `tools/lint/png_parity.py` (untracked), and a fresh `.ignore/benchmark_results/vp_parity_tmp/` directory with 4 PNGs (~700KB) dated Oct 7 21:34–22:29. These are not the literal filenames the plan listed (so they are not proof the *old* debris was deleted and regrew identically), but they are the same category of "stdout captured straight to repo root, never gitignored" debris the plan's own title promises to "stop it recurring." It has not stopped recurring.

This is a credibility-critical finding exactly as flagged: the plan claims deletion and a `.gitignore` fix; neither occurred; the repo root is visibly littered with both the original (undeleted) debris and new debris of the same kind.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line/path) | Notes |
|---|---|---|---|---|---|
| R1 | Delete `build-g/`, `build-h/`, `build-i/`, `build-j/`, `build-final/` | plan §1.1 | MISSED | all 5 present, `du -sh` confirms ~1.9GB total | |
| R2 | Delete 7 named root `build-h_*.log` files | plan §1.1 | MISSED | all 7 present at repo root, untracked | |
| R3 | Delete named probe files under `.ignore/agent_patches/` | plan §1.1 | MISSED | all present (`deepseek_probe.txt`, `logs/probe_deepseek.log`, `logs/probe_xiaomi_flash.log`, `logs/probe_xiaomi_pro.log`, `xiaomi_probe.txt`, `tasks/probe_xiaomi.md`) | |
| R4 | Delete 9 named parity debug images | plan §1.1 | MISSED | all present under `.ignore/benchmark_results/demo_scenedraw_parity/` | |
| R5 | Add `build-*.log` to `.gitignore` | plan §1.2.3 | MISSED | `.gitignore` tracked, unmodified, no `build-*.log` pattern; only `build-*/` (line 4) exists | |
| R6 | Point `dispatch.ps1` probes at scratch dir (conditional) | plan §1.2.4 | NOT VERIFIED | not checked — contingent on continued use, out of scope of this audit's direct evidence | |
| R7 (acceptance) | `git status --short` shows none of the listed paths | plan §4 Stage 3 Item 1 | NOT MET | `git status -uall` at session start shows the root logs/dirs are untracked (`??`) and present | |

## Findings
### Bugs
N/A (cleanup/ops task, not code).

### Needs Work
- **~1.9GB of build trees** (`build-g`, `build-h`, `build-i`, `build-j`, `build-final`) still on disk, explicitly listed for deletion and never removed.
- **7 root `build-h_*.log` files** still present and still untracked (`??` in `git status`) — exactly the problem the `.gitignore` fix was meant to prevent going forward, and the fix was never made.
- **`.gitignore` missing `build-*.log`** — even a future cleanup pass would see these recur as untracked noise.
- **Probe files and debug images** from the original inventory are all still present — zero items from the five-row deletion table were actually removed.
- **New, unrelated debris actively accumulating** at repo root (`bench_out.txt`, `e00_out.txt`, `e04_debug.txt`, `e04_full.txt`, `e04_out.txt`, `e04_tail.txt`, `e07_out.txt`, `e11_out.txt`, `fib_out.txt`, `mesh_out.txt`, `mutation_out.txt`, `smoke_out.txt`, `.ignore/benchmark_results/vp_parity_tmp/*.png`) — none of this is covered by the plan's specific deletion list (different filenames), so it cannot be scored against the plan directly, but it demonstrates the underlying problem ("dispatch debris recurring") is ongoing and unaddressed by any mechanism this plan was supposed to put in place.

### Out of Scope / Misaligned
- The new root-level debris (`e04_*`, `bench_out.txt`, etc.) is outside this plan's named scope (different filenames/sources) and should not be deleted by an agent — flagging only as evidence the recurrence problem is unresolved, per task instructions (**do not delete anything**, verification only).

### Good
N/A — no part of this plan was executed.

## Prioritized Action List
1. (High) Actually execute plan Stage 1/2: list and delete the five build trees, 7 root logs, probe files, and 9 debug images per the plan's own table (after a human/agent look at each, per the plan's Golden Rule) — none of this has happened yet.
2. (High) Add `build-*.log` to `.gitignore` to stop this specific recurrence.
3. (Medium) Given new debris is accumulating under different names (`e04_out.txt` etc.), consider broadening the `.gitignore` pattern or the cleanup plan to cover `*_out.txt`/`*_debug.txt`-style scratch captures at repo root, since the narrow `build-*.log` fix alone won't stop today's visible recurrence.
4. (Low) Re-run `git status --short` after cleanup to confirm the plan's own acceptance check (§5, row G) actually passes.

## Assumptions & Limits
- Static verification only; no deletions were performed by this audit (per task instructions).
- File timestamps (Oct 7, same day as the plan) are used only to establish the new debris is recent/ongoing, not to prove a causal link to this specific plan's (non-)execution.
- `.ignore/todo/todo.md:2581` and `todo_raylib_integration.md:179` corroborate: both still show this item unchecked, consistent with the on-disk evidence that no execution occurred.
